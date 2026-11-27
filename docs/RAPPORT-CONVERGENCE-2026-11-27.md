# Mission autonome « Convergence FYGO OS V1.0 » — rapport final (27/11/2026, 19 h 10)

Propriétaire absent jusqu'à minuit. **Aucune fusion, aucun déploiement, aucun redémarrage de production, aucune
modification des bases de production, aucune installation, aucun envoi distant, aucune dépense.** 0 sous-agent.

## 1. Résumé chiffré

| Étape | Résultat | Statut |
|---|---|---|
| 1. V0.28 | A7 **31/32** après relecture (24 + 8 scénarios) ; mode approfondi ×1 : 23/24 (automatique), médiane 20,9 s ; ×2,5 : 21/24, **non retenu** ; Open WebUI vu à l'écran sur l'essai :8098 ; nettoyage fait | **réel** (instances d'essai) |
| 2. M1-C | R1, R2, R3, R4 faits ; R7 déjà résolu par L0 (vérifié) ; 5 défauts réels du parcours rc5 de production corrigés | **réel** (clone) |
| 3. Validation M1-C | 32 scénarios **32/32** après relecture (28/32 automatique), médiane 6,2 s ; 4 mutations détectées sur 4 ; base de production et base non désignée refusées (tests) ; profil conforme à l'unité réelle | **réel** ; suite complète : **partiel** (voir § 3) |
| 4. Bêta | jeu n° 14 figé (40 questions, 0 KO d'oracle, 0 refus d'indépendance), protocole Rapide / Approfondi à froid et à chaud, scénarios B1–B7, reprise R1–R5 | **préparé, non lancé** |

## 2. Branches, commits, rapports

- `~/experiments/fygo-v028`, branche **`v028`** (tête ecac401) : `docs/V028-RAPPORT.md`, `docs/V028-ESSAI-APPROFONDI.md`,
  `docs/V028-PREPARATION-ACTIVATION.md`, `docs/RECETTE-UTILISATEUR.md`, `outils/dev/claude-ntfy` (v3, catégorie « étape »).
- `~/experiments/fygo-m1c`, branche **`m1c`** (partie de `v028` 593377f ; tête : commit du rapport après ad60032) :
  `docs/M1C-RAPPORT.md`, `docs/BETA-PREPARATION.md`, `evals/validation_set_14.json`, `tests/test_m1c.py`.
- `main` (production) : seulement ETAT.md, NEXT_STEPS.md et ce rapport (documentation).
- Mesures : `evals/v022_quotidien/res/` des deux clones ; journaux : `~/experiments/fygo-v028-outils/`.

## 3. Écarts et limites, déclarés

- **Deux passages de la suite complète** au lieu d'un : le premier (`release-check`) a montré 1 échec sur 1 285 sans
  le nommer ; le second a identifié une fuite d'environnement du harnais (`test_data_v010`), corrigée et vérifiée de
  façon ciblée. `release-check` nomme désormais les tests en échec. Le passage complet **sans échec** reste à constater.
- Un seul passage par configuration mesurée : les écarts de 1 à 2 scénarios ne sont pas significatifs (X3 faux en V0.28,
  juste en M1-C : non attribué).
- La mission lancée par le scénario M1 du passage M1-C s'est terminée après la suppression de l'instance d'essai ; ses
  fichiers de sortie temporaires ont été effacés sans relecture (le verdict du scénario est conservé).
- `release-check` des clones : critères 2, 4, 5, 7 KO à cause de l'environnement du clone (dépôt `origin`, base neuve).
- Les essais anciens `~/experiments/essais/v010` et `v022o` (antérieurs à la mission) sont laissés en place.

## 4. Décisions laissées au propriétaire

1. Fusion et activation de **V0.28** (procédure et retour arrière : `docs/V028-PREPARATION-ACTIVATION.md`).
2. Intégration de **M1-C**, après V0.28 (redémarrage de l'adaptateur : le parcours rc5 gagne ses garde-fous).
3. Lancement de la **campagne de bêta** (jeu n° 14 et protocole figés).
4. Confirmer la réception des notifications ntfy identifiables sur le téléphone.
5. Facteur du mode approfondi : laissé à 1 (mesure) ; à revoir seulement avec une nouvelle mesure.

## 5. État réel de la production (vérifié à 18 h 35)

`main` 6f3789a puis commits de documentation seulement ; arbre propre ; `fygo-llm`, `fygo-ui`, `fygo-chat-adapter`,
`fygo-chat`, `fygo-search` actifs, PID inchangés depuis le début de la mission ; `health-check` VERT. Aucun processus
ni port d'essai restant (8093–8100 libres) ; seuls les conteneurs de production `fygo-openwebui` et `fygo-searxng`
tournent.

## 6. Prochaines étapes vers la V1.0

Activation de V0.28 → intégration de M1-C (suite complète en production) → campagne de bêta (J1 à J5) sur le jeu n° 14,
avec la préparation de RC1 sur CPU → RC1 → campagne J6 de 14 jours → V1.0 (pas avant la seconde quinzaine de janvier
2027, sans garantie). Avant la V1.0 : essai réel de reprise par Codex ou Gemini CLI.
