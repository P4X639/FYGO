"""Portail V0.12 (docs/V012-PORTAIL.md) : sections d'usage, état public à cinq valeurs et chiffres lus sur le système.

- Chaque section regroupe des services DU REGISTRE (fygo/services.toml) : aucune carte, aucune adresse n'est écrite ici.
  Un identifiant absent du registre est signalé (« absent du registre »), jamais remplacé par une carte inventée.
- L'état public d'un service est l'une de cinq valeurs — opérationnel, expérimental, désactivé, indisponible, prévu —
  dérivée de l'état VÉRIFIÉ par le portail (portal.probe) : rien n'est « opérationnel » sans vérification réelle.
- Les chiffres (bases, documents, modèles, skills, outils MCP, pipelines…) sont lus à chaque calcul du portail sur la
  base, la configuration, le code ou les fichiers de l'instance. Un chiffre illisible est rendu « non lu » avec la raison :
  jamais une valeur par défaut. Lecture seule : aucune écriture, aucun appel au modèle, aucune sonde GPU (les compteurs de
  mémoire du pilote sont lus dans /sys).
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from .version import ROOT

ETATS_PUBLICS = {"operationnel": "Opérationnel", "experimental": "Expérimental", "desactive": "Désactivé",
                 "indisponible": "Indisponible", "prevu": "Prévu"}

# Ordre d'affichage = ordre de la mission V0.12. Le premier service d'une section en est le service principal.
SECTIONS = [
    {"id": "vue-generale", "titre": "Vue générale de la plateforme",
     "resume": "État d'ensemble mesuré : services, ressources, alertes, journal.",
     "services": ["tableau-de-bord", "surveillance", "supervision-missions", "journal"], "chiffres": ["services", "version", "developpement"]},
    {"id": "chat", "titre": "Accès au chat",
     "resume": "Conversation avec FYGO (Open WebUI), réponses sourcées par les bases documentaires, recherche web locale.",
     "services": ["fygo-chat", "adaptateur-chat", "recherche-web", "question-cli"], "chiffres": ["chat_outils"]},
    {"id": "missions", "titre": "Missions et historique",
     "resume": "Missions autonomes multi-agents : suivi, reprise, historique.",
     "services": ["console-missions", "missions", "missions-reprise", "suspension-chat", "agents", "deliberation"],
     "chiffres": ["missions_total", "missions_en_cours", "missions_terminees", "missions_echec", "roles"]},
    {"id": "documents", "titre": "Documents et bases RAG",
     "resume": "Bases documentaires cloisonnées, import en deux temps, recherche hybride avec renvois.",
     "services": ["documents-web", "bases-rag", "import-documentaire", "ingestion", "espace-documentaire", "memoire", "rag-bilingue"],
     "chiffres": ["kb_bases", "kb_documents", "kb_fragments", "memoires"]},
    {"id": "modeles", "titre": "Modèles et GPU",
     "resume": "Serveur d'inférence local, routage des modèles, mesures du laboratoire, ressources.",
     "services": ["modeles-gpu", "serveur-inference", "passerelle-llm", "labo-modeles", "routage", "routage-conseil",
                  "plan-ressources", "adaptateurs-lora", "budgets"],
     "chiffres": ["modeles_declares", "modeles_locaux", "vram", "adaptateurs"]},
    {"id": "images", "titre": "Génération et édition d'images",
     "resume": "FYGO Creative : génération, édition, vidéo courte, en local et isolé.",
     "services": ["creative", "creative-edition", "creative-edition-chat", "video-courte"],
     "chiffres": ["creative_active", "creative_modeles", "creative_prets", "creative_generations"]},
    {"id": "donnees", "titre": "Analyse de données",
     "resume": "FYGO Data : analyse traçable de CSV et XLSX, graphiques, documents produits.",
     "services": ["analyse-donnees", "analyse-donnees-chat", "documents-produits"],
     "chiffres": ["donnees_operations", "donnees_graphiques", "donnees_agregats"]},
    {"id": "outils", "titre": "Outils et MCP",
     "resume": "Serveurs MCP externes (épinglés, isolés), serveur MCP de FYGO, catalogue de skills.",
     "services": ["mcp-client", "mcp-serveur", "skills"],
     "chiffres": ["mcp_serveurs", "mcp_serveurs_actifs", "mcp_outils", "mcp_outils_autorises", "skills", "skills_utilisables"]},
    {"id": "pipelines", "titre": "Pipelines",
     "resume": "Pré et post-traitements réutilisables par skills ; expérimentation contrôlée.",
     "services": ["pipelines", "evolution"], "chiffres": ["pipelines", "pipelines_executions", "experiences"]},
    {"id": "veille", "titre": "Veille technologique",
     "resume": "Collecte quotidienne, innovations, recommandations d'optimisation.",
     "services": ["veille", "observatoire", "innovations", "optimisation", "veille-versions"],
     "chiffres": ["veille_elements", "veille_collectes", "veille_recos"]},
    {"id": "benchmarks", "titre": "Benchmarks",
     "resume": "Bancs reproductibles et évaluations enregistrées.",
     "services": ["bancs", "labo-modeles", "inventaire"], "chiffres": ["bancs_veille", "mesures_banc", "modeles_evalues"]},
    {"id": "securite", "titre": "Sécurité et diagnostics",
     "resume": "Droits (Guardian), sauvegardes, identité, diagnostic, essais isolés.",
     "services": ["diagnostic", "sauvegardes", "identite-web", "identite-comptes", "configuration", "essais-isoles"],
     "chiffres": ["roles", "refus_guardian_7j", "sauvegardes", "derniere_sauvegarde"]},
    {"id": "documentation", "titre": "Documentation",
     "resume": "Guide, documents consultables, recherche dans la documentation.",
     "services": ["documentation"], "chiffres": ["docs_md", "docs_indexes"]},
    {"id": "a-propos", "titre": "À propos de FYGO",
     "resume": "Identité, histoire, architecture, principes et limites du projet.",
     "services": ["a-propos"], "chiffres": ["version", "developpement", "commit"]},
    {"id": "feuille-de-route", "titre": "Feuille de route",
     "resume": "Jalons et travaux, lus dans docs/ROADMAP.md.",
     "services": ["feuille-de-route"], "chiffres": ["jalons", "roadmap_faits", "roadmap_a_faire"]},
]


def public_state(s: dict) -> tuple[str, str]:
    """(état public, raison) d'un service déjà sondé. « opérationnel » et « expérimental » exigent une vérification réelle :
    page ou adresse qui répond, unité active, ou code présent pour une commande / un outil / un fichier."""
    e, detail = s.get("etat"), s.get("detail") or ""
    code = (s.get("code") or {}).get("etat")
    if e == "prevu" or s.get("maturite") == "prevu":
        return "prevu", "pas encore disponible"
    if e == "desactive":
        return "desactive", detail
    if e == "arrete":
        if s.get("unite_activee") in ("disabled", "masked"):
            return "desactive", f"arrêté volontairement : unité désactivée ({detail})"
        return "indisponible", f"arrêté ({detail})"
    if e == "actif" or (e == "sans-interface" and code == "present"):
        why = detail if e == "actif" else f"{detail} ; code vérifié, exécution non testée par le portail"
        return ("operationnel" if s.get("maturite") == "production" else "experimental"), why
    if e in ("non-verifie", "inconnu", "sans-interface"):
        return "indisponible", "état non vérifiable" + (f" ({detail})" if detail else "")
    return "indisponible", detail or "indisponible"


# --- chiffres -----------------------------------------------------------------------------------------------------------

class _Ctx:
    def __init__(self, system, services):
        self.system, self.services = system, services
        self.cfg = getattr(system, "cfg", None)
        self.store = getattr(system, "store", None)

    def n(self, sql: str, args: tuple = ()) -> int:
        return int(self.store.rows(sql, args)[0]["n"])

    def intel(self, sql: str) -> int:
        """Base de la veille (var/intel.db) ouverte en LECTURE SEULE : rien n'est créé si elle n'existe pas."""
        p = Path(self.cfg.data_dir) / "intel.db"
        if not p.is_file():
            raise FileNotFoundError("base de veille absente")
        db = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
        try:
            return int(db.execute(sql).fetchone()[0])
        finally:
            db.close()


def _vram(_c) -> str:
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            tot = int((card / "device" / "mem_info_vram_total").read_text())
            used = int((card / "device" / "mem_info_vram_used").read_text())
            return f"{used / 2**30:.1f} / {tot / 2**30:.1f} Gio"
        except (OSError, ValueError):
            continue
    raise FileNotFoundError("compteurs du pilote illisibles")


def _backups(c, last: bool = False):
    d = c.cfg.path("backups", "~/backups")
    files = sorted((f for f in Path(d).glob("fygo-*.db") if f.is_file()), key=lambda f: f.stat().st_mtime)
    if not last:
        return len(files)
    if not files:
        return "aucune"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(files[-1].stat().st_mtime))


def _roadmap(kind: str):
    from .dashboard import roadmap
    rm = roadmap()
    if kind == "jalons":
        return len(rm)
    return sum(1 for m in rm for i in m["items"] if i["status"] == kind)


def _mcp(c, what: str) -> int:
    if what == "serveurs":
        return len(c.system.mcp.servers())
    if what == "actifs":
        return sum(1 for s in c.system.mcp.servers().values() if s.get("enabled", True))
    cat = c.system.mcp.catalog()
    tools = [t for s in cat for t in s["tools"]]
    return len(tools) if what == "outils" else sum(1 for t in tools if t["status"] == "autorisé")


def _version(key: str):
    from .version import info
    return info().get(key)


def _data(name: str) -> int:
    from . import dataset
    return len(getattr(dataset, name))


# clé → (libellé, source lisible, fonction(contexte), besoin du système)
FIGURES = {
    "services": ("services déclarés au registre", "fygo/services.toml", lambda c: len(c.services), False),
    "version": ("version publiée", "étiquette Git vX.Y.Z (fygo/version.py)", lambda c: _version("stable"), False),
    "production": ("version en production", "étiquette vNNN-rcN du commit en service (fygo/version.py)", lambda c: _version("production"), False),
    "developpement": ("version candidate non fusionnée", "étiquettes vNNN-rcN (fygo/version.py)", lambda c: _version("development"), False),
    "commit": ("révision", "Git", lambda c: _version("commit"), False),
    "chat_outils": ("outils du chat déclarés", "chat/tools.py",
                    lambda c: len(set(re.findall(r'Tool\("([a-z_]+)"', (ROOT / "chat" / "tools.py").read_text()))), False),
    "missions_total": ("missions enregistrées", "base : missions", lambda c: c.n("SELECT COUNT(*) AS n FROM missions"), True),
    "missions_en_cours": ("en cours ou en attente", "base : missions",
                          lambda c: c.n("SELECT COUNT(*) AS n FROM missions WHERE status IN ('running','pending','suspended')"), True),
    "missions_terminees": ("terminées", "base : missions", lambda c: c.n("SELECT COUNT(*) AS n FROM missions WHERE status='done'"), True),
    "missions_echec": ("échouées, annulées ou à relire", "base : missions",
                       lambda c: c.n("SELECT COUNT(*) AS n FROM missions WHERE status IN ('failed','cancelled','needs_review')"), True),
    "roles": ("rôles d'agents (Guardian)", "fygo.toml [guardian.roles]", lambda c: len(c.cfg.get("guardian.roles", {}) or {}), True),
    "kb_bases": ("bases documentaires", "base : kb", lambda c: len(c.system.knowledge.names()), True),
    "kb_documents": ("documents indexés", "base : kb_docs", lambda c: c.n("SELECT COUNT(*) AS n FROM kb_docs"), True),
    "kb_fragments": ("fragments indexés", "base : kb_chunks", lambda c: c.n("SELECT COUNT(*) AS n FROM kb_chunks"), True),
    "memoires": ("souvenirs en mémoire", "base : memories", lambda c: c.n("SELECT COUNT(*) AS n FROM memories"), True),
    "modeles_declares": ("modèles déclarés", "fygo.toml [models]", lambda c: len(c.cfg.models()), True),
    "modeles_locaux": ("modèles locaux présents", "fichiers de ~/models admis par le profil",
                       lambda c: len(__import__("fygo.compute", fromlist=["x"]).local_models(c.cfg)), True),
    "vram": ("mémoire GPU dédiée (occupée / totale)", "/sys/class/drm (compteurs du pilote)", _vram, False),
    "adaptateurs": ("adaptateurs LoRA enregistrés", "base : adapters", lambda c: len(c.system.adapters.list()), True),
    "creative_active": ("module activé", "fygo.toml [creative] enabled", lambda c: "oui" if c.system.creative.enabled() else "non", True),
    "creative_modeles": ("modèles d'image déclarés", "fygo.toml [creative.models]", lambda c: len(c.system.creative.models()), True),
    "creative_prets": ("modèles prêts (fichiers et moteur présents)", "fichiers vérifiés",
                       lambda c: sum(1 for m in c.system.creative.models().values() if m["ready"]), True),
    "creative_generations": ("générations enregistrées", "journal : media_generated",
                             lambda c: c.n("SELECT COUNT(*) AS n FROM events WHERE kind='media_generated'"), True),
    "donnees_operations": ("types d'opérations", "fygo/dataset.py", lambda c: _data("OP_TYPES"), False),
    "donnees_graphiques": ("types de graphiques", "fygo/dataset.py", lambda c: _data("CHARTS"), False),
    "donnees_agregats": ("agrégats", "fygo/dataset.py", lambda c: _data("AGGS"), False),
    "mcp_serveurs": ("serveurs MCP déclarés", "fygo.toml [mcp.servers]", lambda c: _mcp(c, "serveurs"), True),
    "mcp_serveurs_actifs": ("serveurs MCP activés", "fygo.toml [mcp.servers]", lambda c: _mcp(c, "actifs"), True),
    "mcp_outils": ("outils MCP découverts", "base : mcp_tools", lambda c: _mcp(c, "outils"), True),
    "mcp_outils_autorises": ("outils MCP autorisés", "épinglage et contrôle des descriptions", lambda c: _mcp(c, "autorises"), True),
    "skills": ("skills au catalogue", "skills/*/SKILL.md", lambda c: len(c.system.skills.catalog()), True),
    "skills_utilisables": ("skills utilisables", "activés et sans erreur", lambda c: sum(1 for s in c.system.skills.catalog() if s["usable"]), True),
    "pipelines": ("pipelines déclarés", "pipelines/", lambda c: len(c.system.pipelines.catalog()), True),
    "pipelines_executions": ("exécutions enregistrées", "journal : pipeline_run",
                             lambda c: c.n("SELECT COUNT(*) AS n FROM events WHERE kind='pipeline_run'"), True),
    "experiences": ("expériences Evolution", "base : experiments", lambda c: c.n("SELECT COUNT(*) AS n FROM experiments"), True),
    "veille_elements": ("éléments de veille", "var/intel.db : items", lambda c: c.intel("SELECT COUNT(*) FROM items"), True),
    "veille_collectes": ("collectes", "var/intel.db : runs", lambda c: c.intel("SELECT COUNT(*) FROM runs"), True),
    "veille_recos": ("recommandations", "var/intel.db : recos", lambda c: c.intel("SELECT COUNT(*) FROM recos"), True),
    "bancs_veille": ("bancs exécutés", "var/intel.db : benches", lambda c: c.intel("SELECT COUNT(*) FROM benches"), True),
    "mesures_banc": ("mesures de banc", "base : bench", lambda c: c.n("SELECT COUNT(*) AS n FROM bench"), True),
    "modeles_evalues": ("modèles évalués", "base : model_scores", lambda c: c.n("SELECT COUNT(DISTINCT model) AS n FROM model_scores"), True),
    "refus_guardian_7j": ("refus de Guardian (7 jours)", "journal : outils refusés",
                          lambda c: c.n("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.verdict')='denied' "
                                        "AND ts > ?", (time.time() - 7 * 86400,)), True),
    "sauvegardes": ("sauvegardes conservées", "dossier des sauvegardes (fygo-*.db)", lambda c: _backups(c), True),
    "derniere_sauvegarde": ("dernière sauvegarde", "date du fichier le plus récent", lambda c: _backups(c, last=True), True),
    "docs_md": ("documents du projet", "docs/*.md", lambda c: len(list((ROOT / "docs").glob("*.md"))), False),
    "docs_indexes": ("documents consultables", "base fygo-docs", lambda c: len(c.system.knowledge.documents("fygo-docs")), True),
    "jalons": ("jalons", "docs/ROADMAP.md", lambda c: _roadmap("jalons"), False),
    "roadmap_faits": ("travaux faits", "docs/ROADMAP.md (✅)", lambda c: _roadmap("fait"), False),
    "roadmap_a_faire": ("travaux à faire", "docs/ROADMAP.md (⏳)", lambda c: _roadmap("à faire"), False),
}


def figure(key: str, ctx: _Ctx) -> dict:
    label, source, fn, needs = FIGURES[key]
    out = {"cle": key, "libelle": label, "source": source, "valeur": None}
    if needs and ctx.system is None:
        return out | {"erreur": "non lu (système non fourni)"}
    try:
        v = fn(ctx)
        out["valeur"] = v if isinstance(v, (int, str)) else str(v)
    except Exception as e:                                       # jamais de valeur par défaut : la raison est affichée
        out["erreur"] = f"non lu : {str(e)[:80] or type(e).__name__}"
    return out


def build(services: list[dict], system=None) -> list[dict]:
    """Sections du portail à partir des services déjà sondés (payload) et du système réel."""
    by = {s["id"]: s for s in services}
    ctx, cache = _Ctx(system, services), {}
    out = []
    for sec in SECTIONS:
        items = []
        for sid in sec["services"]:
            s = by.get(sid)
            if s is None:
                items.append({"id": sid, "nom": sid, "etat_public": "indisponible", "raison": "absent du registre", "absent": True})
                continue
            items.append({"id": sid, "nom": s["nom"], "etat_public": s["etat_public"], "raison": s["etat_public_raison"],
                          "url": s.get("url") if s["etat"] == "actif" and s.get("vue") != "api" else None,
                          "commande": s.get("commande") if s["etat_public"] in ("operationnel", "experimental") and not s.get("url") else None})
        compte = {k: sum(1 for i in items if i["etat_public"] == k) for k in ETATS_PUBLICS}
        lien = next((i for i in items if i.get("url")), None)
        for k in sec["chiffres"]:
            if k not in cache:
                cache[k] = figure(k, ctx)
        out.append({"id": sec["id"], "titre": sec["titre"], "resume": sec["resume"], "etat": items[0]["etat_public"],
                    "principal": items[0]["nom"], "compte": {k: v for k, v in compte.items() if v}, "services": items,
                    "lien": {"url": lien["url"], "nom": lien["nom"]} if lien else None,
                    "chiffres": [cache[k] for k in sec["chiffres"]]})
    return out
