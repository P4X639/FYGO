# FYGO

## The AI project: FYGO "For your good only"

## My guideline: "Independence Through Knowledge"

FYGO OS est un environnement de travail et de recherche en intelligence artificielle qui fonctionne **sur une machine
locale**. Il choisit les modèles d'après des mesures, répond à partir de documents cités, confie des missions à des agents
aux droits limités et n'adopte ses propres évolutions qu'après des mesures et un accord humain.

Trois principes guident sa conception ([vision](docs/VISION.md)) :

1. **Mesurer plutôt que croire :** les choix s'appuient sur des mesures enregistrées.
2. **Fédérer plutôt que réécrire :** FYGO relie des logiciels open source existants.
3. **Ne dépendre de personne :** aucun modèle, fournisseur ou agent ne doit être indispensable.

> **État au 01/12/2026 :** FYGO OS 0.23 est en service localement. La V1.0 n'est pas terminée et la recette n'a pas été
> exécutée. L'état détaillé est dans [ETAT.md](ETAT.md).

## Parcours conseillé à l'auditeur

| Pour comprendre | Lire |
|---|---|
| L'architecture, les technologies et les choix techniques | [vue d'ensemble](docs/auditeur/ARCHITECTURE.md), puis [décisions (ADR)](docs/DECISIONS.md) |
| Les phases de développement | [chronologie](docs/auditeur/CHRONOLOGIE.md), puis [versions](docs/CHANGELOG.md) |
| Les tests | [synthèse](docs/auditeur/TESTS.md), [protocole](docs/PROTOCOLE-EXPERIMENTAL.md) et [mesures](docs/BENCHMARKS.md) |
| La recette | [synthèse des 60 signalements](docs/auditeur/RECETTE.md) et [référentiel](docs/RECETTE-REFERENTIEL.md) |
| La sécurité | [démarche](docs/auditeur/SECURISATION.md) |
| Les échecs, la dette et les travaux non terminés | [limites](docs/auditeur/LIMITES.md) |
| Ce qui a été anonymisé ou exclu | [PUBLICATION.md](PUBLICATION.md) |

## Fonctions et maturité

| Fonction | État |
|---|---|
| Inférence locale sur GPU (llama.cpp, Vulkan) et choix des modèles d'après des mesures | en service |
| Chat et Assistant avec réponses sourcées (RAG hybride, reclassement, citations) | en service ; objectif de qualité J1 non atteint |
| Documents joints, OCR et fichiers Excel, Word, PowerPoint, PDF et CSV | en service ; les pièces jointes ont un problème signalé, dont la cause n'est pas confirmée |
| Recherche web à la demande, par une instance SearXNG locale | en service |
| Portail, tableau de bord, veille, observatoire et surveillance | en service |
| Guardian : droits, isolement et journal des actions | en service |
| Skills, pipelines, serveur et client MCP | disponibles ; usages et limites dans la documentation |
| Missions confiées à des agents | expérimental ; aucune mission réelle complète depuis le 19/11 |
| Mode approfondi | expérimental ; aucun gain de justesse mesuré en Bêta 1 |
| Génération d'images et adaptation LoRA | expérimental |
| Outils de données du chat, identité par compte, session du portail, mémoire du chat | désactivés |
| Fournisseurs distants | **simulés**, budget externe nul |

## Architecture

```
 Navigateur ──► Open WebUI ──► adaptateur FYGO (chat/) ──┬─► RAG, outils, missions (fygo/)
                                                        └─► llama.cpp (modèles locaux)
 Portail et tableau de bord (fygo ui) ─────────────────────► noyau FYGO ──► SQLite
```

| Dossier | Contenu |
|---|---|
| `fygo/` | noyau Python : routage, agents, mémoire, RAG, Guardian, évolution et interface |
| `chat/` | adaptateur entre Open WebUI et FYGO, Assistant et clés locales |
| `skills/`, `pipelines/` | compétences et enchaînements réutilisables |
| `scripts/`, `deploy/`, `outils/` | exploitation, services systemd et outils de développement |
| `adapt/`, `kb/` | essais d'adaptation LoRA ; liste des sources de démonstration |
| `tests/`, `evals/` | tests automatisés ; jeux, campagnes et résultats d'évaluation |
| `demo*/` | démonstrations |
| `docs/` | architecture, décisions, mesures, audits et rapports |

**Technologies :** Python, SQLite, llama.cpp avec Vulkan, modèles gpt-oss et Qwen3, Open WebUI, Podman, SearXNG, bubblewrap, MCP,
systemd et Git.

Les services écoutent sur `127.0.0.1`. Les clés, bases locales et modèles ne sont pas dans le dépôt. Pour en savoir plus :
[architecture et choix techniques](docs/auditeur/ARCHITECTURE.md), [sécurité](docs/SECURITY.md) et
[clés locales](docs/CLES-LOCALES.md).

## Démarrer

Il faut Linux, Python 3.11 ou plus, llama.cpp et des modèles GGUF compatibles. Le noyau n'a besoin d'aucun paquet Python ;
certaines fonctions ont leurs propres dépendances. FYGO a été conçu et mesuré sur **une seule machine** (AMD Ryzen AI
Max+ 395). **L'installation n'est pas encore reproductible partout.** Lire d'abord
[installations](docs/INSTALLATIONS.md) (à réécrire) et [configuration](fygo.toml).

```bash
python3 -m unittest discover -s tests -t .   # tests ; certains dépendent de l'environnement
python3 -m fygo doctor                       # diagnostic
python3 -m fygo status                       # modèles, mémoire et mesures
python3 -m fygo serve-llm                    # modèles locaux
python3 -m fygo ui                           # portail : http://127.0.0.1:8090
python3 -m fygo release-check                # contrôle complet de l'installation en service
```

Avant de lancer le chat, créer explicitement le registre des clés révoquées et la clé de l'adaptateur :
[clés locales](docs/CLES-LOCALES.md). Aucun service ne crée de clé.

| Commande | Rôle |
|---|---|
| `fygo ask "…"` | poser une question, dirigée vers un modèle d'après les mesures |
| `fygo kb …` | gérer les bases documentaires et les interroger |
| `fygo mission "…"` | confier une mission aux agents (expérimental) |
| `fygo eval …`, `fygo bench …` | évaluer un modèle, mesurer ses performances |
| `fygo evolve …` | essayer une évolution ; son adoption exige un accord humain |
| `fygo mcp` | démarrer le serveur MCP sur l'entrée et la sortie standard |

`fygo` signifie ici `python3 -m fygo`, depuis la racine du dépôt. Voir aussi : [toutes les commandes](docs/REFERENCE-CLI.md),
[guide](docs/GUIDE.md) et [questions fréquentes](docs/FAQ.md).

## Méthode de développement et de recette

1. **Chercher d'abord** une solution open source, puis noter les choix d'architecture dans les [ADR](docs/DECISIONS.md).
2. **Développer à part :** les évolutions importantes sont préparées hors de la production, dans des branches ou des clones.
3. **Mesurer :** les campagnes de validation utilisent des jeux et des critères fixés à l'avance. Les résultats négatifs sont conservés.
4. **Tester et prévoir le retour arrière :** tests automatisés, `release-check`, sauvegardes et tags de retour.
5. **Activer avec accord :** une mise en production exige l'accord du propriétaire.
6. **Faire la recette :** le propriétaire teste et signale les anomalies. Lui seul peut les clore.

## Résultats mesurés

| Contrôle | Résultat | Source |
|---|---|---|
| Version en service (dépôt d'origine), 01/12 | `release-check` 11/11 ; 1 313 tests, 0 échec, 0 ignoré | [ETAT.md](ETAT.md) |
| Assistant rc5, jeu 11 figé | 37,5/40 en moyenne ; 8 critères sur 8 | [rapport](docs/V021-ASSISTANT-RC5.md) |
| **Bêta 1, jeu 14** | **31 à 34/40 : objectif J1 non atteint** | [rapport](docs/BETA1-RAPPORT.md) |
| **Outils de données** | **91,4 % : critères non atteints, non activés** | [rapport](docs/V023-OUTILS.md) |

Les jeux sont différents : leurs scores ne se comparent pas directement. Certaines mesures exigent la machine, les modèles ou
des bases absentes du dépôt. Voir les [mesures](docs/BENCHMARKS.md) et le
[protocole expérimental](docs/PROTOCOLE-EXPERIMENTAL.md).

## Historique et preuves

L'historique Git de FYGO commence le **15/11/2026**. Le dépôt d'origine n'est pas réécrit. Le commit GitHub du 30/09/2026 vient
d'une démonstration sans lien avec FYGO : **il ne prouve pas son origine** ([détails](PUBLICATION.md)).

| Période | Étapes principales |
|---|---|
| 15 → 17/11 | conception, noyau, V0.1, V0.2, puis FYGO Chat (V0.7) |
| 18 → 21/11 | missions, portail, données, documents et campagnes de sécurité (V0.8 à V0.12) |
| 21 → 26/11 | observatoire, surveillance et validation de l'Assistant (V0.13 à V0.21) |
| 26 → 28/11 | usage quotidien, audits M1 à M8, corrections, intégrations et Bêta 1 |
| 30/11 → 01/12 | étude, recette préparée mais non exécutée, protection des clés |

```bash
git log --graph --oneline --all              # commits, branches et fusions
git tag --sort=creatordate                   # étiquettes ; une étiquette « rc » ne prouve pas un déploiement
git log --format='%h %ad %an %s' --date=iso  # dates et auteurs enregistrés par Git
```

À lire ensuite : [chronologie détaillée](docs/auditeur/CHRONOLOGIE.md), [versions](docs/CHANGELOG.md), [décisions d'architecture](docs/DECISIONS.md),
[synthèse des audits](docs/SYNTHESE-AUDITS-M1-M8.md), [feuille de route V1.0](docs/V1.0-FEUILLE-DE-ROUTE.md) et
[index de la documentation](docs/INDEX.md). Certains documents sont anciens ou à réécrire : leur statut est dans l'index.

## Rôle du propriétaire et des assistants IA

**Le propriétaire définit et pilote le projet, rend les arbitrages et valide les mises en production.** Le dépôt en garde des
traces. **Elles ont été retranscrites par l'agent** : ce sont des preuves indirectes, et aucun commit de FYGO n'a le propriétaire
pour auteur.

| Rôle | Traces dans le dépôt |
|---|---|
| Objectifs, périmètre et limites | directives V1.1 à V1.4 de [CLAUDE.md](CLAUDE.md) ; périmètre de la V1.0 (ADR-079) |
| Décisions et autorisations | [ADR-079 à ADR-084](docs/DECISIONS.md) : périmètre, orientations, clôture des audits, reprise, mises en production et clés |
| Recette | campagne des 28 et 30/11 : 60 signalements, tous ouverts dans le [référentiel](docs/RECETTE-REFERENTIEL.md). **La campagne suivante n'a pas été exécutée.** |
| Cadre donné aux assistants IA | autonomie limitée, tests, traçabilité et accord avant toute mise en production : [AGENTS.md](AGENTS.md) |

**Des assistants IA (Claude) ont participé à la conception, au code, aux tests, aux analyses et à la documentation.** Dans l'historique d'origine, 713 des
727 commits le signalent par `Co-Authored-By`. L'auteur Git de ces 727 commits est un compte d'agent : **l'historique ne
mesure donc pas, à lui seul, la contribution de chacun.** Les commits ne sont pas signés et leurs dates viennent de la machine locale.

## Licence

FYGO OS est distribué sous licence [Apache 2.0](LICENSE) (identifiant SPDX `Apache-2.0`), © 2026 Norbert COLIN, dans la
limite des droits que détient le titulaire. Voir aussi [NOTICE](NOTICE).

- **Couvert :** le code, les tests, les scripts, les configurations et la documentation propres à FYGO OS.
- **Non couvert**, chacun garde sa licence :
  - les logiciels et bibliothèques tiers (llama.cpp, SearXNG, Open WebUI, paquets Python…), installés à part ou lancés
    comme services séparés : [docs/LICENSES.md](docs/LICENSES.md) ;
  - les modèles d'IA, jamais inclus dans le dépôt, et leurs conditions d'usage : même document ;
  - les extraits de contenus tiers repris dans le dépôt : [LICENCES-TIERS.md](LICENCES-TIERS.md).
- **Nom :** la licence ne donne aucun droit sur le nom ni sur un logo « FYGO » (Apache 2.0, section 6).
- **Rôles :** le titulaire conçoit, pilote et arbitre le projet et valide ses mises en production ; une grande partie du
  code et de la documentation a été rédigée par l'assistant IA Claude sous sa direction. Les droits que le titulaire
  détient sur ces parties dépendent du droit applicable aux contenus produits avec une IA.
- **Date :** le fichier `LICENSE` est ajouté le 02/12/2026 ; les versions antérieures n'en contiennent pas.

[PUBLICATION.md](PUBLICATION.md) indique ce qui est conservé, modifié ou exclu de ce dépôt public. Les anciens documents
qui disent le projet « propriétaire » ou « confidentiel » datent d'avant cette publication et ce choix de licence.
