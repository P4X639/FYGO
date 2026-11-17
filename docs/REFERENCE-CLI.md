# Référence des commandes `fygo`

Générée par `python3 -I scripts/cli-reference.py` à partir de l'aide réelle de chaque commande ; ne pas modifier à la main.
Toutes les commandes se lancent depuis le dossier du projet : `python3 -m fygo COMMANDE …`. Procédures pas à pas :
docs/ADMINISTRATION.md.

## Vue d'ensemble

```text
usage: fygo [-h]
            {status,version,serve-llm,bench,autotune,eval,ask,plan,mission,ingest,kb,skills,pipeline,mcp-client,adapters,panel,hybrid-demo,creative,budget,memory,discover,evolve,report,doctor,release-check,ui,mcp,watch,backup} ...

FYGO OS

positional arguments:
  {status,version,serve-llm,bench,autotune,eval,ask,plan,mission,ingest,kb,skills,pipeline,mcp-client,adapters,panel,hybrid-demo,creative,budget,memory,discover,evolve,report,doctor,release-check,ui,mcp,watch,backup}
    status              état du système, des modèles et des points d'accès
    version             version stable, version en développement, commit
                        (source unique : fygo/__init__.py, ADR-057)
    serve-llm           lance llama-server (mode routeur) au premier plan
    bench               mesure llama-bench d'un modèle du registre
    autotune            mesure CPU / Vulkan / ROCm pour chaque modèle et écrit
                        le plan de calcul
    eval                évalue un modèle sur la suite locale et enregistre ses
                        scores
    ask                 question simple, routée automatiquement
    plan                orchestrateur : ressources qui seraient retenues pour
                        une demande, et pourquoi (rien n'est exécuté)
    mission             exécute une mission multi-agents
    ingest              ingère des documents (texte, PDF, DOCX, XLSX, PPTX…)
                        dans la mémoire, avec source citée
    kb                  bases de connaissances (RAG) : create, add, list,
                        docs, search, ask, drop
    skills              catalogue de skills : list, show, test, enable,
                        disable, select, run
    pipeline            pipelines de pré et post-traitement : list, run NOM
                        TEXTE (ou --file), auto TEXTE
    mcp-client          serveurs MCP externes : list, discover, pin SERVEUR,
                        call SERVEUR OUTIL JSON
    adapters            registre des adaptateurs LoRA : list, show, register,
                        enable, disable
    panel               délibération : deux modèles répondent, se critiquent,
                        un arbitre tranche
    hybrid-demo         SIMULATION : parcourt les cinq modes et les budgets
                        avec un faux fournisseur distant local
    creative            FYGO Creative (expérimental) : list, ou generate
                        "consigne" --out DOSSIER
    budget              état des budgets et du grand livre des appels distants
    memory              mémoire persistante
    discover            veille open source
    evolve              expérimentation contrôlée
    report              auto-diagnostic à partir du journal : échecs, refus,
                        modèles non évalués
    doctor              vérifie l'environnement : moteur, modèles, GPU,
                        isolation, services
    release-check       vérifie les critères objectifs de fin de la V0.1
                        (docs/V0.1.md)
    ui                  interface de supervision locale
    mcp                 serveur MCP sur stdio (mémoire, missions, état,
                        question routée)
    watch               veille planifiée : versions des briques suivies,
                        nouveaux dépôts et modèles ; rapport daté
    backup              sauvegarde cohérente de la base dans le dossier de
                        sauvegardes

options:
  -h, --help            show this help message and exit
```

## `fygo status`

```text
usage: fygo status [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo version`

```text
usage: fygo version [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo serve-llm`

```text
usage: fygo serve-llm [-h] [--profile PROFILE] [--print]

options:
  -h, --help         show this help message and exit
  --profile PROFILE
  --print            affiche la commande sans la lancer
```

## `fygo bench`

```text
usage: fygo bench [-h] [--ngl NGL] [--threads THREADS] [--prompt PROMPT]
                  [--gen GEN]
                  model

positional arguments:
  model

options:
  -h, --help         show this help message and exit
  --ngl NGL
  --threads THREADS
  --prompt PROMPT
  --gen GEN
```

## `fygo autotune`

```text
usage: fygo autotune [-h] [models ...]

positional arguments:
  models

options:
  -h, --help  show this help message and exit
```

## `fygo eval`

```text
usage: fygo eval [-h] [--suite SUITE] [--repeat REPEAT]
                 [--split {reglage,controle}] [--only ONLY]
                 model

positional arguments:
  model

options:
  -h, --help            show this help message and exit
  --suite SUITE         nom d'une suite de evals/ (core, hard, agentic,
                        agentic_long)
  --repeat REPEAT       agentic : nombre d'essais par tâche
  --split {reglage,controle}
                        agentic : sous-ensemble (non enregistré)
  --only ONLY           agentic : identifiants séparés par des virgules (non
                        enregistré)
```

## `fygo ask`

```text
usage: fygo ask [-h] [--category CATEGORY] [--prefer {quality,speed}]
                [--check]
                question

positional arguments:
  question

options:
  -h, --help            show this help message and exit
  --category CATEGORY
  --prefer {quality,speed}
  --check
```

## `fygo plan`

```text
usage: fygo plan [-h] [--confidential] request

positional arguments:
  request

options:
  -h, --help      show this help message and exit
  --confidential
```

## `fygo mission`

```text
usage: fygo mission [-h] [--resume ID] [--repo REPO] [--tests TESTS]
                    [--verify ID] [--reclassify ID]
                    [--status {done,needs_review,failed}] [--reason REASON]
                    [--no-model]
                    [goal]

positional arguments:
  goal

options:
  -h, --help            show this help message and exit
  --resume ID           reprend une mission interrompue ou en échec là où son
                        journal s'arrête
  --repo REPO           dépôt Git local : la mission travaille sur un clone,
                        les tests décident de la fin, le résultat est un
                        correctif
  --tests TESTS         commande de tests du dépôt (défaut : [missions]
                        test_cmd)
  --verify ID           contrôle a posteriori les livrables d'une mission
                        (contrôles indépendants, ADR-054)
  --reclassify ID       change le statut d'une mission terminée (décision
                        humaine tracée ; livrables et journal conservés)
  --status {done,needs_review,failed}
                        avec --reclassify : nouveau statut
  --reason REASON       avec --reclassify : motif (obligatoire)
  --no-model            avec --verify : contrôles déterministes seulement,
                        sans confrontation phrase / extrait
```

## `fygo ingest`

```text
usage: fygo ingest [-h] [--quality] paths [paths ...]

positional arguments:
  paths

options:
  -h, --help  show this help message and exit
  --quality   PDF : conversion par Docling (titres, tableaux ; plus lent)
```

## `fygo kb`

```text
usage: fygo kb [-h] [--license LICENSE] [--url URL] [--quality] [-k K]
               [--mode {hybrid,lexical,semantic}] [--no-rerank]
               [--model MODEL]
               {create,add,list,docs,search,ask,remove,drop} [name] [args ...]

positional arguments:
  {create,add,list,docs,search,ask,remove,drop}
  name
  args

options:
  -h, --help            show this help message and exit
  --license LICENSE
  --url URL
  --quality
  -k K
  --mode {hybrid,lexical,semantic}
  --no-rerank
  --model MODEL
```

## `fygo skills`

```text
usage: fygo skills [-h] [--role ROLE] [--params PARAMS]
                   {list,show,test,enable,disable,select,run} [name] [text]

positional arguments:
  {list,show,test,enable,disable,select,run}
  name
  text

options:
  -h, --help            show this help message and exit
  --role ROLE
  --params PARAMS
```

## `fygo pipeline`

```text
usage: fygo pipeline [-h] [--file FILE] {list,run,auto} [name] [text]

positional arguments:
  {list,run,auto}
  name
  text

options:
  -h, --help       show this help message and exit
  --file FILE      lire le texte d'entrée dans ce fichier
```

## `fygo mcp-client`

```text
usage: fygo mcp-client [-h] [--role ROLE]
                       {list,discover,pin,call} [server] [tool] [args]

positional arguments:
  {list,discover,pin,call}
  server
  tool
  args

options:
  -h, --help            show this help message and exit
  --role ROLE
```

## `fygo adapters`

```text
usage: fygo adapters [-h] [--base-model BASE_MODEL] [--specialty SPECIALTY]
                     [--dataset DATASET] [--license LICENSE]
                     [--version VERSION] [--gguf GGUF]
                     [--compatibility COMPATIBILITY]
                     {list,show,register,enable,disable} [name] [path]

positional arguments:
  {list,show,register,enable,disable}
  name
  path

options:
  -h, --help            show this help message and exit
  --base-model BASE_MODEL
  --specialty SPECIALTY
  --dataset DATASET
  --license LICENSE
  --version VERSION
  --gguf GGUF
  --compatibility COMPATIBILITY
```

## `fygo panel`

```text
usage: fygo panel [-h] question

positional arguments:
  question

options:
  -h, --help  show this help message and exit
```

## `fygo hybrid-demo`

```text
usage: fygo hybrid-demo [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo creative`

```text
usage: fygo creative [-h] [--out OUT] [--file FILE] [--model MODEL]
                     [--width WIDTH] [--height HEIGHT] [--steps STEPS]
                     [--seed SEED] [--task TASK] [--frames FRAMES]
                     {list,generate} [prompt]

positional arguments:
  {list,generate}
  prompt

options:
  -h, --help       show this help message and exit
  --out OUT
  --file FILE
  --model MODEL
  --width WIDTH
  --height HEIGHT
  --steps STEPS
  --seed SEED
  --task TASK
  --frames FRAMES
```

## `fygo budget`

```text
usage: fygo budget [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo memory`

```text
usage: fygo memory [-h] {add,search} text

positional arguments:
  {add,search}
  text

options:
  -h, --help    show this help message and exit
```

## `fygo discover`

```text
usage: fygo discover [-h] [--models] query

positional arguments:
  query

options:
  -h, --help  show this help message and exit
  --models
```

## `fygo evolve`

```text
usage: fygo evolve [-h] [--hypothesis HYPOTHESIS] [--approve]
                   [--metric METRIC]
                   {propose,develop,sync,measure,promote,rollback,list} [name]

positional arguments:
  {propose,develop,sync,measure,promote,rollback,list}
  name

options:
  -h, --help            show this help message and exit
  --hypothesis HYPOTHESIS
  --approve             accord humain explicite pour la promotion
  --metric METRIC       commande affichant un JSON {"score": n} en dernière
                        ligne
```

## `fygo report`

```text
usage: fygo report [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo doctor`

```text
usage: fygo doctor [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo release-check`

```text
usage: fygo release-check [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo ui`

```text
usage: fygo ui [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo mcp`

```text
usage: fygo mcp [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo watch`

```text
usage: fygo watch [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo backup`

```text
usage: fygo backup [-h]

options:
  -h, --help  show this help message and exit
```
