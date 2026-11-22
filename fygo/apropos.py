"""Rubrique « À propos de FYGO » (V0.13, docs/V013-APROPOS.md) : états vérifiables et architecture interactive.

Cinq niveaux, jamais confondus :
1. version publiée   — `__version__` (fygo/__init__.py) et son étiquette Git ; étiquettes candidates (`*-rc*`) à part ;
2. code sur main     — dernier commit de la branche `main` du dépôt (lecture Git) ;
3. code déployé      — commit chargé par chaque service : pour l'interface, noté au chargement du module (réel) ; pour les
                       autres services, DÉDUIT du dernier commit antérieur à leur démarrage (systemd), et signalé comme tel ;
4. fonction activée  — réglages lus dans fygo.toml de l'instance et variables d'environnement du processus (jamais un secret) ;
5. expérimental/simulé — modèles servis par un fournisseur simulé, fonctions déclarées expérimentales ou simulées.

Règle : une valeur non mesurée est renvoyée comme `None` avec la mention « non mesuré », jamais estimée. Chaque mesure
porte sa date et sa source (table `bench`, plan de calcul, journal). Rien n'est modifié : lecture seule (Git, systemd,
configuration, base). La disposition du schéma (positions) est la seule donnée écrite à la main.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from .version import LOADED, ROOT, declared, info as version_info, stable_tag

DOCS = ROOT / "docs"
CACHE_S = 30


def _git(*args: str, root: Path | None = None) -> str:
    try:
        p = subprocess.run(["git", "-C", str(root or ROOT), *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


# Commit réellement chargé par le processus qui sert cette page : noté au chargement du module (fygo/web.py l'importe au
# démarrage). version.info() relit Git à chaque appel et décrit donc le DÉPÔT, pas le code en mémoire.
CHARGE = {"commit": LOADED, "ts": time.time()}


# --- 1 et 2 : version publiée, code sur main ------------------------------------------------------------------------
def published() -> dict:
    stable, _dev = declared()
    tag = stable_tag(stable)
    info = _git("log", "-1", "--format=%h%x1f%cs", tag).split("\x1f") if tag else []
    rcs = []
    for l in _git("for-each-ref", "refs/tags", "--sort=-creatordate", "--format=%(refname:short)\x1f%(creatordate:short)").splitlines():
        name, _, date = l.partition("\x1f")
        if re.search(r"-rc\d*$", name):
            rcs.append({"etiquette": name, "date": date})
    return {"version": stable, "etiquette": tag, "commit": info[0] if len(info) == 2 else None,
            "date": info[1] if len(info) == 2 else None, "candidates": rcs[:6],
            "source": "fygo/__init__.py (__version__) et étiquette Git"}


def main_branch() -> dict:
    ref = "main" if _git("rev-parse", "-q", "--verify", "refs/heads/main") else "HEAD"
    last = _git("log", "-1", "--format=%h%x1f%cd%x1f%s", "--date=format:%Y-%m-%d %H:%M", ref).split("\x1f")
    stable, _ = declared()
    tag = stable_tag(stable)
    vi = version_info()
    ahead = _git("rev-list", "--count", f"{tag}..{ref}") if tag else ""
    return {"ref": ref, "commit": last[0] if len(last) == 3 else None, "date": last[1] if len(last) == 3 else None,
            "sujet": last[2][:140] if len(last) == 3 else None, "commits_non_publies": int(ahead) if ahead.isdigit() else None,
            "developpement_declare": vi["development"], "production": vi["production"], "production_tag": vi["production_tag"],
            "candidate_tag": vi["candidate_tag"], "branche_courante": _git("rev-parse", "--abbrev-ref", "HEAD"),
            "source": "Git (branche main) ; production et candidate déduites des étiquettes vNNN-rcN (fygo/version.py)"}


# --- 3 : code déployé -------------------------------------------------------------------------------------------------
UNITS = ("fygo-ui.service", "fygo-chat-adapter.service", "fygo-llm.service", "fygo-chat.service", "fygo-search.service",
         "fygo-backup.timer", "fygo-intel-collect.timer", "fygo-watch.timer")


def _systemd(units: tuple[str, ...]) -> dict | None:
    try:
        r = subprocess.run(["systemctl", "--user", "show", *units, "--timestamp=unix",
                            "-p", "Id,ActiveState,UnitFileState,ActiveEnterTimestamp,WorkingDirectory"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    out = {}
    for block in r.stdout.strip().split("\n\n"):
        kv = dict(l.split("=", 1) for l in block.splitlines() if "=" in l)
        if kv.get("Id"):
            out[kv["Id"]] = kv
    return out


def deployed() -> dict:
    head = _git("rev-parse", "--short", "HEAD")
    later = int(_git("rev-list", "--count", f"{CHARGE['commit']}..HEAD") or 0) if CHARGE["commit"] and head else None
    ui = {"commit_charge": CHARGE["commit"], "charge_le": time.strftime("%Y-%m-%d %H:%M", time.localtime(CHARGE["ts"])),
          "depot": head, "commits_non_charges": later, "methode": "réel : commit noté au chargement du processus",
          "remarque": "les pages HTML sont relues à chaque requête ; le code Python ne change qu'au redémarrage"}
    sd = _systemd(UNITS)
    services = []
    for u in UNITS:
        kv = (sd or {}).get(u)
        if kv is None:
            services.append({"unite": u, "etat": "inconnu", "detail": "systemd illisible depuis ce processus" if sd is None else "unité absente",
                             "commit": None, "methode": None})
            continue
        st, wd = kv.get("ActiveState", "inconnu"), kv.get("WorkingDirectory", "")
        ts = kv.get("ActiveEnterTimestamp", "").lstrip("@")
        item = {"unite": u, "etat": st, "activee": kv.get("UnitFileState", ""), "commit": None, "methode": None,
                "depuis": time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts))) if ts.isdigit() and int(ts) else None}
        if u.endswith(".timer"):
            item["methode"] = "minuterie : chaque déclenchement exécute le code du dépôt à cet instant"
        elif st == "active" and ts.isdigit() and int(ts) and wd and Path(wd).is_dir():
            at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))
            c = _git("log", "-1", f"--before={at}", "--format=%h", "HEAD", root=Path(wd))
            n = _git("rev-list", "--count", f"--since={at}", "HEAD", root=Path(wd))
            item.update(commit=c or None, commits_posterieurs=int(n) if n.isdigit() else None,
                        methode="déduit : dernier commit du dépôt antérieur au démarrage (à vérifier par redémarrage)")
        services.append(item)
    return {"interface": ui, "services": services, "systemd_lisible": sd is not None,
            "source": "processus fygo-ui, systemctl --user show (lecture seule), Git du répertoire de travail de chaque unité"}


# --- 4 : fonctions activées / désactivées ------------------------------------------------------------------------------
FLAGS = (   # (clé de fygo.toml, signification) — jamais une clé sensible (filtrée ci-dessous de toute façon)
    ("brain.mode", "Mode d'orchestration (local-only : aucun appel distant)"),
    ("routing.advisory", "Routage en mode conseil (journalise le choix sans l'appliquer)"),
    ("knowledge.rerank", "Reclassement des passages par le modèle local"),
    ("knowledge.bilingual.enabled", "Requête doublée en anglais (expérimental)"),
    ("creative.enabled", "Génération locale d'images et de vidéos"),
    ("creative.edit.chat", "Édition d'image proposée dans le chat"),
    ("creative.edit.agents", "Édition d'image proposée aux agents"),
    ("missions.claims_blocking", "Un chiffre absent des sources bloque le livrable"),
    ("guardian.allow_unsandboxed_exec", "Exécution hors isolation bwrap"),
    ("chat.identity", "Identité signée d'Open WebUI exigée"),
    ("chat.outils_donnees", "Outils d'analyse de données dans le chat"),
    ("ui.auth", "Authentification de l'interface"),
)
ENV = ("FYGO_PROFILE", "FYGO_ESSAI", "FYGO_CONFIG", "FYGO_ALLOW_UNSANDBOXED_EXEC")
SENSITIVE = re.compile(r"key|secret|token|password|passwd|credential|cle", re.I)
SHORT = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")


def _show(v) -> tuple[bool | None, str]:
    if v is None:
        return None, "absent (valeur par défaut du code)"
    if isinstance(v, bool):
        return v, "activé" if v else "désactivé"
    s = str(v)
    if not SHORT.match(s):
        return None, "valeur non affichée"
    return (s not in ("off", "none", "")), s


def functions(cfg) -> dict:
    flags = []
    for key, sens in FLAGS:
        if SENSITIVE.search(key):
            continue
        on, val = _show(cfg.get(key) if cfg else None)
        flags.append({"cle": key, "valeur": val, "active": on, "sens": sens, "source": "fygo.toml"})
    env = []
    for name in ENV:
        if SENSITIVE.search(name):
            continue
        v = os.environ.get(name)
        shown = None if v is None else (v if name in ("FYGO_PROFILE", "FYGO_ESSAI", "FYGO_ALLOW_UNSANDBOXED_EXEC") and SHORT.match(v) else "défini")
        env.append({"nom": name, "valeur": shown or "non défini", "source": "environnement du processus fygo-ui"})
    return {"reglages": flags, "environnement": env,
            "source": "configuration chargée par cette instance (FYGO_CONFIG ou fygo.toml) ; environnement du seul processus fygo-ui"}


def observatoire_state(cfg) -> dict | None:
    """État réel de l'Observatoire IA (V0.14) : dernière collecte lue dans intel.db (lecture seule), minuteur installé ou non."""
    import sqlite3
    try:
        db = Path(cfg.data_dir) / "intel.db" if cfg else None
    except Exception:  # noqa: BLE001
        db = None
    last = None
    if db and db.exists():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
            try:
                last = con.execute("SELECT started, status FROM obs_collects ORDER BY id DESC LIMIT 1").fetchone()
            finally:
                con.close()
        except sqlite3.Error:
            last = None
    timer = (Path.home() / ".config/systemd/user/fygo-observatoire.timer").exists()
    when = time.strftime("%d/%m/%Y %H:%M", time.localtime(last[0])) if last else None
    return {"nom": "Observatoire IA", "nature": "expérimental",
            "detail": (f"dernière collecte le {when} ({last[1]})" if last else "jamais collecté") + " ; collecte automatique "
                      + ("installée (minuteur fygo-observatoire.timer)" if timer else "non activée : collecte manuelle seulement"),
            "source": "var/intel.db (table obs_collects) et ~/.config/systemd/user"}


# --- 5 : expérimental et simulé ----------------------------------------------------------------------------------------
def experimental(cfg) -> list[dict]:
    out = []
    for name, m in (cfg.models() if cfg else {}).items():
        prov = str((cfg.get(f"endpoints.{m.endpoint}", {}) or {}).get("provider", m.endpoint))
        if prov == "simulated":
            out.append({"nom": name, "nature": "simulé", "detail": f"modèle distant servi par le fournisseur simulé ({m.endpoint}) : réponses « [SIMULATION] », prix fictifs",
                        "source": "fygo.toml [endpoints]"})
    if cfg and cfg.get("knowledge.bilingual.enabled") is not None:
        out.append({"nom": "RAG bilingue", "nature": "expérimental", "detail": "désactivé" if not cfg.get("knowledge.bilingual.enabled") else "activé",
                    "source": "fygo.toml [knowledge.bilingual]"})
    obs = observatoire_state(cfg)
    if obs:
        out.append(obs)
    from .dashboard import features
    for f in features():
        st = f["state"]
        if "simul" in st or "expériment" in st:
            out.append({"nom": f["feature"], "nature": "simulé" if "simul" in st else "expérimental", "detail": st,
                        "source": "docs/V0.2.md (registre historique, voir sa date)", "historique": True})
    return out


# --- mesures : chacune avec sa date et sa source ------------------------------------------------------------------------
def measures(system) -> dict:
    out = {"bench": [], "plan": None, "journal": None}
    store = getattr(system, "store", None)
    if store is not None:
        try:
            for r in store.rows("SELECT ts, model, backend, test, ROUND(value,1) AS value, unit FROM bench WHERE id IN "
                                "(SELECT MAX(id) FROM bench GROUP BY model, backend, test) ORDER BY model, backend, test"):
                out["bench"].append({"modele": r["model"], "backend": r["backend"], "test": r["test"], "valeur": r["value"], "unite": r["unit"],
                                     "date": time.strftime("%Y-%m-%d", time.localtime(r["ts"])), "source": "table bench (var/fygo.db)"})
            r = store.rows("SELECT COUNT(*) AS n, MIN(ts) AS t0, MAX(ts) AS t1, AVG(json_extract(data,'$.tps')) AS tps, "
                           "AVG(json_extract(data,'$.seconds')) AS s FROM events WHERE kind='llm' AND ts > ?", (time.time() - 7 * 86400,))[0]
            if r["n"]:
                out["journal"] = {"appels_7j": r["n"], "debit_moyen": round(r["tps"], 1) if r["tps"] else None,
                                  "duree_moyenne_s": round(r["s"], 2) if r["s"] else None,
                                  "periode": f"{time.strftime('%Y-%m-%d', time.localtime(r['t0']))} → {time.strftime('%Y-%m-%d', time.localtime(r['t1']))}",
                                  "source": "journal (events, kind=llm), 7 derniers jours"}
        except Exception:
            pass
    try:
        from .compute import load_plan
        plan = load_plan(system.cfg) or {}
        if plan.get("measured_at"):
            out["plan"] = {"date": plan["measured_at"], "source": "plan de calcul (fygo autotune)",
                           "modeles": {k: {x: v.get(x) for x in ("backend", "gen_tps", "latency_s")} for k, v in (plan.get("models") or {}).items()},
                           "llama_bin": Path(plan.get("llama_bin") or "").name or None}
    except Exception:
        pass
    return out


# --- architecture : composants et cheminement d'une requête --------------------------------------------------------------
# (id, nom, fonction, fichiers de code, unité, id du registre du portail, dépendances, documents, x, y)
NODES = (
    ("chat", "FYGO Chat", "Interface de conversation (Open WebUI) : la porte d'entrée des questions.", ("scripts/openwebui.sh",),
     "fygo-chat.service", "fygo-chat", ("adaptateur",), ("CHAT.md", "MULTI-UTILISATEURS.md"), 20, 30),
    ("adaptateur", "Adaptateur RAG", "Relie le chat au RAG : recherche, renvois vérifiables, droits par compte.", ("chat/adapter.py",),
     "fygo-chat-adapter.service", "adaptateur-chat", ("knowledge", "brain", "guardian"), ("CHAT.md", "FIABILITE-ASSISTANT.md"), 200, 30),
    ("ui", "Interface et passerelle", "Portail, dashboard, missions, API compatible OpenAI sur 127.0.0.1:8090.", ("fygo/web.py", "fygo/portal.py"),
     "fygo-ui.service", "portail", ("brain", "knowledge", "store", "agents"), ("PORTAIL.md", "V012-PORTAIL.md"), 20, 150),
    ("knowledge", "Bases de connaissances", "RAG : bases cloisonnées, recherche lexicale + sémantique, reclassement, citations.",
     ("fygo/knowledge.py",), None, "bases-rag", ("brain", "store", "guardian"), ("AUDIT-RAG.md", "V011-RAG.md", "RAG-BILINGUE.md"), 380, 30),
    ("brain", "Routeur (Brain)", "Choisit le modèle d'après les mesures ; local d'abord, budgets distants à zéro.",
     ("fygo/brain.py", "fygo/budget.py"), None, "routage", ("llm",), ("ROUTAGE.md", "ROUTAGE-CONSEIL.md", "V011-ROUTAGE.md"), 380, 150),
    ("llm", "Moteur d'inférence", "llama.cpp en mode routeur : charge les modèles à la demande sur 127.0.0.1:8080.",
     ("fygo/llm.py", "fygo/compute.py"), "fygo-llm.service", "serveur-inference", ("gpu",), ("BENCHMARKS.md", "V012-BENCHMARKS.md", "LABO-MODELES.md"), 560, 150),
    ("gpu", "GPU (Vulkan)", "Radeon 8060S intégrée : calcul des modèles, mémoire partagée.", (), None, "modeles-gpu", (),
     ("ROCM-ANALYSE.md", "V012-RESSOURCES.md"), 560, 270),
    ("guardian", "Guardian", "Contrôle chaque action d'outil : droits par rôle, isolation bwrap, journal.", ("fygo/guardian.py",),
     None, None, ("store",), ("SECURITY.md", "SECURITE-ADVERSARIALE.md", "V012-SECURITY.md"), 200, 150),
    ("agents", "Agents et missions", "Planification, rôles, délégation, critique croisée, contrôles indépendants.",
     ("fygo/agents.py", "fygo/webmissions.py"), None, "missions", ("brain", "guardian", "skills", "mcp", "pipelines"),
     ("MISSIONS-V010.md", "V012-MISSIONS.md"), 200, 270),
    ("skills", "Skills", "Compétences réutilisables décrites par un fichier SKILL.md.", ("fygo/skills.py",), None, "skills", ("guardian",),
     ("DECISIONS.md",), 20, 390),
    ("mcp", "MCP", "Client et serveur MCP : outils branchés avec droits par rôle.", ("fygo/mcp_client.py",), None, "mcp-client", ("guardian",),
     ("SECURITY.md",), 200, 390),
    ("pipelines", "Pipelines", "Chaînes réutilisables : préparation, recherche, réponse, contrôle.", ("fygo/pipeline.py",), None, "pipelines",
     ("skills", "knowledge"), ("DECISIONS.md",), 380, 390),
    ("store", "Journal et mémoire", "Base SQLite locale : événements, missions, mesures, mémoire.", ("fygo/store.py", "fygo/memory.py"),
     None, "memoire", (), ("DONNEES.md", "ROLLBACK.md"), 20, 270),
    ("veille", "Veille et optimisation", "Collecte, classement, recommandations et bancs de mesure.", ("fygo/intel",),
     "fygo-intel-collect.timer", None, ("brain", "store"), ("V012-VEILLE.md", "INTELLIGENCE.md"), 380, 270),
    ("creative", "Création d'images", "Génération locale (stable-diffusion.cpp) après confirmation.", ("fygo/creative.py",), None, None,
     ("gpu", "guardian"), ("CREATIVE.md", "CREATIVE-EDITION.md"), 560, 390),
)
# cheminement d'une question posée dans FYGO Chat (chaque étape relie deux composants déclarés ci-dessus)
FLOW = (("chat", "adaptateur", "la question part vers l'adaptateur"), ("adaptateur", "guardian", "droits du compte vérifiés"),
        ("adaptateur", "knowledge", "recherche hybride dans les bases autorisées"), ("knowledge", "brain", "passages reclassés"),
        ("brain", "llm", "modèle choisi d'après les mesures"), ("llm", "gpu", "génération sur la carte graphique"),
        ("adaptateur", "chat", "réponse et renvois vers les passages sources"))
FLAG_OF = {"creative": "creative.enabled", "knowledge": "knowledge.rerank"}


def _doc_entries(names: tuple[str, ...]) -> list[dict]:
    return [{"nom": n, "chemin": f"docs/{n}"} for n in names if (DOCS / n).is_file()]


def architecture(system, units: dict | None) -> dict:
    cfg = getattr(system, "cfg", None)
    mes = measures(system) if system is not None else {"bench": [], "plan": None, "journal": None}
    nodes = []
    for nid, nom, fonction, files, unit, sid, deps, docs, x, y in NODES:
        present = [f for f in files if (ROOT / f).exists()]
        if unit and units is not None and unit in units:
            st = units[unit].get("etat", "inconnu")
            etat = {"active": "actif", "inactive": "arrêté", "failed": "en échec"}.get(st, "inconnu")
            detail = f"{unit} : {st}"
        elif unit:
            etat, detail = "inconnu", f"{unit} : systemd illisible depuis ce processus"
        else:
            etat = "code présent" if present and len(present) == len(files) else "code absent" if files else "matériel"
            detail = "module chargé à la demande par les services (pas de processus propre)" if files else "ressource matérielle"
        flag = FLAG_OF.get(nid)
        if flag and cfg is not None:
            on = cfg.get(flag)
            detail += f" ; réglage {flag} = {on if on is not None else 'absent'}"
            if on is False and nid == "creative":
                etat = "désactivé"
        m = []
        if nid in ("llm", "gpu"):
            m += [{"libelle": f"{b['modele']} · {b['backend']} · {b['test']}", "valeur": b["valeur"], "unite": b["unite"], "date": b["date"],
                   "source": b["source"]} for b in mes["bench"]][:12]
        if nid in ("llm", "brain") and mes["plan"]:
            for k, v in mes["plan"]["modeles"].items():
                if v.get("gen_tps"):
                    m.append({"libelle": f"{k} · génération ({v.get('backend')})", "valeur": v["gen_tps"], "unite": "jetons/s",
                              "date": mes["plan"]["date"][:10], "source": mes["plan"]["source"]})
        if nid == "brain" and mes["journal"]:
            j = mes["journal"]
            m.append({"libelle": "appels de modèle, 7 jours", "valeur": j["appels_7j"], "unite": "appels", "date": j["periode"], "source": j["source"]})
            if j["debit_moyen"]:
                m.append({"libelle": "débit moyen observé", "valeur": j["debit_moyen"], "unite": "jetons/s", "date": j["periode"], "source": j["source"]})
        version = None
        if nid == "llm" and mes["plan"] and mes["plan"].get("llama_bin"):
            version = {"valeur": mes["plan"]["llama_bin"], "source": "nom du dossier du binaire (plan de calcul)"}
        elif files and present and all(f.startswith(("fygo/", "chat/")) for f in files):
            c = _git("log", "-1", "--format=%h %cs", "--", *present)
            version = {"valeur": f"code FYGO, dernière modification {c}" if c else "code FYGO", "source": "Git (dernier commit touchant ces fichiers)"}
        nodes.append({"id": nid, "nom": nom, "fonction": fonction, "fichiers": present, "unite": unit, "service": sid,
                      "dependances": list(deps), "docs": _doc_entries(docs), "etat": etat, "etat_detail": detail,
                      "version": version, "mesures": m, "mesure_statut": "mesuré" if m else "non mesuré (aucune mesure enregistrée par FYGO pour ce composant)",
                      "x": x, "y": y})
    return {"noeuds": nodes, "flux": [{"de": a, "vers": b, "etape": t} for a, b, t in FLOW]}


# --- constats d'audit calculés (incohérences visibles sans lire le code) --------------------------------------------------
def findings(pub: dict, main: dict) -> list[dict]:
    out = []
    dev = main.get("developpement_declare")
    # versions réellement livrées : un document V0NN-* autre que l'énoncé de mission ou un protocole préparatoire
    versions_docs = sorted({int(m.group(1)) for p in DOCS.glob("V0*-*.md")
                            if (m := re.match(r"V0(\d{2})-(?!MISSION|PALIER|PROTOCOLE)", p.name))})
    ch = (DOCS / "CHANGELOG.md").read_text() if (DOCS / "CHANGELOG.md").exists() else ""
    ch_versions = re.findall(r"^## 0\.(\d+)", ch, re.M)
    last_ch = max((int(v) for v in ch_versions), default=None)
    if versions_docs and dev:
        try:
            d = int(dev.split(".")[1])
        except (IndexError, ValueError):
            d = None
        if d is not None and max(versions_docs) > d:
            out.append({"niveau": "incohérence", "texte": f"Version en développement déclarée : {dev} ; des documents de versions plus récentes existent "
                        f"(V0.{max(versions_docs)}). Le numéro de fygo/__init__.py n'a pas suivi.", "source": "fygo/__init__.py, docs/V0NN-*.md"})
    if last_ch is not None and versions_docs and max(versions_docs) > last_ch:
        manq = [f"0.{v}" for v in versions_docs if v > last_ch]
        out.append({"niveau": "périmé", "texte": f"Le journal des versions s'arrête à 0.{last_ch} ; aucune section pour {', '.join(manq)}.",
                    "source": "docs/CHANGELOG.md"})
    if pub.get("etiquette") and main.get("commits_non_publies"):
        out.append({"niveau": "info", "texte": f"{main['commits_non_publies']} commits sur {main['ref']} depuis la version publiée {pub['version']} "
                    f"({pub['etiquette']}, {pub.get('date')}) : le code en service n'est pas une version publiée.", "source": "Git"})
    if pub.get("candidates"):
        out.append({"niveau": "info", "texte": "Étiquettes candidates sans publication : " + ", ".join(c["etiquette"] for c in pub["candidates"]) + ".",
                    "source": "Git (étiquettes *-rc*)"})
    v02 = (DOCS / "V0.2.md").read_text()[:600] if (DOCS / "V0.2.md").exists() else ""
    m = re.search(r"jusqu'à la (V[\d.]+)", v02)
    if m:
        out.append({"niveau": "périmé", "texte": f"Le tableau « état des fonctions » vient de docs/V0.2.md, tenu jusqu'à la {m.group(1)} seulement ; "
                    "il est présenté comme historique, l'état actuel vient des sondes du portail.", "source": "docs/V0.2.md"})
    return out


_cache: dict = {"t": 0.0, "data": None}


def payload(system=None, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    if _cache["data"] and now - _cache["t"] < CACHE_S:
        return _cache["data"]
    cfg = getattr(system, "cfg", None)
    pub, mb, dep = published(), main_branch(), deployed()
    units = {s["unite"]: s for s in dep["services"]} if dep["systemd_lisible"] else None
    data = {"genere": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "cache_s": CACHE_S,
            "niveaux": {"publiee": pub, "main": mb, "deploye": dep, "fonctions": functions(cfg), "experimental": experimental(cfg)},
            "architecture": architecture(system, units), "constats": findings(pub, mb), "preuves": proofs()}
    _cache.update(t=now, data=data)
    return data


PROOF_RE = re.compile(r"^(RAPPORT|AUDIT|BENCHMARKS|V0\d{2}-BENCHMARKS|V0\d{2}-DEPLOYMENT|V0\d{2}-SECURITY|RAPPORT-VALIDATION|PROTOCOLE|NIGHT_REPORT|CORRECTIONS|FIABILITE)")


def proofs() -> list[dict]:
    """Rapports, audits et bancs (docs/) avec la date de leur dernière modification dans Git."""
    dates = {}
    cur = None
    for l in _git("log", "--format=@%cs", "--name-only", "--", "docs/").splitlines():
        if l.startswith("@"):
            cur = l[1:]
        elif l.startswith("docs/") and l not in dates:
            dates[l] = cur
    return sorted(({"nom": p.name, "chemin": f"docs/{p.name}", "date": dates.get(f"docs/{p.name}")}
                   for p in DOCS.glob("*.md") if PROOF_RE.match(p.name)), key=lambda d: d["date"] or "", reverse=True)
