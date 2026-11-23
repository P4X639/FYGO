# V0.17 — Observatoire IA : rapport de la release candidate `v017-rc1` (nuit du 22 au 23/11/2026)

Critères d'acceptation, rédigés avant le développement : docs/V017-CRITERES.md. Branche `v017`, clone
`~/experiments/fygo-v017`. **Rien de la V0.17 n'est en production.**

## 1. Ce qui a été développé

Le code nouveau est dans `fygo/intel/obs_analyse.py` (fonctions pures : aucun appel réseau, aucune écriture). Il est
branché sur `fygo/intel/observatoire.py`, `fygo/intel/web.py`, `fygo/__main__.py` et `fygo/intel/observatoire.html`.

### 1.1 GitHub : projets réellement émergents

**Sept signaux distincts**, jamais additionnés (`signaux` de chaque dépôt). Une mesure absente reste « non disponible »,
jamais 0.

| Signal | Mesure |
|---|---|
| Popularité absolue | étoiles, forks |
| Croissance récente | Δ étoiles sur 7 j (ou 30 j) entre deux instantanés datés ; sinon « tendance non disponible » |
| Activité | commits des 30 derniers jours, contributeurs |
| Fréquence des versions | intervalle moyen entre les dates des 5 dernières releases (dates conservées depuis la V0.17) |
| Maturité | score V0.13 (âge, releases, licence, contributeurs) |
| Maintenance | score V0.13 (dernier envoi, commits, dernière release) |
| Pertinence FYGO | score V0.13 (domaine, mots-clés, licence) |

**Verdict de légitimité** (`legitimite`) :

- **« émergence confirmée »** seulement si les six conditions sont réunies :
  - croissance datée positive ;
  - au moins 10 commits en 30 jours ;
  - au moins 5 contributeurs ;
  - au moins une version publiée ;
  - maintenance d'au moins 50 ;
  - aucun signal à vérifier.
- **« données insuffisantes »** dès qu'une de ces mesures manque.
- **« à confirmer : popularité sans activité suffisante »** pour une forte popularité sans activité suffisante.
- **« pas d'émergence mesurée »** sinon.

Une forte croissance d'étoiles seule n'est donc jamais une émergence confirmée.

**Tendances** : `/api/observatoire/tendances?domaine=…` classe par croissance relative les seuls dépôts qui ont un
historique daté. Sans historique, l'API et la page affichent « tendance non disponible » et la date du premier instantané.

**Domaine « évaluation »** ajouté (`topic:llm-evaluation`). Ce domaine ajoute une recherche GitHub par collecte. Les
domaines demandés sont tous filtrables : LLM, agents, RAG, inférence, vision, multimodal, sécurité, évaluation et outils
développeurs. Les domaines MCP, quantification, audio, vidéo et optimisation GPU restent disponibles.

### 1.2 Évolutions des assistants IA

Chaque entrée porte un champ `details`, extrait de manière déterministe du texte de la source.

- **Offres** : expressions « Plus and Pro users », « free tier »… Le seul nom d'un modèle (« Gemini 3 Pro ») ne compte pas.
- **Pays.**
- **Plateformes** : iOS, Android, web, ordinateur, API, CLI, IDE, Chrome.
- **Nature** :
  - fonctionnalité d'application ;
  - capacité de l'API ;
  - modèle ;
  - modèle disponible par API.

  Les fonctionnalités d'une application ne sont jamais confondues avec les capacités de son API ou de ses modèles.
- **Changement de tarif ou de limite** : repéré dans le texte.
- **Statut de vérification** :
  - affirmation du fournisseur ;
  - constaté au catalogue OpenRouter ;
  - poids publiés sur Hugging Face ;
  - saisie manuelle datée.

« Non précisé » s'affiche quand la source ne dit rien.

### 1.3 Classements et benchmarks

**Vue par dimension** (`/api/observatoire/matrice`) : 7 dimensions, chacune donnant ses tableaux séparés.

- Chaque tableau indique sa source, sa date de publication (marquée « ancien » au-delà de 180 jours), sa méthodologie,
  ses limites et sa **nature** :
  - mesure publique ;
  - mesure publique archivée ;
  - mesure locale FYGO.
- Les scores déclarés par les fournisseurs (AIME, GPQA déclarés…) ne sont pas collectés. Ils sont listés à part, jamais
  mélangés.
- Aucun score global.

**Comparer un modèle** (`/api/observatoire/comparer?q=…`) donne ses positions tableau par tableau (« rang r sur N »),
jamais agrégées.

**Couverture actuelle (données réelles)** :

| Dimension | Tableaux | Date de publication |
|---|---|---|
| Raisonnement | Open LLM Leaderboard (archivé) et LMArena maths / requêtes difficiles | 2025, ancien / 19/11/2026 |
| Programmation | SWE-bench Verified et LMArena code / développement web | — |
| Connaissances | Open LLM Leaderboard | ancien |
| Multimodal | LMArena vision | — |
| Qualité conversationnelle | LMArena texte et IFEval | — |
| Performances d'inférence | bancs locaux FYGO | — |
| Coût | SWE-bench, coût par tâche | — |

### 1.4 Tarifs

- **Catégorie d'offre**, avec filtre dans la page :
  - API payante ;
  - offre gratuite déclarée ;
  - prix non publié ;
  - non publié en jetons.
- **Variation** : elle n'est calculée qu'entre deux observations valides, de même source, devise et unité, publiées en
  jetons. Sinon, le motif s'affiche (« non comparable : devises différentes »…). C'est vrai aussi pour les événements de
  variation de plus de 10 %.
- **Inchangés** : cache, batch, abonnements (lien officiel, « non vérifié » sans saisie datée) et coût local, présenté
  séparément.

### 1.5 Intelligence utile à FYGO

**Onglet « Pistes FYGO »** (`/api/observatoire/recommandations`, `python3 -m fygo intel observatoire --recommandations`).

Chaque piste indique :

- intérêt ;
- bénéfice ;
- compatibilité matérielle (cibles Vulkan, ROCm ou GGUF citées ; risque si seul CUDA est cité) et logicielle (langage,
  licence) ;
- maturité ;
- risques ;
- coût ;
- effort ;
- méthode de validation (commande ou protocole FYGO existant) ;
- priorité, avec son calcul affiché :
  `0,4 × intérêt + 0,2 × maintenance + 0,2 × maturité + 0,2 × légitimité − 10 par risque` (40 au plus).

**Aucune action automatique.** Un test vérifie qu'un appel ne fait aucune requête réseau et n'écrit rien dans la base.

### 1.6 Collecte

`--dues` donne un état « échec » et sort avec le code 1 quand aucune rubrique demandée n'aboutit. systemd marque alors
le service en échec. Une collecte où au moins une rubrique aboutit reste « partiel » (code 0).

## 2. Tests et vérifications réellement exécutés

**Tests unitaires :**

- 12 nouveaux tests (`tests/test_v017_observatoire.py`), un ou plusieurs par critère.
- 2 attentes anciennes mises à jour, par changement voulu :
  - « partiel » devient « échec » quand rien n'aboutit ;
  - en-tête de l'unité « INSTALLÉE ».
- Les 59 tests de l'Observatoire (V0.13 à V0.17) sont OK.
- Suite complète : voir § 6.

**Données réelles :**

- Sur une copie de `var/intel.db` (205 dépôts, 476 tarifs, 538 benchmarks) :
  - github 0,01 s ;
  - matrice 0,03 s ;
  - comparer 0,03 s ;
  - recommandations 0,05 s.
- Résultats :
  - les 205 dépôts sont en « données insuffisantes », faute d'historique de 7 jours (premier instantané : 21/11) ;
  - 159 recommandations évaluées ;
  - 7 dimensions.

**Panne réseau simulée** (proxy injoignable), avec le code V0.17 sur l'instance isolée :

- `--sections tarifs benchmarks` → « échec », code 1, 0,13 s, 41 Mo ;
- 12 sources en échec visibles ;
- 476 tarifs et 538 benchmarks conservés.

**API sur l'instance isolée** (`essai v017`, port 8097) :

- les 8 points d'accès répondent 200 en 16 à 53 ms ;
- les erreurs restent 404 / 400 comme avant.

**Firefox** (1280 et 390 px, `~/experiments/fygo-v017-captures/check17.py`) :

- les 7 onglets se chargent : aucune erreur JavaScript, aucun échec de chargement, aucun débordement horizontal ;
- vue par dimension : 7 dimensions affichées ;
- « qwen » : 40 positions affichées (52 trouvées) ;
- filtre « offre gratuite déclarée » : 12 lignes de tarifs ;
- « tendance non disponible » affichée ;
- À propos reste séparé.

## 3. Ressources

| Opération | CPU | Mémoire | Durée |
|---|---|---|---|
| Service à vide (`--dues`, rien à collecter) | 0,07 s | 18 Mio au plus | — |
| Panne simulée | — | 41 Mo | 0,13 s |
| Collecte complète réelle (mesurée le 22/11) | 0,57 s | 53 Mo RSS | 270 s, ~75 requêtes |

GPU : aucun. LLM : aucun.

## 4. Limites

- **Tendances et légitimité** : « données insuffisantes » pour tous les dépôts jusqu'à ce que l'historique atteigne
  7 jours (vers le 28/11 avec la collecte quotidienne).
- **Fréquence des versions** : disponible seulement après le prochain enrichissement de chaque dépôt (rotation de
  12 dépôts par jour sans jeton).
- **Détails des assistants** : extraits par expressions régulières de textes en anglais. Une formulation inhabituelle
  donne « non précisé », jamais une invention.
- **Comparaison de modèles** : correspondance par sous-chaîne de nom, donc homonymes possibles (« qwen » englobe toute
  la famille).
- **Compatibilité matérielle** : elle ne porte que sur les mentions du dépôt. « Favorable a priori » n'est pas une
  vérification.

## 5. Retour arrière

- **Code** : V0.17 non fusionnée, il n'y a rien à défaire en production. Après une éventuelle fusion : étiquette
  `prod-avant-v017`, `git reset --hard prod-avant-v017`, redémarrage de fygo-ui.
- **Minuteur** (palier 2, activé le 22/11) : docs/V015-PALIER2.md § 4.

## 6. Suite complète

Exécutée une seule fois sur le code final (commit de la CHANGELOG 0.17) : **929 tests OK** (1 ignoré), 410 s, aucun échec.
