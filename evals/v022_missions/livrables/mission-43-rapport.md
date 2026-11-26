# Mission n° 43 — terminée

> Récupérer la page https://example.com/ et écrire exemple.md avec son titre.

Durée : 68 s

## Étapes

- 1. researcher — faite : Fetch the page at https://example.com/, extract its <title> content.
- 2. developer — faite : Create or overwrite the file `exemple.md` with the extracted title as a Markdown heading.
- 3. verifier — faite : Confirm that `exemple.md` exists and contains the correct title extracted from the page.

## Contrôles automatiques

- ✔ livrable : exemple.md présent (17 octets)
- ✔ renvois réels : exemple.md : 0 renvoi(s) de base, tous désignent un extrait existant
- ✔ images externes : aucune image externe dans les livrables
- ? chiffres retrouvés : aucune affirmation chiffrée à contrôler

## Affirmations chiffrées

| Fichier | Nombre | Statut | Source |
|---|---|---|---|

## Outils et droits

- appels : 8 (denied : 2, ok : 6)
- refus du Guardian : 2
- boucles détectées : 0
- délais d'étape dépassés : 0
- reprises : 0 (bloquées : 0, fichiers partiels supprimés : 0)
- liste blanche : {"developer": ["exec", "kb", "memory", "read", "write"], "researcher": ["kb", "mcp", "memory", "net", "read"], "reviewer": ["kb", "mcp", "memory", "read"], "verifier": ["kb", "mcp", "net", "read"]}

## Livrables

- exemple.md (17 octets, sha256 f1d37c8893c1f3ff)

_« terminée » exige : chaque étape du plan validée, aucune étape en échec, livrables demandés présents et non vides, aucun contrôle bloquant (dont chaque nombre affirmé retrouvé dans une source), avis favorable du relecteur. Une étape exécutée n'est pas un résultat vérifié._
