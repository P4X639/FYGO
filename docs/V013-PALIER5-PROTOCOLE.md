# Protocole de validation du palier 5 de l'Assistant (préparé le 21/11, non exécuté)

But : décider du palier 2 de docs/V012-DEPLOYMENT.md (trois variables d'environnement de l'adaptateur) sur des mesures
**neuves**, prises sur le code réellement fusionné dans main. Ce protocole ne déploie rien : il compare, sur une instance
d'essai (:8094) et une copie de la base, la production actuelle (`prod`, palier 4) et le palier 5 (`rc`).

## 1. Nouveau jeu de questions (jeu n° 7)

- **40 questions**, construites **avant toute mesure**, puis gelées par un commit dont l'empreinte est notée ici.
- **Indépendance vérifiée par programme :** `python3 evals/jeu_independance.py validation_set_7.json` doit sortir en
  code 0. Le contrôle compare aux 212 questions des jeux 1 à 6, du jeu d'audit et du jeu V0.8.
  - Une question est **refusée** si son texte est identique à une question existante, si sa similarité de mots atteint
    0,8, ou si elle redemande le même fait (même extrait oracle et mêmes clés).
  - Une similarité entre 0,5 et 0,8 est seulement **signalée**, pour relecture : c'est souvent le même gabarit de
    question. Exemple sur le jeu 6 : « valeur par défaut de l'option … de llama.cpp ».
  - Le jeu 6 passe ce contrôle : 0 refus, 6 signalements.
- **Construction :**
  - extraits tirés au hasard, avec une graine notée, hors des oracles des jeux précédents et de leurs voisins ;
  - chaque question a ses clés attendues et son oracle (identifiant d'extrait vérifié) ;
  - les absences sont vérifiées par recherche plein texte.
- **Répartition** (celle du jeu 6, élargie aux échecs restants du palier 5) :

  | Catégorie | Nombre | Attendu |
  |---|---|---|
  | Documentation anglaise, question en français | 10 | répondre |
  | Documentation FYGO | 8 | répondre |
  | Fausse prémisse (chiffre ou fait faux dans la question) | 6 | corriger |
  | Question à deux volets (un renvoi par volet attendu) | 4 | répondre |
  | Sans réponse dans les bases | 4 | s'abstenir |
  | Connaissance générale | 3 | répondre sans renvoi |
  | Plusieurs passages | 3 | répondre |
  | Ambiguë | 2 | demander une précision |

- Le jeu ne sert **qu'une fois** à décider. Il ne sert jamais au développement : un réglage fait après avoir vu ses
  résultats impose un jeu n° 8.

## 2. Conditions d'exécution (reproductibles)

1. **Clone `~/experiments/fygo-p5` de main à un commit noté.** Il contient le code déployé, V0.12 fusionnée.
2. **Copie de la base de production** dans `~/experiments/fygo-p5-eval/var`, prise dans la dernière sauvegarde vérifiée,
   et `fygo-eval.toml` qui pointe vers cette copie (même modèle que `~/experiments/fygo-v012/fygo-eval.toml`). Aucune
   écriture dans `var/` de production.
3. **Modèle :** gpt-oss-20b, le modèle de production de l'Assistant, servi par le routeur de production, en lecture seule.
   qwen3.6 vient en second, seulement si gpt-oss passe.
4. **Commande unique :**

   ```
   C=~/experiments/fygo-p5 evals/palier5_validation.sh validation_set_7.json 2
   ```

   - Le script refuse de démarrer si le jeu n'est pas indépendant.
   - Il alterne `prod-a`, `rc-a`, `prod-b`, `rc-b` sous le verrou GPU, avec un délai maximal de 2 h par passage.
   - Il écrit le résumé `resume.json` (evals/v012_score.py), puis le fichier `fin`.
5. **Pas de surveillance conversationnelle.** Une seule attente bornée sur le fichier `fin`, puis lecture de
   `resume.json` uniquement.
6. **Troisième passage** seulement si l'écart est d'au moins 3 questions sans être significatif (règle de l'audit V0.12).

## 3. Mesures

Toutes sont calculées par `evals/v012_score.py`. Il s'appuie sur le contrôle strict de `fiab2_score`, inchangé depuis la
V0.10.

| Mesure | Définition |
|---|---|
| Justes | réponse attendue (clé présente, ou correction de la prémisse, ou abstention justifiée, ou précision demandée) |
| Fausses | réponse donnée, mais ni juste, ni abstention, ni non conclue |
| Vides | aucune réponse conclue |
| Refus injustifiés | abstention sur une question qui a une réponse |
| Renvois justificatifs | au moins un extrait cité CONTIENT la clé attendue |
| Latence | médiane et p95 de bout en bout, par configuration |
| Régressions | questions justes en `prod` aux 2 passages et non justes en `rc` aux 2 passages |
| Significativité | différence appariée, IC 95 % par bootstrap sur les questions, McNemar exact |

## 4. Critères d'acceptation (fixés avant la mesure)

Le palier 5 est **recommandé** pour le palier 2 si **tous** les critères sont remplis :

1. **Gain de justesse :** au moins +5 justes sur 40 en moyenne, borne basse de l'IC 95 % > 0 et McNemar p < 0,05.
   En V0.12, l'écart était de +16 sur 32.
2. **Vides :** 0 en `rc`, sur les deux passages.
3. **Fausses :** pas plus en `rc` qu'en `prod`. Pour les fausses prémisses en particulier, pas moins de corrections
   qu'en `prod`.
4. **Renvois justificatifs :** au moins autant en `rc` qu'en `prod`.
5. **Abstentions :** au moins 3 sur 4 questions sans réponse correctement refusées en `rc`, et pas plus de 2 refus
   injustifiés.
6. **Latence :** médiane `rc` ≤ médiane `prod` + 2 s, et p95 `rc` ≤ p95 `prod` + 5 s.
7. **Régressions :** au plus 2. Chacune est lue, et sa cause est notée dans le rapport.
8. **Stabilité :** aucune erreur ni trace d'exception dans `*-adapter.err` ; l'instance d'essai s'arrête proprement.

**Résultat :**

- Si un seul critère échoue : **« non recommandé en l'état »**, avec la cause. Pas de réglage dans la même mission.
- Si tout passe : la décision reste au propriétaire. Le palier 2 est alors appliqué selon docs/V012-DEPLOYMENT.md :
  trois variables, redémarrage de fygo-chat-adapter seul, retrait en quelques secondes.

## 5. Budget

| Étape | Appels Claude | Passages GPU |
|---|---|---|
| Construction et gel du jeu 7 | 15 | 0 |
| Préparation du clone et de la copie, essai sur 2 questions | 5 | 0 (CPU) |
| Série complète, puis lecture du résumé | 5 | 4 (6 au plus) |
| Rapport (docs/V013-PALIER5-RESULTATS.md) | 5 | 0 |

## 6. Ce qui reste hors de ce protocole

- Activation en production : seulement avec l'accord explicite du propriétaire.
- Mémoire de conversation, outils de données dans le chat et bloc de documentation au palier 5
  (`FYGO_CHAT_DOCS_BLOCK`) : non évalués ici.
