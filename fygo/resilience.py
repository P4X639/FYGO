"""V0.23 (chantier D) — résilience des appels de modèle : erreurs passagères, attente bornée, réaffectation locale.

Règles :
- une erreur est PASSAGÈRE si un nouvel essai identique peut réussir : HTTP 429 (quota), 502, 503, 504, connexion refusée,
  coupée ou expirée. Une erreur 4xx autre, un contexte trop long ou un appel d'outil illisible ne le sont pas ;
- l'attente suit l'en-tête Retry-After du serveur quand il existe, sinon un recul exponentiel ; elle est toujours plafonnée ;
- la réaffectation ne choisit qu'un modèle LOCAL de même capacité (Brain.available exclut les modèles distants) : la bascule
  n'envoie jamais rien hors de la machine et ne change aucun droit (les outils de l'agent restent ceux de son rôle) ;
- la conversation est conservée telle quelle : les appels d'outil déjà exécutés ne sont pas rejoués.
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import re

_TRANSIENT = re.compile(r"HTTP (?:429|502|503|504)\b|URLError|ConnectionRefused|ConnectionReset|ConnectionAborted|"
                        r"RemoteDisconnected|BrokenPipe|IncompleteRead|TimeoutError|timed out|Connection refused|"
                        r"Connection reset|Remote end closed", re.I)
_RA = re.compile(r"retry-after=(\d{1,6}(?:\.\d+)?)")


def transient(err) -> bool:
    """Vrai si un nouvel essai identique peut réussir (quota, surcharge, coupure réseau)."""
    return bool(_TRANSIENT.search(str(err)))


def quota(err) -> bool:
    return "HTTP 429" in str(err)


def retry_after(err) -> float | None:
    m = _RA.search(str(err))
    return float(m.group(1)) if m else None


def backoff(n: int, base: float = 2.0, cap: float = 30.0, err=None) -> float:
    """Attente avant le n-ième nouvel essai (n ≥ 1) : Retry-After si fourni, sinon base × 2^(n-1) ; plafonnée à `cap`."""
    ra = retry_after(err) if err is not None else None
    return round(min(cap, ra if ra is not None else base * 2 ** (n - 1)), 2)


def tokens(messages) -> int:
    """Estimation grossière (≈ 3 caractères par jeton) pour vérifier qu'un modèle de repli a le contexte nécessaire."""
    import json
    return len(json.dumps(messages, ensure_ascii=False, default=str)) // 3
