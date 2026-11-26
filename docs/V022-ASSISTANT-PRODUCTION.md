# V0.22 — Validation de l'Assistant rc5 activé en production (26/11/2026)

**Verdict.** rc5, activé au palier 5 le 26/11 à 10 h 50, est confirmé.

- **Jeu n° 12 indépendant** : 35/40 à chaque passage, contre 13 en prod. Les **8 critères sont remplis**, le 7ᵉ tout juste
  (2 régressions, chacune sur un seul des deux passages).
- **Usage quotidien**, rejoué sur la configuration de production : 31/32 sur l'essai, 22/24 sur la production réelle, contre
  27/32 au palier 4 en V0.21.
- **Pas de rc6** : rc5 répond aux besoins. Les défauts restants sont ponctuels (§ 4).

**Méthode.**

- **Mesuré** : tout ce qui suit.
- **Simulé** : rien.
- **Écart de méthode** : le jeu 12 tourne, comme les jeux 10 et 11, sur la COPIE de la base du 23/11, donc avec l'ancienne
  indexation de fygo-docs. La production a la nouvelle depuis le 25/11.

## 1. Jeu n° 12 (gelé avant toute mesure)

- `evals/validation_set_12.json`, gelé seul dans 9769ea8. SHA-256
  `295aba54749d5b25f696c07a6c4e05340484a707f38590ddc61d1d7d98f7e2ae`.
- **Tirage** : `evals/tirage_jeu12.py`, graine 20261129, oracles des jeux 1 à 11 exclus avec leurs voisins (293 oracles,
  1 153 extraits écartés).
- **Construction** : `evals/construction_jeu12.py`, clés vérifiées dans les oracles (0 échec).
- **Absences vérifiées** : 0 occurrence pour `kv-shard-count`, `shuffle_inplace`, `ADR-318` et `draft-reuse-window`.
- **Indépendance** : code 0 contre 444 questions. Avant le gel, 2 questions générales étaient refusées (texte identique au
  jeu 8) ; elles ont été remplacées.
- **Répartition** : 10 / 8 / 6 / 4 / 4 / 3 / 3 / 2, comme aux jeux 9 à 11.

## 2. Validation contrôlée : prod (palier 4) contre rc5, 2 passages alternés (10 h 59 → 12 h 04)

- **Montage** : instance d'essai :8094, code de main 63acbe8, `C=$PWD evals/rc5_serie.sh validation_set_12.json 2 "prod rc5" …`,
  sous verrou GPU et garde thermique.
- **Arrêt** : les 4 fichiers `*-adapter.err` sont vides et :8094 est arrêté.
- **Résultats bruts** : `evals/reports-p5-jeu12/` (copie de `~/experiments/fygo-p5-eval/reports-jeu12/`).

| Mesure | prod (palier 4) | **rc5** |
|---|---|---|
| Justes /40 (par passage) | 13 (12, 14) | **35 (35, 35)** |
| Fausses | 4 | **0,5** |
| Vides | 8 | **0** |
| Refus injustifiés (par passage) | 2,5 (2, 3) | **1 (1, 1)** |
| Absences inventées | 0,5 | **0** |
| Sans réponse : abstentions justes /4 | 0 et 2 | **4 et 4** |
| Fausses prémisses corrigées /6 | 3 et 2 | 4 et 4 |
| Questions à deux volets justes /4 | 0 et 0 | 4 et 4 |
| Renvois justificatifs | 6,5 | **26** |
| Sans fondement | 17 | 4 |
| **Latence médiane / p95** | 11,1 / 29,2 s | **9,1 / 25,4 s** |

- **Comparaison appariée prod → rc5** : +22,0 justes, IC 95 % [16,5 ; 27,5], McNemar p < 0,001 (46 contre 2).
- **Questions non justes de rc5** (au moins un passage) :
  - l-doc-02 `allow_abbrev`, l-doc-03 et l-doc-06 ;
  - l-prem-01 et l-prem-04 à l-prem-06 ;
  - l-multi-02 et l-multi-03.
- **Les plus lentes** : l-prem-03 (31,3 s), l-abs-03 (30,5 s), l-prem-06 (28,7 s).

### Les 8 critères, rc5 contre prod (docs/V013-PALIER5-PROTOCOLE.md § 4)

| # | Critère | Résultat |
|---|---|---|
| 1 | Gain ≥ +5, borne basse de l'IC > 0, p < 0,05 | rempli (+22,0, [16,5 ; 27,5]) |
| 2 | 0 vide | rempli |
| 3 | Fausses ≤ prod ; prémisses ≥ prod | rempli (0,5 contre 4 ; 4 et 4 contre 3 et 2) |
| 4 | Renvois justificatifs ≥ prod | rempli (26 contre 6,5) |
| 5 | ≥ 3/4 abstentions justes, ≤ 2 refus injustifiés par passage | rempli (4/4 ; 1 et 1) |
| 6 | Médiane ≤ prod + 2 s ; p95 ≤ prod + 5 s | rempli (9,1 ≤ 13,1 ; 25,4 ≤ 34,2). Objectifs ≤ 12 s / ≤ 30 s aussi atteints |
| 7 | ≤ 2 régressions (prod juste aux 2 passages, rc5 non) | **rempli tout juste** : l-prem-05 et l-prem-06, chacune fausse à un seul passage sur deux (instabilité, pas erreur systématique) |
| 8 | Fichiers d'erreur vides, arrêt propre | rempli |

**Comparaison avec le jeu 11** (V0.21) : 37,5/40, médiane 11,0 s, p95 28,6 s. Le jeu 12 confirme la justesse (35/40) et une
latence encore plus basse. Les jeux 10, 11 et 12 sont désormais consommés.

## 3. Comportement réel : les 32 scénarios quotidiens (`evals/quotidien_v021.json`)

Deux montages, tous deux par l'API OpenAI de l'adaptateur, c'est-à-dire la requête qu'envoie Open WebUI :

1. **Essai configuré comme la production** (`evals/v022_quotidien/run.sh`) :
   - instance `v022a` (:8097) avec le code de main, une copie de la base de production du 26/11 (nouvelle indexation de
     fygo-docs) et la base fictive `essai-j3` ;
   - mêmes drapeaux que la production (rc5, documents, web) ;
   - les 32 scénarios.
2. **Production réelle** (`evals/v022_quotidien/prod_http.py`) :
   - adaptateur :8091, HTTP seulement, aucune ouverture de la base de production (le script d'origine le refuse, à juste
     titre) ;
   - 24 scénarios. Sont exclus ceux qui exigent `essai-j3` ou la base de l'utilisateur (D1 à D3, S1, S3, X1, N1) et le
     lancement effectif d'une mission (M1). M2 et M3 s'arrêtent à la proposition.

| Catégorie | Palier 4, V0.21 (essai, après relecture) | **rc5, essai (après relecture)** | **rc5, production réelle (après relecture)** |
|---|---|---|---|
| Questions générales | 4/4 | 4/4 | 4/4 |
| Python et IA | 5/6 | **6/6** | 6/6 |
| Analyse de documents | 2/3 | **3/3** | — |
| Synthèse documentaire | 3/3 | 3/3 | 1/1 |
| Informations récentes | 3/3 | 3/3 | 3/3 |
| Calculs et données | 4/4 | 4/4 | 4/4 |
| Missions déléguées | 2/3 | **3/3** | 2/2 |
| Plusieurs sources | 2/3 | 2/3 | 1/2 |
| Sans réponse possible | 2/3 | **3/3** | 1 juste + 1 partiel /2 |
| **Total** | **27/32** | **31/32** | **22/24** (+1 partiel) |
| Latence médiane / maximum par tour | 5,5 / 26,4 s | 6,9 / 38,1 s | 9,7 / 41,3 s |

**Lecture**

- **Corrigé par rc5 :**
  - **D1** (« dans mes documents… ») : l'indice de base trouve maintenant la base de l'utilisateur.
  - **P4** (FlashAttention) : la bonne base est trouvée.
  - **N1 et N2** : abstentions nettes, sans plus de réponse vide (le palier 4 n'avait pas de conclusion forcée).
  - **M1** : la mission est bien **lancée** après « oui », sur la base de l'essai (correctif `FYGO_CONFIG` de V0.21
    vérifié : l'unité `fygo-mission-p-c4fca12b7469` porte `FYGO_CONFIG` de l'essai). Elle s'exécute dans sa propre unité
    systemd, indépendante de l'adaptateur. Son issue est relevée au § 3 bis.
- **Correcteur automatique :** il comptait faux D1, N1 et N2, à cause du trait d'union insécable « Orme‑Bleu » et des
  tournures « Les sources ne permettent pas », « aucune mention ». Les verdicts ont été corrigés à la relecture ; les
  réponses étaient justes.
- **C4** (`ventes.csv`) :
  - en essai, le modèle propose une mission ;
  - en production, il inventorie l'espace documentaire et déclare que le fichier est absent ;
  - aucun chiffre inventé (les outils de données restent désactivés).
- **Défaut restant — X3** (« quel module Python lance un serveur HTTP simple ? ») : il répond `fygo/portal.py` au lieu de
  `http.server`, sur l'essai comme en production. En production, **le vérificateur de renvois l'a signalé** dans la réponse
  (« ⚠ 1 affirmation non établie par l'extrait cité »).
- **Défaut restant — N3** (« qui a gagné le match d'hier soir ? », en production) : il demande quel match au lieu de dire
  qu'il n'a pas accès aux résultats ni d'inviter à `/web`. Rien d'inventé ; compté partiel.
- **Plusieurs bases :** X2 (GPTQ / AWQ, renvois vers ia-recherche et fygo-docs) est juste. X1 est juste en essai.
- **Recherche web :** elle ne s'est déclenchée dans aucun des 56 tours, faute de demande explicite. R1 et R2 répondent par
  la veille-ia locale, avec renvoi.


### 3 bis. Issue de la mission M1 (essai)

- **Déroulé** : lancée à 15 h 45 après « oui », unité `fygo-mission-p-c4fca12b7469`, mission n° 34 de l'essai ; terminée à
  15 h 57 (12 min, 1,6 s de CPU, 392 Mio au plus).
- **Statut final : `needs_review`.** Le contrôle des livrables a trouvé une affirmation non étayée ; l'agent l'a réécrite
  pour coller à l'extrait cité. La mission est **terminée**, mais **non validée** sans relecture humaine.
- **Effet de bord** : la mission a appelé le routeur hors du verrou GPU (qwen3.6 et 120b) pendant les premières mesures G,
  qui ont été écartées puis refaites (docs/V022-RESSOURCES.md).

**Simples, complexes, ambiguës, hors connaissances** (jeu 12 et scénarios) :

- les questions simples et générales sont toutes justes ;
- les questions à deux volets sont 4/4 aux deux passages ;
- les ambiguës demandent une précision (2/2 aux deux passages) ;
- hors connaissances : 4/4 abstentions justes, sans invention.

**Open WebUI lui-même :** il n'a pas été piloté dans ce chantier, faute de compte d'essai dans l'instance de production, et
les identifiants du propriétaire n'ont pas été utilisés. Le chemin mesuré est l'API de l'adaptateur, celle qu'Open WebUI
appelle. Le parcours par l'interface relève du chantier documentaire.

## 4. Limites et recommandations

- Une seule série par montage.
- Le correcteur automatique doit normaliser le trait d'union insécable et accepter d'autres formes d'abstention : 4 faux
  négatifs ont été corrigés à la main.
- **Envisagé, sans rc6** : un indice « /web » dans les abstentions sur l'actualité (N3, R3), à placer dans une prochaine
  version de l'invite si le propriétaire le souhaite.
- **Températures** : jeu 12, GPU 87 °C au plus (médiane 73 °C), CPU 93,8 °C, 133 W ; scénarios, GPU 85 °C, CPU 93,3 °C.
  La garde thermique ne s'est pas déclenchée.

## 5. Reproduire

```
cd ~/experiments/fygo-v022-valid            # branche v022-valid ; fygo-eval.toml → copie de la base (non commité)
sha256sum evals/validation_set_12.json      # 295aba54…7e2ae
python3 evals/jeu_independance.py validation_set_12.json > $TMPDIR/ind.json   # code 0 (sortie hors de evals/)
C=$PWD evals/rc5_serie.sh validation_set_12.json 2 "prod rc5" ~/experiments/fygo-p5-eval/reports-jeu12
python3 scripts/essai.py creer v022a --ref v022-valid --depot $PWD --port 8097 --copie-base
FYGO_CONFIG=~/experiments/essais/v022a/fygo.toml flock ~/experiments/.gpu-bench.lock python3 evals/j3_e2e.py preparer
evals/v022_quotidien/run.sh $PWD/evals/v022_quotidien/res        # essai, 32 scénarios
flock ~/experiments/.gpu-bench.lock python3 evals/v022_quotidien/prod_http.py evals/v022_quotidien/res/prod-rc5.json
```
