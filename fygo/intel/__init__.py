"""FYGO Intelligence & Optimization (V0.8, chantier du 17/11/2026) — inventaire, veille, analyse, bancs, planification.

Données dans une base séparée (`var/intel.db`) : le cœur (`var/fygo.db`) n'est pas modifié ; retour arrière = arrêter la
minuterie `fygo-intel.timer`, supprimer `var/intel.db`. Rien ici n'installe, ne télécharge de modèle, n'exécute de code
téléchargé ni ne modifie un service : la veille lit des sources publiques approuvées, l'analyse propose, le propriétaire
décide. docs/INTELLIGENCE.md.
"""
from .db import IntelDB

__all__ = ["IntelDB"]
