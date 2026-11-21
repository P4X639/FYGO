# FYGO OS V0.13 — rapport de mission (21/11/2026)

**Branche `v013`**, préparée dans le clone `~/experiments/fygo-v013` à partir de main 7731150. Version candidate
**`v013-rc1`**.

Rien n'a été fusionné dans main ni activé. Aucun service de production n'a été redémarré, aucun minuteur n'a été
installé, aucune notification n'a été envoyée et aucun modèle n'a été téléchargé.

**Organisation :**

- deux sous-agents, chacun dans son clone :
  - A, « À propos » : environ 45 appels d'outils ;
  - B et C, Observatoire : environ 38 appels d'outils ;
- le coordinateur a fait l'intégration, la suite complète, la vérification dans Firefox et ce rapport.

Le détail de chaque chantier est dans docs/V013-APROPOS.md et docs/V013-OBSERVATOIRE.md.

## 1. Fonctionnalités développées

### Chantier A — « À propos de FYGO » (`/a-propos`, `/api/apropos`)

- **Trois niveaux :**
  - **Découvrir** : vision, capacités, indicateurs ;
  - **Comprendre** : architecture interactive et thèmes ;
  - **Explorer** : preuves datées par Git, inventaire filtrable, historique, guides, feuille de route.
- **Cinq états séparés et lus sur le système :**
  - version publiée (étiquette) ;
  - code sur main ;
  - code déployé :
    - fygo-ui : commit réel, noté au démarrage du processus ;
    - autres unités : commit déduit de la date de démarrage, et affiché comme « déduit » ;
  - fonction activée ou désactivée : 12 réglages et 4 variables d'environnement, sans secret ;
  - expérimental ou simulé.
- **Schéma d'architecture :**
  - SVG cliquable et utilisable au clavier, 15 composants ;
  - parcours d'une requête pas à pas ;
  - fiche par composant : fonction, état réel, version, dépendances, mesures datées avec leur source ou « Non mesuré »,
    documentation.
- **Constats de cohérence calculés et affichés sur la page** (audit A1, 10 constats) :
  - `__development__` vaut encore « 0.10 » ;
  - le CHANGELOG s'arrête à la 0.10 ;
  - l'ancien tableau « état réel » venait de docs/V0.2.md, qui n'est plus tenu ;
  - ROADMAP date du 17/11.
- **Rien n'est supprimé :** l'ancienne page reste sur `/a-propos/classique`.

### Chantiers B et C — « Observatoire IA » (`/observatoire`, `/api/observatoire/*`)

- **Réutilisation de la veille existante :**
  - même base `var/intel.db`, avec 4 tables `obs_*` ajoutées ;
  - même registre `sources`, même `journal`, mêmes analyseurs, même déduplication ;
  - `Intel.run` n'est pas modifié.
- **Collecte sans LLM :**
  - cache HTTP avec ETag ;
  - quotas GitHub respectés ;
  - commande `python3 -m fygo intel observatoire [--sections …]`.
- **Traçabilité :** chaque donnée est un enregistrement versionné :
  - source et URL ;
  - dates de publication, de collecte et de vérification ;
  - confiance, validité, version.

  Une source en échec garde son dernier résultat valide, avec son ancienneté.
- **B1 — GitHub :**
  - popularité, maturité, maintenance et pertinence FYGO sont quatre indicateurs distincts, avec leurs formules
    documentées ;
  - les signaux d'anomalie sont prudents et n'affirment jamais une manipulation ;
  - la croissance sur 7, 30 et 90 jours s'affiche « non disponible » tant qu'il n'y a pas d'historique.
- **B2 — Évolutions des IA :**
  - registre extensible de fournisseurs ;
  - chronologie des annonces officielles ;
  - distinction entre application, API et modèle.
- **B3 — Classements :**
  - registre des benchmarks : accessibilité des résultats, méthodologie, lien direct ;
  - un classement ne porte que sur un seul benchmark, sans score global.
- **B4 — Tarifs :**
  - API, abonnements et inférence locale sont séparés ;
  - un tarif absent vaut « non disponible », jamais 0 ;
  - variation (%) = (actuel − précédent) / précédent × 100, calculée séparément pour l'entrée et la sortie ;
  - simulateur avec les hypothèses visibles et un scénario de référence. Le modèle par défaut est gpt-oss-20b, qui tourne
    aussi en local.
- **Résumés sur 24 h et 7 j ; événements importants dédoublonnés**, préparés mais **jamais envoyés**.
- **Planification proposée et non installée :** `deploy/fygo-observatoire.{service,timer}`, quotidienne à 7 h 40.

## 2. Données réelles (deux collectes du 21/11)

| Section | Contenu |
|---|---|
| GitHub | 203 dépôts : un seul instantané, donc croissance non disponible |
| Évolutions | comptes Hugging Face officiels de 12 fournisseurs ; flux officiels OpenAI, Google, Mistral ; 183 entrées affichées |
| Classements | SWE-bench et Open LLM Leaderboard (archivé, modèles anciens) : 383 résultats |
| Tarifs API | OpenRouter : 476 tarifs, dont le batch. Ce sont les prix de l'intermédiaire (confiance moyenne), pas les grilles officielles |
| Non disponible | prix officiels et abonnements (« non vérifié ») ; Anthropic (aucune source lisible par programme) ; LMArena, LiveCodeBench, MMMU, LongBench (liens seulement) ; Artificial Analysis (clé d'API requise) ; énergie locale (non mesurée) |
| Saisies manuelles | aucune |

## 3. Tests et vérifications

- **Suite complète sur la branche intégrée : 891 tests OK, 5 ignorés.** C'est 36 de plus que les 855 de la V0.12 :
  - 12 tests « À propos » ;
  - 22 tests Observatoire, qui couvrent :
    - collecte simulée et déduplication ;
    - fraîcheur, source indisponible, renommage ;
    - variations et tarif absent ;
    - liens et contenu externe hostile ;
    - simulateur ;
  - 2 tests du contrôle d'indépendance du jeu de questions.
- **Firefox (headless), aperçu isolé `scripts/essai.py` sur le port 8098, avec une copie de la base, à 1 280 et 390 px :**
  - les deux pages et leurs 8 onglets s'affichent, sans débordement de page ni erreur affichée ;
  - Observatoire : 203, 183, 25 et 307 lignes affichées ;
  - Captures : `~/experiments/fygo-v013-captures/` et `~/experiments/fygo-v013-a-captures/`.
- **Ressources d'une collecte complète :**
  - 152 à 187 s, dont environ 100 s de pauses imposées par GitHub ;
  - 63 à 73 requêtes, 3,5 à 8,7 Mo téléchargés ;
  - environ 55 Mo de mémoire, moins d'une seconde de CPU ;
  - base : 6,7 Mo, dont 5,5 Mo de cache HTTP.
- **Production pendant la mission :** surveillance V0.12 active, sans intervention.

## 4. Limites

- La croissance GitHub et les variations de prix ne seront calculables qu'après plusieurs collectes quotidiennes. Sans
  minuteur, il n'y aura pas d'historique.
- Tant qu'il n'y a pas d'historique, les très gros dépôts saturent le score de popularité.
- Tarifs : il n'y a qu'une source intermédiaire et aucun prix officiel lu par programme. Les abonnements sont « non
  vérifiés ».
- L'Open LLM Leaderboard est archivé et ne couvre que des modèles anciens.
- La purge de l'historique GitHub (environ 200 lignes par jour) reste à écrire.
- Le commit déployé des services autres que fygo-ui est déduit, pas lu.
- `/api/apropos` est publique, comme `/api/discover`. La console n'écoute que sur 127.0.0.1.
- Firefox a seulement vérifié que les pages s'affichent ; aucun parcours complet au clavier n'a été mesuré.

## 5. Décisions qui demandent l'accord du propriétaire

1. **Fusionner `v013-rc1` dans main**, puis redémarrer **fygo-ui seul**. Aucune autre unité n'est touchée ; aucune
   migration irréversible : les tables `obs_*` sont créées si elles manquent.
2. **Installer le minuteur `fygo-observatoire.timer`** (quotidien). Sans lui, pas d'historique ni de variations.
3. **Jeton GitHub en lecture seule.** Il fait passer le quota de 60 à 5 000 requêtes par heure.
4. **Clé Artificial Analysis** : oui ou non.
5. **Notifications ntfy des événements importants** : oui ou non, et avec quels seuils.
6. **Lien « Observatoire IA » dans le portail** de production.
7. Corriger `__development__`, compléter le CHANGELOG (0.11 et 0.12) et unifier les trois feuilles de route.
8. Laisser `/api/apropos` publique, ou non.

Toujours en attente depuis la V0.12 : le palier 2 (palier 5 de l'Assistant ; protocole prêt dans
docs/V013-PALIER5-PROTOCOLE.md), `plan_confirmation`, `liens_externes`, les téléchargements, l'OCR et la bannière Open
WebUI.

## 6. Déploiement progressif et retour arrière

| Palier | Action | Retour arrière |
|---|---|---|
| 0 | Sauvegarde vérifiée (`fygo backup`), étiquette `prod-avant-v013` | — |
| 1 | `git merge v013-rc1` sur main, suite complète, redémarrage de fygo-ui seul ; contrôle de `/a-propos`, `/observatoire` et de la santé | `git reset --hard prod-avant-v013` puis `systemctl --user restart fygo-ui` |
| 2 | Première collecte manuelle `python3 -m fygo intel observatoire` | les tables `obs_*` peuvent rester, elles sont inertes ; sinon `DROP TABLE obs_*` |
| 3 | Installation du minuteur (copie des fichiers de `deploy/`, `enable --now`) | `systemctl --user disable --now fygo-observatoire.timer` |
| 4 | Jeton GitHub, notifications, lien dans le portail : chacun séparément, sur accord | retrait du réglage |

## 7. Consommation Claude de la mission

| Poste | Appels d'outils | Remarque |
|---|---|---|
| Sous-agent A | environ 45 | budget 80 |
| Sous-agent B et C | environ 38 | budget 80 |
| Coordinateur (intégration, vérification, rapport) | environ 25 | |
| Complément V0.12 (surveillance et protocole du palier 5) | environ 15 | |

Le total est bien en dessous du plafond de 300 appels. La V0.12 en avait fait 776.

Une seule suite complète a tourné, pour la fusion ; une autre a été relancée à cause d'une erreur de chemin de journal.
Aucun sondage ni passage GPU.

Le coordinateur a travaillé dans la session longue du 15/11 à la demande du propriétaire, pas dans une session neuve.
