"""M1-C (M1-R1, M1-R2) — profil versionné du parcours de l'assistant en production, sans secret.

Avant M1-C, le comportement de production n'était défini que par les variables d'environnement des drop-ins systemd
(hors dépôt). Le profil « rc5 » ci-dessous en est la copie versionnée, relevée le 27/11/2026 sur les unités
`fygo-chat-adapter` (10-palier5-rc5.conf, 20-documents.conf, 30-web.conf), puis complétée à l'activation de V0.28
(28/11/2026 : 40-modeles.conf, sélecteur simplifié). Il sert à trois choses :
- les tests du parcours de production (`tests/production.py`) chargent exactement ce profil ;
- `ecarts()` compare le profil à l'environnement réel d'une unité (dérive signalée, jamais corrigée en silence) ;
- `appliquer()` complète l'environnement d'un processus d'essai (les variables déjà posées gardent la priorité).
Aucune valeur secrète : seulement des interrupteurs de comportement.
"""
from __future__ import annotations

import os
import re
import subprocess

PROFILS: dict[str, dict[str, str]] = {
    "rc5": {
        "FYGO_CHAT_EXPERIMENTAL": "1", "FYGO_CITE_LABELS": "1", "FYGO_CHAT_FINAL_RETRY": "1", "FYGO_CHAT_FAST_REVISE": "1",
        "FYGO_CHAT_BASE_HINT": "1", "FYGO_CHAT_RECHECK_V2": "1", "FYGO_CHAT_FAST_CONCLUDE": "1", "FYGO_CHAT_DEADLINE": "1",
        "FYGO_CHAT_DOCS": "1", "FYGO_CHAT_WEB": "1",
        "FYGO_CHAT_MODELES": "simple",   # V0.28, 40-modeles.conf : liste des modèles seulement, sans effet sur le parcours
    },
}
PRODUCTION = "rc5"
UNITE = "fygo-chat-adapter"
# variables de comportement suivies : toute variable de ce motif présente dans l'unité doit figurer dans le profil
SUIVIES = re.compile(r"^FYGO_(CHAT_[A-Z0-9_]+|CITE_LABELS)$")


def profil(nom: str = PRODUCTION) -> dict[str, str]:
    if nom not in PROFILS:
        raise KeyError(f"profil inconnu : {nom} (connus : {', '.join(PROFILS)})")
    return dict(PROFILS[nom])


def appliquer(nom: str = PRODUCTION, env=None) -> dict[str, str]:
    env = os.environ if env is None else env
    for k, v in profil(nom).items():
        env.setdefault(k, v)
    return env


def environnement_unite(unite: str = UNITE) -> dict[str, str]:
    """Variables `Environment=` de l'unité systemd utilisateur (lecture seule)."""
    out = subprocess.run(["systemctl", "--user", "show", "-p", "Environment", "--value", unite],
                         capture_output=True, text=True, timeout=10).stdout
    return dict(x.split("=", 1) for x in out.split() if "=" in x)


def ecarts(env: dict[str, str], nom: str = PRODUCTION) -> list[str]:
    """Différences entre un environnement réel et le profil : manquante, valeur différente, variable hors profil."""
    p, out = profil(nom), []
    for k, v in sorted(p.items()):
        if k not in env:
            out.append(f"{k} absente de l'environnement (profil : {v})")
        elif env[k] != v:
            out.append(f"{k}={env[k]} (profil : {v})")
    for k in sorted(env):
        if SUIVIES.match(k) and k not in p:
            out.append(f"{k}={env[k]} hors profil")
    return out
