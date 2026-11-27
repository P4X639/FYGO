"""Console des missions de fygo-ui (V0.9) : lecture détaillée et actions confirmées, sur le moteur persistant existant.

Aucun second moteur : lecture par `Orchestrator.history / active / pending_side_effects / modified_since_checkpoint /
liveness`, annulation par `Orchestrator.cancel`, reprise et lancement par `fygo mission` dans une unité systemd --user
transitoire (comme le chat) — jamais dans un fil de l'interface. Le verrou de mission (MissionLock) empêche toujours deux
exécutions simultanées ; la reprise d'une étape qui avait agi exige `--confirm` après vérification humaine.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import ROOT

MAX_PREVIEW = 64 * 1024
DUP_WEB_S = 120                                       # V0.19 : fenêtre de refus d'un double lancement web identique
TEXT_SUFFIXES = {".md", ".txt", ".py", ".json", ".csv", ".toml", ".yaml", ".yml", ".html", ".log", ".diff", ".patch", ".sh", ".js", ".css", ""}
ERROR_KINDS = ("error", "llm_error", "chat_mission_error", "resume_blocked")


def _ev(system, mid: int, kinds: tuple) -> list[dict]:
    q = ",".join("?" * len(kinds))
    return [{**r, "data": json.loads(r["data"])} for r in
            system.store.rows(f"SELECT id, ts, kind, actor, data FROM events WHERE mission_id=? AND kind IN ({q}) ORDER BY id", (mid, *kinds))]


def progress(system, mid: int) -> dict:
    plan = _ev(system, mid, ("plan",))
    planned = len(plan[-1]["data"].get("steps") or []) if plan else None
    done = {e["data"].get("n") for e in _ev(system, mid, ("step",))}
    span = system.store.rows("SELECT MIN(ts) AS a, MAX(ts) AS b FROM events WHERE mission_id=?", (mid,))[0]
    return {"etapes_prevues": planned, "etapes_validees": len(done),
            "pourcentage": round(100 * len(done) / planned) if planned else None,
            "duree_s": round((span["b"] or 0) - (span["a"] or 0)) if span["a"] else 0, "debut": span["a"], "dernier_evenement": span["b"]}


def owner_tag(session) -> str | None:
    """Origine enregistrée pour une mission lancée par cette session web (étiquette donnée au code d'accès)."""
    return f"web:{session.label}" if session is not None else None


def visible_ids(system, session) -> set | None:
    """V0.12 (campagne sécurité) : missions visibles par une session web. None = toutes (identité désactivée, ou permission
    « missions.tout_lire » : propriétaire, rôle de test). Sinon, seulement celles lancées par une session de même étiquette.
    Avant : le rôle « utilisateur » lisait toutes les missions, leurs fichiers et les sorties d'outils."""
    if session is None or session.can("missions.tout_lire"):
        return None
    tags = [owner_tag(session)]
    # V0.23 : session ouverte par le pont du chat (étiquette « compte:<sub>@<rôle> », chat/bridge.py) → aussi les missions que
    # ce même compte a lancées depuis le chat (« chat:<sub> »). L'étiquette vient d'un code produit par l'adaptateur après
    # vérification du jeton d'Open WebUI : jamais d'une saisie du navigateur.
    from .webauth import bridged
    b = bridged(session)
    if b is not None:
        tags.append("chat:" + b[0])
    rows = system.store.rows("SELECT mission_id FROM events WHERE kind='mission_start' AND json_extract(data,'$.lance_par') IN "
                             f"({','.join('?' * len(tags))})", tuple(tags))
    return {r["mission_id"] for r in rows}


def check_visible(system, session, mid: int) -> None:
    ids = visible_ids(system, session)
    if ids is not None and mid not in ids:
        raise ValueError(f"mission {mid} inconnue")       # même réponse qu'une mission inexistante


def listing(system, status: str | None = None, limit: int = 100, session=None) -> list[dict]:
    sql, args = "SELECT id, ts, goal, status, result FROM missions", ()
    if status:
        sql, args = sql + " WHERE status=?", (status,)
    ids = visible_ids(system, session)
    if ids is not None:
        ids_sql = ",".join(str(int(i)) for i in ids) or "NULL"
        sql += (" AND" if status else " WHERE") + f" id IN ({ids_sql})"
    out = []
    for m in system.store.rows(sql + " ORDER BY id DESC LIMIT ?", (*args, min(int(limit), 200))):
        p = progress(system, m["id"])
        out.append({"id": m["id"], "ts": m["ts"], "objectif": m["goal"][:300], "statut": m["status"],
                    "resultat": (m["result"] or "")[:300], **p,
                    "processus": system.orchestrator.liveness(m["id"]) if m["status"] in ("running", "pending", "suspended") else None})
    return out


def _hidden(rel: Path) -> bool:
    """Fichiers cachés (dont .git et .fygo*) : jamais listés ni affichés (secrets éventuels, métadonnées internes)."""
    return any(part.startswith(".") for part in rel.parts)


def workspace_files(system, mid: int, limit: int = 200) -> list[dict]:
    ws = system.orchestrator._ws(mid)
    if not ws.is_dir():
        return []
    out = []
    for p in sorted(ws.rglob("*")):
        rel = p.relative_to(ws)
        if _hidden(rel) or p.is_symlink() or not p.is_file() or p.stat().st_nlink > 1:
            continue
        out.append({"chemin": str(rel), "octets": p.stat().st_size, "modifie": p.stat().st_mtime})
        if len(out) >= limit:
            break
    return out


def detail(system, mid: int) -> dict:
    h = system.orchestrator.history(mid)              # ValueError si inconnue
    tools = [{"ts": e["ts"], "role": e["actor"], "outil": e["data"].get("tool"), "verdict": e["data"].get("verdict"),
              "risque": e["data"].get("risk"), "args": {k: str(v)[:120] for k, v in (e["data"].get("args") or {}).items()},
              "sortie": str(e["data"].get("output", ""))[:400]} for e in _ev(system, mid, ("tool",))]
    errors = [{"ts": e["ts"], "type": e["kind"], "acteur": e["actor"],
               "message": str(e["data"].get("error") or e["data"].get("actions") or e["data"])[:400]} for e in _ev(system, mid, ERROR_KINDS)]
    errors += [{"ts": t["ts"], "type": "outil", "acteur": t["role"], "message": f"{t['outil']} : {t['sortie'][:300]}"}
               for t in tools if t["verdict"] not in ("ok", None)]
    steps = [{"n": e["data"].get("n"), "role": e["data"].get("role"), "resultat": str(e["data"].get("result", ""))[:800], "ts": e["ts"]}
             for e in _ev(system, mid, ("step",))]
    review = _ev(system, mid, ("review",))
    row = system.store.rows("SELECT result FROM missions WHERE id=?", (mid,))[0]
    from .missionestim import estimate
    plan = _ev(system, mid, ("plan",))
    est = None
    if h["status"] in ("pending", "running", "suspended") and plan:
        try:                                          # durée restante d'après les durées réelles par rôle (lecture seule)
            e = estimate(system, h["goal"], plan[-1]["data"].get("steps") or [], len(h["etapes_validees"]))
            est = {k: e.get(k) for k in ("duree_restante", "plan", "operations_sensibles")}
        except Exception as ex:                       # une estimation en panne ne masque jamais le détail
            est = {"erreur": str(ex)[:200]}
    paused = _ev(system, mid, ("pause_requested",))
    ps = system.orchestrator.plan_state(mid)
    # V0.12 : plan avec l'état de chaque étape (faite, en échec, en cours, à venir) et la dernière action de l'étape en cours
    done_ev = {e["data"].get("n"): e for e in _ev(system, mid, ("step",))}
    begun = {e["data"].get("n"): e for e in _ev(system, mid, ("step_begin",))}
    from .agents import FAILED_STEP
    plan_steps = []
    for n, st in enumerate((plan[-1]["data"].get("steps") or []) if plan else [], 1):
        d = done_ev.get(n)
        state = ("en échec" if str(d["data"].get("result", "")).startswith(FAILED_STEP) else "faite") if d else \
                ("en cours" if n in begun and h["status"] == "running" else "interrompue" if n in begun else "à venir")
        plan_steps.append({"n": n, "role": st.get("role"), "tache": str(st.get("task", ""))[:400], "etat": state,
                           "debut": begun[n]["ts"] if n in begun else None, "fin": d["ts"] if d else None})
    cur = next((x for x in plan_steps if x["etat"] in ("en cours", "interrompue")), None)
    if cur:
        cur["dernieres_actions"] = [t for t in tools if t["ts"] >= (cur["debut"] or 0)][-5:]
    return {**h, "plan_etapes": plan_steps, "etape_courante": cur, "plan_approbation": {"exigee": ps["exigee"], "approuve": ps["approuve"], "vue": ps["vue"],
                                      "en_attente": bool(ps["exigee"] and not ps["approuve"])},
            "a_confirmer": h["a_rejouer_avec_effets"] if h["status"] == "suspended" else [], "progression": progress(system, mid), "processus": system.orchestrator.liveness(mid),
            "estimation": est, "livrables": system.orchestrator.deliverables(mid),
            "suspension": {"demandee": bool(system.orchestrator._pause_requested(mid)),
                           "derniere": ({"motif": paused[-1]["data"].get("reason"), "par": paused[-1]["data"].get("by"), "ts": paused[-1]["ts"]}
                                        if paused else None),
                           "cause": _suspension_cause(system, mid, h["status"])},
            "etapes": steps, "actions": tools[-200:], "erreurs": sorted(errors, key=lambda x: x["ts"])[-100:],
            "relecture": [{"ok": r["data"].get("ok"), "juge": r["data"].get("judge"), "texte": str(r["data"].get("text", ""))[:1500]} for r in review],
            "resultat": (row["result"] or "")[:4000], "fichiers": workspace_files(system, mid)}


def _suspension_cause(system, mid: int, status: str) -> str | None:
    """Pourquoi une mission est suspendue : pause demandée, ou reprise bloquée (actions à confirmer)."""
    if status != "suspended":
        return None
    ps = system.orchestrator.plan_state(mid)
    if ps["exigee"] and not ps["approuve"]:
        return "plan à approuver avant toute action"
    last = _ev(system, mid, ("mission_paused", "resume_blocked"))
    if not last:
        return "inconnue"
    return "pause demandée" if last[-1]["kind"] == "mission_paused" else "actions non idempotentes à confirmer avant reprise"


def notifications(system, limit: int = 20, session=None) -> list[dict]:
    """Notifications locales de fin (événements `mission_notice`), les plus récentes d'abord. Aucune notification externe."""
    ids = visible_ids(system, session)
    rows = system.store.rows("SELECT id, ts, mission_id, data FROM events WHERE kind='mission_notice' ORDER BY id DESC LIMIT ?",
                             (max(1, min(int(limit), 100)) * (1 if ids is None else 20),))
    rows = [r for r in rows if ids is None or r["mission_id"] in ids][:max(1, min(int(limit), 100))]
    return [{"id": r["id"], "ts": r["ts"], "mission": r["mission_id"], **json.loads(r["data"])} for r in rows]


def file_view(system, mid: int, rel: str) -> dict:
    """Aperçu texte d'un fichier produit : chemin relatif, sans lien symbolique ni sortie de l'espace de travail."""
    ws = system.orchestrator._ws(mid).resolve()
    if not rel or rel.startswith("/") or "\\" in rel or "\0" in rel or any(part in ("..", ".", "") for part in rel.split("/")):
        raise ValueError("chemin refusé")
    if _hidden(Path(rel)):
        raise ValueError("fichier caché refusé")
    p = ws / rel
    for q in [p, *p.parents]:                          # aucun maillon symbolique
        if q == ws:
            break
        if q.is_symlink():
            raise ValueError("lien symbolique refusé")
    p = p.resolve()
    if ws not in p.parents or not p.is_file() or _hidden(p.relative_to(ws)):
        raise ValueError("fichier introuvable dans l'espace de travail de la mission")
    if p.stat().st_nlink > 1:                          # lien physique : pourrait désigner un fichier hors de l'espace (clé…)
        raise ValueError("lien physique refusé")
    if p.suffix.lower() not in TEXT_SUFFIXES:
        return {"chemin": rel, "octets": p.stat().st_size, "apercu": None, "raison": "type non affiché (aperçu texte seulement)"}
    with open(p, "rb") as f:                           # jamais plus que la limite en mémoire
        raw = f.read(MAX_PREVIEW)
    if b"\0" in raw:
        return {"chemin": rel, "octets": p.stat().st_size, "apercu": None, "raison": "contenu binaire"}
    return {"chemin": rel, "octets": p.stat().st_size, "apercu": raw.decode("utf-8", "replace"),
            "tronque": p.stat().st_size > MAX_PREVIEW}


def journal(system, mid: int, after: int = 0, limit: int = 100) -> dict:
    """Journal brut d'une mission, paginé par identifiant d'événement (données tronquées à 600 caractères)."""
    if not system.store.rows("SELECT 1 FROM missions WHERE id=?", (mid,)):
        raise ValueError(f"mission {mid} inconnue")
    limit = max(1, min(int(limit), 200))
    rows = system.store.rows("SELECT id, ts, kind, actor, data FROM events WHERE mission_id=? AND id>? ORDER BY id LIMIT ?",
                             (mid, int(after), limit + 1))
    return {"mission": mid, "evenements": [{**{k: r[k] for k in ("id", "ts", "kind", "actor")}, "data": r["data"][:600]} for r in rows[:limit]],
            "suite": rows[limit - 1]["id"] if len(rows) > limit else None}


# --- actions (appelées seulement après WebAuth.write) -----------------------------------------------------------

def _launch(system, args: list[str], tag: str, by: str) -> dict:
    if not shutil.which("systemd-run"):
        raise RuntimeError("systemd-run indisponible : action refusée (jamais d'exécution dans le processus de l'interface)")
    unit = f"fygo-mission-web-{tag}-{time.strftime('%H%M%S')}"
    # même configuration que l'interface (instance d'essai comprise) : sinon la mission écrirait dans une autre base
    env = [f"--setenv=FYGO_CONFIG={system.cfg.file}"] if os.environ.get("FYGO_CONFIG") else []
    p = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit}", f"--working-directory={ROOT}", *env,
                        "--property=Description=FYGO OS — mission lancée depuis l'interface web", sys.executable, "-m", "fygo",
                        "mission", *args], capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise RuntimeError(f"lancement impossible : {(p.stderr or p.stdout)[:200]}")
    return {"unite": unit}


def propose(system, goal: str, confirmation: bool, by: str, folder: str | None = None, valider_plan: bool = False,
            owner: str | None = None) -> dict:
    goal = (goal or "").strip()
    if not 10 <= len(goal) <= 4000:
        raise ValueError("objectif de 10 à 4 000 caractères")
    data = []
    if folder:                                       # V0.10 : dossier de l'espace documentaire copié dans la mission (--data)
        from .docspace import DocSpace
        folder = str(folder).strip()
        if folder.startswith("-") or "\0" in folder or len(folder) > 300:
            raise ValueError("dossier refusé")
        try:
            DocSpace(system).check_dir(folder)        # refus AVANT toute proposition (racines autorisées seulement)
        except Exception as e:
            raise ValueError(f"dossier refusé : {str(e)[:200]}") from None
        data = [f"--data={folder}"]
    if confirmation is not True:
        from .missionestim import estimate
        try:
            est = estimate(system, goal)
        except Exception as e:                        # l'estimation éclaire la décision, elle ne la bloque pas
            est = {"erreur": str(e)[:200]}
        return {"etape": "proposition", "objectif": goal, "estimation": est, "dossier": folder or None,
                "message": "Confirmez pour lancer cette mission (rien n'est lancé)."}
    # V0.19 : double clic ou double envoi — la mission n'existe pas encore dans la base au moment du second envoi (elle est
    # créée par l'unité lancée) : tout lancement web identique des DUP_WEB_S dernières secondes est refusé
    since = time.time() - DUP_WEB_S
    for e in system.store.rows("SELECT ts, data FROM events WHERE kind='web_mission' AND ts>? ORDER BY id DESC", (since,)):
        d = json.loads(e["data"])
        if d.get("action") == "lancement" and d.get("goal") == goal[:200]:
            system.store.event("web_mission", {"action": "doublon_refuse", "by": by, "goal": goal[:200], "unit": d.get("unit")}, actor="web")
            raise ValueError(f"même objectif lancé il y a {round(time.time() - e['ts'])} s (unité {d.get('unit')}) : doublon refusé")
    opts = (["--valider-plan"] if valider_plan is True else []) + ([f"--lance-par={owner}"] if owner else [])
    r = _launch(system, [*data, *opts, "--", goal], "nouvelle", by)    # « -- » : un objectif « --resume=… » reste un objectif
    system.store.event("web_mission", {"action": "lancement", "unit": r["unite"], "by": by, "goal": goal[:200],
                                       "valider_plan": valider_plan is True,
                                       **({"dossier": folder} if folder else {})}, actor="web")
    return {"etape": "lancee", **r}


def cancel(system, mid: int, reason: str, confirmation: str, by: str) -> dict:
    if confirmation != f"ANNULER {mid}":
        raise ValueError(f"confirmation attendue : « ANNULER {mid} »")
    r = system.orchestrator.cancel(mid, reason, by=by)
    system.store.event("web_mission", {"action": "annulation", "mission": mid, "by": by, "resultat": r.get("status")}, mid, "web")
    return r


def pause(system, mid: int, reason: str, confirmation: str, by: str) -> dict:
    """Suspension contrôlée (V0.10) : entre deux étapes, jamais au milieu d'une action ; reprise explicite seulement."""
    if confirmation != f"SUSPENDRE {mid}":
        raise ValueError(f"confirmation attendue : « SUSPENDRE {mid} »")
    r = system.orchestrator.pause(mid, reason, by=by)
    system.store.event("web_mission", {"action": "suspension", "mission": mid, "by": by, "resultat": r.get("status")}, mid, "web")
    return r


def resume_preview(system, mid: int) -> dict:
    """Ce qu'une reprise rejouerait — sans rien changer (la reprise réelle, elle, peut suspendre la mission)."""
    o = system.orchestrator
    row = system.store.rows("SELECT status FROM missions WHERE id=?", (mid,))
    if not row:
        raise ValueError(f"mission {mid} inconnue")
    live = o.liveness(mid)
    effects = o.pending_side_effects(mid)
    ok = row[0]["status"] in ("running", "failed", "suspended") and live != "vivante"
    ps = o.plan_state(mid)
    return {"plan_a_approuver": ps["vue"] if ps["exigee"] and not ps["approuve"] else None,"mission": mid, "statut": row[0]["status"], "processus": live, "reprenable": ok,
            "raison": None if ok else ("processus encore vivant" if live == "vivante" else f"statut « {row[0]['status']} »"),
            "actions_a_rejouer": effects, "fichiers_modifies": o.modified_since_checkpoint(mid),
            "confirmation_requise": bool(effects), "annulation_demandee": bool(o._cancel_requested(mid)),
            "cause_suspension": _suspension_cause(system, mid, row[0]["status"]),
            # l'étape interrompue : actions réalisées (non réexécutées à l'identique) / commencées sans résultat (effet inconnu)
            "deja_faites": sum(e["verdict"] == "ok" for e in effects), "interrompues": sum(e["verdict"] == "interrompue" for e in effects)}


def resume(system, mid: int, confirm_effects: bool, confirmation: str, by: str, interrupted: str = "a_refaire") -> dict:
    if confirmation != f"REPRENDRE {mid}":
        raise ValueError(f"confirmation attendue : « REPRENDRE {mid} »")
    pre = resume_preview(system, mid)
    if not pre["reprenable"]:
        raise ValueError(f"reprise impossible : {pre['raison']}")
    if pre["confirmation_requise"] and confirm_effects is not True:
        raise ValueError(f"étape interrompue : {pre['deja_faites']} action(s) à effet réalisée(s), {pre['interrompues']} commencée(s) "
                         "sans résultat (effet inconnu) : vérifiez l'espace de travail puis confirmez la reprise")
    if interrupted not in ("a_refaire", "faites", "constat"):
        raise ValueError("interrompues : « a_refaire », « faites » ou « constat »")
    args = ["--resume", str(mid)] + (["--confirm", f"--interrompues={interrupted}"] if confirm_effects and pre["confirmation_requise"] else [])
    r = _launch(system, args, f"reprise-{mid}", by)
    system.store.event("web_mission", {"action": "reprise", "mission": mid, "unit": r["unite"], "by": by,
                                       "avec_confirmation": "--confirm" in args, "interrompues": interrupted}, mid, "web")
    return {"etape": "lancee", **r}


def approve_plan(system, mid: int, empreinte: str, confirmation: str, by: str) -> dict:
    """Approbation du plan présenté (V0.12) : l'empreinte affichée doit être celle du plan en attente — un plan modifié
    entre l'affichage et le clic n'est pas approuvé. L'orchestrateur la revérifie à la reprise (processus séparé)."""
    if confirmation != f"APPROUVER {mid}":
        raise ValueError(f"confirmation attendue : « APPROUVER {mid} »")
    o = system.orchestrator
    if not system.store.rows("SELECT 1 FROM missions WHERE id=?", (mid,)):
        raise ValueError(f"mission {mid} inconnue")
    ps = o.plan_state(mid)
    if not ps["exigee"] or ps["approuve"]:
        raise ValueError("aucun plan en attente d'approbation")
    if not isinstance(empreinte, str) or empreinte != ps["vue"]["empreinte"]:
        raise ValueError("empreinte différente du plan en attente : rechargez la page et relisez le plan")
    if o.liveness(mid) == "vivante":
        raise ValueError("processus de la mission encore vivant")
    r = _launch(system, ["--resume", str(mid), f"--approuver-plan={empreinte}"], f"plan-{mid}", by)
    system.store.event("web_mission", {"action": "approbation du plan", "mission": mid, "unit": r["unite"], "by": by,
                                       "empreinte": empreinte}, mid, "web")
    return {"etape": "lancee", **r}


STATUS_OK = re.compile(r"^(pending|running|done|failed|needs_review|suspended|cancelled)$")
