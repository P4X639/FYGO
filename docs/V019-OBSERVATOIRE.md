# V0.19 — Observatoire IA utile, vérifiable et cohérent

Branche `v019-obs` (clone `~/experiments/fygo-v019-obs`), nuit du 23 au 24/11/2026. **Rien n'est en production** : aucun
service redémarré, aucune fusion.

Conditions de mesure :

- copie de `var/intel.db` faite avec l'API SQLite `backup`, source ouverte en `mode=ro`
  (`~/experiments/fygo-v019-obs-data/intel.db`, non commitée) ;
- **aucune requête réseau externe** : aucune nouvelle collecte ;
- les tests utilisent des réponses HTTP **simulées** (transport factice), jamais présentées comme des données réelles.

Statut :

- **testé** : tests unitaires, audit sur la copie, page dans Firefox sur une instance isolée ;
- **non validé** en production.

## 1. Audit chiffré de la qualité (nouveau)

`fygo/intel/obs_audit.py` mesure les données en lecture seule, sans réseau. Trois points d'accès :

- `python3 -m fygo intel observatoire --audit` ;
- `python3 -m fygo.intel.obs_audit <copie>.db [--derives]` ;
- `GET /api/observatoire/qualite`.

Il mesure, par rubrique :

- les entrées, les versions et les entrées valides ;
- la fraîcheur de chaque source ;
- les champs manquants ;
- les dates invalides ou futures ;
- les sources en échec, avec leur motif ;
- les doublons : versions consécutives identiques, même nom, même système dans un même tableau, même identifiant
  canonique ;
- les prix non vérifiés.

Les « dérivés » sont les indicateurs que la page affiche. Le même script a produit la mesure « avant » (code V0.18) et la
mesure « après » ; un indicateur absent d'une version vaut « non calculé ». Les résultats bruts sont dans
`~/experiments/fygo-v019-obs-data/audit-avant.json` et `audit-apres.json`.

### Qualité avant / après (même copie, données du 22/11 11 h 38, mesurées le 23/11 vers 23 h)

| Indicateur | Avant (V0.18) | Après (V0.19) |
|---|---|---|
| Entrées : GitHub / évolutions / classements / tarifs | 205 / 187 / 538 / 476 | identique (aucune collecte) |
| Dates invalides / futures | 0 / 0 | 0 / 0 |
| Entrées sans source ou sans lien https | 0 | 0 |
| Sources en échec | 1 sur 44 : `lmarena:text/coding`, jamais réussie, « The read operation timed out » | identique, affichée par source |
| Fraîcheur des rubriques quotidiennes (35 h) | « à jour » (seuil 48 h) | « en retard : échéance de collecte manquée » (seuil de la surveillance : 24 h + 6 h) |
| Fraîcheur par source visible | non | oui (44 sources : état, âge, erreur) |
| GitHub : contributeurs / commits / releases non collectés | 169 / 169 / 169 sur 205 | identique (enrichissement par rotation, 12 par jour) |
| GitHub : dates de releases absentes | 205 | identique (collectées depuis la V0.17, aucun enrichissement depuis) |
| GitHub : instantanés par dépôt (1 / 2 / 3) | 37 / 95 / 73 | identique |
| GitHub : émergence | verdict sur un seul intervalle de croissance ; 205 « données insuffisantes » | croissance soutenue exigée ; 205 « non évaluable » (au plus 2 jours d'observation sur 0,8 j) |
| GitHub : « potentiellement utile à FYGO » | non calculé | 136 sur 205 (critères au § 2) |
| Évolutions : statuts | disponible 127 · annonce 72 · expérimental 9 | disponible 127 · annonce 32 · **non qualifié 40** · expérimental 9 |
| Évolutions : catégories | non calculé | multimodalité 79 · agents 15 · programmation 15 · outils 9 · raisonnement 4 · recherche 4 · aucune catégorie citée 98 |
| Assistants sans source officielle | non signalé par un état | Claude : intermédiaire seulement (5 versions OpenRouter) ; Copilot : aucune entrée |
| Classements : tableaux affichés / sans date | 13 / 0 | 13 / 0 |
| Classements : lien direct vers le classement original | page générale du benchmark | 12 sur 13 ; le 13ᵉ est une mesure locale, sans classement public |
| Classements : méthodologie résumée | 0 sur 13 | 13 sur 13 |
| Classements : doublons même système, même tableau (données) | 13 | 13 (masqués à l'affichage depuis la V0.18) |
| Tarifs : prix non publiés / cache non publié | 10 / 134 | identique |
| Tarifs : prix non vérifiés auprès du fournisseur | 476 sur 476, non signalé par ligne | 476 sur 476, signalé par ligne (origine et vérification) |
| Tarifs : variations calculées (entrée-sortie / cache) | 11 / non calculé | 11 / 0 (aucun prix de cache modifié dans l'historique) |
| Tarifs : changements de conditions | non suivis | 2 (prix de cache nouvellement publié : `google/gemma-3-4b-it`, `gryphe/mythomax-l2-13b`) |
| Doublons de versions consécutives, annonces ou identifiants canoniques | 0 | 0 |

## 2. GitHub

Ce qui existait déjà et reste inchangé : les sept signaux séparés de la V0.17, la tendance avec tolérance de la V0.18,
les signaux à vérifier.

Ajouts de la V0.19 :

- **Croissance récente.** La fenêtre réellement mesurée s'affiche (`intervalle_reel_jours`), par exemple
  « 7 j (mesuré sur 6,99 j) ».
- **Émergence** (`A.emergence`, champ `emergence`). Elle se calcule sur la série des étoiles. La source est
  l'historique `obs_records` : chaque version vaut de sa première collecte à sa dernière vérification.
  - Une seule observation est retenue par jour calendaire : deux collectes rapprochées ne comptent qu'une fois.
  - Fenêtre : 30 j. Le nombre de jours d'observation et la durée couverte sont toujours rendus.
  - États :
    - **non évaluable** : moins de 3 jours d'observation, ou moins de 7 j couverts ;
    - **soutenue** : croissance totale positive, au moins 2/3 des intervalles en hausse, et aucun intervalle ne porte
      plus de 60 % de la hausse ;
    - **pic isolé** : un intervalle porte plus de 60 % de la hausse ;
    - **irrégulière** ;
    - **stable ou en baisse**.
  - « Pic isolé » et « irrégulière » sont marqués « momentanée ».
  - **Croissance suspecte** : un saut d'au moins 50 % entre deux observations consécutives. Le signalement est daté, et
    ne conclut jamais sur l'origine des étoiles.
- **Légitimité.**
  - « Émergence confirmée » exige en plus une croissance soutenue et aucune croissance suspecte.
  - Une émergence « non évaluable » donne le verdict « données insuffisantes ».
  - Sans série, le comportement de la V0.17 est inchangé (test existant).
- **Potentiellement utile à FYGO** (`A.utile_fygo`, filtre de la page, `?utile=1`). Les quatre critères sont **tous**
  exigés :
  1. un thème FYGO : un domaine parmi inférence, quantification, RAG, agents, MCP et optimisation GPU, ou un mot-clé
     parmi llama.cpp, gguf, vulkan, rocm, strix, local-first, offline, self-hosted, on-device, MCP, RAG et retrieval ;
  2. une licence permissive ;
  3. un dépôt non archivé ;
  4. un envoi de code depuis moins de 90 jours.

  C'est un indicateur de tri, pas une recommandation : les recommandations restent celles de la V0.17.
- **Date et source** sous chaque dépôt.

## 3. Évolutions des assistants

**Ce que le code collecte réellement :**

- les comptes Hugging Face officiels, soit les poids publiés ;
- les flux officiels lisibles d'OpenAI, de Google (deux flux) et de Mistral ;
- les versions ajoutées au catalogue OpenRouter depuis 90 jours.

Anthropic, Copilot, xAI, Perplexity, DeepSeek, Qwen et Kimi n'ont aucun flux lisible vérifié. Pour Copilot, les modèles
Phi de Microsoft sont exclus à juste titre.

Ajouts de la V0.19 :

- **Statut.**
  - « disponible » si la disponibilité est affirmée.
  - « expérimental » pour preview, bêta, labs…
  - « annonce » seulement si le texte présente quelque chose (introducing, launch, announce…).
  - Sinon **« non qualifié »** : la source ne permet pas de trancher. Sur la copie, 40 entrées passent d'« annonce » par
    défaut à « non qualifié », par exemple « Combatting adversarial distillation ».
- **Catégories** (`A.categories`) : raisonnement, programmation, multimodalité, recherche, agents, contexte, outils. Elles
  sont lues dans le titre, le résumé et la tâche Hugging Face.
  - Pour une version API, seuls le titre et les modalités déclarées comptent : le texte généré par FYGO (« contexte …
    jetons ») n'est pas lu.
  - Un faux positif a été écarté pendant la mise au point : « lower-memory devices » n'est pas du « contexte ».
  - L'onglet Évolutions a un filtre par catégorie ; le tableau des assistants donne les comptes par catégorie.
- **Couverture par assistant** (`etat_couverture`), en trois états :
  - « sources officielles lues » ;
  - « intermédiaire seulement : versions constatées au catalogue OpenRouter » (Claude) ;
  - « aucune entrée : aucune source lisible collectée » (Copilot). Rien n'est inventé.

Chaque entrée garde son URL, sa source, sa date de publication et sa date de vérification. L'audit compte 0 entrée sans
lien https.

## 4. Classements

Ajouts de la V0.19, pour chaque tableau (`ranking`, `matrix`) :

- **Méthodologie résumée** (`methodologie_resume`) ; le lien vers la méthodologie complète est conservé.
- **Lien direct vers le classement original** (`lien_classement`) :
  - SWE-bench : swebench.com ;
  - Open LLM Leaderboard : le space Hugging Face ;
  - LMArena : `https://lmarena.ai/leaderboard/{text|vision|webdev}` ;
  - le jeu de données réellement collecté (`donnees`) est affiché à côté.
- **Date de publication**, ajoutée aussi aux mesures locales.
- **Vue par benchmark** (`par_benchmark`), en plus de la vue par compétence. Il n'y a toujours ni classement général ni
  agrégat.

## 5. Tarifs

Ajouts de la V0.19 :

- **Variations du cache** (lecture, écriture) calculées à part : `variation_cache_precedent`, `variation_cache_{7,30,90}j`.
  Les mêmes règles de comparabilité s'appliquent : même source, devise, unité. L'entrée et la sortie ne changent pas.
- **Origine de chaque prix** :
  - officiel : grille du fournisseur saisie avec une date ;
  - intermédiaire : OpenRouter ;
  - estimation : le simulateur renvoie `nature` = « estimation ».
- **Vérification par ligne** :
  - « non vérifié auprès du fournisseur » ;
  - « concordant avec la grille officielle saisie le … » ;
  - « écart … : la grille officielle fait foi ».
- **Changements de conditions**, à partir de deux sources :
  - contexte ou modalités modifiés : conservés dans `changements_conditions`, sans créer de version de prix, et transmis
    d'une collecte à l'autre ;
  - dimension de prix publiée ou retirée : cache, raisonnement, recherche web.

  Avant la V0.19, un changement de contexte écrasait silencieusement la donnée (`refresh=True`).
- **Historique conservé.** Le calcul des variations entrée / sortie est inchangé : les tests V0.13 et V0.17 passent.

## 6. Fiabilité

**Quotas, vérifiés à la lecture du code et par les tests existants :**

- recherche GitHub sans jeton espacée de 7 s, API « core » de 1 s ;
- arrêt avant épuisement du quota (réserve de 5 requêtes « core », 1 « search ») ;
- attente d'au plus 75 s si la réinitialisation est proche, et une seule reprise ;
- cache ETag / Last-Modified ;
- une seule relecture pour un JSON illisible.

**Dernières données valides conservées lors d'un échec.** Couvert par :

- les tests V0.13, V0.14 et V0.17 existants ;
- un nouveau test `Fiabilite.test_echec_conserve_les_donnees_sans_requetes_repetees`. Toutes les sources répondent 503 :
  l'état est « échec », les prix sont identiques, la source est « en échec » avec son motif, et **chaque URL n'est
  demandée qu'une fois**.

**Fraîcheur :**

- `freshness()` donne désormais l'état de **chaque source** : à jour, en retard, en échec, jamais réussie.
- Une rubrique passe « en retard » au seuil de la surveillance V0.18 (24 h × fréquence + 6 h), puis « ancien » à
  48 h × fréquence, comme avant.

**Constat réel sur la copie :**

- aucune collecte depuis le 22/11 11 h 38 ;
- le passage du minuteur du 23/11 a dû appliquer l'ancienne règle d'échéance, celle d'avant la correction V0.18 fusionnée
  le 23/11 ; c'est une hypothèse cohérente avec docs/V018 § 3, **non vérifiée** dans les journaux systemd ;
- la page affichait « à jour » à 35 h ; elle affiche maintenant « en retard ».

## 7. Page (Firefox headless, instance isolée `essai obs19`, port 8097, copie de la base)

Script : `~/experiments/fygo-v019-captures/check19.py`. Captures : `obs-{1280,390}-*.png`.

**Résultats, aux deux largeurs (1280 et 390 px) :**

- 7 onglets ;
- 0 erreur JavaScript ;
- 0 échec de chargement ;
- 0 débordement horizontal.

**Éléments vérifiés :**

- fraîcheur par source, dans chacune des 4 rubriques ;
- 205 émergences « non évaluable » ;
- 136 lignes après le filtre « potentiellement utiles à FYGO » ;
- 41 étiquettes « non qualifié » ;
- Copilot affiché « aucune entrée » ;
- 15 lignes après le filtre de catégorie « agents » ;
- 13 liens « classement original » et les méthodologies résumées dans la matrice ;
- la colonne « Var. cache », l'origine « intermédiaire » et « conditions changées ».

**Points d'accès :**

- les 7 API (dont `/qualite`) et la page répondent 200 en 17 à 39 ms ;
- une route inconnue répond 404.

L'aperçu a été arrêté et supprimé (`essai.py nettoyer obs19`).

## 8. Tests

**Nouveaux tests** : `tests/test_v019_observatoire.py`, 15 tests, tous **OK**. Ils couvrent :

- l'émergence : non évaluable, une observation par jour, soutenue / pic / suspect / stable, légitimité ;
- l'utilité pour FYGO ;
- la série réelle sur 9 collectes simulées ;
- le statut « non qualifié » ;
- les catégories ;
- la couverture par assistant ;
- le lien direct et la méthodologie ;
- les variations du cache, l'origine et la vérification des prix ;
- les changements de conditions ;
- l'échec sans requêtes répétées ;
- l'état « en retard » ;
- l'audit en lecture seule.

**Modules ciblés, tous OK :** `test_v013/14/15/17/18_observatoire`, `test_intel`, `test_portal_v012` et
`test_v018_surveillance`, soit 134 tests. La suite complète n'a pas été lancée.

## 9. Limites et reste à faire

- **Liens LMArena par catégorie** : leur forme n'a pas été revérifiée par une requête, faute de réseau pendant ce
  chantier. À contrôler lors de la prochaine session réseau autorisée.
- **Émergence non évaluable aujourd'hui.** Il faut 3 jours d'observation couvrant au moins 7 j : premiers verdicts vers
  le 28-29/11 si les collectes quotidiennes reprennent.
- **« Utile à FYGO » est large** (136 sur 205), car les recherches GitHub ciblent déjà les thèmes FYGO. C'est un tri, pas
  une sélection.
- **Catégories et statuts** : expressions régulières sur des textes en anglais. Une formulation inhabituelle donne
  « non qualifié » ou aucune catégorie, jamais une invention.
- **Changements de contexte et de modalités** : suivis seulement à partir de la V0.19, sans historique antérieur.
- **Prix** : aucune grille officielle n'est saisie (`var/observatoire-manuel.json` est absent). Les 476 prix restent
  « non vérifiés auprès du fournisseur ».
- **`lmarena:text/coding`** : toujours « jamais réussie » dans la table `sources`, alors que les données existent
  (V0.18 § 2). Une collecte réussie suffira à corriger l'état.

## Retour arrière

Branche non fusionnée : il suffit de ne rien fusionner. Après une éventuelle fusion, `git revert` des commits V0.19. Les
données ne changent pas de schéma : seuls des champs JSON s'ajoutent dans `obs_records.data` des tarifs
(`changements_conditions`), et le code antérieur les ignore.
