# V0.12 — Portail : intégration fonctionnelle

Branche `v012-portail` (partie de la V0.11 du portail, b0c3132). Mission du 20-21/11/2026. **Rien n'est déployé** : la
production (fygo-ui :8090) sert toujours le portail V0.10. Vérifié sur l'instance d'essai `portail12` (`scripts/essai.py`,
port **8096**), nettoyée ensuite.

Statuts employés : **testé** (exécuté, résultat observé) · **simulé** · **envisagé** · **non validé**.

## 1. État initial (V0.11)

- Portail = registre de 55 services rangés en 12 catégories techniques, recherche par intention, accès rapides.
- Pas de sections d'usage ; aucun chiffre du système (nombre de bases, documents, modèles, skills, outils MCP…).
- États affichés : vocabulaire technique (actif vérifié, installé arrêté, sans interface, non vérifié…), pas les cinq états
  demandés.
- Ni « Documentation » ni « Feuille de route » comme services : seulement dans « À propos de FYGO ».
- Retour au portail : déjà présent sur toutes les pages de fygo-ui (dashboard, supervision, À propos, veille/innovations/
  optimisation/inventaire/bancs par un lien « ← Portail » ; missions, import, labo, connexion par la barre commune de
  `fygo/static/ui.js`). Défaut trouvé : cette barre n'apparaissait qu'**après** la réponse de `/api/session` ; une erreur
  réseau la supprimait.

## 2. Avant / après

| Exigence | V0.11 (avant) | V0.12 (après) | Statut |
|---|---|---|---|
| Sections d'usage | 12 catégories techniques | **15 sections** dans l'ordre de la mission (vue générale, chat, missions et historique, documents et RAG, modèles et GPU, images, données, outils et MCP, pipelines, veille, benchmarks, sécurité et diagnostics, documentation, À propos, feuille de route), avec sommaire ; le catalogue détaillé reste en dessous | testé |
| Aucune fausse carte | registre validé | chaque section ne référence **que des identifiants du registre** (test) ; un identifiant absent serait affiché « Indisponible — absent du registre », jamais complété ; `portal_sections.py` ne contient aucune adresse (test) | testé |
| Cinq états réels | vocabulaire technique | `etat_public` ∈ opérationnel · expérimental · désactivé · indisponible · prévu, **dérivé de l'état vérifié** (page ou adresse qui répond, unité active, code présent) ; « opérationnel/expérimental » impossible sans vérification ; unité arrêtée : `systemctl --user is-enabled` (lecture) distingue arrêt volontaire (désactivé) et panne (indisponible) | testé |
| Chiffres réels | aucun | **51 chiffres** lus à chaque calcul (cache 30 s) : base SQLite (missions, kb, kb_docs, kb_chunks, memories, bench, model_scores, experiments, events), `var/intel.db` en **lecture seule**, fygo.toml (modèles, rôles, MCP, Creative), code (outils du chat, opérations FYGO Data), fichiers (sauvegardes, docs, ROADMAP), `/sys` (mémoire GPU). Chiffre illisible → « non lu : raison », jamais une valeur par défaut. Chaque chiffre porte sa source (infobulle) | testé |
| Documentation, feuille de route | dans À propos seulement | deux entrées de registre, liens `/a-propos#guide` et `/a-propos#roadmap`, **ancres vérifiées** par la sonde de route | testé |
| Retour au portail | présent ; barre ui.js absente si `/api/session` échoue | barre affichée même en cas d'échec (`try/catch`) ; **aucune modification** de missions.html ni import.html (aucune n'était nécessaire) | testé |
| Open WebUI (:8092) | lien depuis le portail | inchangé ; étude seulement (§ 6) | envisagé |

Fichiers : `fygo/portal_sections.py` (nouveau), `fygo/portal.py` (état public, `is-enabled`, vérification d'un service
porté par un fichier : « Configuration » → fichier `fygo.toml` présent), `fygo/portal.html`, `fygo/services.toml`
(+2 entrées, 57 services), `fygo/static/ui.js` (1 ligne), `tests/test_portal_v012.py`, `scripts/verify-portal-v012.py`.

## 3. État réel mesuré à l'essai (instance :8096, copie de la base de production, commit afb4377)

57 services, 0 rejet : **35 opérationnels, 14 expérimentaux, 8 désactivés, 0 indisponible, 0 prévu**. Désactivés :
veille planifiée des versions (fygo-watch.timer arrêté et désactivé volontairement), identité web, identité par compte,
analyse de données / édition d'image / suspension de mission dans le chat, RAG bilingue, routage conseil (réglages).

Exemples de chiffres lus : 33 missions (18 terminées, 15 échouées/annulées/à relire), 6 bases documentaires, 676 documents,
9 046 fragments, 112 souvenirs, 6 modèles déclarés dont 5 présents, mémoire GPU 15,9 / 96,0 Gio, 2 serveurs MCP, 17 outils
MCP dont 8 autorisés, 10 skills, 3 pipelines (25 exécutions), 16 générations d'images, 14 sauvegardes, 80 documents du
projet, 12 jalons (20 travaux faits, 29 à faire).

Veille : l'essai ne copie que `fygo.db`, pas `var/intel.db`. Au premier calcul les trois chiffres de veille étaient donc
« non lu : base de veille absente » (affichage honnête) ; l'ouverture de `/dashboard/veille` par le navigateur a créé une
base vide **dans l'essai** (comportement existant de la page de veille, pas du portail), d'où « 0 » ensuite. En production,
la vraie base est lue.

## 4. Vérification au navigateur réel

`scripts/verify-portal-v012.py` (Selenium de `~/upstream/venv-tools`, Firefox sans tête), lecture seule, refusé hors des
ports d'essai. **71/71 contrôles conformes** (bureau et mobile) :

- 15 sections dans l'ordre de l'API ; les **51 chiffres affichés = valeurs de `/api/portal`** ; état public de chaque
  service de section et de chaque carte = API ; « Ouvrir » (26 liens) **si et seulement si** l'API donne une adresse, et
  seulement pour un service vérifié actif ; 57 cartes = 57 services ;
- recherche « analyser un Excel » : sections masquées, FYGO Data en premier, sections réaffichées après effacement ;
- **aller-retour** : chaque page de fygo-ui liée depuis les sections (/a-propos et ses ancres, /dashboard et ses ancres,
  /dashboard/veille, innovations, optimisation, inventaire, bancs, /import, /labo, /missions, /supervision) ouverte par un
  clic puis retour par le lien de la page (« ← Portail », « ← Portail FYGO OS » ou « ← FYGO OS ») ; /connexion ouverte
  directement puis retour ;
- Open WebUI : lien présent car vérifié actif ; **page non ouverte** (production tierce) ;
- pas de défilement horizontal (1388 ≤ 1400 ; 378 ≤ 390), aucune erreur JavaScript.

**Mobile, ce qui a vraiment été vérifié** : Firefox sans tête ne descend pas sous 500 px de fenêtre et ignore
`layout.css.devPixelsPerPx` (essayé : 780 px CSS) ; l'iframe de 390 px est refusé par `X-Frame-Options: DENY` (protection
voulue, non modifiée). La fenêtre d'affichage a été fixée à **390 × 844 px CSS par WebDriver BiDi**
(`browsingContext.setViewport`) : `innerWidth = 390`, requêtes média réelles, mise en page réelle à 390 px. Ce n'est
qu'une émulation de largeur : ni écran tactile, ni agent utilisateur mobile, ni téléphone réel.

Captures (`docs/img/portail-v012/`) : `portail-bureau.png`, `portail-mobile.png`, `sections-bureau.png`,
`sections-mobile.png`, `retour-dashboard-*.png`, `retour-missions-*.png`.

## 5. Mesures

| Mesure | Valeur |
|---|---|
| `/api/portal` non mis en cache (sondes + 51 chiffres), essai :8096, 4 requêtes à 31 s d'intervalle | 243 ms (1re : lit aussi l'aide de `fygo`), puis 90 à 108 ms (V0.11 : 37 à 45 ms) |
| `/api/portal` en cache | 1 à 2 ms |
| Taille de la réponse | 86,9 ko (V0.11 : 55,5 ko ; production V0.10 : 30,6 ko) |
| Suite complète `python3 -m unittest discover -s tests -t .` | **744 tests, OK** (5 ignorés), 349 s |
| Tests propres au portail | `test_portal` (13) + `test_portal_v011` (21) + `test_portal_v012` (13) |
| Recherche par intention (jeux V0.11) | inchangée : évaluation 22/22, contrôle 13/14 (les deux nouvelles entrées ne déplacent aucun résultat) |

Le coût supplémentaire (~60 ms par calcul, au plus une fois toutes les 30 s) vient des comptages SQLite et des catalogues
(MCP, skills, Creative) ; jugé acceptable, non optimisé (directive V1.3 : une mesure, une décision).

## 6. Open WebUI (:8092) — étude, sans modification

Version lue par `GET /api/version` : **0.13.3** ; `ENABLE_PERSISTENT_CONFIG=false` dans `scripts/openwebui.sh` : la
configuration vient des variables d'environnement à chaque démarrage. Possibilités pour un retour au portail :

1. **Bannière** (`WEBUI_BANNERS`, JSON ; contenu en Markdown, lien possible, refermable) : une ligne dans le fichier
   d'environnement de `scripts/openwebui.sh`, par exemple
   `WEBUI_BANNERS=[{"id":"portail","type":"info","title":"","content":"[← Portail FYGO OS](http://127.0.0.1:8090/)","dismissible":true,"timestamp":0}]`,
   puis redémarrage de `fygo-chat`. **Recommandée** ; envisagée, **non testée** (exigerait un conteneur d'essai Open WebUI).
2. Suggestions de requêtes ou description du modèle avec un lien : moins visibles, détournent leur usage.
3. Injection de CSS/JS ou image modifiée : écartée (maintenance, mises à jour, surface d'attaque).

Décision : au propriétaire (modification d'un service de production).

## 7. Limites connues

- Les chiffres reflètent la base de l'instance qui sert le portail (une copie à l'essai).
- « Opérationnel » pour une commande signifie « code présent » ; le portail n'exécute rien.
- L'état d'une section est celui de son service principal (le premier) ; le détail par service est affiché dessous.
- Une page sans sonde réelle (base non fournie, tests) reste « indisponible — état non vérifiable », jamais opérationnelle.
- Mobile : émulation de largeur seulement (§ 4).
- L'essai a dû utiliser le port **8096** : le port 8098 demandé est réservé par l'essai `portail` du 19/11 (arrêté, non
  créé par cette mission, donc laissé en place). À nettoyer par son auteur ou le propriétaire.

## 8. Décision et retour arrière

Proposition : fusion de `v012-portail` après relecture (palier comparable à la V0.11 : aucun réglage, aucun service touché ;
seul `systemctl --user restart fygo-ui` après fusion). Décision du propriétaire.
Retour arrière : branche non fusionnée, rien à défaire ; après fusion, `git revert` des commits de la branche puis
redémarrage de fygo-ui.
