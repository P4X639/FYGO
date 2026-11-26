# Mission n° 37 — terminée

> Calculer le total des ventes par région à partir des données CSV fournies, identifier la région la plus forte, puis générer un fichier ventes.md contenant un tableau Markdown avec les totaux par région et la région la plus forte. Le livrable attendu est le fichier ventes.md. Utiliser du code pour effectuer les calculs, sans inventer de chiffres. (données d'entrée jointes par l'utilisateur, à lire dans donnees/ : donnees-1.csv ; n'en invente aucune autre)

Durée : 92 s

## Étapes

- 1. researcher — faite : Lire le fichier donnees/donnees-1.csv et le transmettre à l'analyste.
- 2. analyst — faite : Calculer le chiffre d'affaires total par région (unites × prix_unitaire), déterminer la région la plus forte, et écrire les résultats dans un dictionnaire Python.
- 3. developer — faite : Créer le fichier ventes.md contenant un tableau Markdown avec les totaux par région et la région la plus forte, puis sauvegarder le fichier.

## Contrôles automatiques

- ✔ livrable : ventes.md présent (190 octets)
- ✔ renvois réels : ventes.md : 0 renvoi(s) de base, tous désignent un extrait existant
- ✔ images externes : aucune image externe dans les livrables
- ✔ chiffres retrouvés : 3 affirmation(s) chiffrée(s), toutes retrouvées dans une source (outil, extrait, données, consigne)

## Affirmations chiffrées

| Fichier | Nombre | Statut | Source |
|---|---|---|---|
| ventes.md | 2550 | retrouvé | py_run n° 6 |
| ventes.md | 2370 | retrouvé | py_run n° 6 |
| ventes.md | 1360 | retrouvé | py_run n° 6 |

## Outils et droits

- appels : 8 (ok : 7, error : 1)
- refus du Guardian : 0
- boucles détectées : 0
- délais d'étape dépassés : 0
- reprises : 0 (bloquées : 0, fichiers partiels supprimés : 0)
- liste blanche : {"analyst": ["exec", "kb", "mcp", "read", "write"], "developer": ["exec", "kb", "memory", "read", "write"], "researcher": ["kb", "mcp", "memory", "net", "read"], "reviewer": ["kb", "mcp", "memory", "read"]}

## Livrables

- results/ca_total_par_region.py (790 octets, sha256 e14830e7de99a3f3)
- ventes.md (190 octets, sha256 eaa8c194efb355c5)

_« terminée » exige : chaque étape du plan validée, aucune étape en échec, livrables demandés présents et non vides, aucun contrôle bloquant (dont chaque nombre affirmé retrouvé dans une source), avis favorable du relecteur. Une étape exécutée n'est pas un résultat vérifié._
