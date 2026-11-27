<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# Rapport de la mission autonome de 10 heures : V0.9 (nuit du 19 au 20/11/2026)

Branche `v09` (clone `~/experiments/fygo-v09`). **Rien n'a été déployé.** Statuts employés :
**développé** (code écrit), **testé** (tests automatiques), **expérimental** (désactivé par défaut, derrière un
réglage), **validé** (exercé sur une vraie instance, avec de vrais modèles), **déployé** (en production : rien cette nuit).

## 1. Résumé exécutif

- **Production intacte.**
  - `main` est toujours à 07860e8.
  - fygo-ui (PID 696104) et fygo-chat-adapter (PID 696106) tournent sur les mêmes processus qu'avant la mission.
  - Tous les services sont actifs. L'identité web n'est pas activée.
- **Release candidate V0.9 prête pour revue** : branche `v09`, étiquette `v09-rc1`, **532 tests** contre 423 au début.
  Elle réunit les quatre chantiers parallèles (sécurité, fiabilité, données, modèles) et le travail du coordinateur
  (console des missions, import guidé, intégration).
- **Sécurité** :
  - campagne adversariale : **12 défauts trouvés, tous corrigés**, dont un grave (injection d'option : un utilisateur
    pouvait reprendre n'importe quelle mission) ;
  - **24 mutations sur 24 détectées** ;
  - **89 attaques HTTP réelles sur 89 refusées**, sans fuite de secret ;
  - deux défauts de robustesse trouvés par l'intégration : connexion muette jamais fermée, et page blanche sur 401.
- **Assistant : causes des réponses fausses mieux comprises, gain mesuré solidement.**
  - Sur 3 passages appariés, la production donne 9,0 réponses justes sur 35, le palier 5 en donne 28,3 (+19,3,
    p < 0,001), sans hallucination.
  - La cause des réponses finales vides est établie.
  - Au dernier tour, le modèle veut encore chercher : il émet un appel `kb_search`.
  - Aucun outil n'étant déclaré à ce tour, llama.cpp supprime l'appel et rend un contenu vide (12 cas sur 12 au texte
    brut).
  - Correctif expérimental : un nouvel essai, avec effort de raisonnement « low ».
- **Fonctions finalisées** :
  - console des missions : journal paginé, matrice d'interruption en 11 points, interruption et reprise réelles sur une
    vraie mission ;
  - import guidé : dépôt depuis le navigateur, analyse, indexation choisie et confirmée, progression ;
  - `fygo data` exploitable : 6 formats, réponses connues vérifiées, graphiques, rapports reproductibles.
- **Nouvelles capacités** :
  - routage en mode conseil ;
  - laboratoire de modèles `/labo` ;
  - 39 fiches d'innovation ;
  - documents produits reproductibles (Markdown, HTML, ODT) ;
  - mesures d'architecture : 8 Gio de RAM hôte pris par le cache d'invites du 20b.

## 2. État initial et état final

| | Début (19/11 22 h 50) | Fin |
|---|---|---|
| Production | `main` 07860e8 ; fygo-ui 696104, adaptateur 696106 ; 0 mission active | **inchangée** (vérifiée à la fin, section 10) |
| Restauration | `~/backups/fygo-full-20261119-225048` (14/14) ; étiquettes `avant-mission-10h-2026-11-19`, `v09-debut-mission-10h` | idem + étiquette `v09-rc1` |
| Branche v09 | 423 tests | **532 tests**, 46 services au registre (0 écart), RC |
| Essais | `portail` :8098, `v09` :8097 | voir section 10 |

## 3. Développé cette nuit

| Élément | Statut | Référence |
|---|---|---|
| Matrice d'interruption brutale (11 points), console sans écriture en lecture | **testé** | tests/test_interruptions_matrice.py, docs/CONSOLE-ET-IMPORT.md |
| Interruption SIGKILL d'une vraie mission puis reprise confirmée depuis la console | **validé** (essai, vrai modèle) | docs/INTEGRATION-V09.md S7–S8 |
| Journal brut paginé de la mission, rafraîchissement, lien du chat vers `/missions?id=N` | **testé** | idem |
| Import guidé : dépôt navigateur, analyse, indexation des fichiers choisis après « INDEXER BASE », progression | **testé**, **validé** sur l'essai (cas P3a) | docs/CONSOLE-ET-IMPORT.md |
| Vérification du registre du portail (46 services : docs, commandes, routes, unités, dépendances) | **validé** (0 écart) | scripts/verifier-registre.py |
| Sécurité adversariale : 37 tests, `attaque-web.py`, `mutations-securite.py`, 12 corrections | **testé**, **validé** (essai :8096) | docs/SECURITE-ADVERSARIALE.md |
| Configuration de sécurité prête à activer | **prête, non activée** | docs/config-securite-v09.toml |
| `fygo data` V0.9 : manquants configurables, agrégats, tri, top-N, tableau croisé, graphiques SVG accessibles, export neutralisé, `verify` | **testé** (réponses connues, 6 formats, SQLite) | docs/DONNEES.md |
| Outils du chat `data_profile` et `data_query` | **expérimental** (`[chat] outils_donnees`), non essayé avec un modèle | idem |
| `fygo report-doc` : Markdown, HTML autonome, ODT, manifeste SHA-256, octets identiques à date égale | **testé** | idem |
| Réponses vides : `FYGO_CHAT_FINAL_RETRY` ; signal P2 élargi ; consigne « décomposer » ; vérificateur de citations | **expérimental** | docs/FIABILITE-ASSISTANT-2.md |
| Routage en mode conseil (`[routing] advisory`) | **expérimental** (modèle utilisé inchangé, 11 tests) | docs/ROUTAGE-CONSEIL.md |
| Laboratoire de modèles `/labo` | **testé** (lecture seule) | docs/LABO-MODELES.md |
| Fiches d'innovation (ADR-064 : jamais « adoptée » sans gain mesuré) | **testé** | docs/INNOVATIONS-V09.md |
| Architecture, phase 5 : mesures et propositions chiffrées | **mesuré**, rien n'est appliqué | docs/ARCHITECTURE-V09.md |
| Tests d'intégration : 10 scénarios et 6 cas de panne | **validé** (passage 2 : 15/16) | docs/INTEGRATION-V09.md |

## 4. Corrections

- **Sécurité (12 défauts)**, détail dans docs/SECURITE-ADVERSARIALE.md :
  - **D1, élevée** : injection d'option dans le lancement de mission. L'objectif est maintenant passé après `--`.
  - D2 : les écritures de la veille ne demandaient ni permission ni CSRF. Ajout de la permission `veille.ecrire`.
  - D3 : un `Content-Type` « simple » était accepté.
  - D4 : liens physiques et fichiers cachés visibles dans l'espace de mission.
  - D5 : la chaîne de requête était journalisée dans les refus.
  - D6 : un cookie de session venu d'un autre port était accepté. Le cookie porte maintenant le port.
  - D7 : un `Content-Length` invalide bloquait la connexion.
  - D8 : en-tête répété, seul le premier était contrôlé.
  - D9 : un `Referer` étranger était accepté.
  - D10 : l'aperçu de fichier n'était pas borné en lecture.
  - D11 et D12 : jetons du chat (structure, `nbf` et `iat`, durée de vie, en-tête répété).
- **Intégration** :
  - connexion muette jamais fermée : délai de 30 s (e2c6152) ;
  - `docspace_inventory` refusait à tort un nom relatif (8becd6b) ;
  - en mode identité, les anciennes pages restaient vides sur 401 : elles renvoient maintenant vers `/connexion`.
- **Import** : un nom de fichier contenant un chemin est refusé explicitement, au lieu d'être réduit en silence.
- **Données** : `profile --format md` produit enfin du Markdown.

## 5. Tests et résultats

- Suite complète : **532 tests OK**, 1 ignoré, comme avant la mission.
  - Au moment de l'étiquette, une exécution sur quatre a donné **1 erreur intermittente**. Elle n'a pas été capturée ni
    reproduite sur trois relances.
  - Elle est à identifier avant fusion : relancer la suite plusieurs fois.
- Sécurité :
  - 37 tests adversariaux ; ils produisent 15 échecs et 3 erreurs sur le code d'avant correction ;
  - 24 mutations sur 24 détectées ;
  - 89 attaques sur 89 refusées sur l'instance réelle, deux fois.
- Données : 48 comparaisons à réponse connue, 0 écart ; 16 `verify` conformes ; falsification détectée.
- Intégration, sur une instance d'essai avec de vrais modèles (docs/INTEGRATION-V09.md) :
  - passage 1 : **12 sur 16**, avec 2 vrais défauts corrigés et 3 défauts du script ;
  - passage 2, sur la v09 complète : **15 sur 16**.
  - Seul échec restant : S3, une réponse finale vide de l'Assistant sur une question sans réponse. C'est la cause
    établie en A ; le correctif expérimental n'était pas actif. Aucune information inventée.

## 6. Mesures avant / après

| Mesure | Avant | Après | Source |
|---|---|---|---|
| Connexions muettes fermées par fygo-ui en 40 s | 0 sur 5 | **5 sur 5** | intégration P5, passages 1 et 2 |
| Défauts de sécurité connus de la branche v09 | 12 (non connus) | 0 connu | docs/SECURITE-ADVERSARIALE.md |
| Conclusion vide au dernier tour (rejeu direct, 16 essais) | 15 vides | effort « low » : 11 textes sur 11 ; aplati + « low » : 9 sur 9 | docs/FIABILITE-ASSISTANT-2.md |
| Signal de base (jeu de développement séparé) | 50/126 redirections justes, 8 fausses pistes | 64/126, 13 fausses pistes | idem |
| Assistant, jeu n° 3, réponses justes sur 35 (3 passages appariés chacun) | production **9,0 ± 1,7** | palier 5 **28,3 ± 1,5** (+19,3, IC 95 % [14,3 ; 24], p < 0,001) ; nouvel essai seul 11,7 ± 3,1 (non significatif) | docs/FIABILITE-ASSISTANT-2.md, section D |
| Assistant : réponses finales vides par passage | 7,3 | **0** (palier 5 ou nouvel essai) | idem |
| Assistant : latence médiane, p95 | 7,8 s ; 22,0 s | palier 5 : 11,1 s ; 24,7 s | idem |
| Hallucinations relues (12 passages) | 0 | 0 | idem |
| Vérificateur de citations (ancres + juge), étalonnage | — | rappel 0,91 ; 0 négatif accepté sur 26 | idem, section C |
| Part des affirmations citées réellement soutenues par l'extrait cité (juge étalonné, 12 passages) | production 0,62 | palier 5 0,81 ; exp2 0,90 | idem, section C |
| Réponses aux citations toutes valides, sur 35 | production 7,3 | palier 5 23,7 ; exp2 25,3 | idem |
| Débit des modèles, stabilité (5 répétitions) | — | 20b 75,8 t/s (CV 0,7 %) ; qwen3.6 61,7 t/s (CV 0,1 %) | docs/LABO-MODELES.md |
| Mode conseil : coût par décision | — | médiane 4,7 ms | docs/ROUTAGE-CONSEIL.md |
| Mémoire hôte de gpt-oss-20b | 8,0 Gio de RSS (vérifié) dont ≈ 8 Gio de cache d'invites | proposition A1 : ≈ 6 Gio rendus (non appliquée) | docs/ARCHITECTURE-V09.md |

## 7. Problèmes non résolus

- **Assistant** :
  - le correctif des réponses vides supprime toutes les réponses vides, mais seul il n'améliore pas la justesse de
    façon significative : la cause principale des erreurs de production reste le choix de base, corrigé par P1–P4 ;
  - le signal P2 élargi et la consigne « décomposer » ont été isolés (3 passages chacun) : aucun effet établi sur la
    justesse ; citations un peu plus fidèles (0,86 et 0,88 contre 0,81), mais dans le bruit ; non retenus ;
  - défaut confirmé par l'intégration (S3, passage 2) : réponse vide en configuration de production.
- **Navigateur** : non vérifiés, l'envoi du CSRF par la page de veille, le rendu des graphiques SVG dans un lecteur
  d'écran et l'ouverture de l'ODT dans LibreOffice (absent de la machine).
- **Indexation depuis le navigateur** : la tâche vit dans le processus de fygo-ui ; un redémarrage l'interrompt, et il
  faut la relancer (l'indexation est idempotente).
- **Mode conseil** : il ne voit pas la file d'attente réelle sans `--metrics` sur le serveur de modèles, ce qui exige un
  redémarrage.
- **Chargement à froid d'un modèle** : non mesuré, car il faudrait décharger un modèle en service.

## 8. Régressions

- Aucune régression connue sur la suite de tests.
- Changements de comportement **volontaires**, valables aussi en mode « off » :
  - fygo-ui exige un `Content-Type` exactement égal à `application/json` sur ses POST JSON ;
  - fygo-ui refuse un `Referer` étranger sans `Origin`.

  Un client local qui enverrait `text/plain` serait désormais refusé : il n'en existe aucun dans le dépôt (vérifié par
  la suite).
- **En mode identité (non activé)** :
  - `/supervision` et tout script qui appelle `/api/*` sans session reçoivent 401 ;
  - un `[ui.roles]` personnalisé doit inclure `veille.ecrire`.
- Les résultats « profil » de la version 0.1 de `fygo data` ne se vérifient plus à l'identique (nouveaux champs) ; il
  faut les régénérer.

## 9. État de la sécurité

- **Production (code b61e11a)** : les constats A1 à A4 restent ouverts (docs/SECURITE-WEB.md) faute de déploiement :
  - lancement de mission sans identité ;
  - pas de contrôle de l'en-tête Host ;
  - lectures ouvertes à tout compte local ;
  - mission exécutée dans le processus de l'interface.
- **v09** : les quatre sont corrigés, en plus des 12 défauts ci-dessus.
  - Les défenses Host, Origin, Referer, Content-Type, en-têtes de sécurité et délai de socket s'appliquent dès la fusion,
    même en mode « off ».
  - Identité, rôles et actions demandent l'activation en présence du propriétaire.
- **Limites résiduelles** :
  - tout utilisateur du compte `compte-dev` peut produire un code de connexion ;
  - pas de limitation de débit sur l'échange de codes (192 bits, 120 s, usage unique) ;
  - sur 127.0.0.1, `SameSite` ne distingue pas les ports. Protègent : Origin, le jeton CSRF, et l'absence de CORS.

## 10. État des services de production (vérifié le 20/11 à 05 h 09)

| Service | État | PID | Actif depuis |
|---|---|---|---|
| fygo-ui (:8090) | actif | 696104 | 19/11 16 h 21 (**inchangé**) |
| fygo-chat-adapter (:8091) | actif | 696106 | 19/11 16 h 21 (**inchangé**) |
| fygo-llm (:8080) | actif | 19030 | 18/11 12 h 02 |
| fygo-chat (Open WebUI, :8092) | actif | 2310 | 18/11 11 h 49 |
| fygo-search (SearXNG, :8888) | actif | 2311 | 18/11 11 h 49 |

- `scripts/health-check.py` : **VERT**.
- `main` : 07860e8, arbre propre.
- Missions : inchangées (18 terminées, 10 à relire, 3 en échec, 2 annulées, aucune en cours).
- Aucune table de sessions web : l'identité n'a jamais été activée.
- Minuteries : 3 actives, comme avant.
- La série D a utilisé une instance à part (:8094) qui lisait la base de production. Elle n'y a écrit que des
  événements de journal, selon la procédure du palier 5. :8094 est libre.

**Essais en fin de mission** :
- `v09` sur :8097 : aperçu de la release candidate, mode « off », copie de la base, laissé en marche pour votre revue ;
- `portail` sur :8098 : arrêté, dossier conservé (nettoyage à décider) ;
- `sec`, `integ` et `rc` : nettoyés.
- Plus aucun processus expérimental sur 8094, 8096, 8098 et 8099.

## 11. Prototypes disponibles

- **Instances d'essai** : fin de mission, voir section 10. Recréer avec `scripts/essai.py` (docs/ESSAIS.md).
- **Démonstrations** :
  - `bash demo-v09/executer.sh` : données et documents produits ;
  - `python3 scripts/attaque-web.py` : contre un essai en mode session ;
  - `python3 scripts/integration-v09.py` : docs/INTEGRATION-V09.md ;
  - `python3 -m fygo route --explain "…"` ;
  - `python3 -m fygo labo` ;
  - `python3 -m fygo intel fiches`.
- **Capture** : docs/img/labo-v09.png.

## 12. Décisions qui vous reviennent

1. **Fusion de `v09` dans `main`** et redémarrage de **fygo-ui** seul : portail, console, documents, `/labo`, défenses
   permanentes, correctifs de sécurité. Le mode identité reste « off ».
2. **Activation de l'identité web**, en votre présence : docs/SECURITE-ADVERSARIALE.md, section 4, étape A
   (`fygo ui-login --role proprietaire`). Ensuite `actions = true`.
3. **Identité signée du chat** (étape B) : comptes et rôles d'Open WebUI à décider.
4. **Assistant** : activer le **palier 5 avec `FYGO_CHAT_FINAL_RETRY`** (+19,3 réponses justes sur 35, 0 réponse vide,
   0 hallucination, +3,3 s de latence médiane). Redémarrage de fygo-chat-adapter. Ne pas activer P2 élargi ni « décomposer ».
5. **Architecture** :
   - A1 `--cache-ram 2048` : ≈ 6 Gio de RAM hôte ;
   - A2 veille du 20b à 3 600 s ;
   - A4 `--metrics`.

   Les trois demandent un redémarrage de fygo-llm (docs/ARCHITECTURE-V09.md).
6. **Mode conseil du routage** en production pendant une semaine, puis `fygo route --advisory-report`.
7. **Téléchargement** de la tête MTP de Qwen3.6 pour un banc (fiche « haute » ; téléchargement soumis à votre accord).
8. **Nettoyage** : clones `fygo-portail`, `fygo-fiab`, `fygo-donnees`, `fygo-sec`, `fygo-fiab2`, `fygo-donnees2`,
   `fygo-modeles` ; essai `portail` ; données `fygo-fiab-data` (copie de la base).

## 13. Plan de déploiement progressif proposé

| Palier | Contenu | Redémarrage | Critère pour passer au suivant | Retour arrière |
|---|---|---|---|---|
| 1 | Fusion `v09` → `main`, mode « off » | fygo-ui | santé VERT, `verifier-registre.py` 0 écart, `release-check`, 24 h sans erreur `ui_error` | étiquette `prod-avant-v09`, `git checkout`, redémarrer fygo-ui |
| 2 | Identité web, en votre présence (étape A) | fygo-ui | connexion propriétaire vérifiée, `attaque-web.py` contre la production : 89/89 | `auth = "off"` |
| 3 | `actions = true` | fygo-ui | une annulation et une reprise réelles depuis la console | `actions = false` |
| 4 | Assistant : palier 5 + nouvel essai du tour final | fygo-chat-adapter | 3 passages en production ≥ 25/35, 0 réponse vide, 0 hallucination | variables d'environnement retirées |
| 5 | Architecture A1, puis A2 et A4 | fygo-llm | RSS, swap, premier jeton p95 sur une semaine | préréglage précédent |
| 6 | Identité signée du chat (étape B) | adaptateur | comptes décidés, cloisonnement vérifié | `identity = "off"` |

## 14. Recommandations pour la V0.10

1. Mesurer en ligne le choix de base (P2 élargi) et terminer l'étalonnage du juge de citations avant toute décision.
2. Tenir l'indexation lancée depuis le navigateur dans une unité systemd, comme les missions, plutôt que dans fygo-ui.
3. Points d'arrêt avec validation humaine dans les missions (proposition C).
4. Page web de `fygo data` en lecture seule (conception : docs/DONNEES.md, section 13).
5. Contrôle de santé actif qui relance un service bloqué mais vivant (A6).
6. Décodage spéculatif : banc ADR-064 (A7).
7. Limitation de débit sur l'échange de codes de connexion.
