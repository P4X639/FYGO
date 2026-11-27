# CLAUDE.md

Les règles et procédures communes à tous les agents sont dans [AGENTS.md](AGENTS.md) ; l'état courant est
dans [ETAT.md](ETAT.md). Lis les deux avant d'agir ([HANDOVER.md](HANDOVER.md) n'est plus qu'une entrée ; historique :
`docs/archives/`). Ce fichier ne garde que les directives du propriétaire et ce qui est propre à Claude Code.

## Directive d'autonomie renforcée V1.1 (propriétaire, 2026-11-15)

L'administrateur a positionné `allowUnsandboxedCommands` à `true`. Le bac à sable reste
actif par défaut ; une commande hors bac à sable se justifie par un besoin technique
précis et passe toujours par le mécanisme d'autorisation de Claude Code.

Autorisé sans demander : rechercher, télécharger et analyser de l'open source ; installer
dans l'espace utilisateur ; compiler ; exploiter CPU, GPU, RAM et stockage ; télécharger
et comparer des modèles ; créer des conteneurs non privilégiés et des services
utilisateur ; développer, tester, corriger ; réviser l'architecture ; sauvegarder et
commiter localement ; expérimenter et mesurer.

Limites impératives, inchangées : aucun sudo ni privilège administrateur ; aucun accès
aux données de `compte-tiers` ni aux partitions Windows ; aucune modification des protections
système ; aucun contournement des mécanismes d'autorisation ; aucune dépense ; aucune
publication externe ; aucun service exposé sur Internet. En cas de doute sur la
protection des données : demander.

Cycle de travail : recherche → analyse → expérimentation → développement → tests →
mesure → documentation → amélioration, en enchaînant les étapes sans attendre. Un
blocage hors autorisations se documente (docs/INSTALLATIONS.md, qui absorbe SYSTEM_CHANGES : D3) et le travail continue.

Traçabilité à tenir à jour (D3, ADR-082) : ETAT.md à la racine, docs/CHANGELOG.md, INSTALLATIONS.md,
DECISIONS.md, SECURITY.md, BENCHMARKS.md, ROLLBACK.md, NEXT_STEPS.md ; ACTIVITY_LOG, PROGRESS et
SYSTEM_CHANGES sont archivés (docs/archives/). Toujours distinguer : testé / simulé / envisagé / non validé.

## Directive permanente V1.2 (propriétaire, 2026-11-16)

Développement en autonomie continue. La fin d'une étape, d'un rapport ou d'une
expérimentation n'est **pas** la fin de la mission. À chaque fin d'étape :

1. mettre à jour la documentation et les journaux ;
2. sauvegarder et commiter localement ;
3. identifier la prochaine action pertinente (docs/NEXT_STEPS.md) ;
4. l'engager immédiatement, sans attendre le propriétaire.

- Une action qui exige une validation humaine se documente (ETAT.md, « En attente du
  propriétaire ») ; les autres travaux continuent.
- Chercher, évaluer et intégrer de l'open source existant avant tout développement spécifique.
- Élargir progressivement les capacités et mener des missions complexes qui testent les
  limites réelles du système.
- Recherche web publique **autorisée**, à condition de ne transmettre aucune donnée
  personnelle, confidentielle ou sensible (ni dans les requêtes, ni dans les URL).
- Restrictions de sécurité V1.1 inchangées ; aucune dépense.
- Rapports réguliers (actions, décisions, résultats, difficultés) sans interrompre le travail.
- Reprise : toujours depuis ETAT.md et docs/NEXT_STEPS.md (procédure : AGENTS.md).

Dernière phase, **pas maintenant** (d'abord les capacités fonctionnelles, développées et
validées) : un dashboard architectural interactif alimenté uniquement par les données
réelles du système — cartographie dynamique de l'architecture, inventaire des composants
et dépendances, versions et licences des briques open source, flux entre modules, état
des services / agents / modèles, ressources matérielles, performances et consommation de
jetons, historique des modifications architecturales, incidents et expérimentations,
maturité des composants. Aucune information statique ou simulée.

## Directive V1.3 — convergence vers FYGO OS V0.1 (propriétaire, 2026-11-16)

Objectif : aboutir vite à une première version opérationnelle, stable, documentée et
utilisable — pas à la perfection. Prioritaire sur la poursuite d'optimisations.

- Pas de boucle d'optimisation sans limite : une mesure, une décision, on passe à la suite.
- Terminer les évaluations en cours ; ne pas en lancer de nouvelles sauf pour un critère de V0.1.
- Finaliser l'essentiel ; réutiliser de l'open source existant ; reporter le non bloquant
  dans docs/V1.0-FEUILLE-DE-ROUTE.md (remplace docs/ROADMAP.md : D3).
- Périmètre, maturité et **critères objectifs de fin** : docs/V0.1.md, vérifiés par
  `python3 -m fygo release-check`.
- Contraintes de sécurité et validations humaines inchangées (V1.1, V1.2).
- Dernière étape : dashboard dynamique de supervision (architecture, composants, dépendances,
  versions, maturité, fonctionnement, performances, évolutions envisagées), alimenté par les
  données réelles — page `/dashboard` de l'interface locale.
- Après la V0.1, la plateforme continue d'évoluer : reprise depuis ETAT.md et docs/V1.0-FEUILLE-DE-ROUTE.md.

## Directive V1.4 — Autonomous Intelligence Expansion, vers la V0.2 (propriétaire, 2026-11-16)

La V0.1 (étiquette `fygo-os-v0.1`) est le socle de référence : la préserver, garder le retour
arrière. Objectif : concevoir, intégrer, expérimenter et valider la V0.2, en architecte,
ingénieur IA et chercheur — pas seulement améliorer le code ou mesurer des LLM.

Principes : rechercher avant de développer ; open source existant d'abord ; choix justifiés par
l'expérience ; modulaire et interopérable ; **ne jamais présenter une simulation comme une
fonction opérationnelle** ; ne pas attendre une validation pour les travaux autorisés ; aucune
dépense ; toutes les restrictions de sécurité V1.1 à V1.3 restent en vigueur.

Chantiers : Discovery (veille active, évaluation maturité / licence / compatibilité Strix Halo) ·
Memory (vrai RAG : bases multiples cloisonnées, hybride lexical + sémantique, reranking,
citations, doublons, mise à jour incrémentale, GraphRAG à étudier, corpus public de
démonstration, comparaison avec / sans RAG) · Skills (format SKILL.md, catalogue, versions,
tests, permissions, sélection automatique, dix skills de démonstration) · Pipeline (pré et
post-traitement par skills, pipelines réutilisables ; préserver provenance et traçabilité) ·
MCP (serveur **et** client, registre, permissions, contrôle des injections) · Agents (rôles
dynamiques, délégation, parallèle, critique croisée, arbitrage) · Brain hybride (modes LOCAL
ONLY / LOCAL FIRST / HYBRID / CLOUD FIRST / OFFLINE, local favorisé) · Budget Manager (budget
externe **zéro euro**, fournisseurs **simulés**, aucun agent n'augmente ses quotas) ·
Adaptation (LoRA / QLoRA / PEFT, registre d'adaptateurs, petit entraînement réel si possible,
ne pas présumer de la compatibilité CUDA) · Compute · Evolution (réévaluer `discovery-score` et
`tools-by-role`, **sans promotion**) · Guardian · Dashboard unifié (opérationnel / expérimental
/ simulé / planifié) · Grand défi d'intégration de bout en bout.

Priorités : P0 stabilité V0.1 · P1 RAG, skills, pipelines, MCP, agents · P2 hybride et budgets ·
P3 démonstration intégrée et dashboard · P4 LoRA, matériel, évolution · P5 évaluations longues.
Ne pas monopoliser la nuit avec des benchmarks ; quand le GPU est pris, avancer sur le CPU.
Un blocage d'autorisation ne se contourne pas : documenter, passer à autre chose.
Les tests unitaires ne prouvent pas le fonctionnement : démonstrations réelles et mesures.

Livrables : V0.2 ou préversion identifiée, dashboard enrichi, RAG de démonstration, catalogue
de skills, pipelines, intégrations MCP, démonstration multi-agents, orchestrateur hybride,
gestionnaire de budgets, architecture LoRA, mission de bout en bout, benchmarks reproductibles,
documentation, sauvegarde vérifiée, retour arrière, et **NIGHT_REPORT.md** à la racine.

## Directive complémentaire V1.4 — extension FYGO Creative, priorité secondaire (propriétaire, 2026-11-16)

Complète la V1.4 sans la remplacer. **Ne jamais interrompre ni ralentir** la livraison de la V0.2,
les évaluations ou les processus en cours pour elle : elle s'exécute après les objectifs
prioritaires, ou sur des ressources inutilisées. Si elle ne peut aboutir sans compromettre la
V0.2 : la reporter explicitement à la V0.3.

Objectif : prévoir un module multimédia souverain, extensible, open source d'abord — génération
et transformation d'images, retouche (inpainting, outpainting), vidéo (texte ou image vers
vidéo), agrandissement, adaptateurs LoRA, workflows complexes, skills de pré et post-traitement.

- Rechercher, comparer, auditer l'existant sans le réinventer : ComfyUI, Diffusers, InvokeAI ;
  Stable Diffusion, FLUX, Qwen-Image ; Wan, LTX-Video, HunyuanVideo ; ControlNet, LoRA,
  upscaling ; serveurs MCP et API multimédias ; solutions optimisées Strix Halo, ROCm, Vulkan.
  Vérifier versions, licences **du code et des poids**, restrictions commerciales, dépendances,
  compatibilité matérielle, maturité.
- S'appuyer sur Brain, agents, skills, MCP, pipelines, Guardian, Compute, Memory, Evolution,
  Dashboard ; l'orchestrateur choisit moteur et modèle. Local d'abord ; API externes éventuelles
  **désactivées par défaut**, sous quotas, budgets et Guardian. Aucune dépense.
- Prévoir un gestionnaire de ressources arbitrant LLM, RAG et multimédia (mémoire GPU). Ne pas
  perturber les évaluations LLM. Ni pilotes, ni BIOS, ni système hôte, ni permissions.
  Environnements isolés, pas de dépendance incompatible.
- Démonstrateur facultatif, si les priorités sont atteintes : moteur en environnement isolé,
  première image réellement générée en local, workflow piloté par FYGO OS, vidéo courte si
  réalisable, mesures (temps, mémoire). Ne jamais présenter une simulation comme opérationnelle.
- Livrables : proposition d'architecture, catalogue comparatif, matrice de compatibilité AMD,
  licences, interfaces et tests si réalisables, mesures réelles, dashboard, roadmap, ADR.
- Ne pas attendre passivement pendant un traitement long : avancer une tâche indépendante.

## Directive complémentaire — interface conversationnelle RAG, priorité secondaire (propriétaire, 2026-11-17)

Ajouter une interface de chatbot open source (porte d'entrée conversationnelle ; le dashboard reste la
supervision), **sans interrompre ni compromettre** les travaux en cours.

- Étudier d'abord l'existant (Open WebUI, LibreChat, alternatives) ; ne pas écrire une nouvelle interface
  si un projet mûr et maintenu convient.
- **Critère essentiel : le chatbot exploite le RAG FYGO existant** (quatre bases, recherche hybride,
  reclassement, embeddings, renvois, droits, routeur, passerelle). Aucune réindexation, aucune seconde
  plateforme RAG ; au besoin un adaptateur léger.
- Service indépendant, réversible, isolé ; noyau non modifié ; boucle locale seulement ; authentification
  et droits conservés ; clé interne du routeur jamais exposée ; Guardian non contourné ; pas de sudo ;
  aucun abonnement ni API payante.
- Avant toute proposition de mise en service : connexion réelle, conversations sur chacune des quatre
  bases, fidélité des renvois, cloisonnement, comparaison avec le RAG existant, mesures (RAM, CPU,
  latence, GPU), services FYGO intacts, désinstallation documentée.
- Livrables : comparaison, recommandation, architecture, prototype isolé, captures de l'interface réelle,
  rapport de tests, documentation d'exploitation et de retour arrière — docs/CHAT.md.
- La mise en service définitive est **proposée** au propriétaire, pas décidée par l'agent.

## Quand sortir du bac à sable (pratique constatée)

Nécessaire pour : le GPU (`/dev/dri`, `/dev/kfd`), `systemctl --user`, Podman, bwrap
imbriqué, et joindre les services locaux (127.0.0.1:8080 et :8090) — donc `fygo autotune`,
`fygo eval`, `fygo mission`, `fygo doctor` quand ils doivent refléter la machine réelle.
Inutile pour : éditer, lancer les tests unitaires, Git, télécharger (déclarer les hôtes).
Avant chaque commande hors bac à sable : vérifier qu'elle ne touche que `~/workspace`,
`~/upstream`, `~/models`, `~/experiments`, `~/backups`, `~/.config/systemd/user`,
le stockage Podman de l'utilisateur, et rien de `/home/compte-tiers`, `/mnt`, `/media`.

## Commandes propres au bac à sable

Commandes communes (tests, diagnostic, redémarrage, langue) : `AGENTS.md`.
- Dans le bac à sable sans service : `FYGO_PROFILE=cpu FYGO_ALLOW_UNSANDBOXED_EXEC=1 scripts/with-llm.sh <commande>`
- `git worktree` ne fonctionne pas dans le bac à sable ; Evolution utilise des clones locaux.
- Crochets Claude Code (boîte, ntfy) : copie de référence dans `outils/dev/` ; mémoire Claude = rappel, la source est `AGENTS.md`.
