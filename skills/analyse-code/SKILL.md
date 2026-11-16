---
name: analyse-code
description: Analyse statique d'un fichier Python - taille et complexité des fonctions, docstrings absentes, imports inutilisés, pratiques risquées (eval, except nu, argument par défaut modifiable). À utiliser pour relire, auditer ou évaluer du code avant de le livrer.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "validate"
  fygo-keywords: "code, relecture de code, audit de code, python, complexité, qualité du code"
  fygo-roles: "developer reviewer tester security"
---

# Analyse de code

Relis toujours le code avec des faits : le script `scripts/run.py` (entrée : source Python) rend les mesures et les
constats. Dans une mission, complète par l'exécution des tests (`tests_run`) : une analyse statique ne prouve pas que le code fonctionne.

Ordre de gravité à respecter dans ton avis : 1. erreur de syntaxe ou d'exécution ; 2. pratique risquée (`eval`, `exec`,
`except:` nu, `shell=True`) ; 3. fonction de complexité supérieure à 10 ; 4. reste (docstrings, imports inutilisés).
