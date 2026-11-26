"""Sélection des outils de données présentés au modèle (V0.21, chantier D) — DÉSACTIVÉE par défaut.

Constat du 25/11 (docs/V020-J3-PREPARATION.md) : avec tous les outils proposés, gpt-oss-20b choisit `data_query` (calcul libre)
au lieu de `data_analyse` (l'outil validé par l'oracle, 46/46), oublie les filtres et les doublons : 4/10 depuis le chat.

Stratégies, choisies par la variable d'environnement `FYGO_CHAT_TOOLROUTE` (lue à chaque requête ; absente = comportement actuel) :

- `modele`       : rien ne change (tous les outils, consignes actuelles) — la référence ;
- `descriptions` : mêmes outils, consigne de choix réécrite (data_analyse pour toute mesure ; data_query pour lister des lignes) ;
- `hybride`      : présélection déterministe — demande de données détectée → seuls les outils de données (+ inventaire) sont
                   proposés, avec la consigne réécrite ; sinon les outils de données sont RETIRÉS (pas d'appel injustifié) ;
                   le modèle choisit parmi ce petit ensemble ;
- `regles`       : routage déterministe — demande de données détectée → un seul outil proposé (data_query si l'on demande des
                   lignes, data_profile si l'on demande un profil / la qualité, sinon data_analyse) ; le modèle n'écrit que
                   les arguments ; demande ordinaire → outils de données retirés.

Aucun outil n'est AJOUTÉ : on ne fait que retirer de la liste déjà autorisée pour ce compte (`Assistant.tools()`), et
`Assistant.execute` refuse toujours un outil non proposé. Les droits (propriétaire, `[chat] outils_donnees`) sont inchangés.
"""
from __future__ import annotations

import os
import re

STRATEGIES = ("modele", "descriptions", "hybride", "regles", "deterministe", "schema", "validation", "mixte")
# V0.22 (chantier C) : stratégies d'ARGUMENTS (chat/dataplan.py). Pour la liste d'outils proposée au modèle (repli, demande
# ordinaire), elles se comportent comme « regles » ; le traitement d'une demande de données est dans Assistant.answer :
# - deterministe : arguments construits par règles depuis la question et le schéma du fichier, réponse composée par FYGO ;
# - schema       : le modèle remplit un objet JSON CONTRAINT (json_schema de llama-server, colonnes en énumération) ;
# - validation   : le modèle appelle l'outil comme d'habitude, ses arguments sont validés et corrigés contre le schéma ;
# - mixte        : règles d'abord, schéma contraint en repli si la demande est incomplète pour les règles ; validé partout.
ARGUMENTS = ("deterministe", "schema", "validation", "mixte")
DATA = ("data_analyse", "data_query", "data_profile")
AIDE = ("docspace_inventory",)

# Demande de données : un fichier de données nommé, ou un vocabulaire d'analyse appliqué à « ce fichier / ce tableau ».
_FICHIER = re.compile(r"\b[\w.\-]+\.(?:csv|tsv|xlsx|jsonl|json)\b", re.I)
_TABLEAU = re.compile(r"\b(?:fichier|tableau|jeu|feuille|classeur)\s+(?:de\s+)?(?:données|ventes|relevés|chiffres)\b", re.I)
_LIGNES = re.compile(r"\b(?:liste|affiche|montre|donne)[- ]?(?:moi)?\s+(?:les\s+)?(?:\d+\s+)?(?:premières\s+|dernières\s+)?"
                     r"(?:lignes|enregistrements)\b", re.I)
_PROFIL = re.compile(r"\b(?:profil|qualité des données|valeurs manquantes|types? des colonnes|quelles colonnes)\b", re.I)
# Une question SUR les formats ou SUR du code n'est pas une demande d'analyse d'un fichier.
_GENERIQUE = re.compile(r"\b(?:qu['’]est-ce qu['’]un|en python|avec pandas|écris (?:une|un) (?:fonction|script|programme)|"
                        r"comment (?:lire|ouvrir|convertir))\b", re.I)

CONSIGNE = ("Choix de l'outil de données : pour TOUT total, somme, moyenne, chiffre d'affaires, classement, part, évolution "
            "ou comparaison sur un fichier de données, appelle data_analyse en UN appel (mesure = la colonne ou « nom = "
            "expression » ; filtres = chaque condition de la demande, ex. « Retour = non » ; dimensions = la colonne de "
            "regroupement demandée ; periode = la colonne de date si l'on parle d'année, de trimestre ou de mois). Les doublons "
            "exacts sont retirés par défaut. data_query sert seulement à LISTER des lignes ; data_profile à décrire les colonnes. "
            "Recopie la valeur demandée avec son identifiant [Cxx], sans recalculer.")


def strategy() -> str:
    v = os.environ.get("FYGO_CHAT_TOOLROUTE", "").strip().lower()
    return v if v in STRATEGIES else ""


def is_data_request(question: str) -> bool:
    q = question or ""
    if _GENERIQUE.search(q):
        return False
    return bool(_FICHIER.search(q) or _TABLEAU.search(q))


def pick(question: str) -> str:
    if _LIGNES.search(question or ""):
        return "data_query"
    if _PROFIL.search(question or ""):
        return "data_profile"
    return "data_analyse"


def _name(t: dict) -> str:
    return t.get("function", {}).get("name", "")


def route(question: str, tools: list[dict], strat: str | None = None) -> tuple[list[dict], str, dict]:
    """(outils à proposer, consigne système à ajouter, trace) — `tools` est la liste déjà autorisée pour ce compte."""
    strat = strategy() if strat is None else strat
    trace_strat = strat
    if strat in ARGUMENTS:
        strat = "regles"
    names = [_name(t) for t in tools]
    if not strat or strat == "modele" or not any(n in DATA for n in names):
        return tools, "", {"strategie": strat or "aucune"}
    data = is_data_request(question)
    trace = {"strategie": trace_strat, "demande_donnees": data}
    if strat == "descriptions":
        return tools, (" " + CONSIGNE) if data else "", trace
    if not data:                                         # hybride et regles : pas d'outil de données hors demande de données
        out = [t for t in tools if _name(t) not in DATA]
        trace["proposes"] = len(out)
        return out, "", trace
    if strat == "hybride":
        keep = set(DATA) | set(AIDE)
        out = [t for t in tools if _name(t) in keep]
        trace["proposes"] = [_name(t) for t in out]
        return out, " " + CONSIGNE, trace
    choice = pick(question)
    out = [t for t in tools if _name(t) == choice] or [t for t in tools if _name(t) in DATA]
    trace["proposes"] = [_name(t) for t in out]
    return out, f" Appelle {choice} pour répondre. " + CONSIGNE, trace
