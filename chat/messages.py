"""V0.28 (A3, M6-R4, M6-R9, M6-R13) — messages destinés à l'utilisateur, en langage courant.

Le motif technique d'un refus reste dans le journal (évènements `chat_livrable`, `chat_media_refused`) pour le diagnostic ;
l'utilisateur reçoit une phrase compréhensible et une action possible. Aucun terme technique (format interne, nom
d'exception, isolation, signature, identifiant de proposition) n'apparaît dans ces messages (tests/test_v028_alpha.py).
"""
from __future__ import annotations

import re

SIGNALER = "si le problème se reproduit, écrivez `/signaler` suivi d'une courte description"
TERMES_INTERDITS = ("RAG", "JSON", "bwrap", "HMAC", "sources", "Timeout", "Error", "Exception", "BinOp", "proposition P-",
                    "journal du service", "Guardian", "jetons", "API", "HTTP")


def livrable_refus(nom: str, motif: str) -> str:
    """Refus d'un fichier téléchargeable (`chat/livrables_chat.py`) : cause compréhensible et action proposée."""
    m = str(motif or "")
    nombres = re.findall(r"le nombre ([-\d.,]+) ne figure", m) or (
        [x.strip() for x in m.rsplit(" : ", 1)[1].split(",") if x.strip()][:5] if "nombres absents des sources" in m and " : " in m else [])
    if nombres:
        cite = ", ".join(nombres[:5])
        return (f"Je n'ai pas créé le fichier {nom} : je n'ai trouvé ni dans votre demande ni dans vos documents certains "
                f"chiffres que le fichier aurait contenus ({cite}). FYGO n'invente jamais un chiffre. Indiquez ces valeurs "
                "dans votre message, ou joignez le document qui les contient, puis redemandez le fichier.")
    if re.search(r"échec de fabrication|TimeoutExpired|délai", m):
        return (f"Je n'ai pas réussi à fabriquer le fichier {nom} cette fois-ci (le traitement a échoué ou a pris trop de "
                f"temps). Réessayez dans un instant ; {SIGNALER}.")
    if re.search(r"non activé|désactivé|format", m, re.I):
        return f"Je ne peux pas encore créer de fichier {nom} : ce format n'est pas disponible sur cette installation."
    return (f"Je n'ai pas réussi à mettre en forme le contenu du fichier {nom}. Reformulez votre demande plus simplement "
            f"(par exemple avec moins de tableaux ou de calculs), puis réessayez ; {SIGNALER}.")


def image_refus(raisons: list[str]) -> str:
    """Refus d'une image confirmée (admission GPU, droits) : la génération d'images est une fonction en essai (M6-R13)."""
    txt = " ".join(map(str, raisons or [])).lower()
    if any(k in txt for k in ("gpu", "mesure", "mémoire", "verrou", "occup")):
        cause = "la carte graphique est occupée par un autre traitement"
    elif any(k in txt for k in ("droit", "rôle", "refus")):
        cause = "votre compte n'a pas accès à cette fonction"
    else:
        cause = "les ressources nécessaires ne sont pas disponibles"
    return (f"Image non générée : {cause}. Rien n'a été lancé. La génération d'images est une fonction **en essai** ; "
            "vous pourrez réessayer plus tard en répondant de nouveau « oui ».")


def mission_echec(action: str, mid: int) -> str:
    return f"{action} de la mission n° {mid} impossible pour le moment. Réessayez dans un instant ; {SIGNALER}."
