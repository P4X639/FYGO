"""Demande de précision (mission V0.10, chantier 1) — DÉSACTIVÉE par défaut : FYGO_CHAT_CLARIFY=1.

Une PREMIÈRE question courte dont le sujet n'est désigné que par un pronom ou un possessif (« Comment je l'active ? »,
« Quelle est sa valeur par défaut ? ») ne peut pas être comprise sans contexte : FYGO demande de quoi il s'agit au lieu de
chercher au hasard ou de répondre « la documentation ne le dit pas ». Règle déterministe et prudente : la question ne doit
contenir AUCUN mot porteur de sujet (nom propre, terme technique, nom commun hors d'une courte liste de mots génériques).
Les faux déclenchements sont mesurés hors ligne sur toutes les questions des jeux d'évaluation (evals/clarify_check.py).
"""
from __future__ import annotations

import os
import re

PRONOUN = re.compile(r"\bl['’]\s*\w+|\b(?:le|la|les|lui|leur|y|en)\s+\w+|\b(?:sa|son|ses|leurs?)\s+\w+|\b(?:ça|cela|celui-ci|celle-ci|ceci|ce truc|ce machin)\b",
                     re.I)
STOP = set("""je tu il elle on nous vous ils elles me te se moi toi le la les l un une des du de d au aux à a et ou en dans sur pour par
avec sans que qui quoi quel quelle quels quelles est sont c ce cet cette ces sa son ses leur leurs lui y ne pas plus comment pourquoi
quand où combien est-ce qu peux peut pouvez dois doit faut faire fait il-y-a déjà encore svp stp merci bien alors donc ça cela ceci
celui celle ceux mon ma mes ton ta tes notre votre nos vos là ici déjà maintenant""".split())
GENERIC = set("""active activer désactive désactiver installe installer configure configurer règle régler lance lancer utilise utiliser
marche marcher fonctionne fonctionner change changer modifie modifier supprime supprimer mets mettre ouvre ouvrir trouve trouver
arrête arrêter démarre démarrer vaut valoir sert servir fais dire dis redonner redonne rappelle rappeler parlait parlions parlé
valeur défaut version prix taille limite chiffre nombre paramètre option réglage commande nom adresse durée date état
la-dessus dessus""".split())
GENERIC |= {"port"}      # ajouté d'après le jeu d'AUDIT (amb-01), jamais d'après les jeux de validation
WORD = re.compile(r"[\wÀ-ÿ'’-]+")


def enabled() -> bool:
    return os.environ.get("FYGO_CHAT_CLARIFY") == "1"


def needs_clarification(question: str, earlier_turns: int = 0) -> bool:
    """Vrai si la question, posée sans contexte, n'a pas de sujet identifiable."""
    q = (question or "").strip()
    if earlier_turns or not q or len(q) > 120:
        return False
    if not PRONOUN.search(q):
        return False
    words = [w.lower().strip("'’-") for w in WORD.findall(q.replace("’", "'"))]
    words = [w.split("'", 1)[-1] if "'" in w else w for w in words]
    content = [w for w in words if w and w not in STOP and w not in GENERIC]
    return not content


QUESTION = ("De quoi parlez-vous exactement ? Votre question ne précise pas son sujet (le service, la fonction, le document "
            "ou l'option concernés). Pouvez-vous le nommer ? Je chercherai ensuite dans les documents.")
