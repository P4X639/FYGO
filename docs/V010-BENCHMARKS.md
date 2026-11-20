# FYGO OS V0.10 — mesures (20/11/2026)

Machine : EVO-X3 (Strix Halo, mémoire unifiée), llama-server b12418 Vulkan. Toutes les mesures ont été faites sur des
instances d'essai ou des copies, **jamais sur la production**, sous le verrou GPU unique (`~/experiments/.gpu-bench.lock`).
Les réponses de l'Assistant ont été produites par le **vrai** modèle de production (gpt-oss-20b via le routeur de production,
en lecture seule), à travers un adaptateur d'essai (port 8094) branché sur une **copie** de la base.

Légende : **réel** = mesuré ici, avec le vrai modèle / le vrai GPU ; **repris** = mesure d'une mission précédente, citée.

## 1. Protocole de l'Assistant

- Jeux : **n° 4** (nouveau, 32 questions, graine 20261120, extraits qu'aucun jeu précédent n'utilise : 16 documentaires,
  3 multi-documents, 5 fausses prémisses, 3 sans réponse, 2 ambiguës, 3 générales) et **n° 3** (35 questions, V0.9).
  Le jeu de développement des seuils (élargissement) est distinct des deux.
- Configurations, mêmes données, même modèle, mêmes paramètres :
  - `prod` : code de production ;
  - `rc` : palier 5 (`EXPERIMENTAL` + `CITE_LABELS` + `FINAL_RETRY`) ;
  - `cand` : rc + `WIDEN` + `CITE_REPAIR` + `CLARIFY` ;
  - `rcq` : rc avec qwen3.6-35b-a3b.
- Ordre des passages entrelacé (a : prod, rc, cand ; b : cand, rc, prod ; c : rc, prod, cand) pour ne pas avantager une
  configuration par l'état du cache.
- Notation : `evals/fiab2_score.py` (règles fixées avant les passages) ; test de McNemar sur les paires, IC 95 % bootstrap.

## 2. Résultats de l'Assistant

Série du 20/11, 10 h 02 à 13 h 01, sans erreur (`~/experiments/fygo-v010-eval/serie.out` ; notes :
`reports/score-j4-prod.json`, `score-j4-rc.json`, `score-j3-rc.json`).

### 2.1 Jeu n° 4 (32 questions, jamais utilisé pour régler quoi que ce soit), 3 passages par configuration

| Configuration | Justes (3 passages) | Moyenne | Renvois valides | Non conclues | Latence médiane / p95 |
|---|---|---|---|---|---|
| prod | 17, 12, 12 | **13,7 ± 2,9** | 8,3 | 5,3 | 12,5 s / 25,7 s |
| rc (palier 5) | 28, 28, 28 | **28,0 ± 0** | 21,7 | 0 | 9,7 s / 29,1 s |
| cand (rc + WIDEN + CITE_REPAIR + CLARIFY) | 30, 29, 31 | **30,0 ± 1,0** | 23,0 | 0 | 11,5 s / 33,5 s |
| rcq (rc avec qwen3.6, 2 passages) | 31, 31 | **31,0 ± 0** | 24,0 | 0 | **21,5 s / 74,4 s** |

| Comparaison | Écart par passage | IC 95 % | Paires (B seul juste / A seul juste) | McNemar |
|---|---|---|---|---|
| prod → rc | **+14,3** | [10 ; 19] | 44 / 1 | p < 0,001 |
| prod → cand | +16,3 | [11,7 ; 21] | 49 / 0 | p < 0,001 |
| rc → cand | +2,0 | [0,3 ; 4] | 7 / 1 | p = 0,07 (**non significatif**) |
| rc → rcq | +3,0 | [−0,3 ; 6,7] | 8 / 2 | p = 0,11 (non significatif) |

### 2.2 Jeu n° 3 (35 questions, V0.9), 3 passages

| Configuration | Justes | Moyenne | Renvois valides | Latence médiane / p95 |
|---|---|---|---|---|
| rc | 31, 31, 32 | **31,3 ± 0,6** | 27,0 | 10,7 s / 25,7 s |
| cand | 30, 29, 29 | **29,3 ± 0,6** | 26,7 | 12,2 s / 30,9 s |

rc → cand : **−2,0** par passage, IC 95 % [−5,3 ; 1], paires 5 / 11, p = 0,21.

### 2.3 Lecture

- **Le palier 5 (rc) est confirmé sur un jeu neuf** : il double les réponses justes (13,7 → 28/32) sans aucune réponse non
  conclue, et ses trois passages sont identiques. La V0.9 l'avait mesuré sur le jeu 3 (9 → 28,3/35) ; le jeu 4 le
  confirme sur des extraits que personne n'avait vus.
- **Les candidats V0.10 ne montrent pas de gain démontré** : +2 sur le jeu 4, −2 sur le jeu 3, aucun des deux
  significatif. Les différences portent sur 9 questions ; l'ablation par drapeau (§ 2.4) cherche lequel aide et lequel nuit.
  Recommandation : **ne pas les activer en bloc**.
- **qwen3.6** donne +3 réponses justes (non significatif), mais il double la latence médiane et triple la p95 (74 s).
  Il ne remplace pas gpt-oss-20b pour l'Assistant interactif. La production n'a pas été modifiée.

### 2.4 Ablation (9 questions où rc et cand diffèrent, 2 passages par drapeau)

Jeu `evals/ablation_v010.json` : les 9 questions où rc et cand différaient. 2 passages par configuration, entrelacés,
13 h 09 à 13 h 36 ; note `reports/score-ablation.json`. Chaque drapeau est ajouté **seul** au palier 5.

| Question | rc | cand | +WIDEN | +CLARIFY | +CITE_REPAIR |
|---|---|---|---|---|---|
| x-hom-02 | 2/2 | 2/2 | 2/2 | 1/2 | 1/2 |
| x-fren-01 | 0/2 | 0/2 | 1/2 | 0/2 | 0/2 |
| x-fren-02 | 1/2 | 1/2 | 1/2 | 2/2 | 1/2 |
| x-multi-03 | 1/2 | 2/2 | 1/2 | 0/2 | 0/2 |
| x-abs-03 | 2/2 | 1/2 | 0/2 | 2/2 | 1/2 |
| y-doc-08 | 1/2 | 2/2 | 2/2 | 1/2 | 2/2 |
| y-doc-11 | 0/2 | 2/2 | 1/2 | 0/2 | 0/2 |
| y-prem-03 | 1/2 | 1/2 | 1/2 | 2/2 | 1/2 |
| y-amb-01 | 0/2 | 2/2 | 1/2 | 2/2 | 1/2 |
| **total** | 8/18 | 13/18 | 10/18 | 10/18 | 7/18 |

Lecture :

- Ces questions ont été choisies **parce qu'elles variaient**. Les écarts de la série tiennent surtout à la variabilité
  du modèle sur des questions instables.
- La « régression systématique » de x-fren-02 (rc 3/3 contre cand 0/3 dans la série) ne se reproduit pas : 1/2 de part
  et d'autre. Les drapeaux ne changent ni l'invite ni la liste des outils (vérifié dans le code).
- Aucun drapeau ne nuit de façon nette.
- Seul effet cohérent avec sa conception : CLARIFY résout la question ambiguë y-amb-01 (2/2). Il a déjà montré
  0 faux déclenchement sur 535 questions.
- WIDEN aide en partie la récupération manquée (y-doc-11) mais peut ramener un extrait voisin plutôt que le bon
  (x-multi-03 dans la série).
- **Décision** : aucun drapeau ne montre de gain démontré ; tous restent désactivés. CLARIFY est le premier
  candidat à une mesure dédiée sur davantage de questions ambiguës (le jeu 4 n'en compte que 2).

## 3. Données (chantier 3) — réel

| Mesure | Valeur |
|---|---|
| Concordance avec un oracle Python indépendant (n'importe pas `fygo`), cas des ventes synthétiques (612 lignes, 12 doublons, manquants, 1 aberrante) | **46/46 en CSV, 46/46 en XLSX** (refait par le coordinateur) |
| Falsification d'un chiffre dans le journal de calcul | détectée (`verify` : code 2) |
| `fygo data analyse` | 0,07 à 0,09 s ; 32 à 34 Mo de RSS |
| Assistant réel (gpt-oss-20b), question d'analyse, 4 séries de 3 avec le code corrigé entre les séries | série 1 : 0/3 → série 4 : **3/3** en CA net ; 50 chiffres cités sur 60 (les manques sont des omissions, pas des erreurs) ; aberrante signalée 3/3 ; 0 chiffre faux sur les 12 essais |
| Latence de l'Assistant sur l'analyse | 20 à 24 s ; 4 à 6 appels du modèle |

## 4. Inférence — décodage spéculatif n-grammes (réel, instance isolée :8086, gpt-oss-20b, 3 répétitions)

| Configuration | Mémoire GPU | Recopie d'un extrait | Synthèse documentaire | Conversation |
|---|---|---|---|---|
| sans | 11,64 Gio | 75,5 t/s | 75,5 t/s | 75,8 t/s |
| `ngram-simple` | 11,69 Gio | **106,4 t/s** (+41 %) ; 87/433 jetons d'ébauche acceptés | 85,6 t/s (+13 %) | 75,4 t/s (0 %) |
| `ngram-mod` | 11,70 Gio | 87,1 t/s (très variable : 71 à 166) | 162,4 t/s (dépend des répétitions entre requêtes) | 79,6 t/s |

Limites :

- les sorties ne sont pas identiques bit à bit à la référence, mais la référence ne l'est pas non plus d'une répétition à
  l'autre (non-déterminisme du moteur), donc l'identité n'est pas démontrable ;
- `ngram-mod` profite des répétitions entre requêtes : son gain sur une invite réelle est imprévisible ;
- mesure sur des invites courtes : à refaire sur la charge réelle de l'Assistant avant de décider.

## 5. Modèles et routage (repris, docs/LABO-MODELES.md et docs/MODELES-V09.md ; rien de nouveau n'a été téléchargé)

| Modèle | Mémoire | Débit | Premier jeton | Chargement |
|---|---|---|---|---|
| gpt-oss-20b | 11,6 Gio | 75,8 t/s (dispersion 0,7 %) | 0,09 s | 4,0 s |
| qwen3.6-35b-a3b | 20,9 Gio | 61,7 t/s (0,1 %) | 0,05 s | 8,0 s |
| gpt-oss-120b | 60,0 Gio | 51,1 t/s | — | **21,4 s** ; ne peut pas cohabiter avec les deux autres (≈ 59 Gio libres) |

Concurrence (`parallel = 1`) :

- deux requêtes sur le **même** modèle font la queue (premier jeton 2,3 à 3,3 s au lieu de 0,11 s) ;
- sur **deux modèles différents**, elles partagent le GPU : premier jeton 0,14 s, chaque génération environ 30 % plus lente,
  débit total 71 t/s.

Qualité documentaire de qwen3.6 dans l'Assistant : configuration `rcq`, § 2.

Le routage conseillé (V0.8) n'a choisi le meilleur modèle mesuré que dans 30 % des cas : **il ne doit pas devenir automatique**.
Le choix du modèle de production n'a pas été modifié.

## 6. Missions (réel, essai isolé, repris du chantier missions : docs/MISSIONS-V010.md § 4)

7 cas réels sur 7 conformes (reprise après SIGKILL sans double exécution, suspension, annulation entre deux étapes,
confirmation des opérations sensibles). Un défaut de qualité (relecteur) et un défaut d'état (étape en échec) ont été
constatés ; le second est corrigé (commit 55b1eb3).

## 7. Création d'images (réel, chantier creative : docs/CREATIVE-EDITION.md)

| Opération (832 × 1216, Z-Image Turbo, sd-cli Vulkan) | Temps | Fidélité hors zone éditée |
|---|---|---|
| Inpainting masqué | 32 à 34 s | ≈ 40,5 dB (PSNR), pixels hors masque préservés |
| Variante | 18 à 23 s | — |
| Outpainting | 39 à 44 s | image d'origine conservée au centre |
| Agrandissement | Lanczos + raffinement | pas une super-résolution IA |

Mémoire : +4 à 5 Gio de VRAM et +6 Gio de GTT pendant l'opération ; contrôle d'admission mémoire existant.

## 8. Portail (réel, navigateur Firefox sans tête, essai :8099)

- 50 services, 0 rejet ; état mesuré en direct (28 actifs, 21 en ligne de commande, 1 arrêté : `fygo-watch.timer`
  inactif en production, constat réel) ;
- 12 catégories affichées ; recherche par usage (« analyser un fichier » → FYGO Data, « modifier une image » →
  édition d'images) ; 0 lien externe ; 5 pages liées répondent ;
- défauts trouvés au navigateur et corrigés : « Dépend de » affichait `[object HTMLSpanElement]` (défaut hérité de la
  V0.9) ; la version affichée était « V0.8 » sur la branche V0.10.

## 9. Variabilité et tests instables

- La relance de la suite complète reste stable (579 tests). L'erreur intermittente de la V0.9 n'a pas été reproduite
  (3 sur 3 propres dans cette mission, 7 sur 8 au total).
- La référence du moteur n'est pas déterministe d'une répétition à l'autre (§ 4) : toute comparaison de qualité se fait
  par répétitions, jamais sur un passage.
