# V0.21 — Assistant rc5 : analyse du p95 de rc4, parcours rapide / approfondi, validation sur le jeu n° 11

**Verdict (protocole docs/V013-PALIER5-PROTOCOLE.md, appliqué strictement) : rc5 remplit les 8 critères et les objectifs
du propriétaire sur le jeu n° 11 gelé** — 37,5/40 justes (37 et 38), 0 refus injustifié, 0 vide, 0 absence inventée,
médiane 11,0 s, p95 28,6 s (prod : 11,4 / 26,9 s ; rc4 : 11,1 / 38,5 s). **Recommandé pour le palier 5, sur accord
explicite du propriétaire ; rien n'est activé.** Réserve : l'écart de justesse rc4 → rc5 (+1,5) n'est pas significatif ;
le gain de rc5 est la latence, obtenue par les plafonds de jetons (le budget par parcours ne s'est jamais déclenché, § 5).

Mesuré = exécution réelle (instance d'essai :8094, copie de la base `~/experiments/fygo-p5-eval/var`, gpt-oss-20b servi par
le routeur de production, `ubatch = 2048`). Simulé = tests unitaires (faux modèle). Envisagé = non développé.

## 1. Jeu n° 11, gelé avant tout développement

- `evals/validation_set_11.json`, 40 questions, commit seul f14baa9, SHA-256
  `7419eddd3b46828acb0cb1a1bcbc8ba368b3de1469a8748a1b015e765f5552cf`.
- Tirage `evals/tirage_jeu11.py`, graine 20261128 : oracles des jeux 1 à 10, du jeu d'audit, du jeu V0.8 et de
  base_choice_dev exclus avec leurs voisins (±2) — 274 oracles, 1 083 extraits écartés ; veille-ia écartée.
- Construction `evals/construction_jeu11.py` : clés vérifiées par programme dans les oracles (0 échec), chaque volet dans
  son extrait ; absences vérifiées en plein texte (0 occurrence : `kv-dedup-ratio`, `titlewords`, `ADR-212`,
  `draft-swap-interval`).
- Indépendance (`evals/jeu_independance.py`) : code 0 contre 404 questions. Au premier contrôle, 2 questions générales
  étaient identiques au jeu 9 ; remplacées **avant** le gel et toute mesure. Rapport : `evals/validation_set_11-independance.json`.
- Répartition 10 / 8 / 6 / 4 / 4 / 3 / 3 / 2, comme aux jeux 9 et 10.

## 2. D'où vient le p95 de rc4 (jeu 10, 2 passages, 80 questions ; `evals/decomp_latence.py`, sans GPU)

Chaque question est découpée en : tour 1 (choix de la base et première requête), tours suivants (recherches reformulées),
appels après la dernière recherche (conclusion, conclusion forcée, révision P3), revérification v2, et temps hors modèle
(recherche hybride, reclassement, contrôles). Résultat brut : `evals/reports-p5-jeu10-decomp-rc4.json`.

| Poste (moyenne, s) | Questions ≤ médiane | Toutes | Queue (≥ p90, 9 questions) |
|---|---|---|---|
| Durée totale | 6,7 | 15,7 | **44,3** |
| Tour 1 (choix de la base, 1re requête) | 2,1 | 2,6 | 7,1 |
| Tours suivants (reformulations) | 0,4 | 2,5 | 7,1 |
| Après la dernière recherche (conclusion / forcée / révision) | 2,8 | 5,7 | **13,4** |
| Revérification v2 | 0 | 2,5 | **12,3** |
| Hors modèle (RAG, reclassement, contrôles) | 1,5 | 2,4 | 4,4 |
| Recherches / appels au modèle | 0,9 / 2,2 | 1,7 / 3,6 | 3,3 / 6,6 |
| Jetons générés | 295 | 703 | 2 181 |

Constats :

1. **La revérification v2 n'est presque jamais acceptée** : 0 reprise gardée sur 27 déclenchements (développement rc4 et
   jeu 10, événements `chat_recheck2_answer`), puis 2 sur 15 au passage de dev rc5 et 0 sur 12 au jeu 11 : 2 sur 54 au total. Elle coûte 10 à 27 s sur 5 des 9 questions de la queue, toutes des fausses
   prémisses ou des volets dont la réponse de correction est prise pour une abstention. La baisse des refus de rc4 vient
   donc de l'indice de base, pas de la revérification.
2. **La conclusion forcée** après quatre recherches raisonne en effort par défaut : 7 à 31 s (j-volets-02).
3. **Boucles de raisonnement** : 4 tours sur 872 dépassent 1 536 jetons (45 à 61 s pour un seul appel ; j-fygo-01 :
   45 s au tour 1, 14 000 caractères de raisonnement). Rares, mais chacun suffit à faire le p95.
4. Les reformulations dans la mauvaise base (7 s dans la queue) restent, malgré l'indice.
5. Chargement : aucun dans les passages (modèle chaud) ; l'inférence est le poste dominant, pas la recherche (≤ 4,4 s).

## 3. rc5 = rc4 − revérification v2 + conclusion rapide + budget de bout en bout

Code `chat/experimental.py`, désactivé par défaut ; tests `tests/test_v021_rc5.py` (4 tests, faux modèle).

- **Version de développement** : sans revérification v2 (constat 1) ; corrigée après le dev (§ 4).
- **`FYGO_CHAT_FAST_CONCLUDE=1`** : premier essai de conclusion forcée plafonné à 2 048 jetons, effort par défaut (version
  de dev : effort « low », abandonné, § 4) ; tronqué → second essai « low », inchangé.
- **Revérification v2 sous budget** : rétablie (`FYGO_CHAT_RECHECK_V2=1`), tentée seulement si moins de 20 s se sont
  écoulées (avec `FYGO_CHAT_DEADLINE=1`).
- **`FYGO_CHAT_DEADLINE=1`, parcours rapide / approfondi** : question à un volet → parcours rapide, budget 18 s ; deux
  volets ou plus → parcours approfondi, 26 s. Passé le budget, plus aucun outil : conclusion directe (événement
  `chat_deadline`). Chaque tour d'outil est plafonné à 2 048 jetons ; un tour tronqué sans appel d'outil part en
  conclusion forcée.
- Inchangé : indice de base, révision P3 rapide, P1 à P4, renvois étiquetés, second essai de conclusion.
- Configuration rc5 : `FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1
  FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1`.
- Envisagé, non développé : indice de base dès la première recherche faible (il faut exposer le score de reclassement au
  tour d'outil).

## 4. Développement (dev_rc5 : 36 questions consommées — dev_rc4 + 12 du jeu 10 ; un passage, 26/11 00 h 52 → 01 h 25)

| dev_rc5 | rc4 | rc5, version de dev |
|---|---|---|
| Justes /36 | 26 | 24 |
| Refus injustifiés | 5 | 9 |
| Absences inventées | 1 | 0 |
| Médiane / p95 | 20,5 / 61,2 s | 18,4 / 35,3 s |

McNemar p = 0,79. Lecture : le p95 baisse, mais les refus montent. Le budget par parcours ne s'est jamais déclenché ;
la conclusion forcée en effort « low » s'abstenait plus (j-prem-01, j-prem-03), et la revérification v2 avait gardé
2 reprises dans le passage rc4. **Correction unique** (commit dédié), non revalidée sur le dev faute de budget GPU :
effort par défaut pour la conclusion (plafond 2 048 jetons conservé) et revérification v2 rétablie sous 20 s. Puis gel.
Le passage de dev prévu à 23 h 45 n'avait pas démarré (interruption de session) : relancé à 00 h 52.

## 5. Jeu n° 11 (2 passages alternés prod / rc4 / rc5, 26/11 01 h 39 → 03 h 23)

`C=$PWD evals/rc5_serie.sh validation_set_11.json 2 "prod rc4 rc5" ~/experiments/fygo-p5-eval/reports-jeu11`, sous verrou
GPU et garde thermique ; 6 fichiers `*-adapter.err` vides, :8094 arrêté. Entre les passages, attentes de 4 à 14 min : le
verrou GPU était pris par les autres chantiers (aucun chevauchement GPU ; une charge CPU des autres chantiers n'est pas
exclue). Résultats bruts : `evals/reports-p5-jeu11/` (6 rapports, résumé, détail, indépendance, journal).

| Mesure | prod (palier 4) | rc4 | **rc5** |
|---|---|---|---|
| **Justes /40** (par passage) | 12,5 (13, 12) | 36 (38, 34) | **37,5 (37, 38)** |
| Fausses | 6,5 | 1,5 | 2,5 |
| Vides | 8 | 0 | **0** |
| Refus injustifiés (par passage) | 0 et 0 | 1 et 2 | **0 et 0** |
| Absences inventées | 0,5 | 0 | **0** |
| Sans réponse : abstentions justes /4 | 2,5 | 4 | 4 |
| Fausses prémisses corrigées /6 | 1 et 0 | 5 et 3 | 3 et 5 |
| Deux volets justes /4 | 1 | 3,5 | 4 |
| Citations exactes / réponses citées | 6,5 / 8 | 28,5 / 29 | 30 / 30 |
| Renvois justificatifs | 5 | 27,5 | **29** |
| Renvoi invalide / sans fondement | 11,5 / 19,5 | 1 / 2,5 | 0 / 2 |
| **Médiane** | 11,4 s | 11,1 s | **11,0 s** |
| **p95** | 26,9 s | 38,5 s | **28,6 s** |

| Comparaison | Écart | IC 95 % | McNemar | Régressions |
|---|---|---|---|---|
| prod → rc4 | +23,5 | [18,5 ; 28,5] | p < 0,001 (47 contre 0) | 0 |
| **prod → rc5** | **+25,0** | **[20,0 ; 30,0]** | **p < 0,001 (50 contre 0)** | **0** |
| rc4 → rc5 | +1,5 | [−2,0 ; 5,0] | p = 0,55 (7 contre 4) | — |

Mécanismes déclenchés (événements de la copie de la base) : indice de base 10 et 13 fois ; revérification v2 3 et 3
fois, 0 reprise gardée ; budget par parcours **0 fois** ; conclusions forcées 3 et 4 (rc5). La baisse du p95 (38,5 →
28,6 s) vient donc des plafonds de 2 048 jetons (tours d'outil et conclusion forcée), pas du parcours rapide / approfondi.

## 6. Les 8 critères (rc5 contre prod)

| # | Critère | rc5 |
|---|---|---|
| 1 | ≥ +5, borne basse > 0, p < 0,05 | rempli (+25,0 ; [20 ; 30] ; p < 0,001) |
| 2 | 0 vide | rempli |
| 3 | Fausses ≤ prod ; prémisses ≥ prod | rempli (2,5 contre 6,5 ; 3 et 5 contre 1 et 0) |
| 4 | Renvois justificatifs ≥ prod | rempli (29 contre 5) |
| 5 | ≥ 3/4 abstentions justes, ≤ 2 refus injustifiés par passage | rempli (4/4 ; 0 et 0) |
| 6 | Médiane ≤ prod + 2 s ; p95 ≤ prod + 5 s | rempli (11,0 ≤ 13,4 ; 28,6 ≤ 31,9) |
| 7 | ≤ 2 régressions | rempli (0) |
| 8 | Fichiers d'erreur vides, arrêt propre | rempli |

Objectifs du propriétaire : ≥ 35/40 (37,5), ≤ 2 refus par passage (0), 0 vide, 0 absence inventée, médiane ≤ 12 s
(11,0), p95 ≤ 30 s (28,6) : **tous atteints**. rc4, à titre de témoin, échoue encore au critère 6 (p95 38,5 > 31,9).

**Températures** (thermo.jsonl, un point / 2 s, 3 493 points) : GPU 87 °C au plus (médiane 74 °C), CPU 89,6 °C,
131 W ; dev : GPU 87, CPU 90 °C. Garde thermique (95 °C GPU / 98 °C CPU sur 30 s) jamais déclenchée.

Limites : jeu 11 désormais consommé ; une seule série de 2 passages ; la correction n'a été vue que par le jeu 11 (sans
réglage après lecture) ; le budget par parcours est du code dormant (jamais atteint, mesuré) ; prod est la copie de la base
du 23/11 avec l'ancienne indexation de fygo-docs.

## 7. Reproduire / activer (NON exécuté)

```
cd ~/experiments/fygo-v021-rc5                   # fygo-eval.toml (non commité) → copie de la base, routeur :8080
sha256sum evals/validation_set_11.json           # 7419eddd…5552cf
python3 evals/jeu_independance.py validation_set_11.json          # code 0
python3 evals/decomp_latence.py ~/experiments/fygo-p5-eval/var/fygo.db RAPPORT.json…
C=$PWD evals/rc5_serie.sh validation_set_11.json 2 "prod rc4 rc5" DOSSIER

# Palier 5, seulement sur accord explicite du propriétaire, après fusion :
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1
systemctl --user restart fygo-chat-adapter
# retour : systemctl --user revert fygo-chat-adapter && systemctl --user restart fygo-chat-adapter
```
