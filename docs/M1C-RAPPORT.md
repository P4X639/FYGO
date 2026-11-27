# M1-C — fiabilité des preuves (lot L2) : rapport (27/11/2026)

**Base Git.** Clone `~/experiments/fygo-m1c`, branche `m1c`, créée depuis `v028` 593377f (elle-même partie de `main`
34278a4) pour hériter des modifications de V0.28 et éviter les conflits : fusionner `v028` **avant** `m1c`.
`main` de production : 6f3789a (ETAT.md seulement depuis). **Non fusionné, rien en production.**
Périmètre : M1-R1, R2, R3, R4, R7 (rapport M1 et `docs/SYNTHESE-AUDITS-M1-M8.md`, lot L2). Aucun critère de réussite
assoupli : les seules modifications de critères sont **plus strictes** (release-check, critères 1 et 3).

## 1. Constat de départ, mesuré (M1-R1)

Les 9 fichiers de tests d'`AssistantCase` (142 tests) ont été instrumentés pour compter l'implémentation réellement servie :

| Harnais | Implémentation servie | Échecs |
|---|---|---|
| tel qu'avant M1-C (sans profil) | `Assistant` (base) : 108 appels, **0 appel de rc5** | 0 |
| profil de production rc5 | `AssistantExp` (rc5) : 105 appels | **14** |

Un premier passage « profil par l'environnement » avait affiché 174 tests réussis : un fichier de tests (`ExpCase`)
retirait `FYGO_CHAT_EXPERIMENTAL` en fin de préparation, et les fichiers suivants retombaient sur la base. Le harnais
de M1-C ne dépend plus de l'ordre des tests : profil appliqué et restauré par test.

## 2. Défauts réels de la production révélés et corrigés

| Défaut (parcours rc5 servi en production) | Correction |
|---|---|
| Appel d'outil identique réexécuté ; propositions de mission en double enregistrées | garde-fous communs `garde_outil` / `execute_garde` (`chat/assistant.py`), utilisés par les deux parcours |
| Aucun plafond par outil (hors `kb_search`) | idem (4 par réponse) |
| Aucun délai sur les outils lents : un outil bloqué bloquait la réponse | `execute_bounded` aussi en rc5 ; l'état de requête rc5, local au fil, est transmis au fil de l'outil (`contexte_fil`) |
| Validation des arguments d'outils de données et résultats transmis à `produire_fichier` absents (fonction désactivée en production) | idem |
| Proposition d'annulation ou de suspension annoncée « rien n'est **lancé** tant que… » | texte selon le type (annulé, suspendu, lancé), comme le parcours de base |

`kb_search` garde le mécanisme propre à rc5 (requêtes identiques non relancées, tours limités), celui qui est mesuré en
production : il n'est pas modifié.

## 3. Livrables par anomalie

| Anomalie | Réalisé | Preuve |
|---|---|---|
| **M1-R1** | `AssistantCase` sert **par défaut le profil de production** ; repli de base **nommé** (`PARCOURS = "base"`, 4 classes : conclusion à plat, second essai, plafond au 5e appel, crochet de données) ; `PARCOURS = "manuel"` pour les essais rc5 ciblés ; test qui vérifie l'implémentation servie ; 3 commentaires trompeurs corrigés | `tests/test_chat_assistant.py` (`TestParcoursDeProduction`, `TestParcoursDeBase`) |
| **M1-R2** | profil versionné sans secret `chat/profil.py` (10 variables, identiques à l'unité réelle : 0 écart, lu le 27/11) ; `ecarts()` ; `release-check` critère 3 échoue en cas de dérive | `tests/test_m1c.py` |
| **M1-R3** | `FYGO_EVAL_DB` obligatoire, base de production refusée (même par un lien), empreinte SHA-256 de la base lue écrite dans le résultat ; trois scripts importateurs alignés | `evals/fiab2_score.py`, `tests/test_m1c.py` |
| **M1-R4** | test d'indice de base déterministe : document à terme distinctif, aucune condition, **0 test ignoré** dans ce fichier ; `release-check` publie le nombre et les motifs des tests ignorés et échoue si un test `[production]` est ignoré | `tests/test_chat_experimental.py`, `fygo/release.py`, `tests/test_release_etat.py` |
| **M1-R7** | **déjà résolu par L0**, vérifié sans refaire : HANDOVER.md entrée de 15 lignes, ETAT.md 140 lignes, plus de préfixes « 0000 », historique archivé | réserve maintenue : essai réel de reprise par Codex ou Gemini avant V1.0 |

## 4. Les tests détectent ce qu'ils prétendent couvrir (mutations, copie jetable)

| Mutation réintroduite | Tests visés | Résultat |
|---|---|---|
| M0 témoin : code M1-C | garde-fous, missions, M1-C, indice de base (19) | OK |
| M1 : rc5 d'avant M1-C | garde-fous et missions (9), harnais M1-C | **5 échecs** : défauts détectés |
| M2 : même code, harnais d'avant | 7 | OK : **les anciens tests ne voyaient pas ces défauts** |
| M3 : notation d'avant M1-C | base d'évaluation (4) | **4 erreurs** : détecté |
| M4 : profil amputé d'une variable | profil (4) | **2 échecs** : détecté |

## 5. Tests et mesures

- Tests ciblés : 187 tests (11 fichiers d'`AssistantCase` et V0.28) et 8 tests M1-C, tous OK.
- Suite complète : un seul passage final (§ 6).
- Non-régression réelle du parcours de production modifié : 32 scénarios quotidiens rejoués sur une instance d'essai
  du code M1-C (§ 6).

## 6. Résultats de validation

**32 scénarios quotidiens, code M1-C, profil rc5** (instance d'essai `m1c`, copie de la base, adaptateur :8099 lancé avec
`chat/profil.py`, un passage, `res/m1c-32.json`, 27/11 18:34) :

| | V0.28 (même protocole) | M1-C |
|---|---|---|
| Justes, notation automatique | 21/24 + 8 (relus) | **28/32** |
| Justes après relecture | 31/32 (X3 faux) | **32/32** |
| Médiane / maximum | 5,4 s / — | 6,2 s / 37,4 s (p95 15,9 s) |

Relecture (mêmes règles qu'en V0.28) : G2 juste (réponse générale exacte ; le correcteur attend un mot absent), D1 juste
(trait d'union insécable « Orme‑Bleu »), N1 et N2 abstentions justes, C4 limite déclarée comme en production (outils de
données désactivés). X3, faux en V0.28, est juste : variation d'un passage unique, **non attribuée** à M1-C. Conclusion
prudente : **aucune régression mesurée** ; aucun gain n'est affirmé. En C4, le modèle appelle deux fois
`docspace_inventory` avec des arguments différents : le garde-fou de doublon ne bloque que les appels identiques (attendu).

### 6 bis. Passage final de `release-check` dans le clone (27/11, 18:37)

- **Critère 1 : 1 285 tests, 1 échec, 0 test ignoré** (hors bac à sable, les 15 tests ignorés du bac à sable s'exécutent).
  L'échec, `test_fast_revise…effort_low_et_plafond`, dépendait de l'ordre : `test_data_v010` préparait à la main une
  instance de test auxiliaire sans jamais exécuter ses nettoyages, et le profil rc5 appliqué par le nouveau harnais
  contaminait les fichiers suivants. **Défaut du harnais révélé par M1-C**, corrigé (ad60032) ; l'enchaînement fautif
  passe et l'environnement est propre après le module.
- **Écart déclaré à la règle « une suite complète par mission »** : un second passage de la suite seule a été
  nécessaire, `release-check` ne conservant pas le nom des tests en échec. Il nomme désormais les tests en échec.
  Aucun troisième passage : la correction ne touche qu'un test, vérifiée de façon ciblée. Le passage complet sans
  échec reste à constater lors de l'intégration.
- Critère 3 : **profil rc5 conforme** (contrôle M1-R2 exercé sur l'unité réelle). Critères 6, 8, 9, 10, 11 OK.
- Critères 2, 4, 5, 7 KO : environnement du clone (dépôt `origin` du clonage, base `var/` neuve sans mission ni score),
  comme pour la V0.28 ; ils seront vérifiés sur la production après intégration.

## 7. Anomalies résiduelles et conditions d'intégration

- Les 15 autres tests ignorés dépendent du bac à sable (bwrap, convertisseurs, Pillow) : publiés par `release-check`,
  aucun n'est marqué `[production]` ; **hors bac à sable, 0 test ignoré** (mesuré).
- `tests/test_v020_resilience.py` lit en lecture seule une **copie** de la base de surveillance de production : à
  remplacer par un jeu de données figé (M1-R3, au sens large), non fait.
- Le parcours de base reste un repli nommé ; sa suppression est une décision après la V1.0.
- Le jeu n° 14 et `tirage_jeu14.py` utilisent déjà `base_evaluee()` ; les anciens scripts de tirage (jeux 10 à 13)
  gardent leur chemin codé vers une copie (jamais la production) : non modifiés, pour garder la reproductibilité.
- **Intégration :** après V0.28, `git merge --no-ff` de `m1c` (retour arrière : `git revert -m 1`) ; aucun redémarrage
  n'est requis pour les tests, mais le parcours rc5 servi change (garde-fous) : redémarrage de `fygo-chat-adapter` ; `release-check` en production montrera la liste des tests ignorés et le contrôle du
  profil ; aucune variable de production à changer (le profil égale l'unité).
