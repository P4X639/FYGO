# Mission n° 40 — à relire

> Chercher dans la documentation FYGO (base fygo-docs) la procédure pour effectuer une sauvegarde complète et la vérifier. Rédiger un fichier sauvegarde.md contenant la procédure détaillée avec les renvois de la documentation. Ensuite, créer un script Python verif.py qui, lorsqu'il est exécuté avec un chemin en argument, indique si le chemin existe et effectue un test de vérification de la sauvegarde.

Durée : 729 s

## Étapes

- 1. librarian — faite : Interroger la base de connaissances fygo-docs pour extraire la procédure détaillée de sauvegarde complète, y compris les renvois exacts de chaque extrait utilisé.
- 2. developer — faite : Créer le fichier `sauvegarde.md` contenant la procédure de sauvegarde complète avec les renvois de la documentation, puis écrire le script `verif.py` qui, lorsqu’il est exécuté avec un chemin en argum

## Contrôles automatiques

- ✔ livrable : sauvegarde.md présent (3355 octets)
- ✘ livrable : verif.py absent (trouvé à la place : .run.py)
- ✔ renvois réels : sauvegarde.md : 13 renvoi(s) de base, tous désignent un extrait existant
- ✔ renvois fournis : sauvegarde.md : chaque renvoi a été fourni par kb_search
- ✔ bases demandées : sauvegarde.md : renvois tous dans fygo-docs
- ✘ affirmations étayées : 8 phrase(s) confrontée(s) à leur extrait (gpt-oss-120b) : 0 étayée(s), 7 non étayée(s), 1 contredite(s) — « Référence : `` » (Aucun énoncé fourni, l'extrait ne peut ni être confirmé ni contredit.)
- ✔ images externes : aucune image externe dans les livrables
- ✔ chiffres retrouvés : 15 affirmation(s) chiffrée(s), toutes retrouvées dans une source (outil, extrait, données, consigne)

## Affirmations chiffrées

| Fichier | Nombre | Statut | Source |
|---|---|---|---|
| sauvegarde.md | 600 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 60 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 1 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 14 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 14 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 8 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 62 | retrouvé | kb_search n° 14 |
| sauvegarde.md | 700 | retrouvé | kb_search n° 14 |
| sauvegarde.md | 600 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 14 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 14 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 148 | retrouvé | kb_search n° 14 |
| sauvegarde.md | 7 352 | retrouvé | kb_search n° 14 |
| sauvegarde.md | 19 | retrouvé | kb_search n° 1 |
| sauvegarde.md | 600 | retrouvé | kb_search n° 1 |

## Outils et droits

- appels : 23 (ok : 22, error : 1)
- refus du Guardian : 0
- boucles détectées : 0
- délais d'étape dépassés : 0
- reprises : 0 (bloquées : 0, fichiers partiels supprimés : 0)
- liste blanche : {"developer": ["exec", "kb", "memory", "read", "write"], "librarian": ["kb", "memory", "read"], "reviewer": ["kb", "mcp", "memory", "read"]}

## Livrables

- sauvegarde.md (3355 octets, sha256 106f2d3c86ca2387)
- scripts/verif.py (2252 octets, sha256 89aab532026b9b03)

_« terminée » exige : chaque étape du plan validée, aucune étape en échec, livrables demandés présents et non vides, aucun contrôle bloquant (dont chaque nombre affirmé retrouvé dans une source), avis favorable du relecteur. Une étape exécutée n'est pas un résultat vérifié._
