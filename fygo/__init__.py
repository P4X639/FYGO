"""FYGO OS — noyau d'orchestration (bibliothèque standard Python uniquement)."""
# Seul endroit où les numéros de version s'écrivent (ADR-057) ; fygo/version.py les relit à chaque appel.
__version__ = "0.7.0"          # miroir contrôlé de la dernière étiquette publiée vX.Y.Z (fygo/version.py le vérifie)
# Version en production, candidate et synchronisation : déduites des étiquettes Git (fygo/version.py), jamais écrites ici.
