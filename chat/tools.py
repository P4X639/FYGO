"""Registre des outils de FYGO Assistant (V0.8, 19/11).

Avant : la liste des outils (`Assistant.tools`) et leur exécution (`Assistant.execute`) étaient deux longues chaînes de
conditions à modifier ensemble, plus la consigne système. Ici, **un outil = une entrée** : nom, description, paramètres,
condition d'accès (droits du compte), fonction d'exécution, et quelques propriétés que la boucle exploite :

- `read_only` : sans effet ; un appel identique dans la même réponse n'est pas réexécuté (doublon évité) ;
- `proposes` : l'outil n'agit pas, il enregistre une proposition que seul un « oui » de l'humain exécute ;
- `timeout` : délai au-delà duquel le modèle reçoit une erreur claire au lieu d'attendre indéfiniment ;
- `hint` : une phrase ajoutée à la consigne système **seulement si l'outil est proposé au compte**.

Ajouter un outil : écrire sa fonction `run(assistant, args, convo) -> str | Proposal` et l'ajouter à `REGISTRY`. La sécurité ne
dépend pas du modèle : un outil absent de la liste du compte n'est jamais exécuté (`Assistant.execute`), et chaque fonction
revérifie ce qui dépend des arguments (base, skill, mission d'un autre compte).
"""
from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path as PurePath
from typing import Callable


@dataclass
class Proposal:
    """Résultat d'un outil qui propose : identifiant, mission concernée (ou None), message pour le modèle."""
    pid: str
    mission: int | None
    out: str


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    params: dict | Callable                     # dict, ou fonction(assistant) -> dict (énumérations propres au compte)
    required: tuple
    available: Callable                         # fonction(assistant) -> bool : droits du compte, configuration
    run: Callable                               # fonction(assistant, args, convo) -> str | Proposal
    read_only: bool = True
    proposes: bool = False
    timeout: float = 120.0
    hint: str = ""
    guardian: bool = False                      # exécuté par Guardian.call (droits, refus et journal de Guardian)
    tags: tuple = field(default_factory=tuple)

    def schema(self, a) -> dict:
        props = self.params(a) if callable(self.params) else self.params
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": {"type": "object", "properties": props, "required": list(self.required)}}}


S = {"type": "string"}
I = {"type": "integer"}


def new_pid() -> str:
    return "P-" + secrets.token_hex(6)


# --- outils historiques (comportement inchangé, déplacé depuis Assistant.execute) ------------------------------------
def _catalogue(a, args, convo):
    return json.dumps(a.catalogue(str(args.get("section") or "tout"), args.get("base")), ensure_ascii=False)[:12000]


def _skill_run(a, args, convo):
    if args.get("skill") not in a.skills():
        raise PermissionError(f"skill non disponible pour le chat : {args.get('skill')}")
    r = a.s.skills.run(args["skill"], str(args.get("text", "")), args.get("params") if isinstance(args.get("params"), dict) else None)
    r.pop("private", None)                          # valeurs réelles d'une anonymisation : jamais renvoyées au modèle
    return json.dumps({"text": r["text"][:6000], "report": r.get("report")}, ensure_ascii=False)


def _skill_test(a, args, convo):
    if args.get("skill") not in a.skills():
        raise PermissionError(f"skill non disponible pour le chat : {args.get('skill')}")
    return json.dumps(a.s.skills.test(args["skill"]), ensure_ascii=False)[:6000]


def _pipeline_run(a, args, convo):
    if args.get("pipeline") not in a.pipelines():
        raise PermissionError(f"pipeline inconnu : {args.get('pipeline')}")
    r = a.s.pipelines.run(args["pipeline"], str(args.get("text", "")))
    return json.dumps({k: r.get(k) for k in ("status", "output", "model", "seconds", "trace", "defects", "sources") if k in r},
                      ensure_ascii=False, default=str)[:8000]


def _journal(a, args, convo):
    from chat.assistant import JOURNAL
    kind = JOURNAL.get(str(args.get("kind")))
    if kind is None:
        raise PermissionError(f"journal inconnu : {args.get('kind')}")
    rows = a.s.store.rows(f"SELECT ts, kind, actor, mission_id, data FROM events WHERE kind IN ({','.join('?' * len(kind))}) ORDER BY id DESC LIMIT 10", kind)
    return json.dumps([{"date": time.strftime("%d/%m %H:%M:%S", time.localtime(r["ts"])), "type": r["kind"], "acteur": r["actor"],
                        "mission": r["mission_id"], "donnees": json.loads(r["data"])} for r in rows], ensure_ascii=False, default=str)[:6000]


def _plan(a, args, convo):
    from fygo.plan import explain
    r = explain(a.s, str(args.get("request", ""))[:2000])
    return json.dumps({k: r[k] for k in ("decision", "forme", "modele_retenu", "modeles_locaux", "distant", "bases", "skills", "roles", "ressources")},
                      ensure_ascii=False, default=str)[:6000]


MAX_DONNEES = 200_000


def donnees_collees(text: str) -> list[dict]:
    """V0.22 (J4) : données collées dans la demande — blocs entre ``` et suites d'au moins 3 lignes tabulaires (même nombre,
    non nul, de séparateurs « , ; tabulation | »). Recopiées octet pour octet : le modèle reformule l'objectif et perdait les
    données (mission M04 du 26/11 : les agents ont alors fabriqué un CSV et calculé dessus)."""
    import re as _re
    out, text = [], (text or "")[:MAX_DONNEES]
    for m in _re.finditer(r"```([\w.+-]*)\n(.*?)```", text, _re.S):
        if m.group(2).strip():
            ext = {"csv": "csv", "tsv": "tsv", "json": "json", "md": "md", "markdown": "md"}.get(m.group(1).lower(), "txt")
            out.append({"nom": f"donnees-{len(out) + 1}.{ext}", "contenu": m.group(2)})
    rest = _re.sub(r"```.*?```", "", text, flags=_re.S)
    run: list[str] = []
    for line in rest.splitlines() + [""]:
        seps = max(((s, line.count(s)) for s in (",", ";", "\t", "|")), key=lambda x: x[1])
        if seps[1] and (not run or max(run[0].count(s) for s in (",", ";", "\t", "|")) == seps[1]):
            run.append(line)
            continue
        if len(run) >= 3:
            sep = max((",", ";", "\t", "|"), key=lambda s: run[0].count(s))
            out.append({"nom": f"donnees-{len(out) + 1}." + ("tsv" if sep == "\t" else "csv"), "contenu": "\n".join(run) + "\n"})
        run = [line] if seps[1] else []
    return out


def _mission_propose(a, args, convo):
    goal = str(args.get("goal", "")).strip()[:2000]
    if len(goal) < 15:
        raise ValueError("objectif trop court")
    pid = new_pid()
    data = donnees_collees(getattr(a, "user_text", "") or "")
    if data:
        goal = (goal + " (données d'entrée jointes par l'utilisateur, à lire dans donnees/ : "
                + ", ".join(d["nom"] for d in data) + " ; n'en invente aucune autre)")[:2400]
    from fygo.guardian import user_urls
    # V0.23 : adresses écrites par l'utilisateur (pas par le modèle) et gardées dans l'objectif qu'il confirme
    urls = sorted(user_urls(getattr(a, "user_text", "") or "") & user_urls(goal))[:20]
    a.s.store.event("chat_proposal", {"id": pid, "goal": goal, "convo": convo, "user": a.a.who().tag,
                                      **({"donnees": data} if data else {}), **({"adresses": urls} if urls else {})}, actor="chat")
    jointes = (f" Les données de la demande ({', '.join(d['nom'] for d in data)}) seront jointes telles quelles à la mission."
               if data else "")
    return Proposal(pid, None, f"Proposition enregistrée ({pid}). Elle ne sera lancée que si l'utilisateur répond « oui ».{jointes} "
                               "Présente-lui l'objectif et demande-lui de confirmer.")


def _image_propose(a, args, convo):
    from chat.assistant import FORMATS, FRAMES
    s, g = a.s, a.s.guardian
    if "media" not in g.allowed(a.role):
        raise PermissionError("le rôle « chat » n'a pas le droit « media » (décision du propriétaire, fygo.toml [guardian.roles])")
    prompt = str(args.get("prompt", "")).strip()[:1000]
    if len(prompt) < 3:
        raise ValueError("description de l'image trop courte")
    fmt = FORMATS.get(str(args.get("format") or "png").lower().strip("."))
    if not fmt:
        raise ValueError(f"format non pris en charge : {args.get('format')} (png, jpg ou webp)")
    model = str(args.get("model") or "") or None
    if model and model not in s.creative.models():
        raise ValueError(f"modèle d'image inconnu : {model} (disponibles : {', '.join(s.creative.models())})")
    if str(args.get("width", "")).isdigit() and str(args.get("height", "")).isdigit():
        w, h = int(args["width"]), int(args["height"])
    elif args.get("cadrage") in FRAMES:
        w, h = FRAMES[args["cadrage"]]
    else:
        w, h = FRAMES["carré"]
    s.creative.check_size(w, h)                                   # refus avant la confirmation, pas après
    adm = s.creative.admission("txt2img", model)
    pid = new_pid()
    goal = f"Générer une image {w} × {h} en {fmt.upper()} ({adm.get('model') or model or '?'}) : {prompt}"
    s.store.event("chat_proposal", {"id": pid, "goal": goal, "kind": "image", "prompt": prompt, "width": w, "height": h,
                                    "format": fmt, "model": model, "convo": convo, "user": a.a.who().tag}, actor="chat")
    now = "possible maintenant" if adm["ok"] else "impossible maintenant : " + " ; ".join(adm["reasons"])
    return Proposal(pid, None, f"Proposition enregistrée ({pid}). Génération {now}. Rien n'est généré tant que l'utilisateur ne répond pas « oui ». "
                               "Présente-lui la description et demande-lui de confirmer.")


def chat_images(a, convo: str = "") -> list[dict]:
    """Images de CE compte produites depuis le chat (génération ou modification), la plus récente d'abord ; celles de la
    conversation `convo` en tête. Chaque entrée : proposition, fichier servi, et (projet, version) si c'est une modification."""
    rows = a.s.store.rows("SELECT data FROM events WHERE kind='chat_proposal' AND json_extract(data,'$.kind') IN ('image','image_edit') "
                          "ORDER BY id DESC LIMIT 200")
    out = []
    for r in rows:
        d = json.loads(r["data"])
        if d.get("user", "local") != a.a.who().tag:
            continue
        f = a.a.media_dir() / f"{d['id']}.{d.get('format', 'png')}"
        if f.is_file():
            out.append({"id": d["id"], "file": f.name, "convo": d.get("convo", ""), "kind": d["kind"], "prompt": d.get("prompt", "")})
    return sorted(out, key=lambda x: x["convo"] != convo or not convo)          # tri stable : conversation courante d'abord


def _image_edit_propose(a, args, convo):
    """V0.10 : modification de l'image PRÉCÉDENTE (édition versionnée, original conservé) — jamais une nouvelle génération."""
    s, g = a.s, a.s.guardian
    if "media" not in g.allowed(a.role):
        raise PermissionError("le rôle « chat » n'a pas le droit « media »")
    from fygo.creative_edit import DEFAULT_STRENGTH, DIRECTIONS, REGIONS
    op = str(args.get("operation") or "inpaint")
    if op not in DEFAULT_STRENGTH:
        raise ValueError(f"opération inconnue : {op}")
    prompt = str(args.get("prompt", "")).strip()[:1000]
    if len(prompt) < 3:
        raise ValueError("consigne trop courte")
    imgs = chat_images(a, convo)
    want = str(args.get("image") or "").strip()
    src = next((i for i in imgs if i["id"] == want), None) if want else (imgs[0] if imgs else None)
    if src is None:
        raise ValueError("aucune image précédente de ce compte à modifier" + (f" (image {want} introuvable)" if want else "")
                         + " : propose plutôt une nouvelle image avec image_propose, en le disant à l'utilisateur")
    zone = str(args.get("zone") or "bas")
    cote = str(args.get("cote") or "bas")
    if zone not in REGIONS or cote not in DIRECTIONS:
        raise ValueError("zone ou côté inconnu")
    force = args.get("force")
    params = {"op": op, "prompt": prompt, "zone": zone, "part": float(args.get("part") or 0.3), "cote": cote,
              "pixels": int(args.get("pixels") or 256), "facteur": float(args.get("facteur") or 1.5),
              **({"force": float(force)} if force not in (None, "") else {})}
    adm = s.creative.admission(OP_TASK[op])
    what = {"inpaint": f"régénérer la zone « {zone} » ({int(params['part'] * 100)} %)", "variant": f"variante de toute l'image (force {params.get('force', DEFAULT_STRENGTH['variant'])})",
            "outpaint": f"agrandir la toile vers le {cote} de {params['pixels']} px", "upscale": f"agrandir × {params['facteur']} (Lanczos + raffinement, pas une super-résolution IA)"}[op]
    pid = new_pid()
    goal = f"Modifier l'image {src['id']} (original conservé, nouvelle version) : {what} — {prompt}"
    s.store.event("chat_proposal", {"id": pid, "goal": goal, "kind": "image_edit", "source": src["id"], "source_file": src["file"],
                                    "params": params, "prompt": prompt, "format": "png", "convo": convo, "user": a.a.who().tag}, actor="chat")
    now = "possible maintenant" if adm["ok"] else "impossible maintenant : " + " ; ".join(adm["reasons"])
    return Proposal(pid, None, f"Proposition de modification enregistrée ({pid}) sur l'image {src['id']}. {now.capitalize()}. Rien n'est "
                               "modifié tant que l'utilisateur ne répond pas « oui » ; l'image d'origine sera conservée. Présente-lui "
                               "la modification et demande-lui de confirmer.")


OP_TASK = {"inpaint": "inpaint", "variant": "img2img", "outpaint": "outpaint", "upscale": "upscale"}


def _mission_resume(a, args, convo):
    mid = int(args.get("id", 0))
    st = a.status(mid)
    if st.get("erreur"):
        raise ValueError(st["erreur"])
    ps = a.s.orchestrator.plan_state(mid) if st["statut"] == "suspended" else {}
    if ps.get("exigee") and not ps.get("approuve"):     # V0.12 : le plan se lit et s'approuve hors du chat (empreinte)
        raise ValueError(f"mission {mid} : son plan attend l'approbation du propriétaire (console /missions ou "
                         f"`python3 -m fygo mission --resume {mid} --approuver-plan {ps['vue']['empreinte']}`) ; "
                         "le chat ne peut pas l'approuver à sa place.")
    pending = a.s.orchestrator.pending_side_effects(mid) if st["statut"] == "suspended" else []
    if st["statut"] == "suspended" and pending:     # étape interrompue après une action : vérification humaine, hors chat
        raise ValueError(f"mission {mid} suspendue : l'étape interrompue avait déjà agi (écriture, exécution ou réseau). "
                         "Le propriétaire doit vérifier l'espace de travail puis lancer lui-même "
                         f"`python3 -m fygo mission --resume {mid} --confirm` ; le chat ne peut pas confirmer à sa place.")
    if not st.get("interrompue") and st["statut"] not in ("failed", "suspended"):   # V0.10 : suspendue par une pause → reprise possible
        raise ValueError(f"mission {mid} : statut « {st['statut']} », rien à reprendre")
    pid = new_pid()
    goal = f"Reprendre la mission n° {mid} : {st['objectif'][:300]}"
    a.s.store.event("chat_proposal", {"id": pid, "goal": goal, "resume": mid, "convo": convo, "user": a.a.who().tag}, actor="chat")
    return Proposal(pid, mid, f"Proposition de reprise enregistrée ({pid}). Elle ne sera lancée que si l'utilisateur répond « oui ». "
                              "Présente-lui la mission et demande-lui de confirmer.")


def _mission_status(a, args, convo):
    return json.dumps(a.status(int(args.get("id", 0))), ensure_ascii=False)


# --- nouveaux outils V0.8 : suivre, lister, annuler (après « oui »), espace documentaire -------------------------------
def visible_missions(a, limit: int = 10, statuses: tuple | None = None) -> list[dict]:
    """Missions que ce compte peut voir : toutes pour le propriétaire, sinon celles lancées depuis ses propres propositions."""
    q, args = "SELECT id, ts, status, goal FROM missions", []
    if statuses:
        q += f" WHERE status IN ({','.join('?' * len(statuses))})"
        args += list(statuses)
    rows = a.s.store.rows(q + " ORDER BY id DESC LIMIT ?", (*args, 500 if not a.owner() else limit))
    if not a.owner():
        mine = set()
        for r in a.s.store.rows("SELECT mission_id, data FROM events WHERE kind='chat_mission' AND mission_id IS NOT NULL"):
            if a.mine(json.loads(r["data"]).get("proposal")):
                mine.add(r["mission_id"])
        rows = [r for r in rows if r["id"] in mine][:limit]
    return rows


def _missions_list(a, args, convo):
    from fygo.agents import STATUSES
    which = str(args.get("filtre") or "recentes")
    statuses = {"actives": ("pending", "running", "suspended"), "echouees": ("failed", "cancelled"),
                "a_relire": ("needs_review",)}.get(which)
    n = max(1, min(int(args.get("nombre") or 10), 30))
    out = []
    for r in visible_missions(a, n, statuses):
        item = {"id": r["id"], "date": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"])), "statut": r["status"],
                "statut_lisible": STATUSES.get(r["status"], r["status"]), "objectif": r["goal"][:160]}
        if r["status"] == "running":
            stop = a.interrupted(r["id"])
            item["processus"] = f"interrompue ({stop})" if stop else "en cours"
        out.append(item)
    return json.dumps({"filtre": which, "missions": out, "nombre": len(out),
                       "remarque": "liste exacte tirée du journal de FYGO ; aucune autre mission n'est visible pour ce compte"
                       if not a.owner() else "liste exacte tirée du journal de FYGO"}, ensure_ascii=False)


def _mission_history(a, args, convo):
    mid = int(args.get("id", 0))
    st = a.status(mid)                              # même visibilité que mission_status (mission d'un autre compte : inconnue)
    if st.get("erreur"):
        raise ValueError(st["erreur"])
    h = a.s.orchestrator.history(mid)
    tl = h["chronologie"]
    keep = [{"date": time.strftime("%d/%m %H:%M:%S", time.localtime(e["ts"])), "evenement": e["kind"],
             **{k: v for k, v in e.items() if k not in ("id", "ts", "kind", "actor")}} for e in tl]
    if len(keep) > 40:                              # chronologie longue : début et fin, le milieu résumé
        keep = keep[:15] + [{"evenement": f"… {len(keep) - 30} événements intermédiaires omis …"}] + keep[-15:]
    return json.dumps({"id": mid, "statut": h["status"], "statut_lisible": h["statut"], "objectif": h["goal"][:300],
                       "etapes_validees": h["etapes_validees"], "actions_outils": h["actions_outils"],
                       "actions_a_confirmer_avant_reprise": len(h["a_rejouer_avec_effets"]),
                       "controles_automatiques": st.get("controles_automatiques"), "relecteur": st.get("relecteur", "")[:400],
                       "chronologie": keep}, ensure_ascii=False, default=str)[:9000]


def _mission_cancel(a, args, convo):
    mid = int(args.get("id", 0))
    reason = str(args.get("reason") or "").strip()[:300]
    st = a.status(mid)
    if st.get("erreur"):
        raise ValueError(st["erreur"])
    if st["statut"] in ("done", "needs_review", "cancelled"):
        raise ValueError(f"mission {mid} : statut « {st['statut']} », rien à annuler")
    if len(reason) < 5:                             # Orchestrator.cancel exige un motif de 5 caractères
        reason = "annulation demandée depuis le chat"
    pid = new_pid()
    goal = f"Annuler la mission n° {mid} ({st['statut']}) : {st['objectif'][:200]} — motif : {reason}"
    a.s.store.event("chat_proposal", {"id": pid, "goal": goal, "kind": "cancel", "cancel": mid, "reason": reason, "convo": convo,
                                      "user": a.a.who().tag}, actor="chat")
    return Proposal(pid, mid, f"Proposition d'annulation enregistrée ({pid}). Rien n'est annulé tant que l'utilisateur ne répond pas « oui ». "
                              "Présente-lui la mission concernée et demande-lui de confirmer.")


def _docspace(a, args, convo):
    from fygo.docspace import DocSpace
    ds = DocSpace(a.s)
    folder = str(args.get("dossier") or "").strip()
    if not folder:                                  # sans dossier : les racines autorisées et leurs sous-dossiers, rien de plus
        roots = []
        for r in ds.roots:
            subs = sorted(p.name for p in r.iterdir() if p.is_dir() and not p.is_symlink())[:30] if r.is_dir() else []
            roots.append({"racine": str(r), "existe": r.is_dir(), "sous_dossiers": subs})
        return json.dumps({"racines_autorisees": roots, "usage": "rappeler docspace_inventory avec dossier=<racine ou sous-dossier>"}, ensure_ascii=False)
    inv = ds.inventory(folder)                      # refuse tout chemin hors des racines (Denied → refus)
    items = [{k: v for k, v in i.items() if k in ("fichier", "type", "octets", "lignes", "colonnes", "caracteres", "feuilles", "structure", "execution", "note", "erreur")}
             for i in inv["elements"][:60]]
    return json.dumps({"dossier": inv["dossier"], "fichiers": inv["fichiers"], "par_type": inv["par_type"], "elements": items},
                      ensure_ascii=False, default=str)[:9000]


def _sections():
    return {"type": "string", "enum": ["tout", "modeles", "bases", "documents", "images", "skills", "pipelines", "outils_mcp", "agents"]}


def _image_params(a):
    from chat.assistant import FRAMES
    ready = [n for n, m in a.s.creative.models().items() if "txt2img" in (m.get("tasks") or []) and m["ready"]]
    return {"prompt": {"type": "string", "description": "description de l'image, en anglais de préférence"},
            "format": {"type": "string", "enum": ["png", "jpg", "webp"], "description": "défaut png"},
            "cadrage": {"type": "string", "enum": list(FRAMES), "description": "carré 1024×1024, paysage 1216×832, portrait 832×1216"},
            "width": {"type": "integer", "description": "largeur précise (multiple de 16), à la place du cadrage"},
            "height": {"type": "integer", "description": "hauteur précise (multiple de 16)"},
            "model": {"type": "string", "enum": ready}}


def _edit_params(a):
    from fygo.creative_edit import DIRECTIONS, REGIONS
    return {"prompt": {"type": "string", "description": "description en anglais de l'image ENTIÈRE souhaitée après modification "
                                                        "(sujet conservé + ajout), pas seulement le changement"},
            "operation": {"type": "string", "enum": ["inpaint", "variant", "outpaint", "upscale"],
                          "description": "inpaint : ajouter ou changer quelque chose dans une zone (défaut) ; variant : retoucher toute "
                                         "l'image ; outpaint : agrandir la toile ; upscale : agrandir la résolution"},
            "zone": {"type": "string", "enum": list(REGIONS), "description": "inpaint : zone à régénérer (défaut bas)"},
            "part": {"type": "number", "description": "inpaint : fraction de l'image couverte par la zone, 0,1 à 0,6 (défaut 0,3)"},
            "force": {"type": "number", "description": "variant : 0,2 (léger) à 0,8 (fort) ; défaut 0,5"},
            "cote": {"type": "string", "enum": list(DIRECTIONS), "description": "outpaint : côté agrandi"},
            "pixels": {"type": "integer", "description": "outpaint : pixels ajoutés (défaut 256)"},
            "facteur": {"type": "number", "description": "upscale : facteur (défaut 1,5)"},
            "image": {"type": "string", "description": "identifiant P-… de l'image à modifier (défaut : la dernière de la conversation)"}}


def _edit_available(a):
    return ("media" in a.s.guardian.allowed(a.role) and a.s.creative.enabled() and bool(a.s.cfg.get("creative.edit.chat", False)))


def _missions(a):
    return a.can("missions")


def _owner(a):
    return a.owner()


def _research_on(a) -> bool:
    import os
    return os.environ.get("FYGO_CHAT_RESEARCH") == "1" and bool(a.a.allowed())


def _kb_research(a, args, convo):
    """V0.11 (prototype, FYGO_CHAT_RESEARCH=1) : recherche en plusieurs étapes, bornée, sur les bases que CE rôle peut lire."""
    from fygo.guardian import UNTRUSTED
    from fygo.research import render, research
    g = a.s.guardian
    allowed = [k for k in a.a.allowed() if k in g.kb_allowed(a.role)]          # droits vérifiés côté serveur, comme kb_search
    subs = args.get("sous_questions")
    res = research(a.s.knowledge, str(args.get("question") or ""), allowed, subs if isinstance(subs, list) else None)
    a.s.store.event("chat_research", {"status": res["status"], "used": res["used"], "trace": res["trace"][:8]}, actor="chat-assistant")
    return render(res, UNTRUSTED)


# Ordre = ordre de présentation au modèle (inchangé pour les onze outils historiques ; les nouveaux viennent après).
REGISTRY: list[Tool] = [
    Tool("fygo_catalogue", "Ce qui est réellement disponible dans FYGO OS. section=documents : liste des documents indexés "
         "(facultatif : base=nom d'une base).",
         {"section": _sections(), "base": {"type": "string", "description": "avec section=documents : une seule base"}}, (),
         lambda a: True, _catalogue),
    Tool("kb_search", "Cherche dans les bases documentaires (recherche hybride + reranking). Retourne des extraits avec leur renvoi.",
         lambda a: {"query": S, "kb": {"type": "string", "enum": a.a.allowed(), "description": "base (facultatif : toutes)"}}, ("query",),
         lambda a: bool(a.a.allowed()), None, guardian=True),
    Tool("skill_run", "Applique un skill exécutable à un texte (exécution isolée, sans réseau).",
         lambda a: {"skill": {"type": "string", "enum": sorted(a.skills())}, "text": S, "params": {"type": "object"}}, ("skill", "text"),
         lambda a: bool(a.skills()), _skill_run),
    Tool("skill_test", "Rejoue les cas de test d'un skill (tests/cases.json) et rend le détail, sans rien modifier.",
         lambda a: {"skill": {"type": "string", "enum": sorted(a.skills())}}, ("skill",),
         lambda a: bool(a.skills()), _skill_test, timeout=180),
    Tool("fygo_journal", "Dernières exécutions journalisées (skills, pipelines, outils MCP, missions, actions du chat).",
         lambda a: {"kind": {"type": "string", "enum": sorted(__import__("chat.assistant", fromlist=["JOURNAL"]).JOURNAL)}}, ("kind",),
         _owner, _journal),
    Tool("pipeline_run", "Exécute un pipeline : prétraitement, RAG ou modèle, post-traitement, validation.",
         lambda a: {"pipeline": {"type": "string", "enum": sorted(a.pipelines())}, "text": S}, ("pipeline", "text"),
         lambda a: bool(a.pipelines()), _pipeline_run, read_only=False, timeout=300),
    Tool("mission_propose", "Propose une mission multi-agents (longue). Elle ne sera lancée qu'après confirmation de l'utilisateur.",
         {"goal": {"type": "string", "description": "objectif complet, avec le livrable attendu (nom de fichier)"}}, ("goal",),
         _missions, _mission_propose, read_only=False, proposes=True),
    # 19/11 : l'explication du routage nomme TOUTES les bases et tous les modèles — propriétaire seul
    Tool("fygo_plan", "Explique sans rien exécuter quelles ressources FYGO retiendrait pour une demande (modèle, bases, skills, pipeline, "
         "agents, distant ou local, budget) et pourquoi.", {"request": S}, ("request",), _owner, _plan),
    Tool("image_propose", "Propose de générer une image en local (modèle open source, GPU). Elle ne sera générée qu'après "
         "confirmation de l'utilisateur et si les ressources GPU le permettent. Reprends le format, le cadrage, la résolution "
         "et le modèle demandés par l'utilisateur ; sinon laisse les valeurs par défaut.", _image_params, ("prompt",),
         lambda a: "media" in a.s.guardian.allowed(a.role) and a.s.creative.enabled(), _image_propose, read_only=False, proposes=True),
    Tool("mission_resume", "Propose de reprendre une mission interrompue (redémarrage, panne) là où son journal s'arrête. "
         "Elle ne reprendra qu'après confirmation de l'utilisateur.", {"id": I}, ("id",), _missions, _mission_resume,
         read_only=False, proposes=True),
    Tool("mission_status", "État d'une mission (statut, contrôles automatiques, verdict du relecteur).", {"id": I}, ("id",),
         _missions, _mission_status),
    # --- V0.8 ---
    Tool("missions_list", "Liste les missions que ce compte peut voir, depuis le journal : récentes, actives (en attente, en cours, "
         "suspendues), échouées ou annulées, à relire.",
         {"filtre": {"type": "string", "enum": ["recentes", "actives", "echouees", "a_relire"]},
          "nombre": {"type": "integer", "description": "1 à 30, défaut 10"}}, (), _missions, _missions_list,
         hint="missions_list pour lister les missions (actives, échouées, récentes) au lieu de deviner leurs numéros"),
    Tool("mission_history", "Historique détaillé d'une mission : chronologie (plan, étapes, reprises, erreurs, annulation), étapes "
         "validées, actions d'outils, contrôles et verdict du relecteur.", {"id": I}, ("id",), _missions, _mission_history,
         hint="mission_history pour raconter le déroulement d'une mission"),
    Tool("mission_cancel", "Propose d'annuler une mission non terminée (en attente, en cours, suspendue, échouée). Rien n'est annulé avant "
         "la confirmation de l'utilisateur ; une mission en cours s'arrête avant son étape suivante.",
         {"id": I, "reason": {"type": "string", "description": "motif donné par l'utilisateur"}}, ("id",), _missions, _mission_cancel,
         read_only=False, proposes=True,
         hint="mission_cancel seulement pour une mission dont l'utilisateur a donné le numéro ; s'il ne l'a pas donné, demande-le "
              "(missions_list peut l'aider à choisir)"),
    Tool("docspace_inventory", "Inventaire en LECTURE SEULE de l'espace documentaire contrôlé (racines autorisées seulement) : fichiers, "
         "types, tailles. Sans dossier : les racines et leurs sous-dossiers. Aucun fichier n'est exécuté ni modifié.",
         {"dossier": {"type": "string", "description": "racine ou sous-dossier d'une racine (facultatif)"}}, (), _owner, _docspace,
         hint="docspace_inventory pour décrire les fichiers de l'espace documentaire"),
]


# --- V0.9 (expérimental) : analyse de données en LECTURE SEULE (fygo/dataset.py) --------------------------------------
# Désactivés par défaut : proposés seulement au propriétaire ET si `[chat] outils_donnees = true`. Sans ce réglage, la liste
# d'outils et la consigne du chat sont exactement celles de la V0.8. Racines : celles de l'espace documentaire (DocSpace),
# jamais `[data] roots`. Aucune exécution de code : les paramètres sont déclaratifs (filtres, agrégats, tri) et validés.
DATA_OUT_ROWS = 50                              # lignes de résultat rendues au modèle (au-delà : troncature DÉCLARÉE)
DATA_OUT_CHARS = 9000


def _data_on(a):
    return a.owner() and a.s.cfg.get("chat.outils_donnees", False) is True


def _data_limits():
    from fygo.dataset import Limits
    return Limits(max_octets=20 * 2**20, max_lignes=100_000, delai_s=20.0, memoire_mo=0)


def _data_roots(a):
    from fygo.docspace import DocSpace
    return DocSpace(a.s).roots


def _data_file(a, raw) -> str:
    """V0.10 : un chemin RELATIF est résolu sous les racines de l'espace documentaire (essai réel du 20/11 : le modèle a passé
    « ventes.csv », résolu contre le dossier du service et refusé). Nom seul : recherché sous les racines, accepté s'il est
    unique. Le contrôle de périmètre (`check_path` : racines, « .. », liens) s'applique ensuite comme avant."""
    raw = str(raw or "").strip()
    if not raw or PurePath(raw).is_absolute() or raw.startswith("~") or ".." in PurePath(raw).parts:
        return raw
    roots = _data_roots(a)
    for r in roots:
        if (r / raw).is_file():
            return str(r / raw)
    if "/" not in raw:
        hits = []
        for r in roots:
            for k, f in enumerate(r.rglob(raw)):
                if k > 50:
                    break
                if f.is_file():
                    hits.append(f)
        if len(hits) == 1:
            return str(hits[0])
        if len(hits) > 1:
            raise ValueError(f"« {raw} » est ambigu ({len(hits)} fichiers) : donner le chemin complet ("
                             + ", ".join(str(h) for h in hits[:5]) + ")")
    return raw


def _strs(v, name: str, most: int = 10) -> list[str]:
    if v is None or v == "":
        return []
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("[") and s.endswith("]"):
            # V0.11 (essai réel) : gpt-oss-20b envoie souvent la liste sous forme de texte (« ['Fournisseur'] »). Lecture de
            # LITTÉRAUX seulement (ast.literal_eval n'exécute rien) ; en cas d'échec, le texte reste tel quel.
            import ast
            try:
                lit = ast.literal_eval(s)
                v = lit if isinstance(lit, list) else [v]
            except (ValueError, SyntaxError):
                v = [v]
        else:
            v = [v]
    if not isinstance(v, list) or len(v) > most or not all(isinstance(x, (str, int, float)) for x in v):
        raise ValueError(f"{name} : liste de {most} textes au plus attendue")
    return [str(x)[:300] for x in v]


def _bounded(payload: dict, rows_key: tuple | None) -> str:
    """JSON borné : lignes limitées à DATA_OUT_ROWS puis réduites jusqu'à tenir en DATA_OUT_CHARS ; toute réduction est
    déclarée dans `troncature` (jamais de JSON coupé au milieu)."""
    if rows_key:
        holder, key = rows_key
        rows = holder[key]
        total, keep = len(rows), min(len(rows), DATA_OUT_ROWS)
        while True:
            holder[key] = rows[:keep]
            if keep < total:
                payload["troncature"] = {"lignes_totales": total, "lignes_rendues": keep,
                                         "note": "résultat partiel : ne pas extrapoler ; affiner par filtre, tri ou top"}
            out = json.dumps(payload, ensure_ascii=False, default=str)
            if len(out) <= DATA_OUT_CHARS or keep <= 1:
                break
            keep = max(1, keep // 2)
    out = json.dumps(payload, ensure_ascii=False, default=str)
    if len(out) > DATA_OUT_CHARS:
        raise ValueError("résultat trop volumineux pour le chat : utiliser `python3 -m fygo data` en ligne de commande")
    return out


def _data_head(r: dict) -> dict:
    from fygo.dataset import describe_op
    p = r["provenance"]
    return {"fichier": p["fichier"], "sha256": p["sha256"], "format": p["format"], "encodage": p.get("encodage"),
            "enregistrements_total": p["total_enregistrements"], "enregistrements_utilises": r["enregistrements_utilises"]["compte"],
            "operation": describe_op(r["operation"]), "empreinte_resultat": r["empreinte_resultat"],
            "consigne": "citer le fichier et le SHA-256 ; ne rapporter que des chiffres présents ici"}


def _data_profile(a, args, convo):
    from fygo.dataset import run
    r = run({"type": "profil", "fichier": _data_file(a, args.get("fichier")), "feuille": args.get("feuille") or None,
             "filtres": _strs(args.get("filtres"), "filtres"),
             "manquants": None if args.get("manquants") is None else str(args["manquants"])[:200], "normaliser": True},
            _data_roots(a), _data_limits())
    keep = ("nom", "type", "unite", "compte", "manquants", "manquants_detail", "distincts", "min", "max", "somme", "moyenne",
            "mediane", "ecart_type", "q1", "q3", "valeurs_frequentes")
    res = r["resultat"]
    an = res["anomalies"]
    payload = dict(_data_head(r), colonnes=[{k: c[k] for k in keep if k in c} for c in res["colonnes"]],
                   anomalies={"doublons_lignes_en_trop": an["doublons"]["lignes_en_trop"], "constantes": an["constantes"],
                              "colonnes_vides": an["vides"],
                              "aberrantes": {c: o["compte"] for c, o in an["aberrantes"].items()}})
    nz = res.get("normalisation") or {}
    for k in ("unites_heterogenes", "presque_numeriques"):
        if nz.get(k):
            payload["anomalies"][k] = nz[k]
    if (res.get("quasi_doublons") or {}).get("lignes_en_trop"):
        payload["anomalies"]["quasi_doublons"] = {k: res["quasi_doublons"][k] for k in ("lignes_en_trop", "exemples")}
    return _bounded(payload, (payload, "colonnes"))


def _data_query_raw(a, args, convo):
    from fygo.dataset import run
    kind = {"groupby": "groupby", "agregation": "groupby", "lignes": "lignes", "pivot": "pivot",
            "anomalies": "anomalies"}.get(str(args.get("operation")))
    if kind is None:
        raise ValueError("operation : groupby, lignes, pivot ou anomalies")
    top = args.get("top")
    if isinstance(top, str) and top.strip().isdigit():      # J3 (25/11) : gpt-oss envoie les nombres en texte (« '1' »)
        top = int(top.strip())
    if top is not None and (not isinstance(top, int) or isinstance(top, bool) or not 1 <= top <= 1000):
        raise ValueError("top : entier de 1 à 1000")
    op = {"type": kind, "fichier": _data_file(a, args.get("fichier")), "feuille": args.get("feuille") or None,
          "filtres": _strs(args.get("filtres"), "filtres"),
          "manquants": None if args.get("manquants") is None else str(args["manquants"])[:200], "normaliser": True}
    _data_v010(op, args)
    if kind == "groupby":
        op.update(by=_strs(args.get("by"), "by", 5), agg=_strs(args.get("agg"), "agg"), tri=_strs(args.get("tri"), "tri", 5), top=top)   # « somme(X) » accepté depuis la V0.10
        if not op["by"] and not op["agg"]:
            raise ValueError("groupby : by et/ou agg requis")
    elif kind == "lignes":
        op.update(colonnes=_strs(args.get("colonnes"), "colonnes", 20), tri=_strs(args.get("tri"), "tri", 5), top=top)
    elif kind == "anomalies":
        op.update(colonnes=_strs(args.get("colonnes"), "colonnes", 20))
    else:
        aggs = _strs(args.get("agg"), "agg", 1)
        op.update(lignes=str(args.get("lignes") or ""), colonnes_pivot=str(args.get("colonnes_pivot") or ""),
                  agg=aggs[0] if aggs else "compte")
    r = run(op, _data_roots(a), _data_limits())
    res = r["resultat"]
    if kind == "anomalies":
        cols = {c: {"valeurs": d["valeurs"], "manquants": d["manquants"],
                    "iqr": {k: d["iqr"][k] for k in ("borne_basse", "borne_haute", "compte")} if d.get("iqr") else None,
                    "iqr_enregistrements": [v["enregistrement"] for v in d.get("iqr", {}).get("valeurs", [])][:20],
                    "zscore": {k: d["zscore"][k] for k in ("moyenne", "ecart_type", "seuil", "compte")} if d.get("zscore") else None,
                    "zscore_valeurs": d.get("zscore", {}).get("valeurs", [])[:10]} for c, d in res["colonnes"].items()}
        return _bounded(dict(_data_head(r), resultat={"colonnes": cols, "doublons": res["doublons"]}), None)
    table = {"colonnes": res["colonnes"], "lignes": res["lignes"]}
    if kind == "pivot":
        table["total"] = res["total"]
    if kind == "lignes":
        table["enregistrements"] = res["enregistrements"][:DATA_OUT_ROWS]
    if res.get("top"):
        table["top"] = res["top"]
    if res.get("valeurs_vides_ignorees"):
        table["valeurs_vides_ignorees"] = res["valeurs_vides_ignorees"]
    for k in ("colonnes_calculees", "dedoublonnage"):
        if res.get(k):
            table[k] = res[k] if k == "colonnes_calculees" else {x: res[k][x] for x in ("regle", "retirees_de_la_selection")}
    payload = dict(_data_head(r), resultat=table)
    if kind in ("groupby", "pivot") and not op.get("dedoublonner"):
        # V0.11 (essai réel) : un regroupement SANS dédoublonnage comptait 3 doublons exacts, alors qu'un autre calcul de la
        # même réponse les retirait — deux tableaux incohérents. On le signale au modèle (sans changer le calcul demandé).
        try:
            prof = run({"type": "profil", "fichier": op["fichier"], "feuille": op.get("feuille"), "filtres": op.get("filtres"),
                        "normaliser": True}, _data_roots(a), _data_limits())
            extra = prof["resultat"]["anomalies"]["doublons"]["lignes_en_trop"]
        except Exception:
            extra = 0
        if extra:
            payload["attention"] = (f"{extra} ligne(s) en double exact sont COMPTÉES dans ce calcul. Relance avec "
                                    "dedoublonner=true (ou dis-le clairement) pour que tous les chiffres de ta réponse soient cohérents.")
    out = _bounded(payload, (table, "lignes"))
    return out


def _data_v010(op: dict, args: dict) -> None:
    """V0.10 : colonnes calculées déclaratives (analysées par fygo.dataexpr, aucun eval) et dédoublonnage."""
    calcs = _strs(args.get("calculs"), "calculs", 8)
    if calcs:
        op["calculs"] = calcs
    if args.get("dedoublonner") is True or str(args.get("dedoublonner")).lower() in ("true", "1", "oui"):
        op["dedoublonner"] = True


def _analyse_dir(a):
    return PurePath(a.s.cfg.path("data", "var")) / "donnees-analyses"



def _expr_brackets(expr: str, names: list[str]) -> str:
    """V0.12 (essai réel du chat, 21/11) : gpt-oss écrit les colonnes à espaces SANS crochets (« Prix unitaire »), entre
    accents graves ou entre guillemets doubles. Réécriture vers la seule forme du langage, [Nom de colonne] : accents
    graves et guillemets doubles → crochets ; nom exact d'une colonne à espaces hors crochets → entre crochets (le plus long
    d'abord). Rien n'est deviné : seuls des noms de colonnes EXISTANTS sont encadrés."""
    import re as _re
    s = _re.sub(r"`([^`\[\]]{1,200})`", r"[\1]", str(expr))
    s = _re.sub(r'"([^"\[\]]{1,200})"', r"[\1]", s)
    for n in sorted((n for n in names if not _re.fullmatch(r"[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*", n)), key=len, reverse=True):
        parts = _re.split(r"(\[[^\[\]]*\])", s)
        s = "".join(x if x.startswith("[") else _re.sub(r"(?<![\wÀ-ÿ])" + _re.escape(n) + r"(?![\wÀ-ÿ])", "[" + n + "]", x)
                    for x in parts)
    return s


def _sort_spec(v: str) -> str:
    """« X desc » / « X DESC » / « -X » → « X:desc » (forme attendue)."""
    import re as _re
    from fygo.dataset import AGGS
    v = str(v).strip()
    m = _re.fullmatch(r"(.+?)\s+(asc|desc)", v, _re.I)
    if m:
        v = f"{m.group(1)}:{m.group(2).lower()}"
    elif v.startswith("-") and len(v) > 1:
        v = v[1:] + ":desc"
    # J3 (25/11) : le tri reprend la forme de l'agrégat (« somme:Quantité:desc ») alors que la colonne produite s'appelle
    # « somme(Quantité) » : réécrit dans la forme produite (sens d'origine conservé, rien d'autre n'est deviné)
    m = _re.fullmatch(r"(" + "|".join(AGGS) + r"):(.+?)(?::(asc|desc))?", v, _re.I)
    if m:
        v = f"{m.group(1).lower()}({m.group(2)})" + (f":{m.group(3).lower()}" if m.group(3) else "")
    return v


def _data_columns(a, args) -> list[str]:
    from fygo.dataset import run
    prof = run({"type": "profil", "fichier": _data_file(a, args.get("fichier")), "feuille": args.get("feuille") or None,
                "normaliser": True}, _data_roots(a), _data_limits())
    return [str(c["nom"]) for c in prof["resultat"]["colonnes"]]



def _name_expressions(args: dict, names: list[str], analyse: bool, changed: dict) -> tuple[dict, dict]:
    """Mesure anonyme (« Quantité * [Prix unitaire] ») → « mesure = … » ; regroupement sur « annee(Date) » ou agrégat
    « somme:Quantité * Prix » → colonne calculée nommée ajoutée aux calculs. Jamais pour un nom de colonne existant."""
    import re as _re
    ops = _re.compile(r"[*/+]|\s-\s|\(")
    args = dict(args)
    m = args.get("mesure")
    if isinstance(m, str) and "=" not in m and m.strip() not in names and ops.search(m):
        args["mesure"] = "mesure = " + m.strip()
        changed["mesure"] = [args["mesure"]]
    if not analyse:
        calcs = _strs(args.get("calculs"), "calculs") if args.get("calculs") is not None else []
        n0 = len(calcs)
        for key in ("by", "agg"):
            if args.get(key) is None:
                continue
            vals = _strs(args.get(key), key)
            out = []
            for n, v in enumerate(vals):
                if key == "by":
                    d = _re.fullmatch(r"(mois|annee|année|trimestre|jour)\((.+)\)", v.strip())
                    if d and v.strip() not in names:
                        name = d.group(1).replace("é", "e")
                        calcs.append(f"{name} = {name}({d.group(2)})")
                        v = name
                    elif v.strip() not in names and _re.search(r"[*/+]", v):
                        calcs.append(f"calc_by_{n + 1} = {v.strip()}")
                        v = f"calc_by_{n + 1}"
                else:
                    f, sep, e = v.partition(":")
                    if sep and e.strip() not in names and _re.search(r"[*/+]", e):
                        calcs.append(f"calc_agg_{n + 1} = {e.strip()}")
                        v = f"{f}:calc_agg_{n + 1}"
                out.append(v)
            if out != vals:
                args[key] = out
                changed[key] = out
        if len(calcs) != n0:
            args["calculs"] = calcs
            changed["calculs"] = calcs
    return dict(args), args


_OPS = {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-"}
_ALIAS = re.compile(r"\b(?:IFNULL|COALESCE|ISNULL|NVL)\s*\(", re.I)


def _normalise_ops(args: dict) -> tuple[dict, dict]:
    """V0.21 (chantier D) : notations du modèle ramenées à la grammaire des expressions, AVANT le premier essai :
    opérateurs typographiques (× − ÷), alias SQL de `defaut` (IFNULL, COALESCE, ISNULL, NVL) ; une mesure calculée sans nom
    (« a * b ») reçoit le nom « valeur ». Le sens n'est jamais changé ; la réécriture est déclarée dans le résultat."""
    out, changed = dict(args), {}
    for k in ("mesure", "calculs", "filtres"):
        if out.get(k) is None:
            continue
        one = isinstance(out[k], str) and k == "mesure"
        vals = [out[k]] if one else _strs(out[k], k)
        new = []
        for v in vals:
            w = _ALIAS.sub("defaut(", "".join(_OPS.get(c, c) for c in str(v)))
            if k == "mesure" and "=" not in w and re.search(r"[*/+()]|\s-\s", w):
                w = "valeur = " + w
            new.append(w)
        if new != vals:
            changed[k] = new
            out[k] = new[0] if one else new
    return out, changed


def _declare_norm(r, norm: dict):
    if not norm or not isinstance(r, str):
        return r
    try:
        d = json.loads(r)
        if isinstance(d, dict):
            d["expressions_normalisees"] = norm
            return json.dumps(d, ensure_ascii=False)
    except ValueError:
        pass
    return r + "\n(expressions normalisées : " + json.dumps(norm, ensure_ascii=False) + ")"


def _fold(x: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", x) if unicodedata.category(c) != "Mn").casefold().replace("_", " ").strip()


def _columns_fold(new: dict, names, changed: dict) -> None:
    """Colonnes des filtres et des dimensions écrites sans accent ni majuscule : ramenées au nom exact s'il est unique."""
    by = {}
    for n in names:
        by.setdefault(_fold(n), []).append(n)
    exact = lambda c: by.get(_fold(c), [None])[0] if len(by.get(_fold(c), [])) == 1 and c not in names else None
    if new.get("dimensions") is not None:
        dims = _strs(new["dimensions"], "dimensions")
        out = [exact(d) or d for d in dims]
        if out != dims:
            new["dimensions"] = changed["dimensions"] = out
    if new.get("filtres") is not None:
        fs, out = _strs(new["filtres"], "filtres"), []
        for f in fs:
            m = re.match(r"\s*\[?([^\]=<>!]+?)\]?\s*(=|!=|<=|>=|<|>|contient|commence_par|vide|non_vide)(.*)$", f)
            col = exact(m.group(1).strip()) if m else None
            out.append(f"{col} {m.group(2)}{m.group(3)}" if col else f)
        if out != fs:
            new["filtres"] = changed["filtres"] = out


def _tolerant(a, args: dict, fn, convo):
    """Un seul nouvel essai, après une erreur d'expression : colonnes encadrées, tri normalisé. La réécriture est
    DÉCLARÉE dans le résultat (« expressions_reecrites »), jamais silencieuse."""
    from fygo.dataset import DataError
    args = dict(args)
    if args.get("tri") is not None:
        args["tri"] = [_sort_spec(x) for x in _strs(args.get("tri"), "tri", 5)]
    args, norm = _normalise_ops(args)                     # V0.21 : × − IFNULL… (mesuré : 7 erreurs sur 20 demandes)
    try:
        return _declare_norm(fn(a, args, convo), norm)
    except (DataError, ValueError) as e:
        msg = str(e)
        if "caractère non autorisé" not in msg and "colonne inconnue" not in msg:
            raise
        try:
            names = _data_columns(a, args)
        except Exception:
            raise e
        new, changed = dict(args), {}
        new, args = _name_expressions(args, names, analyse=fn is _data_analyse_raw, changed=changed)
        for k in ("calculs", "filtres", "mesure"):
            if args.get(k) is None:
                continue
            vals = [args[k]] if k == "mesure" else _strs(args.get(k), k)
            out = [_expr_brackets(v, names) for v in vals]
            if out != vals:
                changed[k] = out
                new[k] = out[0] if k == "mesure" else out
        _columns_fold(new, names, changed)              # V0.21 : « region » → « Région » (accents et casse), déclaré
        if not changed:
            raise
        r = fn(a, new, convo)
        try:
            d = json.loads(r)
            d["expressions_reecrites"] = changed
            return _declare_norm(json.dumps(d, ensure_ascii=False), norm)
        except Exception:
            return _declare_norm(r, norm)


def _data_query(a, args, convo):
    return _tolerant(a, args, _data_query_amb, convo)


def _data_query_amb(a, args, convo):
    """V0.11 (essai réel du chat) : sur une colonne inconnue qui désigne PLUSIEURS colonnes (« montant » → Montant HT et
    Montant TTC), le modèle choisissait seul l'une d'elles. Le refus nomme maintenant les candidates et exige la question à
    l'utilisateur ; une seule candidate est seulement suggérée (jamais substituée)."""
    import re as _re
    from fygo.dataset import DataError, run
    try:
        return _data_query_raw(a, args, convo)
    except DataError as e:
        m = _re.search(r"colonne inconnue « ([^»]+) »", str(e))
        if not m:
            raise
        want = m.group(1).strip()
        if ":" in want:
            want = want.split(":", 1)[1]
        key = " ".join(_re.findall(r"\w+", want.lower()))
        try:
            prof = run({"type": "profil", "fichier": _data_file(a, args.get("fichier")), "feuille": args.get("feuille") or None,
                        "normaliser": True}, _data_roots(a), _data_limits())
            names = [c["nom"] for c in prof["resultat"]["colonnes"]]
        except Exception:
            raise e
        cands = [n for n in names if key and _re.search(r"\b" + _re.escape(key) + r"\b", " ".join(_re.findall(r"\w+", str(n).lower())))]
        if len(cands) > 1:
            raise DataError(f"colonne « {want} » AMBIGUË : plusieurs colonnes correspondent ({', '.join(cands)}). Ne choisis pas à la "
                            "place de l'utilisateur : demande-lui laquelle utiliser, sans donner de résultat chiffré.") from None
        if len(cands) == 1:
            raise DataError(f"{e} — colonne au nom proche : « {cands[0]} » (à confirmer avec l'utilisateur si le sens peut différer)") from None
        raise


def _data_analyse(a, args, convo):
    return _tolerant(a, args, _data_analyse_raw, convo)


def _data_analyse_raw(a, args, convo):
    """Analyse complète traçable (fygo.dataanalyse) : chiffres clés avec identifiants de calcul, rapport et graphiques écrits
    SEULEMENT dans var/donnees-analyses/<empreinte>/ (jamais dans l'espace documentaire), journal de calcul vérifiable."""
    import hashlib
    from fygo import dataanalyse as A
    mesure = str(args.get("mesure") or "").strip()[:300]
    if not mesure:
        raise ValueError("mesure requise : colonne numérique, ou « nom = expression » (ex. marge = (prix - cout) * quantite)")
    dims = _strs(args.get("dimensions"), "dimensions", 3)
    periode = str(args.get("periode") or "").strip()[:200] or None
    filtres = _strs(args.get("filtres"), "filtres")
    dedup = args.get("dedoublonner") is not False                       # défaut : doublons exacts retirés (règle déclarée)
    fichier = _data_file(a, args.get("fichier"))
    key = hashlib.sha256(json.dumps([A.VERSION, fichier, mesure, dims, periode, filtres, dedup, args.get("manquants")],
                                    ensure_ascii=False).encode()).hexdigest()[:16]
    out = _analyse_dir(a) / key
    s = A.analyse(fichier, out, _data_roots(a), _data_limits(), mesure=mesure, dimensions=dims, periode=periode,
                  filtres=filtres, manquants=None if args.get("manquants") is None else str(args["manquants"])[:200],
                  dedoublonner=dedup)
    j = s["journal"]
    name = mesure.partition("=")[0].strip()
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total de"))
    q = j["calculs"][0]
    payload = {"fichier": PurePath(j["fichier"]).name, "sha256": j["sha256"], "regles": j["regles"],
               "qualite": {"id": q["id"], "lignes": q["lignes"],
                           "manquants_par_colonne": {c["nom"]: c["manquants"] for c in q["resultat"]["resultat"]["colonnes"] if c["manquants"]}},
               "total": {"id": tot["id"], **tot["valeurs_cles"]}}
    for e in j["calculs"]:
        if e["libelle"].endswith("(classement)"):
            payload.setdefault("classements", []).append({"id": e["id"], "libelle": e["libelle"], "lignes": e["valeurs_cles"]})
        elif e["libelle"].endswith(("mensuel", "trimestriel", "annuel")):
            kind = next(k for k in ("mensuel", "trimestriel", "annuel") if e["libelle"].endswith(k))
            # V0.12 : clés « precedent » omises (une évolution nulle dit déjà que la référence manque) pour tenir dans le
            # budget du chat avec 24 mois + N−1 ; elles restent dans le journal et le rapport.
            payload[kind] = {"id": e["id"], "lignes": [{k: (round(v, 2) if isinstance(v, float) else v)
                                                         for k, v in x.items() if k not in ("precedent", "precedent_n1")}
                                                        for x in e["valeurs_cles"]]}
        elif e["libelle"].startswith("Valeurs aberrantes"):
            d = e["resultat"]["resultat"]["colonnes"][name]
            payload["anomalies"] = {"id": e["id"], "iqr_hors_bornes": d.get("iqr", {}).get("compte"),
                                    "iqr_bornes": [d.get("iqr", {}).get("borne_basse"), d.get("iqr", {}).get("borne_haute")],
                                    "zscore_sup_seuil": [{"enregistrement": v["enregistrement"], "valeur": v["valeur"], "z": round(v["z"], 2)}
                                                         for v in d.get("zscore", {}).get("valeurs", [])[:10]]}
    if j.get("normalisation", {}).get("colonnes"):                       # V0.11 : unités et formats reconnus, déclarés
        payload["normalisation"] = {c: {k: d[k] for k in ("type", "unite") if k in d} for c, d in j["normalisation"]["colonnes"].items()}
    if j.get("quasi_doublons", {}).get("lignes_en_trop"):
        qd = j["quasi_doublons"]
        payload["quasi_doublons"] = {"id": qd["calcul"], "lignes_en_trop": qd["lignes_en_trop"], "groupes": qd["exemples"][:5]}
    if j.get("alertes"):
        payload["points_d_attention"] = [{"texte": x["texte"], "calculs": x["calculs"]} for x in j["alertes"]]
    payload["graphiques"] = [{"fichier": str(out / g["fichier"]), "titre": g["titre"], "calcul": g["calcul"]} for g in j["graphiques"]]
    payload["rapport"] = {"html": str(out / "rapport.html"), "markdown": str(out / "rapport.md"), "journal": str(out / "journal.json"),
                          "verification": f"python3 -m fygo data verify {out / 'journal.json'}"}
    if "rapport.xlsx" in s.get("fichiers", []):                          # V0.12 : livrables traçables
        payload["rapport"].update(xlsx=str(out / "rapport.xlsx"), pdf=str(out / "rapport.pdf"), manifeste=str(out / "livrables.json"))
    payload["consigne"] = ("chaque chiffre cité doit être recopié d'ici, suivi de son identifiant de calcul entre crochets, ex. [C03] ; "
                           "ne calcule rien toi-même (évolutions comprises : evolution_pct, et evolution_n1_pct pour N / N−1) ; annonce la formule de la mesure "
                           "(regles.mesure) et l'unité (normalisation) ; signale les points d'attention (colonnes ambiguës, "
                           "quasi-doublons) ; donne le chemin du rapport et des graphiques")
    return _bounded(_fit_analyse(payload, out), None)


def _fit_analyse(payload: dict, out) -> dict:
    """V0.12 (2 ans de données + N−1 : ≈ 11 000 caractères) : réductions successives, toutes DÉCLARÉES, jusqu'à tenir dans
    DATA_OUT_CHARS — graphiques en noms de fichiers, puis 13 derniers mois, puis points d'attention abrégés. Le rapport,
    le classeur et le journal gardent tout."""
    def size():
        return len(json.dumps(payload, ensure_ascii=False, default=str))
    notes = []
    budget = DATA_OUT_CHARS - 600                 # place de la déclaration « troncature » elle-même
    if size() > budget and payload.get("graphiques"):
        payload["graphiques"] = {"dossier": str(out), "fichiers": [g["fichier"].rsplit("/", 1)[-1] for g in payload["graphiques"]]}
        notes.append("graphiques : noms de fichiers seulement (dossier commun)")
    m = payload.get("mensuel")
    if size() > budget and m and len(m["lignes"]) > 13:
        n = len(m["lignes"])
        m["lignes"] = m["lignes"][-13:]
        notes.append(f"mensuel : 13 derniers mois sur {n} (tous dans le rapport et le classeur)")
    if size() > budget and payload.get("points_d_attention"):
        pts = payload["points_d_attention"]
        for x in pts:
            x["texte"] = x["texte"][:120] + ("…" if len(x["texte"]) > 120 else "")
        notes.append("points d'attention abrégés à 120 caractères")
        if size() > budget and len(pts) > 5:
            # les valeurs aberrantes viennent en tête (les plus fortes d'abord) : on garde les 3 premières et les autres types
            ab = [x for x in pts if x["texte"].startswith("Valeur aberrante")]
            payload["points_d_attention"] = ab[:3] + [x for x in pts if x not in ab]
            notes.append(f"valeurs aberrantes : 3 plus fortes sur {len(ab)} (liste complète : anomalies)")
    if size() > budget and payload.get("regles"):
        keep = ("mesure", "manquants", "doublons", "evolution", "evolution_n1")
        payload["regles"] = {k: v for k, v in payload["regles"].items() if k in keep}
        notes.append("règles : " + ", ".join(keep) + " seulement (toutes dans le journal)")
    if notes:
        payload["troncature"] = {"reductions": notes, "note": "résultat partiel pour le chat : ne pas extrapoler ; le rapport est complet"}
    return payload


_DATA_FILE = {"type": "string", "description": "chemin d'un fichier CSV, TSV, JSON, JSON Lines ou XLSX sous une racine de "
                                               "l'espace documentaire (docspace_inventory les liste)"}
_DATA_LIST = {"type": "array", "items": {"type": "string"}}
_DATA_COMMON = {"fichier": _DATA_FILE, "feuille": {"type": "string", "description": "XLSX : feuille (défaut : la première)"},
                "filtres": dict(_DATA_LIST, description="« colonne opérateur valeur » (ET logique) ; opérateurs = != < <= > >= "
                                                        "contient commence_par vide non_vide"),
                "manquants": {"type": "string", "description": "marqueurs de valeur manquante séparés par des virgules "
                                                               "(défaut NA,N/A,null,-)"}}

REGISTRY += [
    Tool("data_profile", "Profil en LECTURE SEULE d'un fichier de données de l'espace documentaire : types, manquants (dont "
         "marqueurs NA/null/-), distincts, min, max, somme, moyenne, médiane, écart-type, quartiles, doublons, aberrantes. "
         "Rend l'empreinte SHA-256 du fichier. Aucun code exécuté, aucun fichier modifié.",
         dict(_DATA_COMMON), ("fichier",), _data_on, _data_profile, timeout=60,
         hint="data_profile et data_query pour interroger un fichier de données de l'espace documentaire (cite le fichier et "
              "son SHA-256 ; n'invente aucun chiffre absent du résultat ; agrégat de la forme somme:COLONNE)"),
    Tool("data_query", "Requête déclarative en LECTURE SEULE sur un fichier de données de l'espace documentaire : agrégation "
         "(groupby : by + agg somme, moyenne, compte, min, max, mediane, ecart_type, variance, distincts ; sans by = global), "
         "enregistrements (lignes : colonnes, tri, top) ou tableau croisé (pivot : lignes × colonnes_pivot, un agg). "
         "Résultat borné, troncature déclarée.",
         dict(_DATA_COMMON, operation={"type": "string", "enum": ["groupby", "lignes", "pivot"]},
              by=dict(_DATA_LIST, description="colonnes de regroupement"),
              agg=dict(_DATA_LIST, description="fonction:COLONNE, ex. somme:unites ; compte seul = nombre de lignes"),
              tri=dict(_DATA_LIST, description="COLONNE ou COLONNE:desc (pour groupby : nom de colonne du résultat, ex. somme(unites):desc)"),
              top={"type": "integer", "description": "N premières lignes après tri (1 à 1000)"},
              colonnes=dict(_DATA_LIST, description="lignes : colonnes à rendre"),
              lignes={"type": "string", "description": "pivot : colonne en lignes"},
              colonnes_pivot={"type": "string", "description": "pivot : colonne en colonnes"},
              calculs=dict(_DATA_LIST, description="colonnes calculées « nom = expression » (+ - * / parenthèses ; fonctions mois(date), "
                                                   "annee, trimestre, defaut(x, v), arrondi(x, n)), ex. « marge = (prix - cout) * quantite »"),
              dedoublonner={"type": "boolean", "description": "retirer les lignes exactement identiques (première gardée)"}),
         ("fichier", "operation"), _data_on, _data_query, timeout=60),
    Tool("data_analyse", "Analyse COMPLÈTE et traçable d'un fichier de données de l'espace documentaire : qualité (manquants, "
         "doublons exacts retirés, quasi-doublons signalés), valeurs aberrantes (IQR, z-score), total, classement par dimension "
         "avec parts, évolution mensuelle, trimestrielle et annuelle (en %, aussi N / N−1), tableau croisé, graphiques SVG et "
         "rapport (HTML, Markdown, CSV, classeur XLSX, PDF) "
         "avec journal de calcul vérifiable. Formats français reconnus (« 1 234,50 € », « 12 kg », dates JJ/MM/AAAA et ISO) ; une "
         "colonne ambiguë (« montant » HT / TTC, en-tête répété) ou des unités mélangées sont REFUSÉES en nommant les candidates : "
         "redemander à l'utilisateur. Chaque chiffre porte un identifiant [Cxx]. Le fichier source n'est jamais modifié ; le "
         "rapport est écrit dans var/donnees-analyses/.",
         {"fichier": _DATA_FILE,
          "mesure": {"type": "string", "description": "colonne numérique, ou colonne calculée « nom = expression », ex. "
                                                      "« marge = (prix - cout) * quantite »"},
          "dimensions": dict(_DATA_LIST, description="colonnes de regroupement pour les classements, ex. [\"region\"]"),
          "periode": {"type": "string", "description": "colonne de date : évolutions mensuelle, trimestrielle, annuelle et N / N−1"},
          "filtres": _DATA_COMMON["filtres"], "manquants": _DATA_COMMON["manquants"],
          "dedoublonner": {"type": "boolean", "description": "retirer les doublons exacts (défaut : oui)"}},
         ("fichier", "mesure"), _data_on, _data_analyse, timeout=90,
         hint="data_analyse dès qu'on te demande d'analyser des données, un rapport, un graphique, un classement ou une évolution "
              "mensuelle : appelle-le directement (une colonne calculée s'écrit « marge = (prix - cout) * quantite », "
              "periode = la colonne de date), puis recopie ses chiffres avec leur identifiant [Cxx] et donne le chemin du rapport "
              "et des graphiques ; ne calcule rien toi-même ; pour un rapport ou un graphique sur un fichier de données, data_analyse "
              "remplace mission_propose"),
]

# --- V0.10 (expérimental) : suspension d'une mission depuis le chat, après « oui » ----------------------------------------
# Désactivé par défaut (`[chat] outil_suspension = true` pour l'offrir) : la liste d'outils présentée au modèle reste celle
# de la V0.9 tant que le propriétaire ne l'active pas (elle influe sur les choix du modèle, mesurés par le chantier fiabilité).
def _pause_on(a):
    return _missions(a) and a.s.cfg.get("chat.outil_suspension", False) is True


def _mission_pause(a, args, convo):
    mid = int(args.get("id", 0))
    reason = str(args.get("reason") or "").strip()[:300]
    st = a.status(mid)
    if st.get("erreur"):
        raise ValueError(st["erreur"])
    if st["statut"] not in ("running", "pending"):
        raise ValueError(f"mission {mid} : statut « {st['statut']} », rien à suspendre")
    if len(reason) < 5:
        reason = "suspension demandée depuis le chat"
    pid = new_pid()
    goal = f"Suspendre la mission n° {mid} ({st['statut']}) : {st['objectif'][:200]} — motif : {reason}"
    a.s.store.event("chat_proposal", {"id": pid, "goal": goal, "kind": "pause", "pause": mid, "reason": reason, "convo": convo,
                                      "user": a.a.who().tag}, actor="chat")
    return Proposal(pid, mid, f"Proposition de suspension enregistrée ({pid}). Rien n'est suspendu tant que l'utilisateur ne répond pas « oui ». "
                              "Présente-lui la mission concernée et demande-lui de confirmer.")


REGISTRY += [
    Tool("mission_pause", "Propose de suspendre une mission en cours ou en attente : elle s'arrêtera proprement avant son étape suivante "
         "(l'action en cours n'est pas coupée) et ne reprendra que sur demande explicite (mission_resume). Rien n'est suspendu avant "
         "la confirmation de l'utilisateur.",
         {"id": I, "reason": {"type": "string", "description": "motif donné par l'utilisateur"}}, ("id",), _pause_on, _mission_pause,
         read_only=False, proposes=True,
         hint="mission_pause seulement pour une mission dont l'utilisateur a donné le numéro"),
]


REGISTRY.append(
    # V0.10 : désactivé par défaut ([creative.edit] chat = true pour l'activer, décision du propriétaire)
    Tool("media_edit", "Propose de MODIFIER l'image précédente (ajouter ou changer un élément, retoucher, agrandir) au lieu d'en "
         "générer une nouvelle : à utiliser dès que la demande porte sur une image déjà produite (« ajoute des fleurs », « sur "
         "l'image précédente », « rends-la plus lumineuse »). L'original est conservé ; rien n'est fait avant la confirmation.",
         _edit_params, ("prompt",), _edit_available, _image_edit_propose, read_only=False, proposes=True,
         hint="media_edit pour modifier l'image précédente (jamais image_propose dans ce cas : image_propose crée une image nouvelle)"))

# V0.11 (prototype, désactivé) : à la fin du registre pour garder l'ordre de présentation historique
REGISTRY.append(
    Tool("kb_research", "Recherche documentaire en plusieurs étapes pour une question difficile : plusieurs volets, valeur précise, "
         "sources qui peuvent diverger. Cherche chaque volet dans toutes tes bases, reformule si besoin (budget limité) et dit "
         "explicitement quand aucune preuve suffisante n'existe.",
         {"question": S, "sous_questions": {"type": "array", "items": S, "description": "facultatif : les volets à chercher séparément (4 au plus)"}},
         ("question",), _research_on, _kb_research, timeout=180, tags=("v011",)))

# --- V0.24 (expérimental, désactivé par défaut) : fichiers téléchargeables, [chat] livrables = true ----------------------
def _livrables_on(a):
    from chat import livrables
    return livrables.enabled(a.s.cfg)


def _produire(a, args, convo):
    from chat import livrables
    res = args.pop("_resultats", None)                  # posé par la boucle de l'Assistant, jamais par le modèle
    return livrables.produire(a, args, res if isinstance(res, list) else [])


def _document_tableaux(a, args, convo):
    from chat import livrables
    return livrables.document_tableaux(a, args)


_TAB = {"type": "object", "description": "tableau d'un résultat d'outil : {\"resultat\": n (R n), \"tableau\": k (1 par défaut), "
                                         "\"colonnes\": [facultatif], \"titre\": \"…\"} ; ou comparaison de deux résultats : "
                                         "{\"comparer\": [n, m], \"cle\": \"colonne commune\"}"}
REGISTRY += [
    Tool("produire_fichier", "Produit un fichier TÉLÉCHARGEABLE (csv, xlsx, docx, pptx, pdf) et rend un lien temporaire. Les "
         "tableaux viennent UNIQUEMENT des résultats d'outils de données de cette réponse, désignés par leur numéro R1, R2… "
         "(jamais recopiés) ; le texte ne contient aucun chiffre absent de ces résultats (sinon : refus). xlsx = une feuille "
         "par tableau ; csv = un seul tableau.",
         {"format": {"type": "string", "enum": sorted(["csv", "xlsx", "docx", "pptx", "pdf"])}, "titre": S,
          "sections": {"type": "array", "description": "1 à 20 sections", "items": {"type": "object", "properties": {
              "titre": S, "texte": {"type": "string", "description": "texte rédigé, sans chiffre inventé"},
              "tableaux": {"type": "array", "items": _TAB}}}}},
         # sans effet hors de l'espace temporaire du compte (comme data_analyse et son rapport) : pas de « oui » requis
         # V0.25 : ses tableaux exigent les outils de données ; sans eux, les fichiers passent par chat/livrables_chat.py
         ("format", "titre", "sections"), lambda a: _livrables_on(a) and _data_on(a), _produire, timeout=60,
         hint="produire_fichier pour remettre un fichier (Excel, Word, PowerPoint, PDF, CSV) : appelle d'abord l'outil de données "
              "qui calcule les chiffres, puis désigne ses tableaux par leur numéro R n ; recopie le lien rendu tel quel"),
    Tool("document_tableaux", "Extraction en LECTURE SEULE des tableaux et lignes de texte d'un document de l'espace documentaire "
         "(pdf, pdf numérisé si l'OCR est activé, docx, xlsx, pptx, csv, md). Déterministe ; aucun fichier modifié.",
         {"fichier": {"type": "string", "description": "chemin ou nom d'un document sous une racine de l'espace documentaire"}},
         ("fichier",), lambda a: _livrables_on(a) and _data_on(a), _document_tableaux, timeout=120),
]

BY_NAME = {t.name: t for t in REGISTRY}
PROPOSING = frozenset(t.name for t in REGISTRY if t.proposes)
