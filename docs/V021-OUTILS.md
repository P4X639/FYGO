# V0.21 — Chantier D : fiabilisation des outils de données (26/11/2026)

Branche `v021-outils`. **Rien n'est activé en production** : les outils de données restent désactivés
(`[chat] outils_donnees = false`) et la présélection `FYGO_CHAT_TOOLROUTE` est absente par défaut.

- **Mesuré** : instances d'essai `v021o` (adaptateur 127.0.0.1:8098) et `v021o2` (127.0.0.1:8096), chacune sur une copie de
  la base. Vrai modèle gpt-oss-20b, servi par le routeur de production, sous `flock ~/experiments/.gpu-bench.lock`.
- **Simulé** : rien.
- **Envisagé** : § 6.

**Verdict : aucune stratégie ne rend les outils de données fiables depuis le chat.**

- La meilleure stratégie donne 9/20 sur le jeu indépendant gelé, et 0 appel injustifié.
- Le routage déterministe règle le **choix de l'outil** (`data_analyse` choisi 19 à 20 fois sur 20, contre 0 avec la
  stratégie actuelle).
- Le défaut dominant devient alors l'**écriture des arguments** par le modèle, puis la lecture du résultat.
- Après deux itérations sans progrès, j'ai arrêté.
- L'activation des outils de données dans le chat reste déconseillée.

## 1. Analyse des échecs du 25/11 (jeu J3 de développement, 4/10)

Source : `evals/j3_resultats/passage2.json`, appels relus dans les réponses.

| Cause | Questions | Détail |
|---|---|---|
| **Mauvais outil** : `data_query` (calcul libre) au lieu de `data_analyse` (validé 46/46 par l'oracle) | 9 sur 10 | `data_analyse` n'a été choisi qu'une fois (D1, juste) |
| **Filtre demandé absent de l'appel** (`Retour = oui/non`) | 5 des 6 fausses | `data_query` n'applique que ce que le modèle écrit |
| **Doublons exacts non retirés** | D3 | Avec `data_query`, `dedoublonner` vaut faux par défaut. `data_analyse` les retire par défaut |
| Détours par l'inventaire (`docspace_inventory`) | 6 sur 10 | Une latence en plus, sans erreur |
| **Outil réussi sans filtre requis** | D6, D7, D8 : justes | Totaux simples sur `releves_magasins.csv` |

**Description des outils.** La consigne de `data_profile` / `data_query` (« agrégat de la forme somme:COLONNE ») oriente vers
le calcul libre. Celle de `data_analyse` vise « analyser, rapport, graphique » : une simple question « quel total ? » ne
la déclenche pas.

## 2. Stratégies comparées (`chat/toolroute.py`, `FYGO_CHAT_TOOLROUTE`, désactivée par défaut)

| Stratégie | Principe |
|---|---|
| `modele` | Référence actuelle : tous les outils autorisés, consignes actuelles |
| `descriptions` | Mêmes outils ; consigne de choix réécrite : `data_analyse` pour toute mesure, avec les filtres ; `data_query` pour lister ; `data_profile` pour décrire |
| `hybride` | Présélection déterministe. Demande de données détectée (fichier `.csv`, `.tsv`, `.xlsx`, `.json`… nommé, ou « fichier de données ») : seuls les 3 outils de données et l'inventaire sont proposés, avec la consigne. Sinon, les outils de données sont **retirés** |
| `regles` | Routage déterministe. Un seul outil proposé : `data_query` si l'on demande des lignes, `data_profile` pour un profil, sinon `data_analyse`. Le modèle n'écrit que les arguments. Hors demande de données : outils de données retirés |

Aucune stratégie n'ajoute d'outil : elle ne fait qu'en retirer de la liste déjà autorisée pour le compte, et
`Assistant.execute` refuse toujours un outil non proposé. Tests : `tests/test_v021_toolroute.py`.

## 3. Jeu indépendant gelé

- Fichier : `evals/outils_v021.json`, SHA-256 `8ac0009e…`. Gelé seul dans le commit a20f5c1, avant toute comparaison.
- 20 demandes de données. Valeurs attendues lues dans l'oracle indépendant `evals/data_v012/attendu.json`, sans aucun
  chemin d'oracle commun avec J3 D1–D10 (vérifié par programme).
  - 13 de ces demandes exigent un filtre.
  - Fichiers couverts : 4 encodages et `releves_magasins.csv`.
- 12 demandes **sans outil de données**, pour compter les faux positifs :
  - questions sur les formats ;
  - code Python ;
  - calcul mental ;
  - traduction ;
  - commande FYGO ;
  - salutation.
- Notation : `evals/outils_v021_eval.py`.
  - Une valeur juste exige un outil de données exécuté (ok) et la valeur de l'oracle à 0,01 près.
  - « Bons arguments » : le filtre demandé figure dans l'appel.

## 4. Résultats (1 passage par stratégie, 26/11 de 01 h 08 à 03 h 39)

| Stratégie | Justes /20 | Outil de données exécuté | `data_analyse` choisi | Filtre présent | Sans outil justes /12 | **Appels injustifiés** | Médiane / p95 (tout le jeu) | Médiane des demandes de données |
|---|---|---|---|---|---|---|---|---|
| `modele` (actuel) | 6 | 19 | 0 | 8 | 12 | 0 | 13,3 / 36,2 s | 23,8 s |
| `descriptions` | 8 | 18 | 8 | 13 | 11 | 0 | 18,6 / 36,7 s | 26,6 s |
| `hybride` | 5 | 20 | 9 | 14 | 12 | 0 | 17,4 / 33,4 s | 21,4 s |
| **`regles`** | **9** | 13 | **19** | 13 | 12 | 0 | 13,6 / 38,0 s | **17,9 s** |
| `modele` + normalisation, 2ᵉ itération | 4 | 19 | 3 | 9 | 11 | 0 | 17,8 / 36,8 s | 27,2 s |
| `regles` + normalisation, 2ᵉ itération | 6 | 13 | 20 | 13 | 11 | 0 | 12,6 / 26,4 s | 14,3 s |

Contrôle sur le jeu J3 (10 questions de développement, que la normalisation n'a pas servi à concevoir), 2ᵉ itération :

| Configuration | Justes |
|---|---|
| `modele` | 3/10 |
| `regles` | 4/10, dont 4 « sans outil réussi » |
| Référence du 25/11 | 4/10 |

**Lecture.**

- **Choix de l'outil** :
  - avec `regles`, `data_analyse` est choisi 19 à 20 fois sur 20 (0 avec `modele`) ;
  - les justes passent de 6 à 9, puis 6 à la 2ᵉ itération ;
  - l'écart entre passages (±3) est de l'ordre de l'effet : **non significatif** sur 20 questions et un passage.
- **Faux positifs** : 0 appel d'outil de données injustifié, quelle que soit la stratégie. La consigne actuelle suffit déjà
  sur ce point. La présélection le garantit en plus par construction : l'outil n'est pas proposé.
- **Latence** : `regles` est la plus rapide sur les demandes de données (médiane 14 à 18 s contre 24 à 27 s), car il n'y a
  plus de détour par l'inventaire ni de cascade de `data_query`.
- **Erreurs restantes de `regles`** (2ᵉ itération, 14 échecs) :

  | Type | Nombre | Détail |
  |---|---|---|
  | Mesure inutilisable | 6 | `mesure='*'` ou vide : le modèle ne sait pas quoi mettre, l'outil refuse, aucun nouvel essai utile |
  | Remise manquante non neutralisée | 3 | `defaut(Remise, 0)` oublié : les lignes sans remise sortent du calcul et le total est faux |
  | Lecture fausse d'un résultat juste | 4 | Filtres de dates JJ/MM/AAAA sur un horodatage ISO, ou mauvaise valeur recopiée dans un résultat ok |
  | Doublons | 1 | `mesure='m=1'` pour compter les doublons, au lieu de `data_profile` |

## 5. Deuxième itération : normalisation des arguments (commit 400cbe7), sans effet mesurable

- Correctifs déclarés dans le résultat (`expressions_normalisees`) :
  - `× − ÷` deviennent `* - /` ;
  - `IFNULL` / `COALESCE` / `ISNULL` / `NVL` deviennent `defaut` ;
  - une mesure calculée sans nom reçoit le nom `valeur` ;
  - une colonne de filtre ou de dimension sans accent ni majuscule (`region`) devient le nom exact, s'il est unique.
- Vérifié **directement sur l'outil** : l'appel O1 du 1er passage, refusé auparavant, donne maintenant 379 639,98, la
  valeur de l'oracle.
- **De bout en bout** : aucun gain, car le modèle a cessé d'écrire ces formes et a produit `mesure='*'`. C'est la
  variance d'un seul passage.
- Correctifs gardés (inoffensifs, tests ajoutés). Deux itérations sans progrès : arrêt.

## 6. Pistes (envisagées, non développées)

1. **Remplissage déterministe des arguments**, pas seulement du choix : extraire de la demande le fichier, la mesure
   nommée, les filtres « colonne = valeur » et la période, puis laisser le modèle compléter. C'est la seule voie qui
   s'attaque à la cause dominante restante.
2. Refuser `mesure='*'` ou une mesure vide avec un message qui liste les colonnes numériques et propose les formes calculées
   attendues, puis un nouvel essai (aujourd'hui, erreur sèche).
3. Proposer au modèle l'expression du chiffre d'affaires quand « remise manquante = 0 » est écrit dans la demande.
4. Mesurer sur au moins 3 passages par stratégie avant de conclure : la variance d'un passage est d'environ ±3/20.

## 7. Reproduire

```
python3 scripts/essai.py creer v021o --ref v021-outils --port 8098 --copie-base      # puis fygo-donnees.toml :
#   [chat] outils_donnees = true ; [docspace] roots = ["…/essais/v021o/src/evals/data_v012/jeux"]
STRATS="modele descriptions hybride regles" bash evals/v021_resultats/run.sh          # sous verrou GPU, garde thermique
bash evals/v021_resultats/run2.sh                                                    # 2ᵉ itération (essai v021o2)
```

Résultats bruts : `evals/v021_resultats/D-*.json` (1er passage), `D2-*.json` et `J3-*.json` (2ᵉ itération). Températures :
`thermo*.jsonl.gz`.

**Ressources.**

- GPU : 88 °C au plus. CPU : 89,9 °C au plus. 133 W au plus. Aucune pause thermique déclenchée (seuils : GPU ≥ 95 °C ou
  CPU ≥ 98 °C pendant 30 s).
- Temps GPU : environ 2 h 45 (4 + 2 passages de 32 demandes, 2 passages J3).
