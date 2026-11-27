"""Registre d'idempotence des outils de mission (V0.10, chantier 4).

Une reprise de mission ne rejoue jamais sans contrôle une action qui a pu produire un effet. Ce registre dit, outil par
outil, si le rejouer est sans conséquence (« idempotent » : lecture locale) ou non (« non_idempotent » : écriture,
exécution, génération, mémoire) ; les appels qui sortent de la machine sont classés « externe » et traités comme non
idempotents (on ne sait pas ce que l'autre côté fait d'une seconde requête).

Règle de prudence : un outil absent du registre (nouvel outil, outil MCP) est non idempotent. Le test
tests/test_missions_v010.py vérifie que chaque outil de `guardian.TOOLS` est classé, et que le registre est au moins aussi
strict que l'ancienne règle par risque (`SIDE_EFFECT_RISKS`).
"""
from __future__ import annotations

import hashlib
import json

IDEMPOTENT, NON_IDEMPOTENT, EXTERNE = "idempotent", "non_idempotent", "externe"

REGISTRY: dict[str, tuple[str, str]] = {
    # lectures locales : rejouer ne change rien
    "fs_list": (IDEMPOTENT, "lecture d'un dossier de l'espace de travail"),
    "fs_read": (IDEMPOTENT, "lecture d'un fichier de l'espace de travail"),
    "fs_grep": (IDEMPOTENT, "recherche dans les fichiers de l'espace de travail"),
    "git_read": (IDEMPOTENT, "lecture seule d'un dépôt Git autorisé (V0.23 ; aucun effet, sans réseau)"),
    "kb_search": (IDEMPOTENT, "recherche dans les bases documentaires (lecture)"),
    "kb_research": (IDEMPOTENT, "recherche documentaire en plusieurs étapes (lecture, V0.11)"),
    "memory_search": (IDEMPOTENT, "recherche dans la mémoire (lecture)"),
    # effets locaux : rejouer peut doubler ou altérer
    "fs_write": (NON_IDEMPOTENT, "écrit un fichier : en ajout (append), rejouer double le contenu ; sinon écrase une version plus récente"),
    "fs_edit": (NON_IDEMPOTENT, "remplace un passage : rejoué, il échoue ou modifie un texte déjà corrigé"),
    "py_run": (NON_IDEMPOTENT, "exécute du code : effets quelconques dans l'espace de travail"),
    "tests_run": (NON_IDEMPOTENT, "exécute la suite de tests du dépôt : peut écrire des fichiers"),
    "media_generate": (NON_IDEMPOTENT, "écrit une image et mobilise le GPU"),
    "media_edit": (NON_IDEMPOTENT, "crée une nouvelle version d'une image (v1, v2…) et mobilise le GPU"),
    "memory_save": (NON_IDEMPOTENT, "ajoute une connaissance : rejouer crée un doublon"),
    # sorties de la machine
    "web_search": (EXTERNE, "requête envoyée à un moteur de recherche externe"),
    "web_fetch": (EXTERNE, "requête HTTPS vers un site externe"),
}
DEFAULT_UNKNOWN = (NON_IDEMPOTENT, "outil inconnu du registre : traité comme non idempotent (prudence)")
DEFAULT_MCP = (EXTERNE, "outil MCP externe : effet inconnu, traité comme non idempotent")


def classify(tool: str) -> dict:
    """Classe et raison d'un outil : {"outil", "classe", "idempotent", "raison"}."""
    if tool in REGISTRY:
        cls, why = REGISTRY[tool]
    elif str(tool).startswith("mcp__"):
        cls, why = DEFAULT_MCP
    else:
        cls, why = DEFAULT_UNKNOWN
    return {"outil": tool, "classe": cls, "idempotent": cls == IDEMPOTENT, "raison": why}


def guarded(tool: str) -> bool:
    """Vrai si une reprise ne doit jamais rejouer cet outil sans contrôle (journal d'intention avant exécution)."""
    return not classify(tool)["idempotent"]


def fingerprint(tool: str, args: dict) -> str:
    """Empreinte d'un appel (outil + arguments complets, ordre des clés neutralisé) : reconnaît, à la reprise, une action
    identique déjà réalisée avant l'interruption, même si le journal ne garde que des arguments tronqués."""
    raw = json.dumps({"t": tool, "a": args}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def table() -> list[dict]:
    """Registre complet, pour la documentation et la console."""
    return [classify(t) for t in sorted(REGISTRY)]
