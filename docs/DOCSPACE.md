# Espace documentaire et analyse Python contrôlée (expérimental, nuit du 18 au 19/11)

État : **expérimental, testé sur fichiers synthétiques**. Non branché à l'Assistant ni aux missions en production.

## Ce qui existe déjà et est réutilisé

- Conversion multi-format de `fygo.ingest` (MarkItDown sous bwrap sans réseau ; Docling en option pour les PDF).
- Exécution isolée de `Guardian.run_python` : bwrap `--unshare-all` (sans réseau), seul l'espace de travail est monté,
  refus si bwrap est indisponible (sauf dérogation explicite des contextes déjà confinés).
- Le rôle `analyst` des missions calcule déjà avec `py_run` dans cette isolation.

## Ajouts (`fygo/docspace.py`, `fygo docspace`)

| Fonction | Comportement |
|---|---|
| Périmètre | dossiers sous `[docspace] roots` seulement (défaut : `var/docspace`, `evals/docspace_demo`) ; liens symboliques jamais suivis ; tout autre chemin → refus |
| Inventaire | type, taille, SHA-256 ; CSV (colonnes, lignes), XLSX (feuilles, conversion CSV isolée), PDF / DOCX (texte converti), JSON (structure), Markdown |
| Code Python du dossier | **jamais exécuté** : analyse `ast` (fonctions, imports), marqué « non approuvé » |
| Préparation | copie dans un espace de travail neuf `donnees/`, conversions à côté (`.xlsx.csv`, `.pdf.md`), `MANIFESTE.json` (origine, empreintes) |
| Analyse | code **approuvé** (fourni par le propriétaire ou l'agent analyste) via `Guardian.run_python` ; événement `docspace_analysis` (empreinte du code, empreintes des entrées, code retour, durée, mode d'isolation) ; `ANALYSE.json` dans l'espace |

## Démonstration réelle (hors bac à sable, bwrap actif)

`python3 -m fygo docspace evals/docspace_demo --analyze evals/docspace_analysis.py`
sur 5 fichiers synthétiques (CSV, XLSX, PDF écrit à la main, Markdown, et un `outil_suspect.py` destructeur qui ne doit
jamais tourner). Résultat (`var/reports/nuit-docspace-demo.txt`) : chiffre d'affaires Nord 6 200, Sud 4 027,5 ; 840 unités
(vérifié à la main, et cohérent avec le PDF) ; atteinte des objectifs XLSX 124 % / 115 % ; **réseau refusé**, disque de
l'hôte invisible, aucune trace d'exécution du code du dossier ; 0,02 s.

Tests : `tests/test_docspace.py` (4) — périmètre et liens symboliques, inventaire sans exécution, manifeste et empreintes,
analyse tracée et refus sans isolation.

## Limites

- Dans le bac à sable de Claude Code, bwrap imbriqué est indisponible : la conversion n'y est pas isolée (l'inventaire
  l'indique : « convertisseur NON isolé »). Le service réel (hors bac à sable) a bwrap.
- Python isolé = Python système sans pandas / numpy / openpyxl : analyses en `csv` / `statistics` ; XLSX lu après
  conversion CSV. Ajouter des bibliothèques au bac isolé demanderait un environnement dédié (accord du propriétaire).
- Pas de limite mémoire (seulement le délai) dans `run_python` ; à ajouter (`prlimit` ou cgroup utilisateur).
- Pas d'interface : CLI seulement ; brancher sur l'Assistant (outil `docspace_inventory` en lecture) est une proposition.

## Retour arrière

Supprimer `fygo/docspace.py`, `tests/test_docspace.py`, `evals/docspace_*`, le sous-parseur `docspace` ; les espaces
créés sont sous `var/workspace/docspace/` (non versionnés).
