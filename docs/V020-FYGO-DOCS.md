# V0.20 — Documentation et connaissance de FYGO (chantier B)

Branche `v020-docs` (clone `~/experiments/fygo-v020-docs`, depuis `v020`). **Rien n'est fusionné ni activé** ; la base
`fygo-docs` de production n'a pas été touchée (elle date du 18/11). Toutes les mesures portent sur des **copies** de la
base (`~/experiments/fygo-docs-eval/`).

## 1. Documentation mise à jour (testé : contrôle statique et tests ciblés)

- `docs/GUIDE.md` : portail et « À propos », Surveillance (12 onglets, nature des informations, Efficacité, ntfy
  inactif), Observatoire IA (7 onglets, collecte 7 h 40, Pistes FYGO sans action), missions (critères de sortie V0.19,
  doublons refusés, « bloquée »), section « Ce qui n'est pas activé ».
- `docs/ADMINISTRATION.md` : section 8 (versions, `/api/version`), nouvelles sections 10 à 14 — Surveillance et bilan
  (V0.20 : périodes sans mesure comptées comme interruptions ; minuteur ponctuel retiré), minuteurs et attente DNS
  (`fygo.reseau`, code 75, relance 10 min, 3 essais en 2 h), Observatoire, `ubatch = 2048` (en production depuis le 25/11,
  retour arrière), tableau des options désactivées.
- `docs/FAQ.md` : 8 questions nouvelles (version, état, trous de l'historique, Observatoire, DNS, missions terminées,
  fonctions désactivées, ubatch).
- `docs/CHANGELOG.md` : section 0.20 ; l'en-tête 0.19 disait encore « NON fusionnée » (fusionnée le 24/11).

## 2. Cohérence doc ↔ fonctionnalités réelles

`scripts/check-admin-guide.py --statique DOC…` (nouveau, n'exécute que des `--help`, n'écrit rien, utilisable sur la
production) vérifie dans tout le texte : sous-commandes `python3 -m fygo …`, options `--x` et premier argument à choix
contre l'aide réelle ; routes `http://127.0.0.1:8090/…` contre `fygo/web.py` ; fichiers `scripts/`, `docs/`, `deploy/`
cités ; options `` `[section] clé` `` présentes dans le code ou `fygo.toml`.

Écarts trouvés et corrigés :

| Écart | Correction |
|---|---|
| `docs/REFERENCE-CLI.md` (référence « générée ») ne couvrait pas 11 commandes : docspace, route, labo, ui-login, ui-sessions, ui-logout, intel, data, report-doc, resources, surveillance | régénérée par `scripts/cli-reference.py` (40 commandes) ; test qui l'exige complète |
| README : lien vers `docs/PACKAGES.md`, fichier inexistant | lien vers `docs/INSTALLATIONS.md` |
| CHANGELOG : 0.19 « NON fusionnée » | « fusionnée sur main le 24/11 » |
| GUIDE, FAQ, ADMINISTRATION : aucune mention de Surveillance, Observatoire, missions V0.19, ubatch, attente DNS, versions | sections ajoutées (§ 1) |
| FAQ « service ne répond pas » renvoyait à la section 8 pour les journaux | renvoi aux sections 8 et 10, page Surveillance |

Faux positifs écartés par le contrôleur : préfixe d'API `/v1`, commande suivie de `&&`. Vérifié après correction :
README, GUIDE, FAQ, ADMINISTRATION, CHAT, ROLLBACK, MULTI-UTILISATEURS, SECURITY, ARCHITECTURE, INTELLIGENCE cohérents.
Non fait : l'exécution réelle des blocs `sh` (`check-admin-guide.py` sans `--statique`) — elle crée une base d'essai dans
la base désignée et écrit dans `var/` du dépôt : à lancer en production par le propriétaire ou sur un aperçu.

## 3. Réindexation parallèle, incrémentale et réversible (testé sur copie)

Outil : `scripts/kb-fygo-docs.py` (inchangé sans option : mise à jour en place, comme avant) + `fygo/kbswap.py` (bibliothèque
standard). Trois modes nouveaux :

1. `--parallele [--complet]` : la future version est construite dans un **fichier SQLite à part**
   (`<données>/kb-staging/fygo-docs-next.db`, 600), jamais visible du chat pendant la construction. Les documents
   inchangés (même chemin relatif, même SHA-256 que dans `kb_docs` en service, même modèle d'embedding) y sont **copiés
   avec leurs extraits et leurs vecteurs** : non réembarqués. Les autres passent par `Knowledge.add` (contrôle de secrets
   inchangé). `--complet` réembarque tout (à utiliser si `chunk_chars` ou la structuration change).
2. `--basculer` : archive d'abord la version en service (`<données>/kb-archives/fygo-docs-AAAAMMJJ-HHMMSS.db`, 600,
   manifeste `.json` : documents, extraits, vecteurs, empreinte des contenus), puis remplace la base en **une transaction**
   (`BEGIN IMMEDIATE`) ; un lecteur (adaptateur du chat) voit l'ancienne ou la nouvelle version, jamais un mélange ; le
   cache de vecteurs de l'adaptateur est invalidé de lui-même (identifiant maximal changé). Contrôles après bascule :
   intégrité FTS5, contenu identique à la préparation. Bascule refusée si la préparation est vide.
3. `--retour ARCHIVE` : même opération depuis l'archive ; la version remplacée est archivée à son tour.

Tests ciblés : `tests/test_v020_fygo_docs.py` (8 tests : amorçage des seuls inchangés avec vecteurs, document copié vu
« inchangé » par `Knowledge.add`, modèle changé ⇒ réindexation complète, bascule puis retour avec recherche lexicale
correcte, autres bases intactes, archive en 600, refus d'une préparation vide sans rien changer ; contrôle statique) et
`tests/test_admin_docs.py` : 13 tests OK.

Exécution réelle (copie `~/experiments/fygo-docs-eval/var-new/fygo.db`, faite par l'API backup de SQLite depuis
`~/experiments/fygo-p5-eval/var/fygo.db`, elle-même copie de la sauvegarde du 23/11) :

| | Ancienne indexation (18/11) | Nouvelle |
|---|---|---|
| Documents / extraits / vecteurs | 36 / 422 / 422 | 36 / 516 / 516 |
| Documents réutilisés sans réembarquer | — | 25 (203 extraits copiés) |
| Documents réembarqués | — | 11 : README, ADMINISTRATION, REFERENCE-CLI, ROLLBACK, SECURITY, CREATIVE, DECISIONS, CHANGELOG, GUIDE, FAQ, fygo.toml |
| Durée de construction (GPU, embeddings par le routeur :8080) | — | 5,8 s (hors attente du verrou GPU) |
| Bascule | — | intégrité FTS5 OK, identique à la préparation ; archive `fygo-docs-20261125-204630.db` |
| Retour arrière réel (`--retour`) puis nouvelle bascule | — | retour : 422 extraits, empreinte identique à l'ancienne (67b7cab6…), FTS5 OK ; rebascule : 516, empreinte 037626fd…, FTS5 OK ; `quick_check` ok, 5 autres bases intactes |

## 4. Jeu indépendant `evals/fygo_docs_20.json` (gelé avant toute mesure)

- 20 questions, toutes sur des fonctions V0.13 à V0.20 (Surveillance 7, Observatoire 3, attente DNS 2, ubatch 2,
  missions 2, options désactivées 2, versions 1, minuteurs 1), construites par `evals/construire_fygo_docs_20.py` : les clés
  sont vérifiées par programme dans l'extrait oracle de la **nouvelle** indexation (GUIDE 13, FAQ 4, ADMINISTRATION 3).
- Gelé au commit 9d6567f, **SHA-256 `e11ab59dc96926f743cc035a0809bd9309903fa9f386855bc8a86fe7590505ff`**, avant la
  première mesure. `evals/jeu_independance.py` : comparé à 364 questions antérieures, 0 refusée, 0 signalée.
- Les identifiants d'oracles désignent les extraits de la copie mesurée ; une bascule renumérote les extraits. L'état
  mesuré est conservé, identifiants compris, dans l'archive `var-new/kb-archives/fygo-docs-20261125-212310.db`
  (20/20 oracles retrouvés avec leurs clés).
- Les clés de 7 questions sur 20 figurent déjà dans un extrait de l'ancienne indexation (CHANGELOG, fygo.toml…) : le jeu
  n'est pas impossible pour l'ancienne base, mais il la défavorise par construction (questions sur des fonctions récentes).

## 5. Mesures — Assistant de production (palier 4, `FYGO_CHAT_CONTROLE=1`), 1 passage par configuration

Adaptateur d'essai sur :8093 (code du clone, aucune variable de palier 5), routeur de production :8080 en lecture, sous
`flock ~/experiments/.gpu-bench.lock` ; `evals/fygo_docs_mesure.sh 1` ; résultats bruts `~/experiments/fygo-docs-eval/reports/`.

| | Ancienne indexation (18/11) | Nouvelle indexation |
|---|---|---|
| Réponse contenant les clés | 3/20 | **20/20** |
| Juste avec renvoi pertinent (clés + renvoi nommant un document ou une section qui porte les clés, `evals/fygo_docs_renvoi.py`) | 1/20 | **16/20** |
| Juste, notation stricte `v012_score` (clés + renvoi `[base · document #n/total]` valide) | 1/20 | 9/20 |
| Réponses fausses / vides (non conclues) | 7 / 10 | 0 / 0 |
| Refus injustifiés | 0 | 0 |
| Latence médiane / p95 | 20,2 s / 28,7 s | 8,2 s / 10,4 s |
| Durée du passage (GPU) | 6 min 38 s | 3 min 01 s |
| GPU : température max / médiane ; puissance max | 90 °C / 76 °C ; 131 W | 87 °C / 76 °C ; 125 W |

Lecture : **objectif ≥ 16/20 atteint au sens « renvoi pertinent », pas au sens strict.** La nouvelle indexation fait
passer l'Assistant de « je ne trouve pas » à une réponse juste sur les 20 questions. Les 11 réponses justes refusées par la
notation stricte citent la **section** (« [Administrer FYGO OS — procédures > 11. Minuteurs et attente du réseau] ») au
lieu du libellé `[base · document #n/total]` : c'est le défaut de format connu du palier 4, que le palier 5
(`FYGO_CITE_LABELS`, non activé) corrige. 4 réponses justes n'ont aucun renvoi (d-05, d-09, d-19, d-20 : réponse donnée
par la commande seule). Un seul passage : pas d'intervalle de confiance ; l'écart (3 → 20 clés) dépasse de loin la
variabilité observée sur les jeux 7 à 9.

## 6. Procédure de bascule en production (DÉCISION DU PROPRIÉTAIRE, non exécutée)

Préalable : fusion de `v020-docs` (code `fygo/kbswap.py`, docs à jour). Aucun redémarrage n'est nécessaire : l'adaptateur
relit la base à chaque requête.

```bash
cd ~/workspace/fygo-os
python3 -I scripts/fygo-snapshot.py                     # sauvegarde complète préalable (recommandée)
python3 -I scripts/kb-fygo-docs.py --check              # contrôle des secrets, n'écrit rien
python3 -I scripts/kb-fygo-docs.py --parallele          # hors bac à sable (embeddings) ; base en service intacte
python3 -I scripts/kb-fygo-docs.py --basculer           # archive var/kb-archives/fygo-docs-…db puis bascule atomique
python3 -m fygo kb search fygo-docs "attente DNS des collectes" -k 2 --mode lexical --no-rerank
```

Retour arrière (immédiat, sans redémarrage) :

```bash
python3 -I scripts/kb-fygo-docs.py --retour var/kb-archives/fygo-docs-AAAAMMJJ-HHMMSS.db
```

Futures fusions : relancer `--parallele` puis `--basculer` ; seuls les fichiers modifiés sont réembarqués. `--complet` si
le découpage ou le modèle d'embedding change (un modèle différent est détecté et force la réindexation complète).
Les archives s'accumulent dans `var/kb-archives/` (2,5 à 3 Mio chacune, mesuré) : à purger à la main.

## 7. Limites

- Une seule configuration de l'Assistant (palier 4) et un passage par configuration ; notation des renvois « pertinents »
  automatique (nom de fichier ou titre de section), non relue à la main.
- Le contrôle de secrets a tourné dans le clone, sans les secrets locaux de production à comparer (`secrets_locaux_compares`
  = 0) ; en production, `--check` les compare.
- Les blocs `sh` du GUIDE et de l'ADMINISTRATION n'ont pas été exécutés (voir § 2) ; seul le contrôle statique l'a été.
- La liste des fichiers indexés (`INCLUDE`) est inchangée : les rapports V0.13 à V0.20 ne sont pas indexés, leur contenu
  utile est repris dans GUIDE, FAQ et ADMINISTRATION.
- La bascule ne conserve pas les identifiants d'extraits (les renvois `#n/total` restent stables, pas les liens
  `/extrait/ID` déjà affichés dans d'anciennes conversations, qui pointeront vers un extrait absent).
