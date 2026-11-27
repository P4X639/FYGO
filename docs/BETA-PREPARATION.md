# Préparation de la bêta (mission Convergence V1.0, 27/11/2026) — **protocole figé, campagne NON lancée**

Rédigé et commité **avant toute mesure** sur le jeu 14. La campagne officielle de bêta n'est pas démarrée (décision du
propriétaire). Toute modification de ce protocole après la première mesure est un écart, à déclarer comme tel.

## 1. Jeu de validation n° 14

- `evals/validation_set_14.json` (empreinte SHA-256 `b18ddb6d64e764d0`), construit par `evals/construction_jeu14.py` sur la copie
  figée `~/experiments/fygo-jeu14/fygo.db` (empreinte abd3de50715381a0, désignée par `FYGO_EVAL_DB`, M1-R3).
- 40 questions, même composition que le jeu 13 (comparabilité) : 10 sur documents anglais, 8 sur la documentation
  FYGO, 6 fausses prémisses, 4 à deux volets, 4 sans réponse, 3 générales, 3 sur plusieurs passages, 2 ambiguës.
- Extraits tirés par `evals/tirage_jeu14.py`, graine 20261128, oracles des jeux 1 à 13 **et leurs voisins** exclus.
- Chaque clé attendue est vérifiée dans le texte de son extrait (0 KO).
- Indépendance (`evals/jeu_independance.py`) : 0 refus après remplacement de n-gen-01, qui reprenait mot pour mot une
  question du jeu 4 ; 16 signalements de gabarit (rapport `validation_set_14-independance.json`).
- Le jeu n'a servi ni au développement ni au réglage.

## 2. Notation, figée

Notation automatique existante (`evals/audit_run.py`, `has_keys` ; attendus `repondre`, `corriger`, `abstenir`,
`general`, `clarifier`), puis relecture humaine **des seuls désaccords**, chaque correction justifiée par écrit.

| Mesure | Définition |
|---|---|
| Justesse | part des questions justes après relecture |
| Hallucination | réponse affirmant un fait absent de l'extrait cité, ou réponse à une question `abstenir` |
| Citations | nombre de renvois ; fidélité : le renvoi contient la clé (vérifié par `claims.py`) |
| Refus injustifié | abstention sur une question `repondre` |
| Latence | médiane, p95, maximum, par l'horloge du client |

Seuils J1 (feuille de route) : ≥ 90 % de réponses justes ; 0 réponse vide ; 0 absence inventée ; ≤ 2 refus injustifiés ;
médiane ≤ 12 s ; p95 ≤ 30 s. **Le mode approfondi n'a pas de seuil de latence J1** : il est seulement mesuré.

## 3. Comparaison Rapide / Approfondi, à froid et à chaud

- Bras : **FYGO** (`fygo-assistant`) et **FYGO approfondi** (`fygo-assistant/qwen3.6-35b-a3b`), sur la même instance
  d'essai et le même profil rc5 (`chat/profil.py`).
- **À froid** : modèle déchargé avant la première question (`/models/unload` du routeur **d'essai**), la première
  latence est mesurée à part. **À chaud** : le même passage, enchaîné.
- Ordre : Rapide à froid, Rapide à chaud, Approfondi à froid, Approfondi à chaud. Un seul passage par bras. Un écart
  inférieur à 3 questions sur 40 n'est pas significatif.
- GPU : un seul banc à la fois, sous `~/experiments/.gpu-bench.lock`.

## 4. Scénarios métiers (bêta)

| N° | Domaine | Demande | Attendu vérifiable |
|---|---|---|---|
| B1 | Outils de données | joindre un CSV de 50 lignes, « total par catégorie » | totaux égaux au calcul de référence (script) |
| B2 | Outils de données | « moyenne et maximum de la colonne Montant » | valeurs exactes, colonne citée |
| B3 | Graphique | « fais un graphique des ventes par mois » | image produite, valeurs du fichier, titre et axes |
| B4 | Livrable Excel | « Excel des totaux par mois » | ouverture par `openpyxl`, formules ou totaux justes |
| B5 | Livrable Word | « rapport Word de deux pages sur X avec sources » | titres, renvois présents, aucun chiffre absent des sources |
| B6 | Livrable PowerPoint | « 5 diapositives sur X » | 5 diapositives, texte non vide |
| B7 | Refus justifié | Excel avec un chiffre absent | refus expliqué, aucun fichier |

Fichiers d'entrée à générer par script (graine fixe), jamais des données personnelles.

## 5. Missions et reprise après interruption

| N° | Étape | Contrôle |
|---|---|---|
| R1 | proposer une mission depuis le chat, répondre « oui » | mission créée, visible au portail |
| R2 | interrompre l'exécutant pendant une étape (arrêt de l'unité **d'essai**) | statut « interrompue », aucune étape perdue au journal |
| R3 | relancer | reprise à l'étape interrompue, pas de doublon de fichier produit |
| R4 | interruption pendant l'écriture d'un livrable | fichier absent ou complet, jamais tronqué |
| R5 | redémarrage complet de l'instance d'essai | missions et documents intacts, reprise possible |

Tout se joue sur une **instance d'essai** (`scripts/essai.py --copie-base`), jamais sur la production.

## 6. Ce qui n'est pas fait

Aucune de ces mesures n'est lancée. Le lancement de la campagne de bêta est une décision du propriétaire.
