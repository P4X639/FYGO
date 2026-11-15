# ARCHITECTURE — FYGO OS

Statut : **envisagée**. Rien de ce document n'est implémenté ni testé (2026-11-15).

## Principe

Un noyau Python petit et lisible qui coordonne des composants open source éprouvés par
des interfaces standard (API compatible OpenAI, MCP, SQLite, Git). Chaque brique est
remplaçable ; aucun modèle particulier n'est requis. Tous les services écoutent sur
127.0.0.1.

## Couches

1. **Compute** — llama.cpp (`llama-server`), backend choisi par mesure (Vulkan/ROCm).
   Un registre de modèles (YAML) décrit taille, contexte, débit mesuré, usages.
   Chargement à la demande pour rester sous 96 Gio de VRAM avec une marge.
2. **Brain** — routeur : choisit le modèle selon la tâche à partir du registre et des
   benchmarks réels ; escalade vers un modèle plus fort en cas d'échec de validation ;
   validation croisée par un second modèle pour les sorties à risque.
3. **Agents** — rôles spécialisés (planificateur, chercheur, développeur, relecteur)
   définis par des fichiers, exécutés par une boucle outil-appel commune.
4. **Memory** — SQLite unique : journal d'événements, connaissances, vecteurs
   (sqlite-vec), leçons tirées des missions. Sauvegarde = copie d'un fichier.
5. **Guardian** — politique de permissions par outil, budget de ressources, journal
   d'audit en ajout seul ; exécution des outils à risque en conteneur Podman rootless.
6. **Evolution** — une proposition d'amélioration = une branche Git dans un worktree
   isolé + un jeu de benchmarks avant/après ; promotion seulement si la mesure
   s'améliore **et** après accord humain ; retour arrière = `git revert`.
7. **Supervision** — interface web locale légère lisant le journal SQLite.

Discovery, Studio et Automation sont des collectifs d'agents bâtis sur les couches 2 à 5,
pas des sous-systèmes distincts. Cluster : le registre de modèles accepte déjà des
points d'accès distants ; rien d'autre n'est prévu à ce stade.

## Ordre de construction

Compute mesuré → routeur + registre → boucle d'agent + journal → mémoire →
Guardian → Evolution → interface. Chaque étape livre des tests et une mesure.

## Idée directrice

La brique qui n'existe pas ailleurs est le couplage registre-mesuré ↔ routeur ↔ Evolution :
le système choisit ses modèles et accepte ses propres modifications sur la base de
mesures locales reproductibles, jamais d'affirmations.
