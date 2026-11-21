# V0.13 — Chantier A : refonte de la rubrique « À propos de FYGO »

Branche `v013-apropos` (clone `~/experiments/fygo-v013-a`), partie de `main` 7731150. Aucune activation en production :
la fusion et le redémarrage de `fygo-ui` restent une décision du propriétaire.

Statuts employés ici : **testé** (tests unitaires exécutés), **vérifié en aperçu** (instance d'essai isolée sur le port 8097
et captures Firefox), **non validé** (pas encore exercé en production).

## A1. Audit de l'existant (page `fygo/discover.html`, `/a-propos`, `/dashboard/decouvrir`)

Constats précis, relevés le 21/11 sur `main` 7731150 :

| # | Constat | Nature | Traitement V0.13 |
|---|---|---|---|
| 1 | `fygo/__init__.py` déclare `__development__ = "0.10"` alors que les V0.11 et V0.12 sont fusionnées sur `main` (docs V011-*, V012-*, étiquettes `v011-rc1`, `v012-rc1`). La fiche affichait « Version en développement 0.10 ». | incohérence de versions | constat calculé et affiché (Découvrir) ; **correction du numéro soumise au propriétaire** |
| 2 | `docs/CHANGELOG.md` s'arrête à la 0.10 : aucune section 0.11 ni 0.12. La frise « Histoire » s'arrêtait donc là. | information périmée | constat calculé ; complément du journal à décider |
| 3 | La section « Objectifs » titrait « État réel de chaque fonction » un tableau lu dans `docs/V0.2.md`, registre tenu « jusqu'à la V0.7 » (49 lignes). | historique présenté comme actuel | déplacé dans Explorer sous « Registre historique » ; l'état actuel vient des sondes du portail |
| 4 | « Canal en service » et « Dernier commit » venaient de `version.info()`, qui relit Git **à chaque appel** : c'est le commit du dépôt, pas celui du code chargé par le service. Même défaut pour `/version` de l'adaptateur (8091). Après un `git pull` sans redémarrage, la page affichait un code qui ne tournait pas. | confusion dépôt / déployé | niveau « code déployé » séparé : commit noté au chargement de `fygo-ui` (réel), commit des autres unités déduit de leur démarrage (marqué « déduit ») |
| 5 | Aucune distinction entre fonction **présente** et fonction **activée** : les réglages (`knowledge.bilingual.enabled`, `creative.edit.*`, `routing.advisory`…) n'apparaissaient pas. | donnée à rendre dynamique | niveau « fonctions activées », lu dans la configuration de l'instance |
| 6 | Les 12 cartes « Les composants, en clair » et les capacités étaient du texte fixe, sans état, version ni mesure. | donnée statique | schéma interactif alimenté par `/api/apropos` et `/api/portal` |
| 7 | Feuille de route lue dans `docs/ROADMAP.md`, dont la dernière section date du 17/11 ; les feuilles V010-ROADMAP et V012-ROADMAP ne sont pas lues. | information périmée | conservée (Explorer, `#roadmap`) ; fusion des feuilles de route à décider (voir Limites) |
| 8 | Tableaux volumineux affichés d'un bloc : modules du noyau (59 fichiers), composants et licences, modèles, 49 fonctions V0.2, frise complète. | tableaux trop gros | repliés dans Explorer, avec un filtre commun |
| 9 | Entrée `a-propos` du registre : « pas en temps réel ». | description périmée | description et limites mises à jour dans `fygo/services.toml` |
| 10 | Étiquettes candidates `v09-rc1` à `v012-rc1` jamais présentées ; seule la 0.7.0 est publiée (≈ 290 commits depuis). | information manquante | carte « Version publiée » : publiée et candidates séparées |

## A2. Nouvelle organisation (`fygo/apropos.html`, servie sur `/a-propos` et `/dashboard/decouvrir`)

Trois onglets accessibles (`role=tablist`, flèches gauche/droite, Début/Fin ; une ancre d'adresse ouvre l'onglet qui la contient) :

- **Découvrir** : présentation courte, **cinq niveaux d'état** (cartes séparées), constats de cohérence calculés, indicateurs
  essentiels (portail, composants, preuves, budget), capacités avec liens.
- **Comprendre** : schéma SVG navigable, parcours pas à pas d'une requête (FYGO Chat → adaptateur → Guardian → bases →
  routeur → llama.cpp → GPU → réponse avec renvois), fiche de chaque composant, entrées par thème (RAG, modèles, agents,
  skills, MCP, pipelines, GPU, sécurité, optimisation).
- **Explorer** : preuves datées, états détaillés (déploiement par unité, réglages, environnement, expérimental/simulé,
  registre historique V0.2), inventaire filtrable (modèles, bases, licences, modules), historique, guide (`#guide`),
  feuille de route (`#roadmap`), FAQ et recherche documentaire (`#aide`).

Rien n'est supprimé : l'ancienne page reste servie intacte sur **`/a-propos/classique`** (lien en tête de page), et les
ancres vérifiées par le portail (`#guide`, `#roadmap`) existent dans la nouvelle page.

## A3–A4. Sources de chaque donnée

| Donnée | Source | Nature |
|---|---|---|
| Version publiée | `__version__` + étiquette Git `v<version>` (date, commit) ; candidates : étiquettes `*-rc*` | lu |
| Code sur main | `git log -1 main`, `git rev-list --count <étiquette>..main`, `__development__` | lu |
| Code déployé (interface) | `apropos.CHARGE`, noté à l'import de `fygo/web.py` au démarrage ; comparé au HEAD du dépôt | **réel** |
| Code déployé (autres unités) | `systemctl --user show` (état, démarrage, répertoire) + dernier commit antérieur au démarrage | **déduit**, affiché comme tel |
| Minuteries | exécutent le code du dépôt à chaque déclenchement | dit explicitement |
| Fonctions activées | 12 réglages de la configuration de l'instance ; 4 variables d'environnement du seul processus `fygo-ui` (chemins masqués, aucune clé sensible) | lu |
| Expérimental / simulé | modèles du fournisseur `simulated` ; réglage bilingue ; statut « expérimental » du registre du portail ; registre V0.2 marqué « historique » | lu |
| État d'un composant | unité systemd ; sinon présence du code ; sinon état public du portail (`/api/portal`) marqué « (portail) » | lu |
| Version d'un composant | version sondée par le portail ; sinon dossier du binaire llama.cpp (plan de calcul) ; sinon dernier commit touchant ses fichiers | lu |
| Mesures | table `bench` (dernière valeur par modèle/backend/test, avec date), plan `fygo autotune` (`measured_at`), journal `events` 7 jours | mesuré, daté, sourcé |
| Composant sans mesure | — | « Non mesuré », jamais estimé |
| Preuves | `docs/` (rapports, audits, bancs, déploiements, sécurité), date du dernier commit | lu |
| Constats | comparaisons calculées : `__development__` / documents V0NN livrés / CHANGELOG / étiquettes / `docs/V0.2.md` | calculé |

API : `GET /api/apropos` (lecture seule, cache 30 s, ajoutée aux API publiques comme `/api/discover` : elle n'expose que
des commits, des états et des booléens de réglage). La seule donnée écrite à la main est la disposition du schéma
(positions, liste des composants et du parcours, dans `fygo/apropos.py`).

## Tests et vérifications

- `tests/test_v013_apropos.py` (12 tests, **testé**) : cinq niveaux et sources ; systemd illisible → aucun commit deviné ;
  commit déduit marqué « déduit » ; aucun secret ni chemin dans les réglages ; modèle simulé classé simulé ; base vide →
  tous les composants « non mesuré » et jamais « actif » ; mesure réelle datée et sourcée ; liens vers des fichiers
  existants, dépendances et parcours cohérents, services du registre existants ; constats ; HTML sans ressource externe,
  sans `innerHTML`, avec ancres et attributs ARIA ; routes `/a-propos`, `/dashboard/decouvrir`, `/a-propos/classique`,
  `/api/apropos`.
- Tests existants relancés : `test_portal`, `test_portal_v011`, `test_portal_v012`, `test_discover` — OK.
- **Vérifié en aperçu** : instance d'essai `v013a` (port 8097, arrêtée ensuite), captures Firefox 1280 px et 390 px dans
  `~/experiments/fygo-v013-a-captures/`. Firefox `--screenshot` n'attendant pas les requêtes, les captures sont faites sur
  une copie de la page où les réponses réelles de `/api/apropos`, `/api/portal` et `/api/discover` sont incorporées.

## Limites

- Commit des services autres que `fygo-ui` : **déduit** (dernier commit antérieur au démarrage) ; exact si le dépôt n'a pas
  changé de branche pendant que le service tournait. Un redémarrage le rend certain.
- L'aperçu sans copie de la base n'a aucune mesure : en production, la table `bench`, le plan de calcul et le journal
  alimentent les fiches du moteur, du GPU et du routeur. Les autres composants n'ont pas de mesure enregistrée par FYGO
  (latence RAG, etc.) : ils affichent « Non mesuré » et renvoient à leurs documents.
- L'inventaire (Explorer) dépend de `/api/dashboard`, lourd et soumis à la session si `ui.auth = session` : en cas d'échec,
  la page le dit au lieu d'afficher des tableaux vides.
- La recherche documentaire et l'ouverture des documents passent par la base `fygo-docs` : un document hors base est
  affiché comme chemin, non cliquable.
- Le schéma SVG défile horizontalement dans son cadre sous 620 px ; la liste « Tous les composants » donne le même accès.

## Décisions à soumettre au propriétaire

1. Corriger `__development__` (0.10 → 0.12 sur `main`, ou 0.13) et compléter `docs/CHANGELOG.md` (0.11, 0.12).
2. Fusionner la branche et redémarrer `fygo-ui` (seul moyen de charger `fygo/apropos.py`) ; retour arrière : revenir au
   commit précédent et redémarrer, l'ancienne page restant de toute façon sur `/a-propos/classique`.
3. Unifier les feuilles de route (ROADMAP, V010-ROADMAP, V012-ROADMAP) ou les lire toutes dans Explorer.
