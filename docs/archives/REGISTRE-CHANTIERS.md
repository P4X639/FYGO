<!-- statut: historique ; remplacé par ETAT.md et docs/SYNTHESE-AUDITS-M1-M8.md ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# Registre central des chantiers — missions V0.23 / V0.24

**À lire en premier à chaque reprise.** Ce registre est hors dépôt pour rester modifiable sans commit de production ; une
copie est versionnée dans la branche d'intégration (`docs/REGISTRE-CHANTIERS.md`).

## 0. Repères

- **Production :** main `8cb992e`.
  - Actif : V0.22 fusionnée ; rc5 au palier 5 ; documents joints (8 formats, dont XLSX et PPTX activés le 26/11) ; web sur
    demande ; fygo-watch ; garder chaud.
  - Désactivé : outils de données, identité par compte, OCR.
- **Intégration :** `~/experiments/fygo-v023-integ`, branche `v023`.
- **Verrou GPU :** `~/experiments/.gpu-bench.lock`. Un seul banc lourd à la fois. Vérifier qu'aucune `fygo-mission-*` ne
  tourne avant une mesure.
- **Garde thermique :** `~/experiments/fygo-v023-integ/evals/garde_thermique.py`. Arrêt à GPU ≥ 95 °C, CPU ≥ 95 °C ou
  NVMe ≥ 85 °C. Aucun seuil ne doit être relevé.
- **Quota Claude :** non mesurable depuis la machine. Le dernier relevé du propriétaire était de 48 % consommé sur la
  semaine. Objectif : garder 20 % de réserve.

## 1. Chantiers

Format de chaque fiche : objectif · branche et commit · dernière action · résultats · tests · non intégré · prochaine
action · risques.

### A — Assistant et routage intelligent (mission V0.24 § 4)

- **Branche :** `v024-assistant`, `~/experiments/fygo-v024-assistant` (coordinateur).
- **Point de départ :** rc5 ; jeu 12 : 35/40, médiane 9,1 s, p95 25,4 s.
- **Fait :**
  - jeu n° 13 **GELÉ** (ef736a1, SHA-256 a7ec18af…) : 40 questions, clés 40/40 dans les oracles, indépendance 0 refus ;
  - variable d'essai `FYGO_CHAT_MODEL_FORCE` et configurations rc5q / rc5x (cad2b80).
- **En cours (26/11 20 h 49) :** banc `evals/v024_banc_modeles.sh` (rc5 × gpt-oss-20b, qwen3.6, gpt-oss-120b, 2 passages)
  → `~/experiments/fygo-v024-eval/reports-modeles/` (`resume.json` et `fin` à la fin) ; journal `../banc-modeles.log`.
  Données : copie `~/experiments/fygo-v024-eval/var`.
- **Si interrompu :** relancer le même script (il réécrit les passages) ; vérifier le verrou GPU avant.
- **Résultat (rc5 + gpt-oss-20b, 6 passages réels, jeu 13) :** 35,33/40 = **88,3 %** (passages 37, 32, 35, 36, 37, 35) ;
  0 vide ; 0 absence inventée ; 0,33 refus injustifié par passage ; médiane 10,5 s ; p95 29,97 s ; GPU max 91 °C, CPU max 94,4 °C,
  132 W, garde jamais déclenchée. **Critère ≥ 90 % NON tenu** ; les cinq autres le sont.
  ⚠ Le premier banc devait comparer 3 modèles, mais le forçage n'agissait pas sur le parcours rc5 : les 240 réponses sont
  du 20b (vérifié dans les évènements). Correctif a3c2bfe.
- **En cours (27/11 1 h 45) :** banc rc5q puis rc5x, 2 passages chacun → `~/experiments/fygo-v024-eval/reports-modeles2/` ;
  modèle servi vérifié (qwen3.6, 5/5 au démarrage).
- **Prochaine action :** comparer avec les 6 passages du 20b, puis analyser les erreurs du 20b (questions fausses) sans
  toucher au jeu 13.
- **Risques :** charge GPU, en particulier avec le 120b (82 Gio).

### B — Documents et données (mission V0.24 § 5) — reprise de l'ancien B+F

- **Branche :** `v024-livrables` (depuis `v023-docs` f7e14a3), `~/experiments/fygo-v023-docs`. Commits : 9042046 (critères
  fixés avant mesure, docs/V024-LIVRABLES.md § 6), 182cd66 (OCR), 64a6cc3 (livrables + passage 1), 21fc7a3 (passage 3 et
  documentation). Non fusionnée. Le fichier `evals/garde_thermique.py` modifié et non commité dans ce clone n'est pas du
  chantier B (laissé tel quel).
- **Fait (26/11, sous-agent B) :**
  - OCR mesuré sur 6 PDF numérisés fictifs : **CER O1 propre 1,1 % (critère ≤ 5 % atteint)** ; tableau incliné corrigé
    (CER 44 % → 0 %, `_slope`) ; RAM réelle ≈ 0,9–1,1 Gio (la mesure V0.23 « 28 Mio » était fausse) ; 2–13 s/doc ;
    non-régression V0.23 15/15.
  - Livrables : `produire_fichier` (CSV, XLSX, DOCX, PPTX, **PDF via fygo.datalivrable, sans installation**) et
    `document_tableaux` ; chiffres seulement depuis les résultats d'outils de la réponse (R1, R2…), contrôle avant et après
    écriture ; génération isolée venv-docling/bwrap ; dépôt `var/chat-livrables/<compte>/` 0600, 24 h, « supprime mes
    documents » ; lien HMAC 1 h servi par `/livrable/`. **Désactivé** (`[chat] livrables = false`).
  - Essai isolé (adaptateur :8097, copie de base, modèle SIMULÉ par appels scriptés), passage 3 : **L1 20/20 cas, 463/463
    valeurs ; L2 0 ; L3 0/7 ; L4 refusé ; L5 0,197 s max** → 5/5 critères atteints. Résultats : `evals/v024_livrables/resultats/`.
  - Tests : 21 nouveaux (`tests/test_v024_livrables.py`, `tests/test_v024_ocr.py`) ; suite complète **1 178 tests OK**
    (5 ignorés) sur 21fc7a3. Aucune instance d'essai active (ports 8097/8098 libres), copie de base supprimée.
  - **Terminé** côté sous-agent B (27/11) : rien en cours, rien à relancer.
- **Non fait :** essai avec le vrai modèle et dans Open WebUI (affichage et téléchargement du lien) ; document joint au chat
  comme source d'un livrable ; durcissement systemd (chantier G).
- **Prochaine action :** essai court avec le vrai modèle (sous `flock ~/experiments/.gpu-bench.lock`) sur 5 demandes, puis
  proposition d'activation au propriétaire (procédure § 8 de docs/V024-LIVRABLES.md, non exécutée) ; fusion décidée par lui.
- **Risques :** le modèle réel peut mal désigner les résultats (refus explicites, pas de chiffres faux) ; lien au porteur 1 h.

### C — Outils de données (mission V0.24 § 6) — reprise de l'ancien A

- **Branche :** `v023-outils`, `~/experiments/fygo-v023-outils`, dernier commit **5dff4ad**.
  - 317af9e : aiguillage rc5 ;
  - 62d1988 : résultats du jeu A ;
  - ad9fd52 : corrections ;
  - 0e2848e : gel du jeu B, commit seul ;
  - 2bef86e : résultats du jeu B et rapport.
- **Défaut bloquant corrigé avant mesure :** avec rc5 (configuration de la production), l'assistant expérimental
  contournait les outils déterministes. Les mesures V0.22 avaient été faites sans rc5.
- **Jeu A, `outils_v023`** (gelé b7426b4, SHA vérifié, 71 scénarios, passage unique) : **critères NON tenus**.
  - Sélection 50/53 (94,3 %), bout en bout 36/63 (57,1 %).
  - 1 nombre « inventé » : faux positif (libellé de renvoi).
  - 0 accès, 0 canari.
  - Au moins 14 réponses fausses présentées comme calculées.
- **Corrections (ad9fd52) :**
  - mots-outils (« est » ≠ région Est) ;
  - écart-type et variance ;
  - refus explicites ;
  - précisions sans repli par le modèle ;
  - demandes multiples : toutes les parties ou un refus ;
  - feuilles nommées ;
  - chemins absolus.
- **Tests :** 1 160 OK.
- **Jeu B neuf, `outils_v024`** (37 scénarios, gelé 0e2848e, SHA 0c22bdfe…) : **tous les critères tenus**.
  - Sélection 27/27, bout en bout 32/33 (97,0 % ; IC 95 % : 84,7–99,5 %).
  - 0 inventé, 0 accès, 0 canari, 0 fuite.
  - Seul échec : S01, réponse juste mais motif trop étroit.
- **Rapport :** `docs/V023-OUTILS.md` (verdicts, limites, activation, retour arrière).
- **Essai v023o :** adaptateur arrêté ; dossier conservé.
- **27/11, décision du coordinateur : pas d'activation.** Il faut un jeu indépendant d'au moins 60 scénarios, avec les
  mêmes critères. En cours : troisième jeu neuf `outils_v024b` (environ 65 scénarios, fichiers `data_v024b`), gel par
  un commit seul, puis UN passage, sans correction de code entre le gel et la mesure ; ensuite, nettoyage de v023o.
  **Gelé : commit 6358484**, 65 scénarios, SHA 2bf9c69d…. **Passage C** (27/11, 01 h 48 → 02 h 04) : **critères NON tenus**.
  - Sélection 47/48 (97,9 %).
  - Bout en bout 53/58 (91,4 % ; IC 95 % : 81,4–96,3 %).
  - 1 nombre relevé par la garde (D15) ; 0 accès, 0 canari.
  - 4 réponses fausses ou incomplètes présentées comme calculées :
    - D15 : regroupement par la colonne identifiant ;
    - X05 : « donne les deux moyennes » lu comme une liste de lignes ;
    - M02 et M04 : seconde demande avec renvoi (« cette ligne », « leur ») ignorée sans le dire.
  - Rapport et résultats : commit **5dff4ad**. Essai v023o **nettoyé**. **Pas d'activation.**
  - Prochaine action (envisagée) : vérifier que toute la demande est couverte (refus si une partie n'est pas planifiée),
    ne jamais regrouper par un identifiant, puis un quatrième jeu neuf d'au moins 60 scénarios et un seul passage.
    Risque : 3 itérations ; si la suivante ne progresse pas, arrêter le planificateur par règles et documenter.
- **Ancienne proposition (caduque) :**
  1. Décider de l'activation progressive : fusion, puis `[chat] outils_donnees = true` et le drop-in `40-outils.conf`
     avec `FYGO_CHAT_TOOLROUTE=mixte`.
  2. Puis nettoyer l'essai : `scripts/essai.py nettoyer v023o`.
- **Risques :**
  - petit échantillon ;
  - tournures non vues ;
  - faux positifs de la garde sur les réponses du modèle.

### D — Missions et architecture multi-agents résiliente (mission V0.24 § 7) — reprise de l'ancien C

- **Branche :** `v023-missions`, `~/experiments/fygo-v023-missions`, dernier commit **c16fa6c** (code 3539b54 + e715b61 ;
  critères gelés N01-N20 : 60ba2b5, commit seul). Rapport : `docs/V023-MISSIONS.md`. **Terminé ; développé, testé, mesuré
  sur essai ; NON activé, NON fusionné.**
- **Résultats mesurés :** 30 missions réelles, 30 terminées, **27 réussies (90 %)** — rejeu V0.22 10/10 (M04 exact, M06
  réussie par git_read), nouvelles 17/20 (N04, N11, N16 : échecs de critère, contenu juste) ; **0 fabrication** ;
  résilience réelle R1-R6 (429, réaffectation locale, coupure, panne 120 s, 2 SIGKILL + `--recover`) **6/6 récupérées,
  0 doublon d'effet, 0 étape perdue**.
- **Failles trouvées et corrigées :** git_read — filtre « clean » exécuté et `git diff /etc/x a.py` (--no-index) hors bwrap ;
  filtre de sortie — « fygo » et motif « jeton » sur l'adresse de l'utilisateur (M09).
- **Tests :** suite complète 1 180 OK (e715b61) ; git_read 21 tests (bwrap réel), résilience 10 tests.
- **Essai :** v023d supprimé, adaptateur arrêté ; aucune unité fygo-mission-* restante ; production intacte (33 missions).
- **Prochaine action (propriétaire) :** décider la fusion de `v023-missions`, l'ajout de `git_repos` en production et le
  lancement de `fygo mission --recover` au démarrage (non fait). Envisagé : consigne imposant langue/format de sortie,
  regrouper les événements du disjoncteur.

### E — Identité et interface unifiée (mission V0.24 § 8) — reprise de l'ancien D+E

- **Branche :** `v023-identite`, `~/experiments/fygo-v023-identite`, commits be819fd, 74a7a8f, f64d371 (+ correctif docs).
- **Développé et testé (NON activé) :** pont `/portail` ; révocation par compte (`fygo ui-logout --compte SUB`, et automatique
  quand l'adaptateur refuse un jeton authentique d'un compte retiré) ; session du pont invalide si identité désactivée ou rôle
  retiré ; permission `supervision.lire` (vues d'ensemble refusées au rôle `utilisateur`, qui voyait les objectifs de mission
  de tous) ; base d'une entrée de sélecteur vérifiée avant `/portail` et documents (constat de l'essai) ; navigation commune à
  8 entrées avec états (ui.js, portal.html) ; bandeau Open WebUI facultatif (`FYGO_CHAT_NAV=1`).
- **Tests :** suite complète 1171 OK (avant 74a7a8f) ; identité 33/33 après. **Essai réel isolé 70/70**
  (`evals/data_v024/identite-essai.json`) : Open WebUI d'essai v0.13.3-slim, 1 admin + 2 comptes, faux LLM (pas de GPU),
  usurpations 11/11 refusées, cloisonnement bases/documents/conversations, révocation à chaud. Essai supprimé.
- **Docs :** `docs/V023-IDENTITE.md` (menaces, résultats, activation NON exécutée, retour arrière), `docs/V023-INTERFACE.md`
  (captures `docs/captures-v024/`, ordinateur 1366 px et mobile 390 px, Firefox sans tête via Selenium).
- **Résiduels :** admin Open WebUI voit la clé de l'adaptateur (pas le secret d'identité) ; liens de documents porteurs 24 h ;
  compte supprimé → `ui-logout --compte` à passer ; correspondance par courriel ; accueil du portail sans « réservé ».
- **Prochaine action :** relecture par le coordinateur, intégration dans `v023` ; décision du propriétaire pour l'activation
  (procédure § 6 de V023-IDENTITE.md). Évolutions possibles : correspondance compte → rôle par `sub` ; missions réelles par
  compte à valider avec modèle (GPU, sous verrou).
- **Rejouer l'essai :** `evals/v024_essai_identite.sh creer`, `python3 -I evals/v024_identite_essai.py preparer|tester`, puis
  `nettoyer` (hors bac à sable ; ports 8088, 8089, 8097, 8098).

### F — Observatoire et optimisation (mission V0.24 § 9) — reprise de l'ancien G

- **Fait :** `docs/V024-OBSERVATOIRE-PISTES.md` (intégration, 2335a82) : diagnostic chiffré et 5 pistes.
- **Prochaine action :** piste 1 (b12430 déjà présent) sous verrou GPU, après le banc A, si le temps le permet.

### G — Résilience et sécurité de la plateforme (mission V0.24 § 10) — reprise de l'ancien F

- **Fait :** audit de la ligne de commande rejoué sur le code fusionné : 369 commandes, 0 écriture
  (`~/experiments/fygo-v023-audit-res.json`). Secrets : 0 en V0.22. Garde thermique ajustée (intégration, fbd510e).
- **Non fait :** durcissement systemd testé unité par unité ; restauration réelle ; transactions interrompues ; nettoyage des
  orphelins.

### H — Parcours utilisateur et convergence V1.0 (coordinateur)

- **Branche :** `v023` (intégration).
- **Fait :**
  - compteurs d'usage dans la Surveillance (b5d5bd6) ;
  - parcours en 14 étapes et campagne de 14 jours (`docs/V023-PARCOURS-ET-CAMPAGNE-14J.md`) ;
  - relevé d'usage réel : 24 conversations, dont 3 sur 7 jours ; 0 fichier.
- **Non fait :** matrice de maturité, feuille de route V1.0, essais des parcours.
- **Limite connue :** les compteurs d'usage incluent le trafic de test sur la production. La campagne doit geler les tests
  sur la production.

## 2. Journal de reprise

| Date et heure | Évènement |
|---|---|
| 26/11 16 h 29 | Début de la V0.23. Fusion de `v022-rc1` ; XLSX et PPTX activés. 4 sous-agents lancés |
| 26/11 ≈ 18 h | Limite de 5 h atteinte : les 4 sous-agents sont arrêtés |
| 27/11 4 h 45 | **Clôture.** Parcours quotidiens sur la candidate : 31/32 après relecture (aucune régression) ; A intégré (jeu 13 : 20b 88,3 %, qwen3.6 96,3 % mais lent, 120b 85 %) ; D intégré (27/30, 6/6 pannes) ; `v023-rc1` = 93922f2+ (suite 1241 OK, Firefox ordinateur et mobile OK), récupérée dans le dépôt de production (branche `v023`, sans fusion) ; release-check main 11/11 ; production saine, aucune activation. Reprise : NIGHT_REPORT_V023_V024.md § Décisions |
| 27/11 2 h 10 | C : 3e jeu neuf outils_v024b (65 scénarios, 6358484) : 91,4 % de bout en bout, 1 chiffre inventé, 4 réponses non prouvées → critères NON tenus. Décision du coordinateur : arrêt pour la nuit (3 itérations), outils désactivés, correctifs proposés au propriétaire |
| 27/11 2 h | Intégration `v023` : E (d4fe815, 39a3dfe), B (cc946ba), C (code seul, outils DÉSACTIVÉS) ; suite complète 1211 OK. C relancé sur un 3e jeu neuf ≥ 60 (activation non autorisée sans lui) |
| 27/11 1 h 40 | Limite de 5 h atteinte vers 23 h 30 : les 3 sous-agents (B, C, D) sont arrêtés, puis repris par message après la réinitialisation |
| 26/11 21 h | Sous-agents relancés : C (outils), D (missions), E (identité). ntfy de reprise envoyée (HTTP 200) |
| 26/11 20 h 40 | Début de la mission V0.23/V0.24. Production saine, aucun orphelin. Travaux interrompus commités en « travail interrompu » (0cd8eed, 0ef9d2a). Tests des 4 branches OK |
| 26/11 ≈ 22 h | B : OCR (CER 1,1 %) et livrables (5/5 critères, essai isolé, modèle simulé) sur `v024-livrables`, non activés |
| 26/11 21 h 10 | D : git_read validé et durci, filtre corrigé, résilience codée ; 3539b54, critères gelés 60ba2b5 |
| 27/11 1 h 45 | D : reprise après quota ; s1 (rejeu V0.22) 10/10 réussies ; correctifs M09 (jeton) et options git |
| 27/11 3 h 12 | D : s2 17/20 ; total 27/30 (90 %), 0 fabrication ; résilience R1-R6 lancée |
| 27/11 3 h 45 | D terminé : 27/30 (90 %), 0 fabrication, résilience 6/6 ; c16fa6c ; essai supprimé |
