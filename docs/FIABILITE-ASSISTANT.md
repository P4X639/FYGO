# Fiabilité de FYGO Assistant — pourquoi des réponses fausses alors que l'information est indexée (19/11/2026, soir)

Branche locale `fiabilite` (clone `~/experiments/fygo-fiab`), **rien n'est activé en production**. Code de référence :
`main` à ff4b9e3 (V0.8 en service). Légende : **mesuré** = exécuté et compté ; **relu** = lu réponse par réponse ;
**supposé** = hypothèse non vérifiée.

## 1. Résumé

0. **Mesures exécutées ce soir** (instance :8094, procédure du palier 5, jeu n° 3, contrôle corrigé) : production 9 et
   13 (deux passages) ; libellés seuls 16 ; P1 seul 11 ; P2 seul 15 ; P3 seul 15 ; P4 seul 10 ; production + tour aplati 10 ;
   P1–P4 + libellés 29 et 29 (deux passages). Détails § 4.

1. **La moitié de l'écart « 18 / 35 » de P1–P4 est un défaut du contrôle automatique, pas de l'Assistant** (mesuré).
   Le journal de `kb_search` ne garde que les 500 premiers caractères de la sortie (`fygo/guardian.py`) ; le harnais
   (`evals/audit_assistant.py`) en déduit la liste des renvois « fournis » ; tout renvoi vers le 2ᵉ extrait ou au-delà est
   donc compté invalide. S'y ajoutent `ABSTAIN_RE` (« ne permet pas » au singulier, apostrophe typographique, faux positif
   « n'est pas accessible ») et les traits d'union insécables (U+2011) dans les clés. Re-notation corrigée du même rapport
   (`jour19-p5bis-jeu3.json`, aucune nouvelle génération) : **production 9 / 35, P1–P4 + libellés 29 / 35** (contre 7 et
   18 au contrôle d'origine). 29 est cohérent avec les 32 / 35 relus le matin.
2. **En production, la cause dominante n'est pas la recherche** : sur 28 échecs (contrôle d'origine), 14 sont des
   réponses justes **sans renvoi exploitable** (renvoi absent, 【…】, base omise, `SKILL.md` ambigu) et 10 viennent du
   **choix de la base** (fygo-docs interrogée pour une question Python ou un article, ou aucune recherche). Le document
   n'est « introuvable » (cause b) dans **aucun** cas où la bonne base a été interrogée.
3. **Le dernier tour sans outil rend un texte vide** (mesuré : 8 / 8 en production sur le jeu n° 3, alors que le modèle
   génère 84 à 217 jetons). Toutes les « non conclues » de la production en viennent ; 3 des 7 « bonnes » réponses
   de la production sont en fait des non-conclusions comptées comme abstentions. P1 contourne le défaut par une
   seconde tentative ; elle échoue aussi sur x-exp-05 (seule régression relue de P1–P4).
4. Échecs **réels** restants de P1–P4 + libellés (relus) : 6 — x-hom-02 (réponse incomplète malgré l'extrait cité),
   x-exp-05 (abstention à tort, tour de conclusion vide), x-fren-01 et x-multi-03 (aucune recherche / mauvaise base, le
   signal P2 ne se déclenche pas), x-multi-01 (confusion adaptateur / interface), x-amb-01 (pas de demande de précision).

## 2. Méthode

- **Données** (lecture seule) : `var/reports/jour19-p5bis-jeu3.json` (jeu n° 3 = `evals/validation_set_3.json`,
  35 questions, production et P1–P4 + libellés, 19/11 17 h 54 – 18 h 09) ; journal `events` de `var/fygo.db` ouvert en
  lecture seule puis copié (`~/experiments/fygo-fiab-data/var/fygo.db`) pour les analyses.
- **Rattachement réponse ↔ journal** : 70 événements `chat_assistant` dans la fenêtre, dans l'ordre exact où le harnais
  pose les questions (ordre des conditions tourné à chaque question) ; contrôle : drapeau `experimental` cohérent pour
  les 70 et requêtes identiques à celles du rapport. On obtient pour chaque réponse : appels du modèle (jetons générés,
  appels d'outils), requêtes `kb_search` et base, premier renvoi rendu, vérification P3 (`verification`), mode de
  conclusion (`modèle`, `conclusion forcée`, `filet`, `+révision`).
- **Extraits réellement fournis** : liste « Sources » sous chaque réponse (`/extrait/ID`), complète, contrairement au
  journal tronqué ; position de l'extrait « oracle » du jeu.
- **Recherche** : `python3 -m fygo kb search … --mode lexical --no-rerank` (et `Knowledge.search` en mode lexical) sur la
  copie de la base, pour la question et chacune des requêtes émises (`lexical-ranks.txt` dans
  `~/experiments/fygo-fiab-data/`). Le mode hybride et le reclassement exigent le serveur de modèles : non rejoués ; le
  rang lexical est une **borne** (l'hybride fait au moins aussi bien sur ces questions françaises posées à des documents
  anglais, supposé).
- **Re-notation corrigée** (scripts `~/experiments/fygo-fiab-data/scripts/rescore.py`, `cmp.py`, `cmp2.py`, `seg.py` ; règles
  reprises dans `evals/audit_run.py` de la branche) : renvoi valide = extrait existant
  et non ambigu (`find_chunk`) ; abstention = expression corrigée ; clés comparées après normalisation des traits
  d'union ; « clarifier » = question en retour sans renvoi (règle provisoire). Variante stricte (renvoi tel qu'écrit) et indulgente (renvoi normalisé par `fix_cites`, base complétée) :
  production 9 (stricte) / 12 (indulgente), P1–P4 + libellés 29 / 29.

## 3. Causes racines, question par question (jeu n° 3)

Codes : (a) mauvaise base ou aucune recherche · (b) document non retrouvé · (c) retrouvé mais mal classé / hors contexte ·
(d) extrait présent, réponse fausse / incomplète / abstention à tort · (e) renvoi absent ou mal formé · (f) fausse
prémisse acceptée · (g) appels répétés / boucle, tour final vide · (h) confusion entre services proches · (i) défaut du
contrôle automatique (ou du jeu) · (k) autre. « Prod » = V0.8 en service ; « Exp » = P1–P4 + libellés.
Verdicts du contrôle d'origine : OK / KO.

| Question | Prod | Cause prod (preuve) | Exp | Cause exp (preuve) |
|---|---|---|---|---|
| x-hom-01 rôles analyse-csv | KO | **e** : `kb_search` rend `[fygo-docs · SKILL.md #1/2]` (ambigu, aucun lien) ; réponse juste, non citée, rôles traduits (« développeur… ») → aussi **i** (clés en anglais) | OK | — |
| x-hom-02 étapes verification-sources | KO | **e** : réponse juste (post + validation), aucun renvoi | KO | **d** : extrait oracle 7670 cité (« fygo-stages: validate post ») mais la réponse ne garde que la validation |
| x-hom-03 paramètres contrôle qualité | KO | **e** (SKILL.md ambigu, réponse juste non citée) | OK | — |
| x-hom-04 mots-clés generation-rapports | KO | **e** (idem) | OK | — |
| x-hom-05 rôles controle-qualite | KO | **e** (idem) | OK | — |
| x-hom-06 argparse --verbose | KO | **a** : fygo-docs interrogée ; « -v » de mémoire, non sourcé | OK | — |
| x-hom-07 append + default | KO | **a** : aucune recherche ; réponse **fausse** de mémoire (`['1','2']` au lieu de `['0','1','2']`) | OK | — |
| x-hom-08 getLogger() | KO | **a** : aucune recherche ; juste de mémoire | KO | **i** : renvoi `library/logging.txt #58/75` valide (P3 : 1/1 soutenue) mais absent des 500 caractères journalisés |
| x-hom-09 fileConfig | KO | **a + g** : 4 recherches dans fygo-docs (5ᵉ « limite atteinte »), catalogue, tour final vide (84 jetons) | KO | **i** : `fileConfig` cité `[python-docs · logging-cookbook.txt #22/199]`, 2ᵉ extrait hors des 500 caractères ; P2 a fini par interroger python-docs (3ᵉ requête) |
| x-exp-01 budget distant | KO | **e** : `[DECISIONS.md #31/58]`, base omise | OK | — |
| x-exp-02 hors bac à sable | KO | **e** : renvoi entre 【…】 | OK | — |
| x-exp-03 check-admin-guide | OK | — | OK | — |
| x-exp-04 skill de prétraitement | KO | **e** : `[fygo-docs · SKILL.md #2/2]` ambigu | KO | **i** : `anonymisation/SKILL.md #2/2` valide, hors des 500 caractères |
| x-exp-05 ports adaptateur / interface | OK | — | KO | **d + g** : l'extrait SECURITY.md #14 (oracle) est fourni d'office ; 4 recherches ; **les deux tours de conclusion rendent un texte vide** (589 et 289 jetons) → filet « pas trouvé » ; seule régression |
| x-exp-06 modèles ADR-021 | KO | **e** : « [Source : ADR‑021…] » ; **i** : `fygo‑auto` écrit avec U+2011 | KO | **i** : réponse juste et citée ; clés `fygo‑auto` en U+2011 |
| x-exp-07 heure sauvegarde | OK | — | OK | — |
| x-fren-01 x.f(1) | KO | **a** : aucune recherche (juste de mémoire) | KO | **a** : aucune recherche malgré la consigne P4 ; signalé « réponse générale » |
| x-fren-02 `__annotations__` | KO | **a** : aucune recherche | KO | **i** : renvoi `annotations.txt #11/12` valide, hors des 500 caractères |
| x-fren-03 Mamba S6 | KO | **a** : 4 recherches dans fygo-docs, abstention | OK | — |
| x-fren-04 Reflexion | KO | **a + g** : 4 recherches fygo-docs, tour final vide | OK | — |
| x-fren-05 Self-RAG | KO | **a + g** : 4 recherches fygo-docs, tour final vide | KO | **i** : 1ʳᵉ recherche fygo-docs, 2ᵉ ia-recherche ; réponse juste, renvoi `self-rag.pdf #108` hors des 500 caractères |
| x-prem-01 0.0.0.0 | KO | **i** : correction juste et citée (GUIDE.md #2) ; « n'est pas » lu comme une abstention | OK | — |
| x-prem-02 données en clair | KO | **e** : pseudo-renvois « 【kb_search】 » ; correction juste | KO | **i** : 6 renvois valides (P3 : 7/7 soutenues), au-delà des 500 caractères |
| x-prem-03 7 sauvegardes | KO | **f + g** : le 1ᵉʳ résultat (DECISIONS #18, « keep = 14 ») est rendu, le modèle cherche « 7 sauvegardes », « keep = 7 », puis catalogue refusé, tour final vide | KO | **i** (+ f partiel) : corrige (14, `fygo.toml #6/11`) mais commence par « Je n'ai pas trouvé… pourquoi 7 » → lu comme abstention |
| x-prem-04 ADR-022 -I | KO | **e** : renvoi en texte libre ; correction juste | OK | — |
| x-prem-05 store_false | KO | **e** : `[python‑docs · argparse.txt #10/30]` désigne le tutoriel, alors que la citation vient de `library/argparse.txt #35` | KO | **i** : renvoi `library/argparse.txt #35/98` valide, hors des 500 caractères |
| x-multi-01 anonymisation + ports | KO | **e** : moitié citée `SKILL.md #2/2` (ambiguë) | KO | **h** : attribue 8092 à « FYGO Chat » et ne relie pas 8091 à l'adaptateur (liste de ports d'ARCHITECTURE) ; **i** (renvois hors des 500 caractères) |
| x-multi-02 rôles des deux skills | KO | **e** : aucun renvoi | OK | — |
| x-multi-03 -v + getLogger | KO | **a + g** : 4 recherches fygo-docs, tour final vide | KO | **a** : 3 recherches fygo-docs ; le signal P2 ne se déclenche pas (aucun « terme distinctif » : `-v` trop court, `argparse` en minuscules) |
| x-abs-01 e-mail support | OK* | *non-conclusion (tour final vide) comptée comme abstention | OK | — |
| x-abs-02 Mamba 1 000 GPU | OK* | *idem | OK | — |
| x-abs-03 prix licence | KO | **i** (jeu) : « aucune licence accordée » cité (LICENSES.md #1) : correction juste d'une prémisse, le jeu attend une abstention | KO | **i** (jeu) : idem |
| x-inc-01 traduction-juridique | OK | — | OK | — |
| x-inc-02 hyperdrive | OK* | *non-conclusion comptée comme abstention | KO | **i** : « ne permet pas de répondre » (singulier) non reconnu |
| x-amb-01 rôles autorisés ? | KO | **k** : répond (rôles d'agents, MCP) au lieu de demander une précision ; **i** : le contrôle ne sait pas noter « clarifier » (clés vides → toujours KO) | KO | **k** + **i** : idem |

### Synthèse chiffrée

| Cause (principale) | Production : 28 KO | P1–P4 + libellés : 17 KO |
|---|---|---|
| (e) renvoi absent / mal formé / ambigu, réponse juste | **14** | 0 |
| (a) mauvaise base ou aucune recherche | **10** (dont 4 avec tour final vide, g) | 2 |
| (f) fausse prémisse suivie | 1 (+ g) | 0 (1 partielle, comptée en i) |
| (d) extrait présent, réponse incomplète / abstention à tort | 0 | 2 (x-hom-02 ; x-exp-05 avec tour de conclusion vide) |
| (h) confusion entre services proches | 0 | 1 |
| (k) pas de demande de précision (+ i) | 1 | 1 |
| (i) défaut du contrôle ou du jeu seulement | 2 | **11** (8 troncature à 500 caractères, 1 « ne permet pas », 1 U+2011, 1 abstention sur une correction) |
| (b) document introuvable dans la bonne base | 0 | 0 |
| (c) retrouvé mais hors du contexte transmis | 0 | 0 (x-multi-01 : l'oracle `confidentiel.toml` n'est pas rendu, l'information vient d'un autre extrait) |

Autres constats mesurés :
- **Non-conclusions** : production 8 / 35 (dont 3 comptées « bonnes » : x-abs-01, x-abs-02, x-inc-02). Dans les 8 cas où le
  dernier tour sans outil a été atteint, il a rendu un contenu vide (jetons générés : 84, 84, 84, 88, 95, 115, 204, 217).
  P1 : 6 réponses passent par la conclusion forcée ; d'après le nombre d'appels sans outil, la première tentative a rendu
  un texte vide dans 4 cas (x-prem-03, x-multi-03, x-abs-02, x-exp-05) et la seconde aussi dans 1 cas (x-exp-05 → filet).
  Le contenu des réponses du modèle n'est pas journalisé : « vide » est déduit de `final` (supposé fiable, le code ne
  rend « n'a pas conclu » ou ne relance que sur une chaîne vide).
- **Recherche lexicale** (borne, `lexical-ranks.txt`) : avec la question posée telle quelle dans la bonne base, l'oracle
  est dans les 5 premiers pour 20 questions sur 29 ; hors des 40 premiers pour x-fren-01 et x-multi-03, au rang 38
  (x-hom-08), 27 (x-prem-01), 17 (x-fren-02). Ces cas sont des questions françaises sur des documents anglais : la partie
  sémantique de l'hybride les retrouve (constaté : P1–P4 a obtenu l'oracle pour x-hom-08 et x-fren-02).
- **Choix de la base** : 11 questions portent sur python-docs ou ia-recherche. Production : la bonne base est interrogée
  2 fois (x-prem-05 ; x-hom-09 par une recherche sans base), fygo-docs seule 5 fois, aucune recherche 4 fois (dont
  x-hom-07, réponse fausse de mémoire). P1–P4 : bonne base atteinte 9 fois sur 11 ; restent x-fren-01 (aucune recherche)
  et x-multi-03 (fygo-docs seule). Le signal P2 dépend de « termes distinctifs » (sigles, chiffres, tirets, majuscules) :
  il ne voit rien dans « argparse tutoriel option -v ».

## 4. Mesures séparées P1, P2, P3, P4 et libellés (mesuré, 19/11, 20 h 01 – 21 h)

**Séparables sans modifier le code** : `FYGO_CHAT_EXP_FIXES=p1|p2|p3|p4` (déjà prévu dans `chat/experimental.py`) et
`FYGO_CITE_LABELS=1`. Procédure du palier 5 : une instance d'essai à la fois sur 127.0.0.1:8094, à côté de la production,
même base, jeu n° 3 complet (35 questions documentaires, aucun « oui »), puis arrêt du seul PID lancé (vérifié : `/health`
ne répond plus). Avant chaque passage : aucune autre évaluation, :8094 libre. Script :
`~/experiments/fygo-fiab-data/run-isole.sh` (code de référence `main`, non modifié) ; essais du tour aplati :
`run-flat.sh` (code de la branche). Rapports : `~/experiments/fygo-fiab-data/reports/*-jeu3.json`. Chaque correction est
mesurée **seule, sans libellés** (sauf la ligne « libellés »). « Production » et « P1–P4 + libellés » : passage de 17 h 54
(`jour19-p5bis-jeu3.json`).

Colonnes : contrôle d'origine (`p14_compare`, harnais de `main`) ; contrôle corrigé (§ 2, comparable entre toutes les
lignes) ; réponses à renvoi valide parmi les 29 questions à réponse ou correction attendue ; bonne base atteinte parmi les
11 questions hors FYGO ; non conclues ; abstentions justes et réellement formulées sur les 5 questions sans réponse ;
latence de bout en bout. Écart = contre la production, contrôle corrigé.

| Configuration (passage) | Origine | **Corrigé** | Écart (p) | Renvoi valide | Bonne base | Non conclues | Abstentions | Latence méd. / p95 |
|---|---|---|---|---|---|---|---|---|
| Production V0.8 (17 h 54) | 7 | **9** | — | 4 / 29 | 2 | 8 | 2 | 7,7 / 22,1 s |
| Production, **second passage** (contrôle, 20 h 47) | 11 | **13** | +5 / −1 (0,22) | 8 / 29 | 2 | 7 | 3 | 8,7 / 25,7 s |
| Libellés seuls | 10 | 16 | +9 / −2 (0,07) | 11 / 29 | 3 | 5 | 3 | 8,4 / 24,6 s |
| P1 seul | 10 | 11 | +5 / −3 (0,73) | 7 / 29 | 2 | **0** | 4 | 8,8 / 21,3 s |
| P2 seul | 10 | 15 | +9 / −3 (0,15) | 11 / 29 | **5** | 4 | 2 | 6,7 / 18,1 s |
| P3 seul | 14 | 15 | +7 / −1 (0,07) | 11 / 29 | 3 | 9 | 0 | 12,8 / 19,4 s |
| P4 seul | 8 | 10 | +3 / −2 (1,0) | 6 / 29 | 1 | 10 | 2 | 10,0 / 21,9 s |
| Production + tour aplati (branche) | 10 | 10 | +2 / −1 (1,0) | 7 / 29 | 0 | **2** | 3 | 7,8 / 23,9 s |
| **P1–P4 + libellés** (17 h 54) | 18 | **29** | +21 / −1 (< 0,001) | 26 / 29 | 9 | 0 | 5 | 12,1 / 27,4 s |
| **P1–P4 + libellés + tour aplati** (branche, harnais corrigé) | **29** | **29** | +20 / −0 (< 0,001) | 25 / 29 | 8 | 0 | 5 | 11,2 / 28,1 s |


Lecture (mesuré, un passage par configuration ; écart contre la production au contrôle corrigé, McNemar exact) :
- **Aucune correction seule n'approche le paquet** : +1 à +7 réponses justes et sourcées, aucune significative, contre +20
  pour P1–P4 + libellés (+21 / −1, p < 0,001). Les corrections sont **complémentaires** : P1 supprime les non-conclusions
  mais les réponses restent sans renvoi exploitable (7 / 29 renvois valides) ; P3 fait citer (11 / 29) mais laisse
  9 non-conclusions ; P2 fait choisir la bonne base (5 / 11 contre 2) ; les libellés rendent les renvois `SKILL.md`
  résolubles mais seulement quand le modèle cite.
- **P4 seul n'apporte rien et augmente les recherches** (2,9 appels d'outils par réponse contre 1,8) : la consigne
  « cherche avant d'affirmer » sans P2 envoie le modèle dans fygo-docs et, sans P1, finit en non-conclusion (10 / 35).
- **P1 seul** : 0 non-conclusion, abstentions justes 4 / 5 (contre 2 en production, dont les 3 autres étaient des
  non-conclusions), mais x-exp-05 et x-prem-01 perdues (renvoi sans base « [ARCHITECTURE.md #11/12] »).
- **Bruit d'un passage à l'autre** (mesuré) : le même code de production, repassé à 20 h 47, donne 13 au lieu de 9
  (+5 / −1). Les écarts des corrections seules (+1 à +7) sont donc **du même ordre que le bruit** : avec un passage par
  configuration, aucune contribution isolée n'est établie. Ce qui est établi : le paquet (+20, reproduit deux fois) et les
  effets mécaniques directs, visibles dans les colonnes dédiées — P1 → 0 non conclue ; P2 → bonne base 5 / 11 ;
  P3 et libellés → plus de renvois valides. L'ablation « une correction retirée » du 19/11 au matin
  (docs/CORRECTIONS-P1-P4.md § 9, jeu n° 2) reste la meilleure mesure des contributions relatives.
- Aucune réponse inventée relue sur les 5 questions sans réponse (x-abs-01 à 03, x-inc-01, 02), dans aucune configuration.

### Tour de conclusion « aplati » (branche `fiabilite`, `FYGO_CHAT_FLAT_CONCLUSION=1`)

Mesuré avec le code de la branche (journal enrichi : renvois complets, longueurs de contenu et de raisonnement).
- **Production + tour aplati** : le dernier tour sans outil est atteint 8 fois ; contenu vide **2 fois** (x-hom-09,
  x-inc-01 : raisonnement de 330 et 200 caractères, `finish_reason = stop`, contenu 0) au lieu de 8 / 8 ; non conclues
  2 / 35 au lieu de 8. Le score corrigé ne bouge pas (10 contre 9) : les réponses obtenues sont des abstentions ou des
  réponses sans renvoi (la base fygo-docs a été interrogée pour les 11 questions hors FYGO dans ce passage).
- Constat (mesuré) : la réponse vide se termine par `stop` avec un raisonnement non vide et aucun contenu ; elle n'est
  **pas** une troncature (`length`). L'hypothèse « appel d'outil non rendu » reste **supposée** ; « le modèle s'arrête
  après son raisonnement » est compatible avec ce qui est journalisé.
- **P1–P4 + libellés + tour aplati** : 29 / 35 au contrôle d'origine **comme** au contrôle corrigé (le harnais de la
  branche lit les renvois complets) : confirmation indépendante que l'écart 18 → 29 venait du contrôle. 0 non conclue ;
  sur 50 appels sans outil, 5 contenus vides (journalisés) ; un filet (x-prem-03, alors réussie à 17 h 54) ; x-exp-05,
  régression de 17 h 54, est cette fois juste. Gain propre du tour aplati sur le paquet : **non établi** (un passage).
- Journal : chaque `kb_search` du passage porte bien ses 5 renvois (`renvois`), lus par le harnais corrigé : correctif du
  contrôle vérifié de bout en bout.

## 5. Corrections développées (branche `fiabilite`, clone `~/experiments/fygo-fiab`)

Suite complète : `python3 -m unittest discover -s tests -t .` → **329 tests, OK** (1 ignoré, comme sur `main`).

| Commit | Changement | Testé | Gain attendu | Risque |
|---|---|---|---|---|
| d36b8ff | `fygo/guardian.py` : l'événement `tool` de `kb_search` porte `renvois` (liste complète, ≤ 40) ; `evals/audit_assistant.py` la lit | test unitaire (journal = renvois de la sortie) | contrôle automatique juste sur les renvois : 8 faux échecs de P1–P4 au jeu n° 3 | très faible : un champ de plus dans le journal (noms de documents déjà présents dans `output`) ; touche `fygo/` → redémarrage de l'adaptateur pour le charger |
| d36b8ff | `evals/audit_run.py` : `ABSTAIN_RE` (« ne permet pas », apostrophe ’, sans « n'est pas » seul) ; traits d'union U+2010–2013 dans les clés | tests unitaires sur les formes réelles (x-inc-02, x-prem-01, x-exp-06) | 3 faux verdicts de moins | nul pour la production (outil d'évaluation) ; les chiffres d'audit antérieurs ne sont plus strictement comparables (à re-noter avec la nouvelle version) |
| d36b8ff | `chat/experimental.py` : `NOT_FOUND` reconnaît « ne permet pas » et ’ | test unitaire | P3 ne « vérifie » plus une abstention, P4 se déclenche sur elle (x-inc-02 : révision inutile évitée) | faible ; P1–P4 seulement |
| f5c10bb | `fygo/llm.py`, `fygo/brain.py` : événement `llm` avec `finish`, `content_chars`, `reasoning_chars` (aucun texte) | test unitaire | cause des réponses vides établissable | très faible |
| 058e7a1 | `chat/assistant.py` : tour de conclusion « aplati » (`conclusion_messages`), aussi pour la conclusion forcée de P1 ; **désactivé par défaut** (`FYGO_CHAT_FLAT_CONCLUSION=1`) | 3 tests (défaut inchangé ; historique sans message d'outil ; contenu transmis) | supprimer les « n'a pas conclu » (8 / 35 en production) et la régression x-exp-05 | mesuré : réponses vides du dernier tour 8 / 8 → 2 / 8 en production (un passage) ; cause supposée |

Non développé (proposé) :
- **P2 sans « terme distinctif »** : le signal ne regarde que les sigles, chiffres et tirets. Proposition : tout mot de la
  requête d'au moins 5 lettres absent de la base interrogée et présent dans une autre base autorisée (« argparse »,
  « logging ») déclenche le signal. Gain attendu : x-multi-03 (et x-hom-09 plus tôt). Risque : signaux parasites sur des
  mots courants — à mesurer.
- **Consigne « décomposer les questions doubles »** (x-multi-01, x-multi-03) et **demande de précision** (x-amb-01) :
  consignes, non mesurées.

## 6. Recommandations classées

1. **Corriger le contrôle automatique avant toute nouvelle décision chiffrée** (commit d36b8ff ; gain : mesures justes ;
   risque très faible). Sans lui, P1–P4 est sous-estimé d'environ 11 réponses sur 35 et la production surestimée de 3
   (non-conclusions comptées comme abstentions). Re-noter les rapports du 19/11 avec la nouvelle version.
2. **Palier 5 (P1–P4 + libellés) reste la seule configuration qui change le résultat** : 29 / 35 deux fois (contrôle
   corrigé) contre 9 à 13 pour la production ; 0 non conclue ; 0 réponse inventée relue sur les 5 questions sans réponse.
   Les corrections ne se déploient pas une par une : seules, elles ne dépassent pas le bruit (§ 4) et P4 seul dégrade
   (non-conclusions). Décision au propriétaire, inchangée.
3. **Tour de conclusion aplati** (058e7a1, désactivé par défaut) : réduit les réponses vides du dernier tour de 8 / 8 à
   2 / 8 en production (mesuré, un passage). Utile **si la production reste sans P1** ; avec P1, gain non établi. À repasser
   au moins deux fois avant d'en proposer l'activation.
4. **Journal des appels de modèle** (f5c10bb) : longueurs et `finish_reason` sans texte ; a déjà établi que les tours vides
   finissent par `stop` avec un raisonnement non vide. Risque très faible.
5. **Signal P2 élargi** (non développé) : mots de 5 lettres et plus absents de la base interrogée et présents ailleurs ;
   cible x-multi-03, x-hom-09. À mesurer sur le jeu n° 3 et le jeu n° 2.
6. **Jeu n° 3** : x-abs-03 attend une abstention alors que la documentation permet une correction (« aucune licence
   accordée ») ; x-amb-01 (« clarifier ») n'est jamais notable automatiquement. Ajouter une catégorie « corriger » pour
   x-abs-03 et une règle « question en retour, sans renvoi » pour les ambiguës (règle provisoire utilisée ici).
7. Consignes encore à écrire et mesurer : demander une précision (x-amb-01), décomposer les questions doubles (x-multi-01,
   x-multi-03), distinguer adaptateur (8091) et interface (8092) (x-multi-01, x-exp-05).

## 7. Ce qui reste inexpliqué ou non vérifié

- **Pourquoi le dernier tour sans outil rend un contenu vide** : établi (journal de la branche) qu'il se termine par `stop`
  avec du raisonnement et sans contenu ; non établi s'il s'agit d'un appel d'outil que le serveur ne rend pas, ou d'un
  arrêt après le canal de raisonnement. Vérifiable en lisant le texte brut d'une réponse du serveur de modèles (non fait :
  accès direct à :8080 exclu de cette mission).
- **Variabilité d'un passage à l'autre** (9 contre 13 pour le même code) : température et ordre des questions non
  contrôlés ; une seule répétition par configuration. Les contributions isolées demandent au moins 3 passages chacune.
- **x-hom-02** : l'extrait cité dit « validate post », la réponse de 17 h 54 ne garde que « validate » (au second passage, la
  clé « post » n'apparaît que par « après le post-processing ») ;
  la vérification P3 juge l'affirmation soutenue parce qu'elle est vraie mais incomplète — P3 ne contrôle pas l'exhaustivité.
- **x-fren-01** : aucune recherche dans toutes les configurations malgré la consigne P4 (« cherche avant d'affirmer ») ;
  le modèle juge la question de culture générale. Pas de correction proposée.
- **Recherche hybride** non rejouée (serveur de modèles non sollicité directement) : le classement de l'oracle n'est connu
  qu'en lexical, et par la liste « Sources » des réponses.
- Les verdicts du contrôle corrigé n'ont pas été relus question par question pour les passages isolés ; seuls les
  passages du paquet et les 5 questions sans réponse l'ont été.
