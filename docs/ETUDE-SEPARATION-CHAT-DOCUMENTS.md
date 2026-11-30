# Étude — séparation FYGO Chat / FYGO Documents (30/11/2026)

**Nature :** étude en lecture seule. Aucun code, aucune configuration ni aucun service n'a été modifié. Aucun banc, aucun
sous-agent. Rien n'a été exécuté contre la production : lecture du code, du journal (`var/fygo.db` en `mode=ro`) et du
code d'Open WebUI v0.13.3 présent dans le stockage Podman local.

**Contradiction de la demande, et choix retenu.** La demande ouvre par « corriger ces anomalies », puis fixe une mission
« exclusivement […] en lecture seule », « ne rien développer ». La règle la plus stricte est appliquée : **aucune
anomalie n'est corrigée**. Les 60 signalements servent de données d'entrée ; chacun est rattaché à une cause et à une
étape (§ 10). Les corrections attendent une décision (§ 12).

**Niveaux de preuve :** **[V]** vérifié (code lu ou journal compté) ; **[D]** déduit du code, non exécuté ;
**[H]** hypothèse à essayer ; **[E]** estimation.

## 1. Synthèse

1. **La séparation est faisable sans nouvelle couche.** Le moteur RAG (`fygo/knowledge.py`) est déjà indépendant du chat.
   Le couplage est dans le parcours de l'assistant (`chat/assistant.py`, `chat/experimental.py`) et dans l'aiguillage
   commun (`Adapter.special`).
2. **La recette confirme le besoin.** fygo-docs a été consultée d'office dans **103 tours d'assistant sur 133** (77 %),
   dont 97 sans aucune recherche demandée par le modèle **[V]**. Au moins 22 signalements sur 60 s'en plaignent
   (recherche de motifs ; 36 textes atteignent la limite de 500 caractères, donc c'est un minimum).
3. **Dans le parcours rc5, ces extraits ne sont pas donnés au modèle** (`FYGO_CHAT_DOCS_BLOCK` absent du profil). Ils
   servent de preuves au vérificateur et s'affichent comme « consultés » **[V]**. C'est surtout un coût et un affichage
   trompeur. La vraie intrusion dans la réponse passe par `kb_search` (7 tours) et `_recheck2` (10 évènements) **[V]**.
4. **Les pièces jointes ont une cause probable, indépendante de la séparation** (§ 6) : Open WebUI 0.13.3 n'insère plus
   leur texte pour une session de navigateur en mode d'appel natif. À traiter en premier.
5. **Un cloisonnement naïf fuirait.** `Knowledge.search(q, [])` cherche dans **toutes** les bases du choix automatique
   **[V]**. Donner « aucune base » à FYGO Chat ne suffit donc pas, et un rôle J5 sans base est exposé au même défaut (§ 5).
6. **Recommandation :** la séparation **logique**, appliquée côté serveur, en **V1.0**, car elle traite une cause majeure
   des défauts de recette. Les **processus, versions et historiques séparés** en **V1.1**. Aucun critère n'est modifié.

## 2. Architecture actuelle

```
Navigateur ── Open WebUI :8092 (comptes, historiques, fichiers)
                   │  une seule connexion : /v1 (+ PUT /process : extraction des pièces jointes)
                   ▼
        chat.adapter :8091 ── identité ─ droits ─ garde de sortie ─ liens signés
                   │  _complete() aiguille sur le NOM du modèle
     ┌─────────────┼───────────────────────────┐
 fygo-assistant[/m]   fygo-rag[:base][/m]        fygo-fast, modèles locaux
     │                 (accepté, hors liste)      (« FYGO sans documents »)
     ├── special() ◄───┤                                   │
     │  portail, /signaler, effacement, livrables,         │ aucun special()
     │  pièces jointes, web                                │
     ▼                 ▼                                   ▼
 AssistantExp (rc5)   prepare() / rag_stream            gateway_stream
  ├ fygo_docs() D'OFFICE      │                            │
  ├ outils, dont kb_search    │                            │
  ├ _recheck2, vérificateur   │                            │
  └────────► fygo.knowledge ◄─┘                            │
                   └──── Brain / passerelle ── llama.cpp :8080 (LLM, embed, rerank)
```

Constats :
- **L'espace dépend du nom de modèle choisi par le client** (`chat/adapter.py`, `_complete`) **[V]**. Ce n'est pas une
  frontière de droits : seul `Adapter.allowed()` en est une, et il dépend du rôle, pas de l'espace.
- **« FYGO sans documents » n'est pas un FYGO Chat.** En flux, il va droit à la passerelle, sans `special()` : ni pièces
  jointes traitées par FYGO, ni `/web`, ni livrables, ni `/signaler`, ni outils **[V]**. L'utilisateur choisit donc
  aujourd'hui entre « outils **et** documents » et « ni l'un ni l'autre ».
- **Le parcours RAG direct existe déjà** (`prepare`, `rag_chat`, `rag_stream`) : choix des bases, dédoublonnage,
  reclassement, renvois. V0.28 l'a retiré de la liste, pas du code **[V]**. Dernier évènement `chat_rag` : n° 23596, donc
  aucun usage journalisé pendant la recette **[V]**.

## 3. Matrice des dépendances

| Composant | Rôle | Dépend du RAG | Dépend du chat | Couplage | Cible |
|---|---|---|---|---|---|
| `fygo/knowledge.py` | recherche hybride, reclassement, renvois | — | non | **indépendant** | mutualisé, appelé par Documents |
| `fygo/kbimport.py`, `ingest.py` | dépôt et indexation | oui | non | **indépendant** | Documents |
| `fygo/guardian.py` (`kb_allowed`) | droits par rôle | lit la liste des bases | non | faible | mutualisé ; l'espace s'ajoute dans l'adaptateur |
| Brain, passerelle, llama.cpp | modèles, embeddings, reclassement | non | non | **indépendant** | mutualisé |
| `chat/identity.py` | compte → rôle | non | non | **indépendant** | mutualisé |
| `chat/outguard.py` | garde de sortie | non | non | **indépendant** | mutualisé |
| `chat/adapter.py` : `prepare`, `rag_*` | parcours RAG direct | oui | aiguillage commun | moyen | socle de Documents |
| `chat/adapter.py` : `special()` | chemins spéciaux | par les livrables | oui | **fort** (ordre implicite, commun aux deux parcours) | liste de chemins par espace |
| `chat/assistant.py` : `fygo_docs()` | extraits d'office | oui | oui | **fort** (à chaque tour) | Documents seulement |
| `chat/experimental.py` (rc5) | boucle, rappels, vérificateur | **oui** (`_recheck`, `_recheck2`, `_base_hint`, `_widen`, `signal`) | oui | **très fort** : une seule méthode `answer` | Documents ; Chat suit le même code sans ses branches RAG |
| `chat/claims.py` | contrôle des affirmations | par les preuves reçues | non | faible (bibliothèque standard seule) | Documents |
| `chat/tools.py` | registre d'outils | `kb_search`, `kb_research` | oui | moyen (`available` existe déjà par outil) | registre commun, filtré par espace |
| `chat/documents.py` | pièces jointes | **non** pour l'analyse ; oui pour `add_to_base` | oui | faible | mutualisé ; l'ajout à une base : Documents |
| `chat/livrables_chat.py` | fichiers | **oui** : une base nommée dans la demande est cherchée (`sources`) | oui | moyen | mutualisé ; sources RAG : Documents seulement |
| `chat/websearch.py` | web sur demande | non | oui | faible | Chat |
| `chat/convmemory.py` | mémoire (désactivée) | non | oui | faible | par espace, si activée |
| `chat/profil.py` | profil rc5, dérive | mélange les deux | — | **fort** : 11 variables communes | deux profils à l'étape 5 |
| `var/fygo.db` | journal, bases, missions | oui | oui | **fort** (une base SQLite) | conservée ; champ `espace` dans les évènements |

Bases présentes **[V]** : defi-inference (21 documents), fygo-docs (36), ia-recherche (26), inference-locale (20),
python-docs (81), veille-ia (1 185, hors choix automatique).

## 4. Architecture cible

### Deux espaces dans Open WebUI

| Option | Principe | Pour | Contre | Avis |
|---|---|---|---|---|
| **A. Deux familles d'entrées, même adaptateur** | « FYGO Chat » et « FYGO Documents » (rapide et approfondi), une instance | faible coût, retour arrière simple | liste d'historiques commune ; le modèle peut être changé en cours de fil, à contrôler côté serveur | **V1.0** |
| **B. Deux adaptateurs, même Open WebUI** | deux connexions ; `OPENAI_API_BASE_URLS` accepte plusieurs URL **[V]** | profils, versions, redémarrages et clés distincts | un service et un port de plus ; historiques toujours communs | **V1.1** |
| **C. Deux instances d'Open WebUI** | deux conteneurs, deux bases | historiques vraiment séparés | comptes en double, J5 alourdi, sauvegardes et mises à jour en double | écartée, sauf exigence stricte sur les historiques |

Les dossiers d'Open WebUI peuvent ranger les conversations, mais ne sont **pas une frontière de sécurité**.

### Deux parcours, sans duplication

```
 _complete() ─ identité ─► espace = fonction(entrée demandée), fixé par le SERVEUR, lié au fil
        ├── CHAT       chemins : /signaler, effacement, pièces jointes, livrables (sans base), web
        │              boucle d'outils SANS kb_search, kb_research, fygo_docs, rappels RAG ; bases = aucune
        └── DOCUMENTS  chemins : pièces jointes, ajout à une base, livrables sourcés
                       parcours rc5 ou parcours RAG direct ; bases = droits du rôle ∩ bases choisies
 Communs : identité, Guardian, outguard, Brain / GPU, liens signés, journal, fabrication de fichiers
```

Règles de conception :
- **Pas de nouvelle classe ni de service en V1.0.** L'espace est une valeur attachée à la requête, comme le rôle
  (`adapter._who`). Il est lu par `allowed()`, `tools()`, `special()` et les branches RAG de rc5.
- **Les bases effectives sont une intersection** : droits du rôle ∩ bases permises par l'espace. Jamais une union.
- **Les anciens identifiants** (`fygo-assistant`, `fygo-rag…`, `fygo-fast`) restent acceptés. Proposition : `fygo-assistant`
  et `fygo-rag…` vont vers Documents, pour garder le comportement des anciens fils ; `fygo-fast` reste inchangé, car c'est
  aussi le modèle des tâches internes d'Open WebUI.
- **Rapide et Approfondi** restent proposés dans les deux espaces. Pour Documents, Bêta 1 n'a montré **aucun gain de
  justesse** en approfondi (écart 0, IC 95 % [−4 ; 4]) et une queue de latence longue : son maintien y est à décider. Pour
  Chat, rien n'est mesuré : le jeu 14 ne compte que 3 questions générales. La recette n'apporte rien non plus : les 133
  tours d'assistant journalisés ont tous utilisé gpt-oss-20b **[V]**.
- **Indépendance vis-à-vis des fournisseurs :** inchangée. Les deux espaces passent par Brain et la passerelle, modèles
  locaux seulement.

## 5. Cloisonnement

| Objet | Aujourd'hui | Cible |
|---|---|---|
| **Bases** | rôle → `[knowledge.access]` ; rien selon l'espace | Chat : aucune ; Documents : droits ∩ sélection ; refus avant toute recherche |
| **Contexte** | historique envoyé par Open WebUI (8 derniers messages dans l'assistant) | un fil garde l'espace de son premier tour ; un changement d'espace est refusé avec un message clair |
| **Historiques** | par compte, dans Open WebUI, tous espaces mêlés | V1.0 : même liste, espace indiqué ; V1.1 : à revoir selon l'usage |
| **Propositions (« oui »)** | par compte **et** `convo`, mais `convo` est **toujours vide** | clé (compte, fil, espace) |
| **Pièces jointes** | par compte, 24 h par défaut, non indexées | inchangé ; jamais de passage automatique vers une base |
| **Liens signés** | rôle dans la signature | inchangé ; l'espace n'ajoute aucun droit |
| **Autorisations** | identité désactivée : un seul utilisateur | J5 : contrôles par compte **et** par espace |

**Défaut 1 : une liste vide vaut « toutes les bases ».**
- `search()` fait `list(kbs or self.auto_names())` ; une liste vide devient donc « toutes, sauf `auto_exclude` » **[V]**.
- `_recheck2` et `prepare` calculent `auto_names(allowed) or allowed`. Si `allowed` vaut `[]`, ils passent `[]` **[D]**.
- **Effet :** un espace Chat « sans base », ou un rôle J5 déclaré avec `[]`, pourrait recevoir des extraits de toutes ces
  bases. `check_role` exige une entrée dans `[knowledge.access]`, mais n'interdit pas une liste vide **[D]**.
- **Aujourd'hui :** l'identité est désactivée et l'unique rôle `chat` a accès aux bases. Aucun accès croisé n'a été
  observé, et le scénario n'a pas été exécuté.
- **Correction proposée :** distinguer `None` (non précisé) de `[]` (aucune base, donc aucun résultat) **dans
  `Knowledge.search`**, y compris dans la variante bilingue. Vérifier tous les appelants, avec des tests négatifs. À faire
  **avant** la séparation et avant J5.

**Défaut 2 : l'identifiant du fil n'arrive pas.**
- Le champ `convo` est vide dans **133 tours sur 133** de la période étudiée **[V]**. L'adaptateur lit `body["chat_id"]`.
- Open WebUI sait l'envoyer dans l'en-tête `X-OpenWebUI-Chat-Id`, mais seulement si `ENABLE_FORWARD_USER_INFO_HEADERS`
  est actif **[V]**. Le script ne l'active qu'avec l'identité (J5), et l'adaptateur ne lit pas cet en-tête **[V]**.
- **Effet :** pour un même compte, les propositions ne sont pas isolées par fil. Un tour dans un autre onglet peut rendre
  un « oui » introuvable **[D]**. Lier un fil à un espace dépend donc de ce point.
- **Confiance :** l'en-tête n'est pas signé, contrairement au jeton d'identité. Il n'est recevable que sur la connexion
  authentifiée par la clé de l'adaptateur, et toujours combiné au compte.

**Sans identifiant de fil, la séparation V1.0 garde une limite :** les bases restent cloisonnées à chaque requête, mais
une réponse de Documents déjà présente dans le fil peut être relue par Chat après un changement de modèle.

## 6. Pièce jointe temporaire ou base persistante

| | Pièce jointe | Base RAG |
|---|---|---|
| But | analyser un fichier maintenant | interroger un fonds durable |
| Stockage | `var/chat-docs/<compte>/`, 24 h par défaut | `kb_docs`, `kb_chunks` |
| Recherche | passages choisis par recouvrement lexical, sans embedding | hybride et reclassement |
| Espaces | Chat **et** Documents | Documents seulement |
| Passage de l'un à l'autre | jamais automatique | demande explicite du propriétaire → dépôt → confirmation dans le portail (mécanisme existant, `add_to_base`) |

Cette distinction existe déjà dans `chat/documents.py` **[V]** et doit être conservée telle quelle.

### Pourquoi les pièces jointes échouent dans le navigateur (T07.1, T12.2)

1. **L'extraction fonctionne [V].** Le journal la montre avant chaque échec : PDF de 2 771 octets → 1 532 caractères ;
   CSV de 126 octets → 202 caractères ; PDF de 9,5 Mo → OCR de 12 pages. Les tours qui suivent sont des `chat_assistant`.
2. **Le chemin documents ne voit rien [V].** Aucun évènement `chat_documents` pendant la recette ; le seul du journal
   (n° 34341) lui est antérieur. Ce chemin attend des balises `<source>` dans les messages.
3. **Open WebUI 0.13.3 ne les insère plus par défaut [V, code lu].** `is_file_context_enabled` vaut vrai par défaut
   seulement si `function_calling == 'legacy'` **ou** s'il n'y a pas de `session_id`. Or le mode par défaut est `native`,
   et `session_id` accompagne les sessions interactives. Dans ce cas, `add_file_context` peut ajouter une simple
   référence `<attached_files>`, pour des outils intégrés que l'adaptateur n'utilise pas.
4. **Cela peut expliquer l'écart avec les tests automatisés [H] :** un appel d'API sans `session_id` reçoit le texte. Les
   scripts de validation n'ont pas été relus sur ce point.

**Conclusion : cause très probable, non reproduite.** Aucune requête réelle du navigateur n'a été capturée. Correctif
minimal à essayer : déclarer `info.meta.capabilities.file_context = true` dans `/v1/models`, qui porte déjà
`info.meta.description`. À vérifier en essai isolé : Open WebUI conserve-t-il ce champ, la balise `<attached_files>`
doit-elle être retirée, l'historique et les relances restent-ils corrects ? Solution de rechange : le mode `legacy`, aux
effets plus larges. **La preuve doit venir d'un vrai navigateur**, pas d'un appel d'API.

**T07 (9 Mo, environ 20 s signalées) :** une extraction de 9,5 Mo par OCR est journalisée à **35,1 s** (12 pages) **[V]**.
Le rapprochement avec ce signalement est probable, pas établi ; la durée du transfert n'est pas mesurée. Ce chemin
n'indexe rien.

## 7. Composants mutualisés

| Composant | Partage | Point d'attention |
|---|---|---|
| LLM, routeur, GPU | total | un seul GPU : la séparation n'ajoute **aucune capacité** ; l'arbitrage reste commun |
| Embeddings, reclassement | Documents (et missions) | Chat ne les appelle plus ; gain de latence **non mesuré** |
| Identité, Guardian | total | l'espace restreint, jamais n'élargit |
| Garde de sortie, liens signés | total | mêmes règles dans les deux espaces |
| Supervision, signalements | total | ajouter l'espace, le profil et le commit chargé (L01) |
| Sauvegardes | total | V1.1 : inclure la seconde unité et son profil |
| Livrables | moteur commun | Chat : demande et pièces jointes ; Documents : extraits en plus |
| Missions | moteur commun | **risque de contournement** : une mission lancée depuis Chat peut chercher dans les bases. Son autorisation doit porter une liste de bases vide, réellement appliquée (`kb_allowed` filtre déjà selon `grant["bases"]`) |
| Pipelines, skills, MCP | moteur commun | même risque : `reponse-sourcee` utilise le RAG ; à exclure de Chat ou à filtrer côté serveur |

## 8. Benchmarks, configurations et versions

| | V1.0 (option A) | V1.1 (option B) |
|---|---|---|
| **Profils** | un profil rc5, plus un réglage explicite de l'espace, suivi par le contrôle de dérive | `chat` et `documents` dans `chat/profil.py` ; dérive contrôlée par unité |
| **Versions** | un commit commun ; `/version` et le journal indiquent le composant et l'espace | chaque service servi depuis sa propre extraction étiquetée ; sinon les « versions » ne sont que des drapeaux dans le même arbre |
| **Retour arrière** | global | par service, si le format de `var/fygo.db` reste compatible |
| **Jeux** | Documents : jeux RAG figés ; Chat : jeu neuf | indépendants, avec un test commun de cloisonnement |

Jeu Chat à créer (rien n'est lancé) : raisonnement, rédaction, code, consignes négatives, fichiers fournis, outils, web,
abstention. **Les scores Chat et Documents ne doivent pas être moyennés** : une moyenne pourrait masquer l'échec de J1.

Latence des tours `chat_assistant` journalisés pendant la recette **[V]** : 28/11, 51 tours, médiane 9,3 s, p95 42,2 s ;
30/11, 82 tours, **médiane 63,8 s, p95 370 s**. Ce **n'est pas un banc** : demandes non comparables, missions et charge
non contrôlées, tours tous supposés issus de la recette. L'écart du 30/11 n'est **pas expliqué** ici et doit l'être avant J6.

## 9. Effets sur J1–J6, C1–C9 et les lots

**Aucun critère n'est modifié.** Les points marqués ◆ demandent l'accord du propriétaire.

| Élément | Effet |
|---|---|
| **J1 / C1** | reste **non atteint** (31 à 34/40). La séparation **n'améliore pas en soi** les faiblesses documentaires (questions en français sur des documents en anglais, passages multiples, fausses prémisses). ◆ Choisir l'espace auquel J1 s'applique, et un éventuel critère propre au Chat. Sans décision, J1 garde son périmètre et se remesure sur un jeu neuf. |
| **C2** | médiane et p95 inchangés. ◆ Mesure par espace ; d'ici là, les seuils actuels s'appliquent à l'ensemble. |
| **J2 / C3** | les faux refus de calcul (T09) se corrigent sans désactiver la protection. |
| **J3 / C4** | **compromis en usage réel** tant que les pièces jointes et les défauts des fichiers ne sont pas traités. |
| **J4 / C5** | mission 34 (513 s, relecture en échec) et mission 35 (fichier `.odt` en texte brut déclaré réussi) : à rejouer dans J4, selon les signalements. |
| **J5 / C6** | défauts 1 et 2 du § 5 à traiter **avant** les essais à deux comptes ; ajouter les attaques entre espaces. |
| **J6 / C8, C9** | séparer **avant** RC1. La faire pendant la campagne remettrait le compteur à zéro. |
| **L1, L2 (intégrés)** | sélecteur, guide et suggestions à adapter ; profil et tests du parcours de production à étendre, jamais à contourner. |
| **L3** | Bêta 2 à placer **après** la séparation, sinon elle mesurerait un parcours destiné à changer. |
| **L4** | cloisonnement par compte et par espace ; base d'aide et base d'administration (D4, M8-R2) dans Documents. |
| **L5** | pas d'unité nouvelle en V1.0 ; une de plus en V1.1. |
| **L6** | guide, architecture et retour arrière à mettre à jour ; **pas de réindexation de fygo-docs avant ce lot**. |
| **L7** | inchangé : toujours le risque majeur. |
| **L8, L9** | l'étape 5 entre dans L8 (V1.1) ; L9 inchangé. |

Origine des lots : M1 → L2 et L5 ; M2 → L1, L3 et L5 ; M3 → L9 ; M4 → L5 et L8 ; M5 → L5, L8 et L9 ; M6 → L1, L4 et L8 ;
M7 → L0, L5 à L8 ; M8 → L0, L1, L4, L6 et L8. Aucun audit n'est rouvert, aucun numéro de mission n'est créé.

## 10. Les 60 signalements, par cause

Les numéros sont ceux de la page Signalements. Un signalement peut avoir plusieurs causes. Les constats viennent du
propriétaire ; la colonne « Analyse » indique ce que l'étude a pu vérifier.

| Cause | Signalements | Analyse | Espace, étape |
|---|---|---|---|
| **RAG non sollicité** | 35508, 35517, 35523, 35539, 35577, 35594, 35607, 35621, 35646, 35673, 35683, 35692, 35702, 35749, 35755, 36613, 36617, 36627, 36631, 36635, 36639, 36652 (au moins) ; 36741 évoque une recherche documentaire malgré la consigne | `fygo_docs()` s'exécute à chaque tour, sans lire les interdictions **[V]** | Chat, étape 2 |
| **Pièces jointes** | 35323, 35513 ; durée et progression : 35485 | § 6 | commun, étape 1 |
| **Calculs dans les fichiers** | 35468, 35473 | refus journalisés : « le nombre 6 ne figure pas dans les sources ». Seuls 1 et 100 sont des constantes admises. Le modèle écrit une moyenne sous la forme `/ 6` **[V]**. Piste : fonctions `SOMME` et `MOYENNE` déclarées et calculées par FYGO, plutôt qu'une liste de constantes plus large | livrables, étape 3 |
| **Forme et contenu des fichiers** | 35484, 35486, 35487, 35495, 35500, 35504, 36741, 36917 | noms et doubles extensions, feuilles ou diapositives en trop, 4:3, consignes recopiées, graphique absent. `datalivrable.py` produit une feuille « Synthèse » **[V]** ; son lien avec ces cas et les autres causes restent à reproduire | livrables, étape 3 (graphiques : D4) |
| **Fichier demandé à tort, ou mission au lieu d'un fichier** | 36621, 35460, 36917 | les exclusions de `format_demande` visent « comment » et les mots de programmation, pas les négations **[V]** ; un PDF a bien été produit juste avant 36621 **[V]**. Mission 34 : aiguillage non reproduit. ODT, ODS, MD, TXT, JSON et HTML ne sont pas des formats activés **[V]** | commun, étape 3 ; missions : J4 |
| **Proposition introuvable** | 35303 | `P-1a2b3c4d5e6f` **n'existe pas** dans les propositions du journal **[V]** : identifiant probablement écrit par le modèle. **Le refus était correct** ; il faut empêcher l'affichage d'une fausse proposition. Le défaut 2 est distinct | commun, étape 1 |
| **Modèle mal identifié** | 35571, 35577, 35621, 35646, 35683, 35692, 35755, 36613 | les 133 tours ont utilisé gpt-oss-20b **[V]** ; le modèle servi doit être donné par FYGO, pas par le LLM | commun, étape 3 |
| **Statut « ok » malgré une erreur, appels MCP** | 35636, 35658, 35673 | pour un outil MCP, tout texte sans préfixe `REFUSÉ` ou `ERREUR` est noté « ok » **[V]** ; le format des retours concernés reste à relire. Arguments modifiés et appels manquants : à reproduire | Chat, étape 3 |
| **Réponse tronquée ou mise en forme** | 35517, 36652, 36627, 35702, 35539 | troncature : cause non établie (budget, délai ou modèle). Bloc JSON non fermé avant les sources : à reproduire | commun, étape 3 |
| **Calculs et affirmations faux** | 35508, 35727, 35714, 35741 | marge, pourcentages, confidentialité affirmée sans preuve, rôles confondus ; aucun recalcul fait ici | Chat (35508, 35714), Documents (35727, 35741) ; J1, J2 |
| **Python et graphiques dans le chat** | 35523, 35527 | **fonction absente, pas une régression** : `py_run` n'est pas au registre du chat. L'exposer change la sécurité ◆ ; pour les graphiques, préférer un moteur déterministe | Chat, V1.1 |
| **Web et URL** | 35551, 35555 | la recherche existe, mais seulement avec `/web` ou une formule reconnue ; aucun outil web n'est proposé au modèle **[V]**. T14.1 : formule exacte non disponible. Lecture d'URL : fonction absente du registre du chat, à étudier (SSRF) ◆ | Chat : `/web` plus visible, étape 2 ; URL : V1.1 |
| **Mémoire persistante** | 35547 ; 35539 pour la mémoire du fil (jugée correcte) | mémoire d'Open WebUI désactivée (`ENABLE_MEMORIES=false`) et mémoire FYGO désactivée **[V]**. Choix de configuration | Chat, V1.1 ◆ |
| **Anonymisation** | 35490, 35587 | limite écrite dans `SKILL.md` : un nom n'est masqué que s'il figure dans `names` ; adresses postales et dates de naissance absentes de la description **[V]**. D'abord corriger l'annonce, puis étendre | Chat, étape 3 (annonce), V1.1 (extension) |
| **Typographie** | 35601 | skill à rejouer seul, pour distinguer sa sortie de la réécriture du modèle | Chat, étape 3 |
| **Catalogue et missions (exposition)** | 35489, 35571, 35577, 35607, 35621, 35692, 35741, 35749 | catalogue à compléter à partir du registre réel. 35749 : `mission_propose` existe **[V]** ; son absence dans ce tour est à comprendre | Chat, étape 3 ; J4 |
| **DocSpace : lecture de fichiers** | 36617, 36631, 36635, 36639 | l'outil actif est un **inventaire** ; les outils de données sont désactivés (D3) et ne suffiraient pas pour tous les formats. Fonction à décider ◆ | Documents ; J2 et V1.1 |
| **DocSpace : chemins, erreurs, doublons** | 35755, 36613, 36652, 36661, 36685, 36700, 36711 | sans dossier, l'outil rend racines et sous-dossiers, **pas les fichiers** **[V]** : en déduire zéro fichier est une erreur. 36711 : chemin altéré dans l'appel, selon le signalement. Autres causes à reproduire ; refus de périmètre à conserver | Documents, étape 3 |
| **Renvois sur les commandes** | 35491 | faux positif du vérificateur ou vraie absence : à rejouer sans affaiblir le contrôle | Documents, étape 3 |
| **Raccourcis permanents** | 35488 | le script fixe 5 suggestions, sans « Anonymiser » ni « Une image » **[V]** | commun, étape 2 |
| **Durée d'un pipeline** | 35702 | surcoût signalé de 17,8 s, non décomposé | Chat, étape 3 |
| **Versions différentes** | 37280 | l'adaptateur annonce `1730497` sur `/version` **[V]**. `fygo-ui` tourne depuis le 27/11 à 23:54:52, donc avant cette fusion (00:02:35) **[V]** ; sa version n'a pas été interrogée, mais l'écart est cohérent | supervision, étape 1 |
| **Réussites à garder en non-régression** | 35594, 35607, 35646, 35658, 35683, 36671 (parfois avec réserves) | sélection de skill, skill indisponible, outil MCP, erreurs MCP, périmètre Git, chemins DocSpace | tests, étape 1 |

**Limite :** 36 descriptions atteignent la limite de 500 caractères (`MAX` dans
`fygo/signalement.py`). Leur fin n'a pas été enregistrée : avant correction, le propriétaire devra fournir ses notes
complètes pour les cas concernés.

## 11. Trajectoire

Les étapes ne sont pas des missions numérotées. Chacune se fait dans un clone, puis en essai isolé ; l'activation se
décide palier par palier, avec un point de restauration. Estimations **[E]**, hors temps du propriétaire.

| Étape | Contenu | Effort | Risque | Sortie | Cible |
|---|---|---|---|---|---|
| **1. Préalables** | pièces jointes ; `None` ou `[]` ; identifiant du fil ; fausses propositions ; commit par composant ; scénarios de non-régression | 1,5 à 2 j, 80 à 120 appels | moyen : l'identifiant du fil touche au parcours J5 | pièce jointe lue **depuis un vrai navigateur** ; `search(q, [])` ne rend rien ; un « oui » ne vaut que dans son fil | V1.0 |
| **2. Séparation logique** (option A) | espace fixé par le serveur, entrées du sélecteur, bases et outils filtrés, chemins par espace, missions et pipelines compris | 2 à 3 j, 120 à 180 appels | **élevé** : régression de rc5, contournement par mission ou pipeline | Chat : **0 appel** au RAG, même sur demande piégée ; Documents : comportement rc5 conservé, hors changements décidés | V1.0 |
| **3. Anomalies communes** | fichiers, négations, statuts, modèle servi, DocSpace, rendu, catalogue | 3 à 4 j, 150 à 220 appels | moyen : ne pas affaiblir les contrôles | chaque cas rejoué ; fichiers rouverts avec un lecteur indépendant | V1.0 |
| **4. Mesure** | Documents sur un jeu neuf figé ; jeu Chat ; Bêta 2 | 2 à 3 j, plus le GPU | J1 peut rester non atteint | résultats séparés, critères inchangés | V1.0 (L3) |
| **5. Séparation technique** (option B) | deux unités, deux profils, versions servies depuis des extractions étiquetées | 3 à 4 j | moyen : exploitation, schéma commun | redémarrage et retour arrière d'un espace sans toucher l'autre | V1.1 |

**Ordre :** 1 → 2 → 3 → 4 (avec le reste de L3) → J5 → RC1 → J6. L5 et L6 avancent sur le CPU, sans agents simultanés.

**Retour arrière des étapes 1 à 4 :** la séparation est commandée par un réglage désactivé par défaut. L'éteindre rend les
entrées et l'aiguillage actuels, sans migration de données ni réindexation. La correction de `search(q, [])` ne doit
**pas** dépendre de ce réglage. Un fil ouvert dans un nouvel espace devra rester lisible ; le comportement de ses
identifiants après retour arrière est à tester.

### Scénarios comparés

| Scénario | Effet sur la V1.0 [E] | Avis |
|---|---|---|
| **S1. Tout reporter en V1.1** ; corriger seulement les anomalies (étapes 1, 3 et 4) | moins de développement, mais RAG non sollicité en J6, ou correctif partiel à refaire | non retenu |
| **S2. Séparation logique en V1.0, technique en V1.1** | 8,5 à 12 j pour les étapes 1 à 4, dont **2 à 3 j propres à la séparation** ; l'étape 4 recoupe L3 | **recommandé** |
| **S3. Séparation complète en V1.0** | 3 à 4 j de plus ; L5, J5 et RC1 alourdis | non retenu |

**Calendrier [E] :** « seconde quinzaine de janvier 2027 » était déjà une borne au plus tôt, avant la recette. Les étapes 1
à 3 demandent 6,5 à 9 j de travail, soit environ 3 ou 4 missions, donc **environ 2 semaines de plus** au rythme retenu
(2 missions par semaine). La séparation elle-même en représente moins d'une ; le reste vient des anomalies, à traiter dans
tous les cas. **V1.0 plutôt début février 2027 au plus tôt**, sans garantie et sans compter un nouvel échec de J1 ou J2.

## 12. Recommandation et décisions attendues

**Recommandation : S2.** Séparation logique en V1.0, séparation technique en V1.1.
- **Pour la V1.0 :** c'est la réponse la plus directe au reproche le plus fréquent. Elle rend les mesures interprétables
  et doit précéder J6, car un changement pendant la campagne remettrait le compteur à zéro.
- **Contre une séparation technique immédiate :** aucun besoin démontré de versions indépendantes avant la V1.0, aucune
  capacité GPU gagnée, et une unité de plus à sécuriser, sauvegarder et restaurer.
- **Ce que la séparation ne règle pas :** J1, les pièces jointes, la qualité des fichiers et les latences du 30/11.
- **Condition d'arrêt :** si l'étape 2 ne garantit pas 0 appel au RAG depuis Chat, missions et pipelines compris, elle
  n'est pas activée. Le report en V1.1 est alors proposé.

Décisions demandées au propriétaire :
1. **Corrections :** lancer l'étape 1 ? C'est la partie « corriger » de la demande, non engagée ici.
2. **Trajectoire :** S2, avec les étapes 2 et 3 avant Bêta 2 ?
3. **Historiques :** une liste commune suffit-elle en V1.0 ? Une séparation stricte impose de réexaminer l'option C.
4. **Anciens fils :** `fygo-assistant` vers Documents (proposé) ou vers Chat ?
5. **Critères :** périmètre de J1 et C2 par espace, critère propre au Chat ? Sans accord, rien ne change.
6. **Approfondi :** le garder dans Documents malgré Bêta 1 ?
7. **Fonctions nouvelles** (Python, lecture d'URL, mémoire, lecture DocSpace) : proposées après la V1.0, sauf avis
   contraire ; les outils de données restent dans D3.
8. **Signalements :** fournir la fin des textes tronqués ; relever la limite de 500 caractères ?

## 13. Limites de l'étude

- Aucune reproduction, aucun essai et aucune capture de requête : les points [D] et [H] restent à confirmer.
- Le code d'Open WebUI lu est celui d'une couche du stockage Podman local. Le script vise v0.13.3 par défaut, mais le lien
  entre cette couche et le conteneur en marche n'a pas été contrôlé.
- État des services lu le 30/11 à 20:32 : 5 services actifs, PID inchangés. Ni `doctor`, ni `health-check`, ni
  `release-check`, ni tests n'ont été lancés.
- Les comptages partent de l'évènement n° 35250 (28/11) et supposent que les tours journalisés viennent de la recette. Le
  classement des signalements repose sur une lecture et des motifs de texte, pas sur une relecture croisée.
- Les efforts sont des ordres de grandeur, sans mesure.
