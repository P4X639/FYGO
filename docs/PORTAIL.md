# Portail FYGO OS — point d'entrée unique (http://127.0.0.1:8090/)

**Statut : développé et testé sur une instance d'essai (branche `portail`). Non déployé.** Décision : ADR-078.

## 1. Ce que c'est

`http://127.0.0.1:8090/` devient la porte d'entrée de toute la plateforme. Une carte par service, regroupées par catégorie,
avec :
- l'état **mesuré** du service ;
- sa maturité et son droit d'accès ;
- sa version ;
- un bouton « Ouvrir » ou « Voir », seulement si une page existe ;
- sinon, la commande à taper.

On y trouve aussi une recherche, des filtres par état, catégorie, maturité et accès, et des favoris, gardés dans ce
navigateur seulement. Chaque page de fygo-ui a un lien « ← Portail » : tableau de bord, Veille, Innovations,
Optimisation, Inventaire, Bancs, À propos, Supervision. Open WebUI (FYGO Chat) n'est pas modifié : le projet ne contrôle
pas son interface.

Les routes existantes restent servies :

| Adresse | Avant | Après |
|---|---|---|
| `/` | page de supervision des missions | **portail** |
| `/supervision` | — | la page de supervision des missions, inchangée |
| `/portail` | — | portail (alias) |
| `/dashboard` et `/dashboard/veille`, `/dashboard/innovations`, `/dashboard/optimisation`, `/dashboard/inventaire`, `/dashboard/bancs` | inchangé | inchangé, plus un lien « ← Portail » |
| `/dashboard/decouvrir` | « Découvrir FYGO » | même page, titrée « À propos de FYGO » |
| `/a-propos` | — | « À propos de FYGO » (alias) |
| `/api/portal` | — | registre validé et états (JSON, en cache 30 s) |
| toutes les autres `/api/…` et `/v1/…` | inchangé | inchangé |
| `http://127.0.0.1:8092/` (FYGO Chat) | inchangé | inchangé |

Seul changement visible pour un ancien lien : `/` affichait la supervision des missions, qui est maintenant à
`/supervision`. Le portail y renvoie : carte « Supervision des missions » et accès rapide « Missions ».

### « À propos de FYGO »

Aucune rubrique portant ce nom n'a existé dans l'historique Git (recherche dans tous les commits). La rubrique existante
qui présente FYGO s'appelle « Découvrir FYGO » (e9a8f54, 17/11). Elle contient :
- fiche d'identité et version installée ;
- présentation, vision et objectifs ;
- histoire tirée de Git ;
- architecture et technologies ;
- guide ;
- développement et open source ;
- feuille de route ;
- FAQ et recherche dans la documentation.

Elle couvre tout ce qui est demandé : elle est **réutilisée telle quelle**, titrée « À propos de FYGO » et servie aussi à
`/a-propos`. Rien n'a été recréé.

## 2. Ajouter un service (sans toucher au code du portail)

Ajouter une entrée `[[service]]` à `fygo/services.toml`, ou un fichier `fygo/services.d/<id>.toml`, puis recharger la
page : le cache dure 30 s, et aucun redémarrage n'est nécessaire.

```toml
[[service]]
id = "mon-module"                       # minuscules, chiffres, tirets
nom = "Mon module"
description = "Ce qu'il fait, en une phrase."
categorie = "veille"                    # liste fermée : fygo/portal.py, CATEGORIES
maturite = "experimental"               # production | experimental | developpement | prevu
acces = "local"                         # local | compte-openwebui | cle-api | proprietaire
limites = "Ce qu'il ne fait pas encore." # OBLIGATOIRE depuis la V0.11
permission = "rôle X"                   # facultatif (V0.11) : droit précis en plus du niveau d'accès
option = "section.cle"                  # facultatif (V0.11) : réglage de fygo.toml qui conditionne la fonction
outil = "nom_outil"                     # facultatif (V0.11) : outil du chat ; module = "fygo/x.py" sinon
intentions = "autre façon de le dire"   # facultatif (V0.11) : pour « Que voulez-vous faire ? »
url = "/dashboard/mon-module"           # facultatif : chemin de fygo-ui ou http://127.0.0.1:PORT/…
vue = "interface"                       # interface | supervision | api
commande = "python3 -m fygo mon-module" # facultatif : affichée, jamais exécutée
sonde = "route"                         # route | systemd:fygo-….service|timer | http://127.0.0.1:PORT/health
version = "fygo"                        # facultatif : texte, « fygo », ou http://127.0.0.1:PORT/… (JSON « version »)
doc = "docs/MON-MODULE.md"
```

Règles :
- ne déclarer que ce qui existe ;
- une fonction en ligne de commande n'a pas d'`url` ;
- un service `prevu` n'a ni adresse ni commande ;
- un test vérifie que chaque commande `python3 -m fygo X` du registre existe, et que chaque document cité existe ;
- V0.11 : une fonction dont le code existe mais que le propriétaire n'a pas activée se déclare avec `option` : elle est
  affichée « Désactivé (code présent) », jamais comme utilisable. Détails : docs/V011-PORTAIL.md.

## 3. États affichés

| État | Signification | Mesure |
|---|---|---|
| Actif (vérifié) | le service répond | page de fygo-ui réellement demandée (et section `#ancre` présente), unité systemd `active` **et** adresse d'interface qui répond (V0.11), ou réponse HTTP 2xx/3xx |
| Désactivé (code présent) | V0.11 : le code existe, la fonction est coupée par un réglage | `option` non remplie dans la configuration de l'instance |
| Indisponible | une dépendance est arrêtée, la page ou la section manque, ou le code est introuvable | — |
| Non vérifié | V0.11 : page déclarée mais non demandée (portail calculé hors serveur) ; jamais affichée « active » | — |
| Installé, arrêté | l'unité existe mais ne tourne pas, ou l'adresse ne répond plus | unité `inactive`/`failed`, ou erreur de connexion ; le lien est alors masqué |
| Sans interface web | fonction réelle, utilisable en ligne de commande ou par le chat | aucune adresse déclarée |
| Prévu | annoncé, pas encore disponible | `maturite = "prevu"` |
| État inconnu | aucune sonde déclarée, ou réponse illisible | — |

La maturité (production, expérimental, en développement, prévu) est un autre axe que l'état : par exemple, un service
expérimental peut être actif.

**Disponibilité ≠ droit d'accès.** Le badge d'état dit si le service répond, et la ligne « Accès » dit qui peut s'en
servir. C'est chaque service qui contrôle l'accès, pas le portail :
- Open WebUI : comptes ;
- adaptateur et passerelle : clé d'API ;
- ligne de commande : compte système du propriétaire.

fygo-ui n'authentifie pas le navigateur : il n'écoute que sur la boucle locale. Le portail n'ouvre donc aucun droit
nouveau. Il ne fait que montrer des liens vers des pages déjà servies.

## 4. Sécurité et performances

Validation des déclarations : une entrée invalide est **écartée** et signalée en bas du portail, jamais affichée à moitié.
Sont refusés :
- tout hôte autre que 127.0.0.1, localhost ou ::1 ;
- tout schéma autre que `http` (`javascript:`, `data:`, `file:`, `https` vers l'extérieur…) ;
- les chemins `//…` ;
- les identifiants dans l'URL ;
- les unités hors `fygo-*` et les caractères de commande ;
- les champs inconnus, les textes trop longs, les caractères de contrôle ;
- les catégories, maturités et accès hors liste ;
- les documents hors du dépôt (`..`) ;
- un identifiant déjà déclaré : le premier fichier l'emporte, pas d'écrasement silencieux.

Côté page : les textes du registre sont insérés comme texte (aucun `innerHTML`). Les liens sont revalidés dans le
navigateur (boucle locale ou chemin de fygo-ui seulement). Les commandes sont affichées, jamais exécutées.

Sondes :
- seulement celles déclarées : aucun balayage de ports ;
- délai 1 s, 24 au plus ;
- unités interrogées en un seul `systemctl --user is-active`, qui lit l'état sans rien démarrer ;
- `GET /health` du serveur d'inférence ne charge aucun modèle.

Coût :
- cache de 30 s ;
- la page se rafraîchit toutes les 60 s, seulement quand elle est visible ;
- mesuré sur l'instance d'essai : réponse en cache 5 ms.

## 5. Inventaire (19/11/2026, généré depuis le registre)

41 services sont déclarés :
- 25 actifs ;
- 1 installé mais arrêté : veille planifiée des versions, minuterie `fygo-watch.timer` désactivée ;
- 14 sans interface web ;
- 1 prévu : dépôt de documents depuis le navigateur.

Parmi eux, 7 sont expérimentaux ou en développement. « Supervision » renvoie à une section du tableau de bord : on y lit
l'état, on agit en ligne de commande ou dans le chat.

| Catégorie | Service | Maturité | Page | Commande |
|---|---|---|---|---|
| Tableau de bord et supervision | Portail FYGO OS | Production | / | — |
| Tableau de bord et supervision | Tableau de bord | Production | /dashboard | — |
| Missions et agents | Supervision des missions | Production | /supervision | `python3 -m fygo mission "objectif"` |
| Documentation et présentation | À propos de FYGO | Production | /a-propos | — |
| Assistant IA et chat | FYGO Chat et FYGO Assistant | Production | http://127.0.0.1:8092/ | — |
| Assistant IA et chat | Adaptateur de chat (API) | Production | API http://127.0.0.1:8091/health | — |
| Assistant IA et chat | Recherche web locale (SearXNG) | Production | http://127.0.0.1:8888/ | — |
| Assistant IA et chat | Question routée en ligne de commande | Production | — | `python3 -m fygo ask "question"` |
| Modèles, GPU et adaptateurs | Serveur d'inférence (llama-server) | Production | — | `python3 -m fygo status` |
| Modèles, GPU et adaptateurs | Passerelle OpenAI de FYGO | Production | API /v1/models | — |
| Modèles, GPU et adaptateurs | Modèles, GPU et ressources | Production | /dashboard#s-mod | `python3 -m fygo doctor` |
| Routage intelligent des modèles | Routage explicable des modèles | Expérimental | — | `python3 -m fygo route "demande"` |
| Routage intelligent des modèles | Plan de l'orchestrateur | Production | — | `python3 -m fygo plan "demande"` |
| Routage intelligent des modèles | Délibération entre modèles | Expérimental | — | `python3 -m fygo panel "question"` |
| Bases documentaires et RAG | Bases documentaires (RAG) | Production | /dashboard#s-rag | `python3 -m fygo kb list` |
| Import et indexation | Import documentaire en deux temps | Expérimental | — | `python3 -m fygo kb import BASE [--apply]` |
| Import et indexation | Dépôt de documents depuis le navigateur | Prévu | — | — |
| Import et indexation | Ingestion dans la mémoire | Production | — | `python3 -m fygo ingest FICHIER` |
| Bases documentaires et RAG | Espace documentaire contrôlé | Production | — | `python3 -m fygo docspace DOSSIER` |
| Bases documentaires et RAG | Mémoire persistante | Production | — | `python3 -m fygo memory search "texte"` |
| Missions et agents | Missions autonomes multi-agents | Production | /dashboard#s-ops | `python3 -m fygo mission --history N | --cancel N | --resume N` |
| Missions et agents | Agents et rôles | Production | /dashboard#s-agents | — |
| Pipelines et workflows | Pipelines de traitement | Production | — | `python3 -m fygo pipeline list` |
| Skills et outils MCP | Catalogue de skills | Production | /dashboard#s-v02 | `python3 -m fygo skills list` |
| Skills et outils MCP | Serveurs MCP externes | Production | /dashboard#s-mcp | `python3 -m fygo mcp-client list` |
| Skills et outils MCP | Serveur MCP de FYGO | Production | — | `python3 -m fygo mcp` |
| Images et création | FYGO Creative — images et vidéo | Expérimental | /dashboard#s-creative | `python3 -m fygo creative generate "consigne" --out DOSSIER` |
| Veille IA et innovations | Veille IA | Production | /dashboard/veille | — |
| Veille IA et innovations | Innovations technologiques | Production | /dashboard/innovations | — |
| Optimisation et expériences | Optimisation et recommandations | Production | /dashboard/optimisation | — |
| Optimisation et expériences | Inventaire matériel et logiciel | Production | /dashboard/inventaire | — |
| Benchmarks et évaluations | Bancs et évaluations | Production | /dashboard/bancs | `python3 -m fygo intel bench MODELE` |
| Veille IA et innovations | Veille planifiée des versions | Production | — | `python3 -m fygo watch` |
| Optimisation et expériences | Expérimentation contrôlée (Evolution) | Expérimental | /dashboard#s-evo | `python3 -m fygo evolve` |
| Modèles, GPU et adaptateurs | Adaptateurs LoRA | En développement | — | `python3 -m fygo adapters list` |
| Budgets et quotas | Budgets et quotas | Production | /dashboard#s-hyb | `python3 -m fygo budget` |
| Journaux et traçabilité | Journaux et traçabilité | Production | /dashboard#s-inc | `python3 -m fygo report` |
| Sauvegardes et restauration | Sauvegardes | Production | — | `python3 -I scripts/fygo-snapshot.py [--verify DOSSIER]` |
| Configuration et administration | Diagnostic et santé | Production | — | `python3 scripts/health-check.py · python3 -m fygo doctor · python3 -m fygo release-check` |
| Configuration et administration | Configuration | Production | — | — |
| Configuration et administration | Identification par compte dans le chat | En développement | — | `python3 scripts/identite-preflight.py --email COURRIEL` |
### Fonctions sans interface graphique

Ces fonctions s'utilisent en ligne de commande, et certaines aussi dans FYGO Assistant. Le portail affiche leur commande
sans la présenter comme une page.

| Fonction | Commande | Aussi dans le chat |
|---|---|---|
| Question routée | `fygo ask` | — |
| Routage explicable | `fygo route` | — |
| Plan de l'orchestrateur | `fygo plan` | `fygo_plan` |
| Délibération entre modèles | `fygo panel` | — |
| Import documentaire en deux temps | `fygo kb import` | — |
| Ingestion dans la mémoire | `fygo ingest` | — |
| Espace documentaire | `fygo docspace` | `docspace_inventory` |
| Mémoire persistante | `fygo memory` | — |
| Pipelines | `fygo pipeline` | `pipeline_run` |
| Serveur MCP de FYGO | `fygo mcp` (stdio) | — |
| Adaptateurs LoRA | `fygo adapters` | — |
| Veille planifiée des versions | `fygo watch` | — |
| Sauvegarde et restauration | `fygo backup`, `scripts/fygo-snapshot.py` | — |
| Diagnostic et santé | `scripts/health-check.py`, `fygo doctor`, `fygo release-check` | — |
| Identification par compte | `scripts/identite-preflight.py` (non activée) | — |

Le serveur d'inférence, l'adaptateur de chat et la passerelle `/v1` sont des **API**. Le portail les montre sans bouton :
l'interface web de llama.cpp est désactivée (`--no-webui`), et les deux autres demandent une clé.

Non retenus dans le registre :
- le fournisseur distant simulé (`fygo hybrid-demo`, port 8095 seulement pendant la démonstration) ;
- les commandes de mesure ponctuelles (`fygo bench`, `fygo autotune`, `fygo eval`), présentées sous « Bancs et
  évaluations » ;
- `fygo discover` et `fygo evolve`, réunis sous la veille et l'expérimentation.

## 6. Tests

`tests/test_portal.py`, 9 tests :
- le registre réel est valide et honnête :
  - aucun rejet ;
  - documents existants ;
  - pas d'adresse pour un service prévu ;
  - pas de « vue interface » sans adresse ;
  - chaque catégorie utilisée ;
- chaque commande `python3 -m fygo X` et chaque script cité existe ;
- un service fictif ajouté dans `services.d` est découvert, puis disparaît quand son fichier est retiré ;
- 15 déclarations dangereuses refusées, et 9 erreurs de structure refusées, dont un identifiant en double ;
- états réels :
  - service HTTP vivant (version lue) ;
  - port fermé → « arrêté » ;
  - unité inactive → « arrêté » ;
  - ligne de commande ;
  - prévu ;
  - page de fygo-ui ;
  - une seule interrogation de systemd ;
- le cache limite les sondes, qui sont plafonnées et toutes déclarées ;
- routes :
  - `/`, `/supervision` (ancienne page, formulaire conservé), `/a-propos`, `/dashboard/decouvrir`, les six pages du
    tableau de bord ;
  - chaque page déclarée est servie ;
  - chaque page contrôlée ramène au portail, et tous ses liens internes répondent 200.

Vérification réelle dans Firefox sans tête, sur l'instance d'essai (:8098, copie de la base), avec les vrais services :
- 41 cartes, sans débordement horizontal au bureau (1280 px) ni sur mobile (390 px) ;
- recherche « annulation » → missions ;
- filtre « arrêtés » → veille planifiée ;
- filtre « veille » → 3 cartes ;
- favori conservé après rechargement ;
- lien « ← Portail » présent sur `/dashboard`, `/a-propos`, `/supervision`, `/dashboard/veille`.

Captures : `var/reports/captures-portail/`.

## 7. Déploiement et retour arrière (sur autorisation du propriétaire)

```bash
python3 -m fygo mission --active                 # aucune mission en cours
python3 -I scripts/fygo-snapshot.py               # sauvegarde
git tag avant-portail-deploiement && git merge --no-ff portail
python3 -m unittest discover -s tests -t .
systemctl --user restart fygo-ui                  # seul service concerné (quelques secondes)
python3 scripts/health-check.py && curl -s http://127.0.0.1:8090/api/portal | head -c 300
```

Retour arrière : `git revert -m 1 <merge>`, ou `git checkout avant-portail-deploiement -- fygo`, puis
`systemctl --user restart fygo-ui`. Il n'y a aucune donnée à restaurer : le portail n'écrit rien, il ne fait que lire le
registre et l'état des services.
