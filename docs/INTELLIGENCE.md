# FYGO Intelligence & Optimization — plan technique et état

> **État au 18/11/2026 (nuit)** : lots A, C, B, E, D, F **développés, en service et essayés sur données réelles** — voir la
> section 8. Le plan d'origine (sections 1 à 7) est conservé tel que validé.

Demande du propriétaire du 17/11/2026 au soir. Ce document est le plan à valider **avant** tout développement lourd ;
rien n'est installé ni modifié. Les validations V0.8 en cours sont terminées (lots A et B, docs/CHAT.md section 16) ;
V0.8 non publiée, V0.7.0 reste la version stable.

Légende : **existant** (code et mesures dans FYGO) · **à vérifier** (hypothèse non contrôlée, vérification prévue au lot A) ·
**proposé** (à construire).

## 1. Audit de l'existant (17/11, lecture du code et des données)

| Besoin | Existant réutilisable | État |
|---|---|---|
| Veille GitHub / Hugging Face | `fygo/discovery.py` : recherche GitHub et Hugging Face, note de popularité, fraîcheur et licence ; `fygo watch` : versions des dépôts suivis (`[watch]` de `fygo.toml`) | existant ; minuterie `fygo-watch.timer` 06 h 15, 3 passages journalisés ; liste de dépôts courte (4) |
| Recherche web sans clé | SearXNG local (`fygo-search`, 127.0.0.1:8888), termes interdits `deny_terms` | existant |
| Inventaire matériel et logiciel | `fygo doctor` (moteur, GPU, isolation, services), `fygo/compute.py` (profils mémoire), `[watch.installed]` | existant, non historisé sous forme d'inventaire |
| Mesures | tables `bench`, `model_scores` ; `fygo eval`, `fygo autotune` ; unités isolées `fygo-bench-*` (systemd-run, arrêtables) ; banc RAG (28 questions), banc chat, banc images | existant |
| Essais isolés et retour arrière | `fygo/evolution.py` : expériences sur clones, mesure avant/après, `promote` seulement avec accord humain, `rollback` | existant |
| Résumés, classement, questions | Brain (modèles locaux), skills (normalisation, vérification de sources), pipelines | existant |
| Base documentaire séparée | Knowledge : bases cloisonnées, recherche hybride, citations, mise à jour incrémentale | existant |
| Supervision | `fygo/web.py` + `fygo/dashboard.html` (127.0.0.1:8090/dashboard), **une seule page** ; API `/api/status`, `/api/report`, `/api/evals`, `/api/bench`… | existant ; pas de navigation entre pages |
| « Demander à FYGO » | Open WebUI accepte `?models=fygo-assistant&q=…` (utilisé par `chat/screenshots.py`) | existant, vérifié |
| Journal, budget, garde-fous | `events`, `budget_ledger` (0 €), Guardian | existant |

Constat : l'essentiel des briques existe ; il manque l'**historisation** (inventaire et nouveautés datées), la **collecte
d'actualités** (flux), un **score explicable** à plusieurs critères, et les **pages** du dashboard.

## 2. Composants open source envisagés (à vérifier au lot A : version, licence, maintenance)

| Rôle | Candidat | Pourquoi | À vérifier |
|---|---|---|---|
| Lecture des flux RSS / Atom (actualités, blogs, arXiv) | **feedparser** (Python) | standard, sans réseau propre, pas d'exécution | licence (BSD attendue), version |
| Publications scientifiques | **API arXiv** (Atom) ; **Hugging Face Daily Papers** | gratuits, sans clé | conditions d'usage et rythme autorisé |
| Dépôts et versions | **API GitHub REST** (sans jeton : quota horaire réduit), déjà utilisée | releases, activité, licence | quota sans authentification, respect strict |
| Modèles | **API Hugging Face Hub**, déjà utilisée | nouveaux GGUF, quantifications | limites d'usage |
| Extraction de texte des pages | **trafilatura**, déjà installé (venv-tools) | nettoyage des articles | — |
| Doublons | empreinte d'URL normalisée + titre ; au besoin **datasketch** (MinHash) | actualités reprises par plusieurs sources | utile seulement si le volume le justifie |
| Mesures d'inférence | **llama-bench** (llama.cpp, déjà installé) ; bancs FYGO existants | tokens/s, latence, mémoire | — |
| Qualité des réponses | bancs FYGO (RAG 28 questions, chat, administration 12) ; **lm-evaluation-harness** seulement si besoin | reproductible, local | coût en temps GPU |
| Planification | **minuteries systemd --user** (déjà utilisées) | pas de nouveau service | — |
| Interface | HTML + JS sans framework, comme le dashboard actuel | cohérence, aucune dépendance | — |

Écartés d'emblée : services payants, clés d'API, agrégateurs propriétaires, scraping de sites qui l'interdisent.

## 3. Architecture proposée (légère, sans nouveau service)

```
minuterie quotidienne (configurable)                                   dashboard 127.0.0.1:8090
  fygo intel collect ──► sources (flux RSS/Atom, arXiv, GitHub, HF)      /dashboard            ← page d'accueil unique
        │  données non fiables : stockées, jamais exécutées              /dashboard/veille     (Page 1 — Veille IA)
        ▼                                                                /dashboard/innovations (Page 2)
  table intel_items (dédoublonnée, datée, source, licence)               /dashboard/optimisation (Page 3)
        │                                                                /dashboard/inventaire
  fygo intel analyze ──► résumé FR (modèle local), thème, score          + bandeau de navigation commun sur toutes les pages
        │                 explicable, comparaison à l'inventaire          + liens : FYGO Chat, extraits, rapports, journal
        ▼
  base RAG « veille-ia » (séparée, publique) ── « Demander à FYGO » ──► Open WebUI ?models=fygo-assistant&q=…
  fygo inventory snapshot ──► table inventory (versions, modèles, quantifications, ressources), historisée
  essais (lot D) ──► Evolution + unités fygo-bench-* (isolées, plafonnées, arrêtables) ──► mesures avant/après
```

- **Rien ne s'installe automatiquement.** La collecte et l'analyse sont automatiques. Les téléchargements volumineux, les installations, les changements de modèle actif, de service ou de configuration sont **proposés** et attendent ton accord (même mécanisme que les propositions de FYGO Assistant).
- **Séparation des données.** La veille est rangée dans sa propre base, `veille-ia`. Elle est exclue de la sélection automatique des bases documentaires privées et n'est interrogée qu'explicitement (bouton « Demander à FYGO », `@veille-ia`). Cela demande un petit réglage de l'adaptateur, à valider.
- **Le dashboard reste ta page d'entrée unique.** Il affiche une barre de navigation commune vers toutes les pages, ainsi qu'une tuile de synthèse par page (nombre de nouveautés, recommandations en attente, dernier passage) qui mène directement à la page concernée.

## 4. Les pages (toutes accessibles depuis /dashboard)

| Page | Contenu | Données |
|---|---|---|
| **Accueil (existant, enrichi)** | navigation vers toutes les pages, tuiles « Veille du jour », « Innovations », « Optimisations proposées », « Inventaire », « Chat », état des services | API existantes + `/api/intel/summary` |
| **1. Veille IA** | actualités et publications, résumé en français, date, lien source, thème (modèles, recherche, agents, RAG, multimodal, open source, réglementation, usages) ; filtres, recherche, historique, doublons regroupés ; marquer intéressant / enregistrer / ignorer ; synthèse du jour | `intel_items` (type = actualité) |
| **2. Innovations technologiques** | projets et versions (GitHub, Hugging Face, publications, benchmarks) : fonctions, licence, maturité, activité du dépôt, compatibilité matérielle **déclarée vs vérifiée**, comparaison avec l'existant, classement par intérêt et potentiel ; historique ; « Envoyer en évaluation FYGO » | `intel_items` (type = projet, version, modèle) |
| **3. Optimisation FYGO** | seulement ce qui s'applique à **cette** machine : compatibilité AMD / EVO-X3, gain attendu vs **gain mesuré**, coûts mémoire, CPU, GPU, disque, état des essais, recommandations classées, risques, retour arrière, **bouton d'accord humain** | `intel_reco`, `bench`, Evolution |
| **Inventaire** | versions installées, modèles et quantifications, moteurs, dépendances, ressources, mesures de référence, historique des changements | `inventory` |

Chaque élément porte une étiquette de nature : **fait vérifié** (source primaire lue) · **mesure externe** (benchmark publié) ·
**hypothèse** (déduite, non vérifiée) · **mesure locale** (faite sur cette machine).

## 5. Score explicable (lot B)

Le score est une somme pondérée de six critères notés de 0 à 5, avec une justification d'une ligne par critère, affichée :
- gain attendu ;
- compatibilité AMD (ROCm, Vulkan, CPU ; **vérifiée** seulement après un essai local) ;
- qualité et performances ;
- maturité et maintenance (versions, activité, nombre de contributeurs) ;
- coût en ressources ;
- licence, sécurité et facilité de retour arrière.

Les poids sont dans `fygo.toml` et réglables par toi. Un critère inconnu reste marqué **inconnu** : il n'est jamais deviné. Ce score étend celui de `discovery.py` sans le remplacer.

## 6. Lots indépendants

| Lot | Contenu | Critères mesurables | Tests | Ressources | Risques |
|---|---|---|---|---|---|
| **A. Inventaire et collecte** | `fygo inventory snapshot` (historisé) ; `fygo intel collect` : flux configurables, arXiv, GitHub releases, HF ; dédoublonnage ; base `veille-ia` | inventaire = état réel (comparé à `doctor`) ; ≥ 95 % des doublons regroupés sur un échantillon annoté de 100 éléments ; 0 requête au-delà des quotas ; 0 terme interdit envoyé | unitaires (analyse de flux sur fichiers figés, dédoublonnage, `deny_terms`), passage réel quotidien | CPU, réseau sortant léger, < 50 Mo de disque par mois (à mesurer) | quotas des API, contenus non fiables (injections) |
| **B. Compatibilité et classement** | score à six critères, comparaison à l'inventaire, résumé et thème par le modèle local | justification complète pour 100 % des recommandations ; accord avec ton classement sur 30 éléments ≥ 70 % ; résumé fidèle (contrôle sur 20) | unitaires du score ; jeu annoté | GPU partagé, **hors des heures d'usage** et file d'attente | résumés inexacts, d'où le lien source toujours visible |
| **C. Pages et navigation** | 3 pages + Inventaire + bandeau de navigation + tuiles d'accueil ; marquer, enregistrer, ignorer ; « Demander à FYGO » | toute page à ≤ 1 clic de l'accueil ; affichage < 1 s pour 1 000 éléments ; affichage téléphone ; captures réelles | tests d'API, captures Selenium | aucune | surcharge visuelle |
| **D. Benchmarks isolés** | recettes reproductibles (tokens/s, latence, mémoire GPU et RAM, qualité RAG et citations, stabilité, images) dans des unités `fygo-bench-*` plafonnées | écart entre deux répétitions ≤ 5 % ; refus de démarrer si une mission ou un modèle actif est occupé ; arrêt à la demande < 5 s | essais d'arrêt, de refus et de répétabilité | GPU la nuit ; disque pour les modèles candidats (**téléchargement sur accord**) | perturbation des services : à éviter par une file et un contrôle d'occupation |
| **E. Planification et historique** | minuterie configurable (heure, sources, volume) ; synthèse quotidienne ; historique des analyses | collecte quotidienne réussie 7 jours sur 7 ; synthèse disponible à l'heure prévue | journal, contrôle de la minuterie | — | sources indisponibles : signalées, sans réessais en boucle |
| **F. Validation et mise à jour** | parcours proposition → ton accord → essai isolé (Evolution) → mesure avant/après → promotion avec accord → retour arrière documenté et exercé | 0 changement sans accord (test) ; retour arrière exercé pour chaque type de changement (modèle, moteur, dépendance) | tests de refus, essai de retour arrière | selon le changement | changement de version du moteur : sauvegarde et retour arrière préalables |

Ordre conseillé : A → C (pages vides puis remplies) → B → E → D → F. Les lots A et C apportent vite une veille visible ; D et F
portent les risques et viennent quand le reste est stable.

## 7. Décisions attendues du propriétaire

1. Valider le plan et l'ordre des lots.
2. **Sources** : liste initiale des flux d'actualité (blogs de laboratoires, revues, sites d'actualité IA) et des dépôts à suivre ; je propose une liste à vérifier au lot A.
3. Poids du score ; heure de la collecte ; volume quotidien (par exemple 50 éléments).
4. Base `veille-ia` exclue de la sélection automatique : oui ou non.
5. Plages horaires pendant lesquelles le GPU peut servir aux résumés et aux essais.

Sécurité, inchangée : aucune API payante, aucun accès entrant, aucun secret dans les requêtes (`deny_terms`), aucune
exécution de code téléchargé pendant la veille, rien d'installé ni changé sans accord.

## 8. État au 18/11/2026 — ce qui fonctionne (mission de nuit)

Code : `fygo/intel/` (≈ 1 400 lignes) — `inventory.py` (A), `sources.py` (C), `core.py` (B, C, F), `bench.py` (D),
`web.py` et `intel.html` (E). Base séparée `var/intel.db` ; `var/fygo.db` n'est pas modifiée (un seul événement
`intel_run` par exécution dans le journal du noyau). Tests : `tests/test_intel.py` (15).

| Lot | Statut | Preuve |
|---|---|---|
| A — inventaire | **opérationnel** | `fygo intel inventory` : matériel (/proc, sysfs), 6 modèles avec quantification lue dans l'en-tête GGUF (`general.file_type`, architecture, contexte entraîné, experts), 3 moteurs (version et commit lus par `--version`, GPU vus par `--list-devices`), 11 unités, 2 conteneurs, 2 environnements Python, composants FYGO, 45 capacités déclarées, mesures disponibles. 0,4 s. Changements entre instantanés (mesures instantanées exclues) : vu en réel (`fygo.version.commit` d69be56 → 7a62260). |
| C — collecte | **opérationnel** | 48 sources (14 flux d'annonces, presse, analyses indépendantes et réglementation ; 13 dépôts suivis par leur flux Atom de versions ; 5 requêtes arXiv ; Hugging Face Daily Papers ; 6 requêtes Hugging Face ; 8 recherches GitHub ; 4 recherches d'actualités SearXNG). Première collecte : 713 éléments, 700 nouveaux, 0 erreur, 1 min 43. Deuxième : 3 nouveaux, 710 doublons reconnus. |
| B — analyse | **opérationnel** | 31 recommandations, chaque critère noté 0-5 avec sa nature de preuve ; inconnu = 0 et couverture affichée ; pondérations modifiables depuis la page (recalcul immédiat) ; décisions mémorisées (une recommandation rejetée ou adoptée garde son statut aux analyses suivantes ; une version plus récente remplace la proposition non décidée). |
| E — pages | **opérationnel** | `/dashboard/veille`, `/innovations`, `/optimisation`, `/inventaire`, `/bancs` servies par `fygo-ui` (8090) ; section « Intelligence & Optimisation » et lien en tête de la navigation de `/dashboard`. Captures : docs/img/intel/. |
| D — banc | **opérationnel** | `fygo intel bench` ou bouton de la page Bancs : premier jeton, débit génération et lecture, variation entre répétitions, mémoire GPU et RAM (échantillonnées), qualité (questions vérifiables de evals/core.json), fidélité RAG (evals/rag_demo.json). Conditions (inventaire, version du moteur, profil) et résultats bruts conservés. Mesures : docs/BENCHMARKS.md. |
| F — automatisation | **opérationnel** (minuteries actives ; première exécution planifiée le 18/11 à 6 h 15 — **pas encore observée**) | `fygo-intel-collect.timer` 6 h 15 (inventaire, collecte, analyse ; sans GPU ; Nice 10, 1 CPU, 2 Go max) puis `fygo-intel-synthesis.timer` 7 h et 9 h (résumés par le modèle local s'il est libre, synthèse, reprise d'une exécution interrompue). Verrou de fichier, reprise par phase, journal d'erreurs, synthèse `var/reports/intel-JOUR.md`. Essayé en réel par `systemctl --user start` : collecte 1 min 41, puis 25 résumés en 1 min 58 et synthèse. |

**« Demander à FYGO »** (chaque découverte et chaque recommandation) : ouvre FYGO Assistant (Open WebUI, 8092) avec le
contexte prérempli et **non envoyé** — analyse approfondie, comparaison avec l'existant (versions installées tirées de
l'inventaire), protocole de banc isolé. Aucun droit supplémentaire : l'assistant agit avec la session de l'utilisateur.

**Non fait / limites** (à ne pas présenter comme fonctionnel) :
- Base RAG `veille-ia` : **non créée**. Il faut d'abord l'exclure de la sélection automatique de l'adaptateur du chat
  (service stable) ; la veille reste donc dans `var/intel.db`, séparée des bases privées.
- Résumés : modèle local, 2 phrases, à vérifier à la source ; « Résumé indisponible » quand le texte source est vide.
- Gains des mises à jour : lus dans les notes de version (**affirmation des auteurs**) ; aucun n'est confirmé tant qu'un
  banc n'a pas mesuré la nouvelle version — ce qui demande de la télécharger (**accord requis**).
- Classement des modèles Hugging Face : beaucoup de variantes communautaires ; pondéré (adoption, éditeur d'origine,
  variantes dérivées), une mesure, réglage arrêté (directive V1.3).
- Redondance : l'ancienne veille `fygo-watch.timer` (6 h 15, `fygo watch`) tourne toujours ; la retirer est une
  décision du propriétaire (service stable de la V0.7).

## 9. Compléments du 18/11 (journée)

| Ajout | État | Preuve |
|---|---|---|
| Base RAG `veille-ia` (phase « base », fygo/intel/kb.py) | **opérationnel** | 288 documents, 714 extraits vectorisés en 14 s ; chaque document porte source, nature, adresse, dates (publication, première et dernière vue), statut, intérêt, résumé. Hors choix automatique (`[knowledge] auto_exclude`) : vérifié sur l'adaptateur réel (question sur llama.cpp b12494 : choix automatique → fygo-docs, defi-inference, inference-locale, abstention ; `@veille-ia` → réponse citée). |
| Ancienne veille `fygo-watch` | **retirée** | requêtes reprises dans la collecte (3 GitHub, 2 Hugging Face : 10 sources, 0 erreur) ; minuterie désactivée. |
| Limitation de débit | **corrigée** | 5 erreurs arXiv (HTTP 429) à 6 h 15 ; une seule nouvelle tentative (Retry-After ≤ 60 s) ; nouvelle collecte arXiv : 0 erreur. |
| Pages Veille / Innovations / Optimisation | **vérifiées dans Firefox** (19/19) | filtres, recherche, statut enregistré puis remis, « Demander à FYGO » (3 choix), lien vers Open WebUI (page de connexion, question conservée), aucune erreur JavaScript, 390 px sans défilement horizontal. Deux défauts réels trouvés et corrigés : la recherche ne filtrait pas sous Firefox ; la page Innovations débordait à 390 px (noms de modèles insécables). Captures : docs/img/intel/verif/. |
| « Demander à FYGO » → FYGO Assistant | **vérifié** jusqu'à la réponse (par l'API de l'adaptateur, même chemin qu'Open WebUI après connexion) | analyse approfondie : `kb_search` dans `veille-ia`, réponse citée (17 s) ; comparaison et protocole : `kb_search` dans `fygo-docs` (26 s). La connexion à Open WebUI elle-même demande le compte du propriétaire : non faite par l'agent. Limite : le protocole de banc proposé par le modèle reste générique. |
| Banc « complet » et comparaison au-delà du bruit | **opérationnel** | voir docs/BENCHMARKS.md et docs/PROTOCOLE-COMPARAISON.md. |
| Protocole nouvelle version de llama.cpp (`fygo intel candidate`) | **opérationnel** | exécuté sur b12430 (déjà présent) ; production intacte. |
| ROCm | **analysé, non installé** | docs/ROCM-ANALYSE.md. |
