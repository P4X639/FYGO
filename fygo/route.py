"""Routage explicable des modèles par profil de tâche (nuit du 18/11, EXPÉRIMENTAL : décision seulement).

Ce module DÉCIDE et EXPLIQUE ; il n'exécute rien et ne charge jamais de modèle :
- lectures seules : registre (fygo.toml), qualité mesurée (`Brain.quality`), latence (`Brain.cost`), état du routeur
  (`GET /models`, `GET /slots` — aucun chargement), mémoire GPU (`dashboard.resources`) ;
- aucun appel de génération, aucun changement du modèle de production (`Brain.pick` reste la règle des appels réels).

Politique, dans cet ordre :
1. Profil de la demande (règles lexicales lisibles, ou imposé) → catégorie mesurée, capacité, préférence qualité / vitesse.
2. Exclusions motivées : capacité absente ; modèle distant ou simulé ; contexte trop court pour la demande ; modèle non
   chargé dont le chargement ne tient pas dans la mémoire GPU libre (il faudrait décharger : jamais décidé ici).
3. Score décomposé (affiché) : qualité − poids × latence relative − pénalité de chargement − pénalité de file d'attente.
   Les poids dépendent de la préférence du profil. Un modèle non chargé n'est retenu que si son gain de qualité dépasse
   le coût estimé du chargement.
4. Mode manuel : le modèle imposé est retenu s'il est admissible ; sinon refus motivé (jamais de substitution silencieuse).
"""
from __future__ import annotations

import json
import re
import statistics
import threading
import time
import urllib.request
from pathlib import Path

PROFILES = {
    "conversation":  {"libelle": "conversation simple", "categorie": "reasoning", "capacite": "chat", "preference": "vitesse"},
    "raisonnement":  {"libelle": "raisonnement complexe", "categorie": "reasoning", "capacite": "chat", "preference": "qualite"},
    "programmation": {"libelle": "programmation", "categorie": "code", "capacite": "tools", "preference": "qualite"},
    "extraction":    {"libelle": "extraction documentaire", "categorie": "extraction", "capacite": "chat", "preference": "vitesse"},
    "synthese":      {"libelle": "synthèse", "categorie": "agent", "capacite": "chat", "preference": "qualite"},
    "agent":         {"libelle": "mission multi-étapes avec outils", "categorie": "agent", "capacite": "tools", "preference": "qualite",
                      "amortissement": 10},   # mission longue : le chargement est payé une fois pour ~10 échanges
    "embeddings":    {"libelle": "embeddings", "capacite": "embedding"},
    "reranking":     {"libelle": "reclassement", "capacite": "rerank"},
    "creatif":       {"libelle": "génération créative (image)", "capacite": "image"},
}
# Règles lexicales, la première qui s'applique l'emporte (ordre : du plus spécifique au plus général).
RULES = [
    ("creatif", r"\b(image|illustration|dessin|dessine|photo|visuel|logo|affiche)\b"),
    ("embeddings", r"\b(embeddings?|vectoris\w*|vecteurs? s[ée]mantiques?)\b"),
    ("reranking", r"\b(reclass\w*|rerank\w*|r[ée]ordonne\w*)\b"),
    ("programmation", r"\b(code|fonction|python|script|bug|test unitaire|programme|refactor\w*|regex|sql|compile\w*)\b"),
    ("extraction", r"\b(extrai\w*|json|champs?|tableau|structur\w*|anonymis\w*|liste les|relève)\b"),
    ("agent", r"\b(mission|livrable|plusieurs étapes|écris un fichier|crée un fichier|rapport\.md)\b"),
    ("synthese", r"\b(résum\w*|synth[èé]\w*|rapport|compte rendu|bilan|récapitul\w*)\b"),
    ("raisonnement", r"\b(pourquoi|démontre\w*|prouve\w*|raisonn\w*|compare\w*|analyse\w*|calcule\w*|probabilit\w*|stratégie|explique en détail)\b"),
]
WEIGHTS = {"qualite": {"latence": 0.01, "chargement": 0.01},     # points de qualité (échelle 0–1) par seconde de latence ou de chargement
           "vitesse": {"latence": 0.05, "chargement": 0.03}}      # (la file d'attente coûte la latence d'une requête)
NOISE = 0.05                    # écart de qualité dans le bruit de mesure (≈ 2 tâches sur 46) : modèles traités ex æquo
LOAD_S_PER_GIB = 1.5            # estimation du temps de chargement (lecture disque + allocation), à mesurer
MEM_MARGIN_GIB = 2.0            # marge (cache KV, tampons)


# Appels en cours dans ce processus, par modèle (tenu par Brain.chat) : la part de la file que /slots ne montre pas.
_inflight: dict[str, int] = {}
_inflight_lock = threading.Lock()
_medians: dict = {}


def inflight(model: str, delta: int) -> None:
    with _inflight_lock:
        _inflight[model] = max(0, _inflight.get(model, 0) + delta)


def median_durations(store, names, ttl: float = 60.0, n: int = 300) -> dict:
    """Durée médiane mesurée d'un appel, par modèle : journal `llm` (n derniers appels), mise en cache `ttl` secondes."""
    now, out = time.time(), {}
    for name in names:
        hit = _medians.get((id(store), name))
        if hit and now - hit[0] < ttl:
            out[name] = hit[1]
            continue
        xs = [r["s"] for r in store.rows("SELECT json_extract(data,'$.seconds') AS s FROM events WHERE kind='llm' "
                                          "AND json_extract(data,'$.model')=? ORDER BY id DESC LIMIT ?", (name, n))
              if isinstance(r["s"], (int, float))]
        val = {"duree_s": round(statistics.median(xs), 2), "n": len(xs), "source": f"journal llm ({len(xs)} appels)"} if xs else None
        _medians[(id(store), name)] = (now, val)
        out[name] = val
    return out


def queue_of(system, state: dict, names) -> dict:
    """Requêtes en cours × durée médiane mesurée, par modèle (la latence du registre à défaut de mesure)."""
    med = median_durations(system.store, names)
    with _inflight_lock:
        local = dict(_inflight)
    out = {}
    for name in names:
        busy = 1 if (state.get(name) or {}).get("occupe") else 0
        m = med.get(name)
        out[name] = {"en_cours": max(local.get(name, 0), busy), "duree_s": m["duree_s"] if m else None,
                     "source": m["source"] if m else "latence du registre (aucun appel journalisé)"}
    return out


def classify(request: str) -> tuple[str, str]:
    low = (request or "").lower()
    for prof, rx in RULES:
        m = re.search(rx, low)
        if m:
            return prof, f"mot-clé « {m.group(0)} »"
    return "conversation", "aucun indice de tâche particulière"


def tokens_of(text: str) -> int:
    return max(1, len(text or "") // 3)             # estimation prudente (≈ 3 caractères par jeton en français)


def model_gib(cfg, m) -> float | None:
    if not m.file:
        return None
    p = cfg.path("models", "~/models") / m.file
    try:
        return round(p.stat().st_size / 2**30, 1)
    except OSError:
        return None


def router_state(cfg, timeout: float = 1.5, slots: bool = False) -> dict:
    """État réel du routeur, en lecture seule : {modèle: {"etat": loaded|unloaded|loading|…, "occupe": bool|None}}.

    `slots=False` (défaut, V0.12) : `GET /models` seulement, « occupe » reste None. `GET /slots?model=X` est transmis à
    l'instance du modèle, où il compte comme une tâche (SLOT_GET) et remet à zéro le compteur d'inactivité de
    `--sleep-idle-seconds` (llama.cpp b12418, server-queue.cpp, task_resets_idle_timer) : un portail ouvert qui relit
    l'état toutes les 15 s empêchait tout modèle chargé de s'endormir (gpt-oss-120b éveillé 78 min sans requête le 20/11,
    qwen3.6 8 h 35 la nuit du 19 au 20). Ne demander les emplacements qu'au moment d'une vraie décision ponctuelle."""
    base, key = cfg.endpoint("local")
    root = base.rstrip("/").removesuffix("/v1")
    hdr = {"Authorization": f"Bearer {key}"} if key else {}

    def get(path):
        with urllib.request.urlopen(urllib.request.Request(root + path, headers=hdr), timeout=timeout) as r:
            return json.load(r)
    out = {}
    try:
        for m in get("/models").get("data", []):
            out[m["id"]] = {"etat": (m.get("status") or {}).get("value", "inconnu"), "occupe": None}
    except Exception as e:
        return {"_erreur": f"routeur injoignable : {type(e).__name__}"}
    for name, st in out.items():
        if slots and st["etat"] == "loaded":
            try:
                slots = get(f"/slots?model={name}")
                st["occupe"] = bool(slots) and all(s.get("is_processing") for s in slots)
            except Exception:
                st["occupe"] = None
    return out


def gpu_free_gib(res: dict) -> float | None:
    g = (res or {}).get("gpu") or {}
    if g.get("vram_total_gib") is not None and g.get("vram_used_gib") is not None:
        return round(g["vram_total_gib"] - g["vram_used_gib"], 1)
    return None


def route(system, request: str = "", profile: str | None = None, model: str | None = None, tokens: int | None = None,
          max_tokens: int = 2048, state: dict | None = None, resources: dict | None = None, queue: dict | None = None,
          need_tools: bool = False, why: str | None = None) -> dict:
    """Décision expliquée. `state` / `resources` / `queue` : état imposé (scénarios reproductibles, marqué « simulé ») ;
    sinon lus sur la machine (« réel »). `queue` : {modèle: {"en_cours", "duree_s", "source"}} ; `need_tools` : l'appel
    transmet des outils (capacité tools exigée) ; `why` : origine d'un profil imposé."""
    s = system
    real = state is None
    if profile is None:
        profile, why = classify(request)
    else:
        why = why or "profil imposé"
    if profile not in PROFILES:
        raise ValueError(f"profil inconnu : {profile} (connus : {', '.join(PROFILES)})")
    P = dict(PROFILES[profile])
    if need_tools and P.get("capacite") == "chat":
        P["capacite"] = "tools"
    if state is None:
        state = router_state(s.cfg, slots=True)        # `fygo route` : une lecture ponctuelle, pas une scrutation
    if resources is None:
        from .dashboard import resources as _res
        resources = _res(s.cfg)
    free = gpu_free_gib(resources)
    need_ctx = (tokens if tokens is not None else tokens_of(request)) + (max_tokens if P["capacite"] in ("chat", "tools") else 0)
    out = {"demande": (request or "")[:300], "profil": profile, "libelle": P["libelle"], "profil_raison": why,
           "mode": "manuel" if model else "auto", "etat": "réel" if real else "simulé", "memoire_gpu_libre_gio": free,
           "contexte_requis": need_ctx, "candidats": [], "modele": None, "raisons": []}
    if state.get("_erreur"):
        out["raisons"].append(state["_erreur"] + " : état des modèles inconnu (traités comme non chargés)")

    if P["capacite"] == "image":
        cm = (s.cfg.get("creative.models", {}) or {})
        ok = {n: c for n, c in cm.items() if "txt2img" in (c.get("tasks") or [])}
        if model and model not in ok:
            out["raisons"].append(f"modèle imposé « {model} » : pas un modèle d'image déclaré ({', '.join(ok) or 'aucun'})")
            return out
        pick = model or (min(ok, key=lambda n: ok[n].get("memory_gb", 99)) if ok else None)
        out["candidats"] = [{"modele": n, "memoire_requise_gio": c.get("memory_gb"), "licence": c.get("license")} for n, c in ok.items()]
        out["modele"] = pick
        out["raisons"].append(f"FYGO Creative : {pick or 'aucun modèle d image déclaré'} ({'imposé' if model else 'le moins gourmand en mémoire'}) ; "
                              "génération seulement sur confirmation (mission)")
        if pick and free is not None and ok[pick].get("memory_gb", 0) + MEM_MARGIN_GIB > free:
            out["raisons"].append(f"mémoire GPU libre {free} Gio < {ok[pick]['memory_gb'] + MEM_MARGIN_GIB} Gio : attendre ou libérer")
        return out

    models = s.cfg.models()
    cands = [m for m in models.values() if P["capacite"] in m.capabilities]
    if model and model not in models:
        out["raisons"].append(f"modèle imposé « {model} » inconnu du registre : refusé (aucune substitution)")
        return out
    lat = {m.name: s.brain.cost(m) * 10 for m in cands}             # Brain.cost = latence d'un échange type / 10
    if queue is None:
        queue = queue_of(s, state, [m.name for m in cands])
    lat_min = min(lat.values()) if lat else 1.0
    rows = []
    for m in cands:
        r = {"modele": m.name, "contexte": m.ctx}
        st = state.get(m.name, {"etat": "absent", "occupe": None})
        r["etat"], r["occupe"] = st.get("etat"), st.get("occupe")
        r["taille_gio"] = model_gib(s.cfg, m)
        if "categorie" in P:
            q, measured = s.brain.quality(m, P["categorie"])
            sc = s.store.scores().get(m.name, {})
            r["qualite"], r["mesuree"] = round(q, 3), measured
            r["mesure"] = ("mesurée" if P["categorie"] in sc else "moyenne d'autres catégories mesurées" if sc else "a priori du registre")
        r["latence_s"] = round(lat[m.name], 2)
        excl = None
        if s.brain.remote(m) or s.brain.simulated(m):
            excl = "modèle distant ou simulé : jamais choisi par le routage local"
        elif m.file and m.name not in s.brain.available(P["capacite"]) and m not in s.brain.available(P["capacite"]):
            excl = "fichier absent ou profil matériel incompatible"
        elif m.ctx < need_ctx:
            excl = f"contexte {m.ctx} < {need_ctx} jetons requis"
        elif r["etat"] != "loaded" and r["taille_gio"] and free is not None and r["taille_gio"] + MEM_MARGIN_GIB > free:
            excl = f"non chargé ; chargement ≈ {r['taille_gio'] + MEM_MARGIN_GIB:.0f} Gio > {free} Gio libres (il faudrait décharger)"
        r["exclu"] = excl
        if not excl and "categorie" in P:
            w = WEIGHTS[P["preference"]]
            load_s = 0.0 if r["etat"] == "loaded" else (r["taille_gio"] or 0) * LOAD_S_PER_GIB
            qd = queue.get(m.name) or {}
            r["file_en_cours"] = int(qd.get("en_cours") or (1 if r["occupe"] else 0))
            r["duree_mediane_s"] = qd.get("duree_s") if qd.get("duree_s") is not None else lat[m.name]
            r["duree_source"] = qd.get("source") or "latence du registre"
            r["attente_estimee_s"] = round(r["file_en_cours"] * r["duree_mediane_s"], 2)   # requêtes en cours × durée médiane
            pen = {"latence": round(w["latence"] * (lat[m.name] - lat_min), 3),
                   "chargement": round(w["chargement"] * load_s / P.get("amortissement", 1), 3),
                   "file": round(w["latence"] * r["attente_estimee_s"], 3)}
            r["penalites"], r["chargement_estime_s"] = pen, round(load_s, 1)
        rows.append(r)
    scored = [r for r in rows if not r["exclu"] and "penalites" in r]
    if scored:
        top = max(r["qualite"] for r in scored)
        for r in scored:                              # écart dans le bruit de mesure : même qualité que le meilleur
            r["qualite_retenue"] = top if top - r["qualite"] < NOISE else r["qualite"]
            r["score"] = round(r["qualite_retenue"] - sum(r["penalites"].values()), 3)
    out["candidats"] = rows
    ok = [r for r in rows if not r["exclu"]]
    if model:
        r = next((x for x in rows if x["modele"] == model), None)
        if r is None or r["exclu"]:
            out["raisons"].append(f"modèle imposé « {model} » refusé : {r['exclu'] if r else 'capacité ' + P['capacite'] + ' absente'}")
            return out
        out["modele"] = model
        out["raisons"].append(f"imposé par l'utilisateur (mode manuel){'' if r.get('etat') == 'loaded' else ' ; non chargé : chargement au premier appel'}")
        return out
    if not ok:
        out["raisons"].append("aucun modèle admissible : " + " ; ".join(f"{r['modele']} — {r['exclu']}" for r in rows))
        return out
    if "categorie" not in P:                          # embeddings, reclassement : un seul modèle de service
        best = ok[0]
        out["modele"] = best["modele"]
        out["raisons"].append(f"modèle de service unique pour « {P['libelle']} »")
        return out
    best = max(ok, key=lambda r: (r["score"], r["etat"] == "loaded", -r["latence_s"]))
    if best["etat"] != "loaded":                     # règle 3 : charger exige un GAIN DE QUALITÉ, pas seulement de latence
        loaded = [r for r in ok if r["etat"] == "loaded" and r["qualite_retenue"] >= best["qualite_retenue"]]
        if loaded:
            keep = max(loaded, key=lambda r: r["score"])
            out["raisons"].append(f"{best['modele']} aurait un meilleur score ({best['score']}) mais n'est pas chargé et n'apporte "
                                  f"aucun gain de qualité sur {keep['modele']} (chargé) : pas de chargement")
            best = keep
    out["modele"] = best["modele"]
    pref = "qualité" if P["preference"] == "qualite" else "vitesse à qualité proche"
    out["raisons"].append(f"profil « {P['libelle']} » ({why}) : préférence {pref}, catégorie mesurée « {P['categorie']} »")
    tie = [r["modele"] for r in ok if r is not best and r.get("qualite_retenue") == best.get("qualite_retenue") and r["qualite"] != best["qualite"]]
    if tie:
        out["raisons"].append(f"écart de qualité avec {', '.join(tie)} inférieur à {NOISE} (bruit de mesure) : ex æquo")
    fq = f", file {best['file_en_cours']} × {best['duree_mediane_s']} s" if best.get("file_en_cours") else ""
    out["raisons"].append(f"{best['modele']} : qualité {best['qualite']} ({best['mesure']}), "
                          f"latence {best['latence_s']} s, {'chargé' if best['etat'] == 'loaded' else 'non chargé'}"
                          f"{', occupé' if best['occupe'] else ''}{fq} → score {best['score']}")
    others = sorted((r for r in ok if r is not best), key=lambda r: -r["score"])
    for r in others[:2]:
        gap = round(best["score"] - r["score"], 3)
        main = max(r["penalites"], key=r["penalites"].get) if any(r["penalites"].values()) else None
        out["raisons"].append(f"écarté : {r['modele']} (score {r['score']}, −{gap}"
                              + (f" ; pénalité principale : {main} {r['penalites'][main]}" if main else "")
                              + (f" ; qualité {r['qualite']}, {r['mesure']}" if r["qualite"] != best["qualite"] else "") + ")")
    for r in rows:
        if r["exclu"]:
            out["raisons"].append(f"exclu : {r['modele']} — {r['exclu']}")
    return out
