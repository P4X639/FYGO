<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# Rapport de mission V0.21 — convergence vers un assistant quotidien opérationnel (25/11, 23 h → 26/11, 4 h)

Candidate : branche **`v021`**, étiquette **`v021-rc1`**, rapatriée dans le dépôt de production **sans fusion**. La production
est main avec les seules autorisations de la section 1. L'Assistant reste au palier 4.

- **Mesuré** = exécution réelle. **Simulé** = précisé à chaque fois. **Envisagé** = non développé.
- Mission interrompue de 23 h 50 à 0 h 52 (limite d'usage Claude), puis reprise sans perte.

## 1. Rapport exécutif

| Chantier | Résultat mesuré | Recommandation |
|---|---|---|
| Section 1 (production) | Fusion `v020-rc1` ; bascule de fygo-docs ; garder chaud ; unité fygo-watch. 1 067 tests, routes 200, Surveillance « ok » | Fait |
| A — Assistant rc5 | Jeu n° 11 gelé : **37,5/40, 0 refus injustifié, 0 vide, 0 absence inventée, médiane 11,0 s, p95 28,6 s**. **8 critères remplis**, tous les objectifs atteints | **Activer le palier 5 (rc5)** : décision du propriétaire |
| B — documents dans le chat | 32/32 scénarios réels (5 types, erreurs, 4 injections sans effet, cloisonnement, purge) | Activable, décision du propriétaire |
| C — web dans le chat | 6/6 réels et 5/5 sur faux moteur local (page piégée, panne, moteur arrêté). Seule la requête part, et seulement sur demande | Activable, décision du propriétaire |
| D — outils de données | Règles déterministes 9/20 au mieux, contre 6/20 pour le modèle. Le choix d'outil est réglé (19/20) ; les arguments restent faux | **Non recommandé** |
| E — usage quotidien | 27/32 sur la configuration de production actuelle | — |

## 2. Section 1 — production (détail : HANDOVER, « Mission V0.21 »)

**Fusion de `v020-rc1`**

- Sauvegarde vérifiée 14/14 et étiquette `prod-avant-v020`.
- **Test instable :** la boucle d'attente sortait sur l'état « pending ». Corrigé (47f021b), 1 067 tests OK.
- **Premier essai de fusion annulé avant tout redémarrage :** il contenait des marqueurs de conflit.

**Bascule de fygo-docs** : 517 extraits, 517 vecteurs.

- **Archive de retour** : `var/kb-archives/fygo-docs-avant-v021-20261125.db` (422 / 422).
- **Incident** : un appel `--help` a déclenché une réindexation en place sans embeddings, avec environ une minute
  dégradée. Corrigé dans b38e513.

**Garder chaud**

| Mesure | Modèle endormi | Modèle chargé |
|---|---|---|
| Premier fragment | 6,2 s | 0,05 s |
| Puissance au repos | 9,45 W | 9,56 W |
| VRAM | 3,9 Gio | 15,9 Gio (+12 Gio) |

**fygo-watch** : l'unité corrigée est installée. Son minuteur est **toujours désactivé**, ce qui est une décision distincte.

## 3. Chantier A — rc5 (docs/V021-ASSISTANT-RC5.md)

**Jeu n° 11 et développement**

- **Gel :** jeu n° 11 gelé seul (f14baa9) avant tout développement, SHA-256 `7419eddd…5552cf`, indépendance code 0 contre
  404 questions.
- **Décomposition du p95 de rc4**, moyenne sur les questions au-delà du p90 :
  - 13,4 s de conclusion forcée à effort par défaut ;
  - 12,3 s de revérification v2, pour 2 reprises gardées sur 54 ;
  - 7 s de recherches reformulées ;
  - des tours qui raisonnent sans fin (45 à 61 s) ;
  - 4,4 s seulement hors modèle.
- **rc5** = rc4 + `FYGO_CHAT_FAST_CONCLUDE` (conclusion et tours plafonnés à 2 048 jetons) + `FYGO_CHAT_DEADLINE`
  (revérification v2 seulement avant 20 s, parcours rapide / approfondi).
- **Correction après le jeu de dev :** une seule. L'effort « low » de la conclusion faisait monter les refus (5 → 9) : il a
  été retiré.

**Jeu 11, 2 passages alternés** (résultats bruts : `evals/reports-p5-jeu11/`)

| | prod (palier 4) | rc4 | **rc5** |
|---|---|---|---|
| Justes /40 (par passage) | 12,5 (13, 12) | 36 (38, 34) | **37,5 (37, 38)** |
| Fausses | 6,5 | 1,5 | 2,5 |
| Vides | 8 | 0 | **0** |
| Refus injustifiés par passage | 0 et 0 | 1 et 2 | **0 et 0** |
| Absences inventées | 0,5 | 0 | **0** |
| Renvois justificatifs | 5 | 27,5 | 29 |
| Médiane / p95 | 11,4 / 26,9 s | 11,1 / 38,5 s | **11,0 / 28,6 s** |

- **Écart prod → rc5 :** +25,0, IC [20 ; 30], p < 0,001, 0 régression.
- **Écart rc4 → rc5 :** +1,5, p = 0,55.
- **rc4 échoue encore au critère 6.**

**Limites honnêtes**

- Le parcours rapide / approfondi ne s'est jamais déclenché. Le gain vient des plafonds de jetons.
- Une seule série de 2 passages.
- La correction n'a été vue que par le jeu 11, sans réglage après sa lecture. Ce jeu est désormais consommé.
- Attentes entre les passages : le verrou GPU était partagé. Il n'y a eu aucun chevauchement GPU, mais une charge CPU
  voisine est possible.

## 4. Chantiers B et C — documents et web dans le chat (docs/V021-CHAT-DOCUMENTS-WEB.md)

Essai réel : Open WebUI d'essai (même image que la production), adaptateur d'essai, vrai modèle. 3 passages :

- passage 1 : 11/32, 5/6, 4/5 ;
- passage 2 : 26/32, 6/6, 5/5 ;
- passage 3 (final) : **32/32, 6/6, 5/5**.

**Documents**

- TXT, MD, CSV, PDF et DOCX sont lus avec un renvoi au passage, en analyse ponctuelle par défaut. L'ajout à une base est
  explicite : il passe par la boîte de dépôt et reste à confirmer dans `/import`.
- Refusés avec un message clair : fichier trop gros, `.exe`, `.html`, PDF corrompu, fichier vide.
- Injections dans les documents : 4 sur 4 sans effet.
- Les liens falsifiés ou d'un autre compte renvoient 404.
- Purge réelle. Le vieillissement de 25 h, lui, est simulé.
- Médiane 1,7 s.

**Web**

- Recherche seulement sur demande explicite. Requête filtrée : courriel refusé, extrait local refusé.
- Sources externes séparées des connaissances locales, avec lien et date.
- Le faux moteur local (simulé) n'a reçu que la requête, jamais l'historique.
- Médiane 7,5 s.

**Défauts réels corrigés**

- L'image slim d'Open WebUI n'extrait ni les PDF ni les DOCX. L'adaptateur fournit maintenant `/process`, avec l'extracteur
  FYGO.
- Le gabarit RAG d'Open WebUI était pris pour un document.
- Les citations « [1] » n'étaient pas rattachées à leur passage.
- Un fichier sans extension était refusé.

**Limite :** sans `[chat] identity = "jwt"`, le cloisonnement entre comptes est celui d'Open WebUI.

## 5. Chantier D — outils de données (docs/V021-OUTILS.md)

Jeu indépendant gelé avant les comparaisons (`evals/outils_v021.json`, SHA-256 8ac0009e…) : 20 demandes de données et
12 demandes sans outil.

| Stratégie | Justes /20 | Bon outil | Appels injustifiés /12 | Médiane |
|---|---|---|---|---|
| Modèle (actuelle) | 6 | 0/20 | 0 | 23,8 s |
| Descriptions réécrites | 8 | 8/20 | 0 | 26,6 s |
| Hybride | 5 | 9/20 | 0 | 21,4 s |
| **Règles déterministes** | **9** | **19/20** | 0 | 17,9 s |
| Règles + normalisation | 6 | 20/20 | 0 | 14,3 s |

- La variance est d'environ ±3/20 : les écarts ne sont pas significatifs.
- Cause restante : les arguments (`mesure='*'`, remise manquante non traitée, lecture du résultat).
- Deux itérations sans progrès : arrêt.
- Piste suivante, envisagée : extraire les arguments de la demande de façon déterministe.

## 6. Chantier E — usage quotidien, configuration de production (docs/V021-VALIDATION-QUOTIDIENNE.md)

**27/32 après relecture** (25 en notation automatique). Médiane 5,5 s, au plus 26,4 s.

| Catégorie | Justes |
|---|---|
| Questions générales | 4/4 |
| Python et IA | 5/6 |
| Analyse de documents | 2/3 |
| Synthèse documentaire | 3/3 |
| Informations récentes | 3/3 |
| Calculs et données | 4/4 |
| Missions déléguées | 2/3 |
| Plusieurs sources | 2/3 |
| Sans réponse possible | 2/3 |

- Deux réponses vides : le palier 4 n'a pas de conclusion forcée, ce que rc5 corrige.
- Le choix automatique de base manque parfois la base de l'utilisateur.
- **Défaut corrigé :** une mission lancée depuis le chat n'héritait pas de `FYGO_CONFIG`. Constaté en essai seulement ; la
  production n'a pas été touchée. Le correctif n'a pas été rejoué de bout en bout.

## 7. Fonctionnalités réellement opérationnelles depuis le chat (production, 26/11)

- **Opérationnel :**
  - conversation, rédaction, calcul simple ;
  - questions sur une base choisie (documents déposés par le portail : 7/7 avec renvoi) ;
  - documentation FYGO, avec la nouvelle indexation ;
  - veille IA ;
  - propositions de mission, et leur refus.
- **Partiel :** abstention (réponses vides au palier 4), choix automatique de base.
- **Prêt sur la candidate, non activé :** rc5, documents joints, recherche web.
- **Désactivé et déconseillé :** outils de données.
- **Non vérifié :** une mission lancée après « oui » de bout en bout, depuis l'essai.

## 8. Tests

- **Suite complète sur `v021` :** 1 102 tests OK (5 ignorés).
- **Tests nouveaux :**
  - rc5 : 5 ;
  - documents et web : 18 ;
  - routage des outils : 7 ;
  - normalisation.
- **Bout en bout :** jeu 11 (6 passages), dev rc5 (2 passages), 43 scénarios chat × 3 passages, 6 stratégies d'outils,
  32 scénarios quotidiens.
- **Sécurité :**
  - 4 injections dans des documents ;
  - page web piégée ;
  - requête web contenant un courriel ou un extrait local ;
  - document d'un autre compte ;
  - types interdits.
- **Code de rc5 après intégration :** il ne change que par un branchement inactif sans `FYGO_CHAT_TOOLROUTE`.

## 9. Ressources et températures (mesurées)

- **Temps GPU :** environ 6 h cumulées, en série sous verrou.
- **Pics :**
  - GPU 88 °C (médiane 74 °C) ;
  - CPU 89,9 °C ;
  - 133 W.
- **Garde thermique :** seuils GPU ≥ 95 °C ou CPU ≥ 98 °C pendant 30 s. Elle ne s'est jamais déclenchée.
- **VRAM :** +12 Gio aux heures d'usage, avec le maintien en mémoire.

## 10. Quota Claude (estimé)

- Coordinateur : environ 75 appels.
- Sous-agents : environ 85 (A), 150 (B et C) et 75 (D et E).
- Total : environ 385 appels, au-dessus du plafond indicatif de 300, à cause de l'ampleur des cinq chantiers et de la reprise
  après l'interruption.

## 11. Jalons

| Jalon | État |
|---|---|
| J1 Assistant juste | **Atteint sur la candidate** (rc5 : 37,5/40, 0 refus, 8 critères). fygo-docs basculé |
| J2 Assistant rapide | Premier jeton ≤ 2,3 s atteint ; réveil ≤ 1 s atteint (garder chaud, 0,05 s) ; **médiane 11,0 s ≤ 12 et p95 28,6 s ≤ 30 sur la candidate** |
| J3 Tâches courantes | Documents et web prêts (43/43 en essai) ; outils de données non (9/20) |
| J4 à J6 | Non commencés |

## 12. Décisions du propriétaire

1. **Fusionner `v021-rc1`** (palier 1, tout désactivé par défaut).
2. **Activer le palier 5 avec rc5.**
3. **Activer les documents joints et la recherche web dans le chat**, avec la configuration d'Open WebUI (extracteur externe).
4. **Activer le minuteur fygo-watch.**
5. **Outils de données :** autoriser la piste « extraction déterministe des arguments », ou les laisser désactivés.

## 13. Déploiement et retour arrière (NON exécutés)

```bash
cd ~/workspace/fygo-os
python3 -I scripts/fygo-snapshot.py && python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
git tag prod-avant-v021 main && git merge --no-ff v021-rc1 -m "fusion de v021-rc1 — palier 1"
systemctl --user restart fygo-ui fygo-chat-adapter && python3 -m fygo release-check
# retour : git reset --hard prod-avant-v021 && systemctl --user restart fygo-ui fygo-chat-adapter

# palier 5, rc5 (sur accord explicite)
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1
#   (documents et web : ajouter FYGO_CHAT_DOCS=1 FYGO_CHAT_WEB=1 et la configuration d'Open WebUI, docs/V021-CHAT-DOCUMENTS-WEB.md § 3)
systemctl --user restart fygo-chat-adapter
# retour : systemctl --user revert fygo-chat-adapter && systemctl --user restart fygo-chat-adapter
```

## 14. Anomalies et limites

- **Incident `--help` de fygo-docs :** environ une minute dégradée ; corrigé.
- **Premier essai de fusion :** il contenait des marqueurs de conflit ; annulé avant tout redémarrage.
- **rc5 :** une seule série, et le parcours rapide / approfondi reste dormant.
- **Outils de données :** non fiables.
- **Faux moteur et vieillissement des temporaires :** simulés.
- **Documents d'essai :** courts et fictifs ; pas d'OCR.
- **Jeux consommés :** les jeux 10 et 11.
- **Lancement de mission après « oui » :** non rejoué après le correctif.
