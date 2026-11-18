"""Lot D — banc reproductible sur le serveur d'inférence déjà en service (aucun nouveau moteur, aucun téléchargement).

Deux profils :
- « rapide » (≈ 3 min) : 2 consignes × répétitions, 14 questions de qualité (evals/core.json), 6 questions RAG ;
- « complet » (≈ 15 min) : 3 consignes dont un long contexte (≈ 3 000 jetons, aiguille à retrouver) × répétitions,
  33 questions de qualité (core + hard, tous les types de vérification : regex, JSON, code exécuté isolé, appels
  d'outils), 43 questions RAG : evals/rag_demo.json en choix automatique des bases (comme le chat ; ses documents attendus sont
  dans ia-recherche, python-docs et inference-locale), evals/fygo_docs.json sur la base fygo-docs.
  Jusqu'au banc n° 5, rag_demo était forcé sur ia-recherche : 7 de ses documents attendus n'y figurent pas (erreur de
  conception du banc, corrigée le 18/11) ; la clé d'appariement inclut la base, ces bancs ne sont donc pas comparés au-delà.
Mesures : premier jeton (flux), débit de génération et de lecture du prompt (minutages de llama-server), durée totale,
mémoire GPU (sysfs) et système avant / pic / après, charge ; qualité ; RAG : recherche (document attendu parmi les
extraits, temps de recherche) séparée de la génération (réponse attendue, renvois valides, document cité).
Statistiques : médiane, p95, min, max, coefficient de variation, intervalle de confiance à 95 % de la médiane
(bootstrap à graine fixe). Occupation vérifiée pendant la mesure : un banc perturbé est marqué comme tel.
Comparaison (`compare`) : un écart n'est un gain ou une perte **mesurés** que s'il dépasse le bruit (intervalles
disjoints et écart ≥ 3 %) ; qualité et RAG comparés question par question (test exact de McNemar, p < 0,05). Conditions et résultats bruts conservés.
"""
from __future__ import annotations

import json
import random
import re
import statistics
import threading
import time
from pathlib import Path

from .. import llm
from ..config import ROOT

PROMPTS = [
    ("court", "Explique en trois phrases ce qu'est la quantification d'un modèle de langage."),
    ("long", "Rédige un paragraphe d'environ 250 mots sur les avantages et les limites de l'inférence locale des modèles de langage."),
]
PROFILES = {
    "rapide": {"prompts": ("court", "long"), "qualite": ("core.json",), "rag": (("rag_demo.json", None, 6),)},          # None : choix automatique des bases
    "complet": {"prompts": ("court", "long", "contexte"), "qualite": ("core.json", "hard.json"),
                "rag": (("rag_demo.json", None, None), ("fygo_docs.json", "fygo-docs", None))},
}
MIN_GAIN_PCT = 3.0


def long_context(n: int = 140) -> tuple[str, str]:
    """Registre synthétique déterministe (≈ 3 000 jetons) et une aiguille à retrouver : lecture du prompt mesurée sur un
    contenu identique d'une version à l'autre, et réponse vérifiable."""
    rnd = random.Random(1151)
    rows = [f"Fiche {i:03d} : composant {rnd.choice(['alpha', 'bravo', 'delta', 'kappa', 'sigma'])}-{rnd.randint(100, 999)}, "
            f"port {rnd.randint(2000, 9999)}, responsable équipe {rnd.choice(['nord', 'sud', 'est', 'ouest'])}, "
            f"révision {rnd.randint(1, 40)}." for i in range(n)]
    target = rows[97]
    port = re.search(r"port (\d+)", target).group(1)
    text = ("Voici un registre technique.\n\n" + "\n".join(rows) +
            "\n\nQuestion : quel est le port de la fiche 097 ? Réponds par le seul numéro de port, puis une phrase qui résume le registre.")
    return text, port


def mem() -> dict:
    from ..compute import _vram_used
    m = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
    return {"gpu_gio": round(_vram_used() / 2**30, 2), "ram_dispo_gio": round(m["MemAvailable"] / 2**20, 2),
            "charge_1min": float(Path("/proc/loadavg").read_text().split()[0])}


class Sampler(threading.Thread):
    """Pics de mémoire GPU, minimum de mémoire disponible et charge pendant la mesure (une lecture toutes les 0,5 s)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop, self.peak_gpu, self.min_ram, self.max_load = threading.Event(), 0.0, 1e9, 0.0

    def run(self):
        while not self.stop.is_set():
            try:
                m = mem()
                self.peak_gpu, self.min_ram = max(self.peak_gpu, m["gpu_gio"]), min(self.min_ram, m["ram_dispo_gio"])
                self.max_load = max(self.max_load, m["charge_1min"])
            except Exception:
                pass
            self.stop.wait(0.5)


def stats(xs: list[float]) -> dict | None:
    """Médiane, p95, extrêmes, coefficient de variation et intervalle de confiance à 95 % de la médiane (bootstrap, graine fixe)."""
    xs = [float(x) for x in xs if x is not None]
    if not xs:
        return None
    s = sorted(xs)
    med = statistics.median(s)
    rnd = random.Random(7)
    boots = sorted(statistics.median(rnd.choices(s, k=len(s))) for _ in range(400)) if len(s) > 1 else [med]
    mean = statistics.fmean(s)
    return {"n": len(s), "mediane": round(med, 3), "p95": round(s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))], 3),
            "min": round(s[0], 3), "max": round(s[-1], 3),
            "cv_pct": round(100 * statistics.pstdev(s) / mean, 1) if len(s) > 1 and mean else None,
            "ic95": [round(boots[int(0.025 * (len(boots) - 1))], 3), round(boots[int(0.975 * (len(boots) - 1))], 3)]}


def timed_stream(base: str, key: str | None, model: str, prompt: str, max_tokens: int = 1024) -> dict:
    """Une requête en flux : temps jusqu'au premier jeton (réflexion comprise), puis minutages rendus par llama-server."""
    t0, first, text, timings, usage = time.time(), None, [], {}, {}
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": max_tokens,
               "stream_options": {"include_usage": True}}
    for line in llm.stream(base, payload, key=key, timeout=600):
        if not line.startswith(b"data:") or line.strip() == b"data: [DONE]":
            continue
        try:
            d = json.loads(line[5:])
        except ValueError:
            continue
        delta = ((d.get("choices") or [{}])[0].get("delta") or {})
        if first is None and (delta.get("content") or delta.get("reasoning_content")):
            first = time.time() - t0
        text.append(delta.get("content") or "")
        timings = d.get("timings") or timings
        usage = d.get("usage") or usage
    return {"ttft_s": round(first, 3) if first else None, "total_s": round(time.time() - t0, 2), "texte": "".join(text),
            "gen_tps": timings.get("predicted_per_second"), "prompt_tps": timings.get("prompt_per_second"),
            "prompt_jetons": timings.get("prompt_n"), "jetons": usage.get("completion_tokens") or timings.get("predicted_n")}


def quality_set(n: int = 6) -> list[dict]:
    """Ancien jeu (profil d'origine, conservé pour comparer aux bancs n° 1 et 2) : questions à regex de core.json."""
    qs = json.loads((ROOT / "evals" / "core.json").read_text())
    return [q for q in qs if (q.get("check") or {}).get("type") == "regex"][:n]


def run_bench(it, model: str | None = None, repeat: int = 3, label: str = "référence", reco_id: int | None = None,
              rag: int | None = None, force: bool = False, profile: str = "rapide", engine: dict | None = None) -> dict:
    from ..evals import check
    s = it.s
    why = it.busy()
    if why and not force:
        return {"etat": "refusé", "raisons": why}
    if profile not in PROFILES:
        return {"etat": "refusé", "raisons": [f"profil inconnu : {profile}"]}
    prof = PROFILES[profile]
    models = {n: m for n, m in s.cfg.models().items() if m.file and "chat" in (m.capabilities or [])}
    model = model or s.cfg.get("intel.bench_model", None) or next(iter(models))
    if model not in models:
        return {"etat": "refusé", "raisons": [f"modèle local inconnu : {model}"]}
    inv = it.db.one("SELECT id, sha, data FROM inventory ORDER BY id DESC LIMIT 1")
    eng = engine or next((e for e in (inv["data"]["moteurs"] if inv else []) if e.get("peripheriques")), {})
    ctx_text, needle = long_context()
    sets = {f: __import__("hashlib").sha256((ROOT / "evals" / f).read_bytes()).hexdigest()[:8]
            for f in {*prof["qualite"], *(r[0] for r in prof["rag"])}}
    cond = {"modele": model, "fichier": models[model].file, "moteur": eng.get("nom"), "version_moteur": eng.get("version"),
            "instance_essai": {k: eng[k] for k in ("sha256", "dossier", "port") if k in eng} or None, "inventaire": inv["sha"] if inv else None, "profil_calcul": __import__("fygo.compute", fromlist=["x"]).effective_profile(s.cfg),
            "profil": profile, "repetitions": repeat, "temperature": 0, "jeux": sets, "occupation_au_depart": why,
            "avant": mem(), "debut": time.strftime("%Y-%m-%d %H:%M:%S")}
    bid = it.db.execute("INSERT INTO benches(ts, status, label, model, reco_id, conditions) VALUES(?,?,?,?,?,?)",
                        (time.time(), "en cours", label, model, reco_id, json.dumps(cond, ensure_ascii=False))).lastrowid
    base, key = s.cfg.endpoint(models[model].endpoint)
    raw, errors, disturbed = [], [], []
    def watch():                                     # perturbation : une autre activité utilise le modèle pendant la mesure
        w = [x for x in it.busy() if "banc" not in x]
        if w:
            disturbed.extend(x for x in w if x not in disturbed)
    sampler = Sampler()
    sampler.start()
    prompts = dict(PROMPTS, contexte=ctx_text)
    try:
        timed_stream(base, key, model, "Bonjour.", 16)               # préchauffage : chargement éventuel du modèle, non compté
        for i in range(repeat):
            for name in prof["prompts"]:
                try:
                    r = timed_stream(base, key, model, prompts[name])
                    row = {"test": name, "essai": i + 1, **{k: v for k, v in r.items() if k != "texte"}, "extrait": r["texte"][:200]}
                    if name == "contexte":
                        row["aiguille_trouvee"] = needle in r["texte"]
                    raw.append(row)
                except Exception as e:
                    errors.append(f"{name}#{i + 1}: {type(e).__name__}: {str(e)[:120]}")
            watch()
        qual = []
        tasks = [t for f in prof["qualite"] for t in json.loads((ROOT / "evals" / f).read_text())]
        if profile == "rapide" and prof["qualite"] == ("core.json",):
            tasks = tasks[:14]
        for q in tasks:
            try:
                t0 = time.time()
                r = s.brain.chat(q.get("category", "chat"), [{"role": "user", "content": q["prompt"]}], tools=q.get("tools"), model=model,
                                 temperature=0.0, max_tokens=2048, actor="intel", retry=False)
                ok, how = check(q, r, s.guardian)
                if r.get("truncated"):
                    ok, how = False, "raisonnement tronqué à max_tokens"
                qual.append({"id": q["id"], "categorie": q.get("category"), "ok": bool(ok), "pourquoi": str(how)[:120],
                             "reponse": (r["content"] or "")[:160], "secondes": round(time.time() - t0, 2)})
            except Exception as e:
                qual.append({"id": q["id"], "categorie": q.get("category"), "ok": False, "pourquoi": f"erreur : {type(e).__name__}"})
                errors.append(f"qualité {q['id']}: {type(e).__name__}")
        watch()
        ragres = []
        for fname, kb, n in prof["rag"]:
            if kb is not None and kb not in s.knowledge.names():
                errors.append(f"rag: base absente {kb}")
                continue
            demo = json.loads((ROOT / "evals" / fname).read_text())
            for q in demo[: (rag if rag is not None else n) or None]:
                try:
                    a = s.knowledge.answer(q["q"], [kb] if kb else None, model=model, actor="intel")
                    if not q.get("doc"):          # question sans réponse dans la base : on attend une abstention, sans renvoi
                        abst = bool(re.search(r"ne permettent pas de répondre", a["answer"], re.I))
                        ok_r = {"retrouve": None, "reponse_attendue": abst, "document_cite": None,
                                "renvois_valides": not a["invalid_citations"], "abstention": True}
                    else:
                        ok_r = {"retrouve": any(q["doc"] in (h.get("name") or "") for h in a.get("hits", [])),
                                "reponse_attendue": all(re.search(k, a["answer"], re.I) for k in q["keys"]),
                                "document_cite": any(q["doc"] in (s_["cite"] or "") for s_ in a["sources"]),
                                "renvois_valides": bool(a["cited"]) and not a["invalid_citations"]}
                    ragres.append({"base": kb or "auto", "question": q["q"][:90], **ok_r,
                                   "recherche_ms": sum(v for k, v in a["timings"].items() if k != "generate_ms" and isinstance(v, (int, float))),
                                   "generation_ms": a["timings"].get("generate_ms")})
                except Exception as e:
                    errors.append(f"rag: {type(e).__name__}: {str(e)[:100]}")
            watch()
    finally:
        sampler.stop.set()
        sampler.join(2)
    after = mem()
    by = lambda test, k: [r[k] for r in raw if r["test"] == test and r.get(k) is not None]
    gen_all = [r["gen_tps"] for r in raw if r.get("gen_tps")]
    st = {"generation_tps": stats(gen_all), "premier_jeton_s": stats([r["ttft_s"] for r in raw if r.get("ttft_s")]),
          "lecture_prompt_tps": stats([r["prompt_tps"] for r in raw if r.get("prompt_tps")]),
          **{f"{t}_{k}": stats(by(t, src)) for t in prof["prompts"] for k, src in (("generation_tps", "gen_tps"), ("duree_s", "total_s"))},
          "contexte_lecture_tps": stats(by("contexte", "prompt_tps")),
          "rag_recherche_ms": stats([r["recherche_ms"] for r in ragres]), "rag_generation_ms": stats([r["generation_ms"] for r in ragres if r["generation_ms"]])}
    frac = lambda xs: f"{sum(xs)}/{len(xs)}" if xs else None
    med = lambda k: (st.get(k) or {}).get("mediane")
    res = {"profil": profile, "debit_generation_tps": med("generation_tps"), "debit_prompt_tps": med("lecture_prompt_tps"),
           "premier_jeton_s": med("premier_jeton_s"), "variation_debit_pct": (st.get("generation_tps") or {}).get("cv_pct"),
           "contexte_long_tps": med("contexte_lecture_tps"),
           "aiguille": frac([r["aiguille_trouvee"] for r in raw if "aiguille_trouvee" in r]),
           "qualite": frac([q["ok"] for q in qual]),
           "qualite_par_categorie": {c: frac([q["ok"] for q in qual if q["categorie"] == c]) for c in sorted({q["categorie"] for q in qual})},
           "rag_fidelite": frac([r["reponse_attendue"] and r["renvois_valides"] for r in ragres]),
           "rag_document_cite": frac([r["document_cite"] for r in ragres if not r.get("abstention")]),
           "rag_recherche_retrouve": frac([r["retrouve"] for r in ragres if not r.get("abstention")]),
           "rag_abstention": frac([r["reponse_attendue"] for r in ragres if r.get("abstention")]),
           "gpu_pic_gio": round(sampler.peak_gpu, 2), "gpu_hausse_gio": round(sampler.peak_gpu - cond["avant"]["gpu_gio"], 2),
           "ram_dispo_min_gio": round(sampler.min_ram, 2) if sampler.min_ram < 1e9 else None,
           "charge_max": sampler.max_load, "erreurs": len(errors), "perturbations": disturbed, "stats": st, "nature": "mesure locale"}
    cond["apres"] = after
    cond["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    status = ("perturbé" if disturbed else "terminé") if not errors else ("partiel" if raw else "échec")
    it.db.execute("UPDATE benches SET ended=?, status=?, conditions=?, results=?, raw=? WHERE id=?",
                  (time.time(), status, json.dumps(cond, ensure_ascii=False), json.dumps(res, ensure_ascii=False),
                   json.dumps({"generation": raw, "qualite": qual, "rag": ragres, "erreurs": errors}, ensure_ascii=False), bid))
    if reco_id:
        it.db.execute("UPDATE recos SET measured=? WHERE id=?", (json.dumps({"banc": bid, **{k: v for k, v in res.items() if k != "stats"}},
                                                                           ensure_ascii=False), reco_id))
    it.db.log("banc", {"id": bid, "modele": model, "profil": profile, "etat": status})
    return {"id": bid, "etat": status, "resultats": {k: v for k, v in res.items() if k != "stats"}, "erreurs": errors[:10]}


# ---------- comparaison de deux bancs (avant / après une mise à jour) : gain ou perte seulement au-delà du bruit
HIGHER = {"generation_tps": True, "lecture_prompt_tps": True, "contexte_lecture_tps": True, "premier_jeton_s": False,
          "rag_recherche_ms": False, "rag_generation_ms": False}


def _verdict(a: dict | None, b: dict | None, higher: bool) -> dict:
    if not a or not b:
        return {"verdict": "non comparable", "raison": "mesure absente d'un côté"}
    d = 100 * (b["mediane"] - a["mediane"]) / a["mediane"] if a["mediane"] else 0.0
    disjoint = b["ic95"][0] > a["ic95"][1] or b["ic95"][1] < a["ic95"][0]
    better = d > 0 if higher else d < 0
    if a["n"] < 3 or b["n"] < 3:
        v = "indicatif (moins de 3 mesures)"
    elif disjoint and abs(d) >= MIN_GAIN_PCT:
        v = "gain mesuré" if better else "perte mesurée"
    else:
        v = "pas de différence mesurable"
    return {"avant": a["mediane"], "apres": b["mediane"], "ecart_pct": round(d, 1), "intervalles_disjoints": disjoint, "verdict": v}


def mcnemar(won: int, lost: int) -> float:
    """Test exact de McNemar (binomial bilatéral sur les paires discordantes) : probabilité d'un écart au moins aussi grand
    par le seul hasard. Mesuré le 18/11 : deux bancs du **même** binaire diffèrent de 2 questions sur 33 (bruit réel,
    même à température 0) ; une règle « plus d'une question » aurait annoncé un faux gain."""
    from math import comb
    n, k = won + lost, min(won, lost)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def _paired(won: int, lost: int) -> str:
    return "pas de différence mesurable" if mcnemar(won, lost) >= 0.05 else ("gain mesuré" if won > lost else "perte mesurée")


def compare(it, a_id: int, b_id: int) -> dict:
    """Banc A (référence) contre banc B (candidat). Conditions différentes (modèle, profil, jeux) signalées."""
    A, B = (it.db.one("SELECT * FROM benches WHERE id=?", (i,)) for i in (a_id, b_id))
    if not A or not B:
        raise KeyError("banc inconnu")
    ca, cb = A["conditions"] or {}, B["conditions"] or {}
    warn = [f"{k} différent : {ca.get(k)} / {cb.get(k)}" for k in ("modele", "profil", "jeux", "repetitions") if ca.get(k) != cb.get(k)]
    warn += [f"banc {x['id']} : {x['status']}" for x in (A, B) if x["status"] != "terminé"]
    sa, sb = (A["results"] or {}).get("stats") or {}, (B["results"] or {}).get("stats") or {}
    metrics = {k: _verdict(sa.get(k), sb.get(k), h) for k, h in HIGHER.items() if sa.get(k) or sb.get(k)}
    qa = {q["id"]: q["ok"] for q in ((A["raw"] or {}).get("qualite") or [])}
    qb = {q["id"]: q["ok"] for q in ((B["raw"] or {}).get("qualite") or [])}
    common = sorted(set(qa) & set(qb))
    won, lost = [q for q in common if qb[q] and not qa[q]], [q for q in common if qa[q] and not qb[q]]
    ra, rb = ((x["raw"] or {}).get("rag") or [] for x in (A, B))
    rkey = lambda r: (r.get("base"), r["question"])
    rag_a, rag_b = ({rkey(r): r["reponse_attendue"] and r["renvois_valides"] for r in x} for x in (ra, rb))
    rc = sorted(set(rag_a) & set(rag_b))
    rwon, rlost = sum(rag_b[k] and not rag_a[k] for k in rc), sum(rag_a[k] and not rag_b[k] for k in rc)
    qual = {"questions_communes": len(common), "avant": sum(qa[q] for q in common), "apres": sum(qb[q] for q in common),
            "gagnees": won, "perdues": lost, "p": round(mcnemar(len(won), len(lost)), 3), "verdict": _paired(len(won), len(lost))}
    rag = {"questions_communes": len(rc), "avant": sum(rag_a[k] for k in rc), "apres": sum(rag_b[k] for k in rc), "gagnees": rwon, "perdues": rlost,
           "p": round(mcnemar(rwon, rlost), 3), "verdict": _paired(rwon, rlost)}
    mem_ = {"avant": (A["results"] or {}).get("gpu_pic_gio"), "apres": (B["results"] or {}).get("gpu_pic_gio")}
    return {"reference": a_id, "candidat": b_id, "avertissements": warn, "mesures": metrics, "qualite": qual, "rag": rag, "gpu_pic_gio": mem_,
            "regle": f"gain ou perte « mesurés » seulement si les intervalles de confiance à 95 % sont disjoints et l'écart ≥ {MIN_GAIN_PCT} % "
                     "(qualité et RAG : test exact de McNemar sur les questions communes, p < 0,05)"}
