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
import secrets
import time
from dataclasses import dataclass, field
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


def _mission_propose(a, args, convo):
    goal = str(args.get("goal", "")).strip()[:2000]
    if len(goal) < 15:
        raise ValueError("objectif trop court")
    pid = new_pid()
    a.s.store.event("chat_proposal", {"id": pid, "goal": goal, "convo": convo, "user": a.a.who().tag}, actor="chat")
    return Proposal(pid, None, f"Proposition enregistrée ({pid}). Elle ne sera lancée que si l'utilisateur répond « oui ». "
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


def _mission_resume(a, args, convo):
    mid = int(args.get("id", 0))
    st = a.status(mid)
    if st.get("erreur"):
        raise ValueError(st["erreur"])
    if st["statut"] == "suspended":                 # étape interrompue après une action : vérification humaine, hors chat
        raise ValueError(f"mission {mid} suspendue : l'étape interrompue avait déjà agi (écriture, exécution ou réseau). "
                         "Le propriétaire doit vérifier l'espace de travail puis lancer lui-même "
                         f"`python3 -m fygo mission --resume {mid} --confirm` ; le chat ne peut pas confirmer à sa place.")
    if not st.get("interrompue") and st["statut"] != "failed":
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


def _missions(a):
    return a.can("missions")


def _owner(a):
    return a.owner()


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

BY_NAME = {t.name: t for t in REGISTRY}
PROPOSING = frozenset(t.name for t in REGISTRY if t.proposes)
