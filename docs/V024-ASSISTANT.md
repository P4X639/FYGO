# V0.24 — Chantier A : Assistant, jeu indépendant n° 13 et comparaison de trois modèles locaux

## Protocole

- **Jeu n° 13 :** 40 questions, gelé avant toute mesure (commit ef736a1, SHA-256 a7ec18af…).
  - Extraits tirés au hasard (graine 20261127), hors des oracles des jeux 1 à 12 et de leurs voisins.
  - Clés vérifiées dans les oracles : 40/40.
  - Indépendance : 0 refus, 8 signalements de gabarit.
  - Répartition 10/8/6/4/4/3/3/2 : documentation anglaise, doc FYGO, fausse prémisse, deux volets, sans réponse, générale,
    plusieurs passages, ambiguë.
- **Configuration :** rc5, identique à la production. Adaptateur d'essai sur :8094, avec une copie de la base
  (`~/experiments/fygo-v024-eval/var`).
- **Modèle :** forcé par `FYGO_CHAT_MODEL_FORCE`, une variable d'essai absente par défaut.
- **Contrôle du modèle servi :** journal d'évènements `chat_assistant` ; 80 réponses servies par modèle comparé.
- **Score :** `evals/v012_score.py`, avec la base d'évaluation désignée (`FYGO_EVAL_DB`).
- **Matériel :** sous verrou GPU, avec garde thermique (GPU 95 °C, CPU 95 °C, NVMe 85 °C), jamais déclenchée.
  - Pics mesurés : GPU 91 °C, CPU 94,4 °C, 132 W.

**Incident de protocole, corrigé :** au premier banc, le forçage n'agissait pas sur le parcours rc5 (`chat/experimental.py`).
Les 6 passages de ce banc ont tous été servis par gpt-oss-20b, ce que confirment 240 évènements sur 240. Ils sont comptés
**comme 6 passages du 20b**, et non comme une comparaison. Correctif : a3c2bfe. Second banc ensuite, avec le modèle servi
vérifié.

## Résultats (mesurés, 27/11/2026)

| Modèle | Passages | Justes /40 | Par passage | Fausses | Vides | Refus injustifiés | Absences inventées | Renvois justificatifs | Médiane | p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-oss-20b (production) | 6 | **35,33 (88,3 %)** | 37, 32, 35, 36, 37, 35 | 1,83 | 0 | 0,33 | 0 | 27,3 | **10,5 s** | **29,97 s** |
| qwen3.6-35b-a3b | 2 | **38,5 (96,3 %)** | 38, 39 | 0,5 | 0 | 0,5 | 0 | 29,5 | 24,0 s | 106,7 s |
| gpt-oss-120b | 2 | 34 (85,0 %) | 33, 35 | 4 | 0 | 0 | 0 | 25 | 12,8 s | 37,3 s |

**Comparaisons appariées :**
- 20b → qwen3.6 : +4,0 questions, IC 95 % [+1,0 ; +7,5], McNemar p = 0,021.
- 20b → 120b : −0,5 question, IC [−5,0 ; +3,5], p = 1,0.
- qwen3.6 → 120b : −4,5 questions, IC [−8,5 ; −1,0], p = 0,012.

**Latence de qwen3.6 :** médiane de 21 s, puis de 27 s selon le passage, **même sans la première question**. 10 questions sur
80 dépassent 60 s. La lenteur vient du modèle dans ce parcours, et non d'un rechargement.

## Verdict au regard des objectifs (fixés par le propriétaire)

| Objectif | gpt-oss-20b | qwen3.6 | gpt-oss-120b |
|---|---|---|---|
| ≥ 90 % justes | **non** (88,3 %) | oui (96,3 %) | non (85 %) |
| 0 vide, 0 absence inventée | oui | oui | oui |
| ≤ 2 refus injustifiés par passage | oui | oui | oui |
| médiane ≤ 12 s | oui | **non** (24 s) | non (12,8 s) |
| p95 ≤ 30 s | oui, de justesse | **non** (107 s) | non |

**Aucune configuration ne tient tous les objectifs.** La production n'est pas modifiée.

**Constats :**
- **Un plus grand modèle n'est pas meilleur.** Le 120b, 82 Gio, est le moins juste : 4 réponses fausses en moyenne contre 1,8
  pour le 20b.
- **qwen3.6 est le plus juste,** et c'est significatif, mais sa latence est environ 2,5 fois plus élevée.
- **Les passages varient beaucoup :** de 32 à 37 justes sur 40 avec le 20b. Deux passages ne suffisent pas pour décider à un
  point près. Le score de rc5 sur le jeu 12 (35/40 en 2 passages) concorde avec la moyenne mesurée ici sur 6 passages.

## Pistes (envisagées, non développées)

1. **Mode « approfondi » choisi par l'utilisateur.** La réponse habituelle reste le 20b, rapide. L'entrée « FYGO Assistant ·
   approfondi » servirait qwen3.6, plus juste et plus lent, et l'utilisateur la choisirait en connaissance de cause.
   L'adaptateur accepte déjà `fygo-assistant/<modèle>`. Il reste à vérifier l'affichage dans le sélecteur et à mesurer sur
   un **jeu n° 14 neuf**.
2. **Routage automatique par complexité.** Les gains de qwen3.6 portent sur 7 questions réparties entre les catégories : deux
   volets, plusieurs passages, doc FYGO, documentation, ambiguë. Une règle fondée sur ces 7 questions serait **ajustée au
   jeu 13** ; elle n'est donc pas développée cette nuit. Il faudrait des critères écrits d'abord, un jeu n° 14, puis une
   mesure de latence par catégorie.
3. **Latence de qwen3.6.** Il faudrait mesurer la part de raisonnement et de jetons générés par question, puis essayer un
   budget de raisonnement plafonné. C'est une hypothèse.

## Fichiers

- **Banc :** `evals/v024_banc_modeles.sh`.
- **Résultats bruts :** `~/experiments/fygo-v024-eval/reports-modeles/`, qui contient les 6 passages du 20b et thermo,
  `reports-modeles2/`, qui contient qwen3.6 et le 120b, et `resume-3modeles.json`.
