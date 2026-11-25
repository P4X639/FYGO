# Référence des commandes `fygo`

Générée par `python3 -I scripts/cli-reference.py` à partir de l'aide réelle de chaque commande ; ne pas modifier à la main.
Toutes les commandes se lancent depuis le dossier du projet : `python3 -m fygo COMMANDE …`. Procédures pas à pas :
docs/ADMINISTRATION.md.

## Vue d'ensemble

```text
usage: fygo [-h]
            {status,version,serve-llm,bench,autotune,eval,ask,plan,docspace,route,labo,mission,ingest,kb,skills,pipeline,mcp-client,adapters,panel,hybrid-demo,creative,budget,memory,discover,evolve,report,doctor,release-check,ui,ui-login,ui-sessions,ui-logout,mcp,watch,backup,intel,data,report-doc,resources,surveillance} ...

FYGO OS

positional arguments:
  {status,version,serve-llm,bench,autotune,eval,ask,plan,docspace,route,labo,mission,ingest,kb,skills,pipeline,mcp-client,adapters,panel,hybrid-demo,creative,budget,memory,discover,evolve,report,doctor,release-check,ui,ui-login,ui-sessions,ui-logout,mcp,watch,backup,intel,data,report-doc,resources,surveillance}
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
    docspace            espace documentaire contrôlé : inventaire d'un dossier
                        autorisé, analyse isolée (bwrap, sans réseau)
    route               routage explicable : quel modèle pour cette demande,
                        et pourquoi (décision seulement, aucun chargement)
    labo                laboratoire de modèles : comparaison depuis les
                        mesures enregistrées (lecture seule)
    mission             exécute une mission multi-agents
    ingest              ingère des documents (texte, PDF, DOCX, XLSX, PPTX…)
                        dans la mémoire, avec source citée
    kb                  bases de connaissances (RAG) : create, add, list,
                        docs, search, ask, drop ; bilingual stats|clear|purge
                        (cache de la requête bilingue expérimentale)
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
    creative            FYGO Creative (expérimental) : list ; generate
                        "consigne" --out DOSSIER ; start --project NOM
                        --source IMAGE ; edit "consigne" --project NOM --op
                        variant|inpaint|outpaint|upscale ; history --project
                        NOM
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
    ui-login            code de connexion à usage unique pour l'interface web
                        (mode [ui] auth = "session")
    ui-sessions         sessions web : actives, expirées, révoquées
    ui-logout           révoque une session web, ou toutes
    mcp                 serveur MCP sur stdio (mémoire, missions, état,
                        question routée)
    watch               veille planifiée : versions des briques suivies,
                        nouveaux dépôts et modèles ; rapport daté
    backup              sauvegarde cohérente de la base dans le dossier de
                        sauvegardes
    intel               Intelligence & Optimization : inventaire, veille,
                        analyse, résumés, exécution quotidienne (var/intel.db)
    data                assistant d'analyse de données (EXPÉRIMENTAL) :
                        profile, groupby, rows, pivot, chart, report, verify —
                        CSV / JSON / JSON Lines / XLSX sous les racines
                        autorisées, résultats vérifiables
    report-doc          documents produits (EXPÉRIMENTAL) : rapport structuré
                        reproductible en formats ouverts (Markdown + SVG, HTML
                        autonome, ODT, CSV, JSON) à partir de résultats FYGO
    resources           ressources GPU (EXPÉRIMENTAL, lecture seule) : etat ;
                        prevoir OP ; proposer OP ; simuler
    surveillance        centre de surveillance : collecte (un passage), etat,
                        incidents, integrite DOSSIER, notifier --essai, purge
                        — sans LLM, lecture seule de la production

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

## `fygo docspace`

```text
usage: fygo docspace [-h] [--analyze SCRIPT] folder

positional arguments:
  folder

options:
  -h, --help        show this help message and exit
  --analyze SCRIPT  code d'analyse APPROUVÉ (fichier) exécuté sur une copie
                    tracée du dossier ; le code du dossier n'est jamais lancé
```

## `fygo route`

```text
usage: fygo route [-h] [--profile PROFILE] [--model MODEL] [--tokens TOKENS]
                  [--explain] [--tools] [--advisory-report] [--days DAYS]
                  [request]

positional arguments:
  request

options:
  -h, --help         show this help message and exit
  --profile PROFILE  profil imposé (conversation, raisonnement, programmation,
                     extraction, synthese, agent, embeddings, reranking,
                     creatif)
  --model MODEL      mode manuel : modèle imposé (refusé, sans substitution,
                     s'il n'est pas admissible)
  --tokens TOKENS    taille de l'entrée en jetons (défaut : estimée sur la
                     demande)
  --explain          explication en texte lisible (profil, capacité, qualité
                     et latence mesurées, chargement, mémoire GPU, file)
  --tools            avec --explain : la demande transmet des outils (capacité
                     tools exigée)
  --advisory-report  mode conseil : accord / désaccord entre le choix réel et
                     le conseil, sur le journal
  --days DAYS        avec --advisory-report : période en jours (défaut 7)
```

## `fygo labo`

```text
usage: fygo labo [-h] [--collecte] [--depuis DEPUIS]

options:
  -h, --help       show this help message and exit
  --collecte       relit le journal du llama-server et la mémoire estimée par
                   le routeur (aucune génération)
  --depuis DEPUIS  avec --collecte : début de la période du journal
```

## `fygo mission`

```text
usage: fygo mission [-h] [--resume ID] [--repo REPO] [--tests TESTS]
                    [--verify ID] [--reclassify ID]
                    [--status {done,needs_review,failed}] [--reason REASON]
                    [--no-model] [--confirm] [--cancel ID] [--history ID]
                    [--interrompues {a_refaire,faites,constat}] [--pause ID]
                    [--estimate] [--deliverables ID] [--idempotence]
                    [--data DOSSIER] [--active] [--droits R1,R2]
                    [--bases B1,B2] [--valider-plan] [--lance-par ORIGINE]
                    [--doublon] [--approuver-plan EMPREINTE] [--report ID]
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
  --confirm             avec --resume : rejouer une étape interrompue qui
                        avait déjà agi (écriture, exécution, réseau) — après
                        vérification
  --cancel ID           annule une mission (en cours : avant l'étape suivante)
                        ; motif par --reason
  --history ID          historique : états, plan, points de reprise, erreurs,
                        décisions
  --interrompues {a_refaire,faites,constat}
                        avec --resume --confirm : actions commencées sans
                        résultat (effet inconnu) — « faites » si la
                        vérification constate leur effet (jamais réexécutées),
                        « a_refaire » sinon (défaut), « constat » : selon
                        l'empreinte observée du fichier écrit (V0.12 ; refus
                        si l'effet n'est pas constatable)
  --pause ID            suspend une mission entre deux étapes (motif par
                        --reason) ; reprise explicite par --resume ID
  --estimate            avec un objectif : ressources estimées avant lancement
                        (modèles, outils, durée réelle des missions passées) ;
                        rien n'est lancé
  --deliverables ID     livrables d'une mission et leur emplacement
  --idempotence         registre des outils idempotents / non idempotents
                        (contrôle de reprise)
  --data DOSSIER        dossier autorisé de l'espace documentaire copié dans
                        l'espace de travail (donnees/, manifeste SHA-256 ;
                        aucun code du dossier exécuté)
  --active              missions non terminées et état réel de leur processus
                        (avant un redémarrage)
  --droits R1,R2        liste blanche des droits accordés à la mission (read,
                        write, exec, net, kb, memory, mcp, media) : chaque
                        rôle du plan reçoit au plus l'intersection avec sa
                        configuration (défaut : celle des rôles)
  --bases B1,B2         bases de connaissances accordées à la mission (défaut
                        : celles des rôles ; « - » : aucune)
  --valider-plan        présente le plan (étapes, outils, droits) AVANT toute
                        action sensible et s'arrête jusqu'à son approbation
                        (V0.12 ; défaut : [missions] plan_confirmation)
  --lance-par ORIGINE   origine du lancement (« web:<étiquette> », «
                        chat:<compte> ») : fixe qui voit la mission dans la
                        console web (V0.12)
  --doublon             autorise une mission au même objectif qu'une mission
                        encore active (V0.19 ; défaut : refusé)
  --approuver-plan EMPREINTE
                        avec --resume : approuve le plan présenté (empreinte
                        affichée) et lance la mission
  --report ID           rapport final avec preuves (étapes, contrôles,
                        affirmations chiffrées, droits, livrables)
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
               [--model MODEL] [--bilingual {on,off}] [--apply]
               [--accept [{nouvelle version,quasi-doublon,suspect,homonyme} ...]]
               [--deposer] [--registre]
               {create,add,list,docs,search,ask,remove,drop,bilingual,import}
               [name] [args ...]

positional arguments:
  {create,add,list,docs,search,ask,remove,drop,bilingual,import}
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
  --bilingual {on,off}  requête bilingue expérimentale pour cet appel (défaut
                        : configuration)
  --apply               import : indexer les fichiers « prêt » de la boîte
                        (sans --apply : analyse seule)
  --accept [{nouvelle version,quasi-doublon,suspect,homonyme} ...]
                        import --apply : accepter aussi ces verdicts («
                        homonyme » = « nouvelle version »)
  --deposer             import : déposer les fichiers donnés après BASE dans
                        sa boîte (provenance enregistrée)
  --registre            import : registre de provenance (dépôts, verdicts,
                        indexation, contrôle qualité)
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
usage: fygo creative [-h] [--project PROJECT] [--source SOURCE] [--op OP]
                     [--parent PARENT] [--strength STRENGTH] [--region REGION]
                     [--frac FRAC] [--mask MASK] [--direction DIRECTION]
                     [--pixels PIXELS] [--scale SCALE] [--feather FEATHER]
                     [--out OUT] [--file FILE] [--model MODEL] [--width WIDTH]
                     [--height HEIGHT] [--steps STEPS] [--seed SEED]
                     [--task TASK] [--frames FRAMES]
                     {list,generate,start,edit,history} [prompt]

positional arguments:
  {list,generate,start,edit,history}
  prompt

options:
  -h, --help            show this help message and exit
  --project PROJECT
  --source SOURCE
  --op OP
  --parent PARENT
  --strength STRENGTH
  --region REGION
  --frac FRAC
  --mask MASK
  --direction DIRECTION
  --pixels PIXELS
  --scale SCALE
  --feather FEATHER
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

## `fygo ui-login`

```text
usage: fygo ui-login [-h] --role ROLE [--label LABEL] [--ttl TTL]

options:
  -h, --help     show this help message and exit
  --role ROLE    proprietaire | utilisateur | test
  --label LABEL  nom lisible de la session (journal)
  --ttl TTL      durée de la session en secondes (défaut : [ui] session_ttl_s,
                 8 h)
```

## `fygo ui-sessions`

```text
usage: fygo ui-sessions [-h]

options:
  -h, --help  show this help message and exit
```

## `fygo ui-logout`

```text
usage: fygo ui-logout [-h] [--all] [id]

positional arguments:
  id

options:
  -h, --help  show this help message and exit
  --all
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

## `fygo intel`

```text
usage: fygo intel [-h] [--json] [--sections [SECTIONS ...]] [--resume]
                  [--dues] [--controle] [--pistes] [--recommandations]
                  [--audit] [--only [ONLY ...]] [--phases [PHASES ...]]
                  [--trigger TRIGGER] [--limit LIMIT] [--model MODEL]
                  [--repeat REPEAT] [--label LABEL]
                  [--profile {rapide,complet}] [--binary BINARY]
                  [--ids IDS IDS]
                  {inventory,collect,analyze,summarize,base,run,status,bench,compare,candidate,fiches,observatoire,sources}

positional arguments:
  {inventory,collect,analyze,summarize,base,run,status,bench,compare,candidate,fiches,observatoire,sources}

options:
  -h, --help            show this help message and exit
  --json                fiches : sortie JSON (défaut : texte lisible)
  --sections [SECTIONS ...]
                        observatoire : github modeles benchmarks tarifs
                        (défaut : toutes)
  --resume              observatoire : afficher l'état et le résumé sans
                        collecter
  --dues                observatoire : collecte incrémentale, seulement les
                        sections arrivées à échéance
  --controle            observatoire : contrôles de cohérence et de
                        provenance, sans collecte
  --pistes              observatoire : pistes pour la feuille de route FYGO
                        (propositions, sans collecte)
  --recommandations     observatoire : recommandations priorisées et
                        explicables (V0.17, sans collecte)
  --audit               observatoire : audit chiffré de la qualité des données
                        (V0.19, lecture seule)
  --only [ONLY ...]     collect : préfixes de sources (flux:, releases:,
                        arxiv:, hf:, github:, searxng:)
  --phases [PHASES ...]
                        run : phases à exécuter (inventaire collecte analyse
                        resumes base synthese)
  --trigger TRIGGER     run : minuterie | manuel | reprise
  --limit LIMIT         summarize : nombre d'éléments
  --model MODEL         bench / summarize : modèle local
  --repeat REPEAT       bench : répétitions
  --label LABEL         bench : libellé de la mesure
  --profile {rapide,complet}
                        bench : rapide (≈ 3 min) ou complet (≈ 15 min)
  --binary BINARY       candidate : dossier du llama-server candidat (dans
                        ~/upstream), comparé au binaire de production
  --ids IDS IDS         compare : banc de référence puis banc candidat
```

## `fygo data`

```text
usage: fygo data [-h] [--feuille FEUILLE] [--filtre FILTRE]
                 [--manquants MANQUANTS] [--by BY] [--agg AGG] [--tri TRI]
                 [--top TOP] [--colonne COLONNE] [--lignes LIGNES]
                 [--colonnes COLONNES]
                 [--genre {histogramme,barres,courbe,nuage}] [--x X] [--y Y]
                 [--classes CLASSES] [--format {json,md,csv,csv-fr,html}]
                 [--normaliser] [--brut] [--calcul CALCUL] [--dedoublonner]
                 [--seuil-z SEUIL_Z] [--mesure MESURE] [--dimension DIMENSION]
                 [--periode PERIODE] [--out OUT]
                 {profile,groupby,rows,pivot,chart,report,verify,anomalies,analyse}
                 fichier

positional arguments:
  {profile,groupby,rows,pivot,chart,report,verify,anomalies,analyse}
  fichier               fichier de données (verify : rapport.json ou résultat
                        JSON)

options:
  -h, --help            show this help message and exit
  --feuille FEUILLE     XLSX : nom de la feuille (défaut : la première)
  --filtre FILTRE       « colonne opérateur valeur » (répétable, ET logique) ;
                        opérateurs : = != < <= > >= contient commence_par vide
                        non_vide
  --manquants MANQUANTS
                        marqueurs de valeur manquante séparés par des
                        virgules, casse ignorée (défaut : NA,N/A,null,- ou
                        [data] manquants ; "" = seulement les cellules vides)
  --by BY               groupby / report : colonne de regroupement (répétable
                        ; aucune = global)
  --agg AGG             fonction:COLONNE — somme, moyenne, compte, min, max,
                        mediane, ecart_type, variance, distincts (répétable)
  --tri TRI             groupby / rows : COLONNE ou COLONNE:desc (répétable,
                        clés successives)
  --top TOP             groupby / rows / chart barres : N premières lignes
                        après tri
  --colonne COLONNE     rows : colonne à rendre (répétable ; défaut : toutes)
  --lignes LIGNES       pivot : colonne dont les valeurs forment les lignes
  --colonnes COLONNES   pivot : colonne dont les valeurs forment les colonnes
  --genre {histogramme,barres,courbe,nuage}
                        chart : type de graphique
  --x X                 chart : colonne en abscisse (catégorie, nombre ou
                        date)
  --y Y                 chart : colonne en ordonnée (courbe, nuage)
  --classes CLASSES     chart histogramme : nombre de classes (défaut 10)
  --format {json,md,csv,csv-fr,html}
                        format de sortie (défaut json ; csv-fr : « ; » et
                        virgule décimale pour un tableur français)
  --normaliser          nombres « 1 234,50 € », unités et dates JJ/MM/AAAA
                        reconnus (V0.11 ; toujours actif pour analyse, sauf
                        --brut)
  --brut                analyse : sans normalisation française (comportement
                        V0.10)
  --calcul CALCUL       colonne calculée « nom = expression » (répétable ; + -
                        * / parenthèses, mois() annee() trimestre() jour()
                        defaut() arrondi() abs() ; aucun eval)
  --dedoublonner        retirer les lignes exactement identiques (première
                        gardée)
  --seuil-z SEUIL_Z     anomalies : seuil du z-score (défaut 3)
  --mesure MESURE       analyse : « nom = expression » ou colonne numérique
                        existante (ex. « ca = quantite * prix * (1 - remise)
                        »)
  --dimension DIMENSION
                        analyse : colonne de regroupement (répétable)
  --periode PERIODE     analyse : colonne de date pour l'évolution mensuelle
  --out OUT             report : dossier de sortie ; chart : fichier SVG (le
                        résultat JSON est écrit à côté)
```

## `fygo report-doc`

```text
usage: fygo report-doc [-h] [--out OUT] [--date DATE] [--formats FORMATS]
                       [--rebuild]
                       {build,verify} chemin

positional arguments:
  {build,verify}
  chemin             build : spécification JSON ; verify : dossier produit

options:
  -h, --help         show this help message and exit
  --out OUT          build : dossier de sortie
  --date DATE        horodatage déclaré (AAAA-MM-JJ[THH:MM:SS]) ; sinon
                     SOURCE_DATE_EPOCH, sinon l'horloge
  --formats FORMATS  parmi md,html,odt (CSV, JSON et SVG toujours produits)
  --rebuild          verify : régénère et compare octet par octet
```

## `fygo resources`

```text
usage: fygo resources [-h] [--depuis DEPUIS] [--images IMAGES] [--json]
                      {etat,prevoir,proposer,simuler} [operation]

positional arguments:
  {etat,prevoir,proposer,simuler}
  operation             llm:MODELE, rag[:MODELE], image[:MODELE], video,
                        donnees

options:
  -h, --help            show this help message and exit
  --depuis DEPUIS       simuler : rejoue aussi le journal réel de fygo-llm
                        depuis cette date (« 2026-11-13 »)
  --images IMAGES       simuler : générations d'image ajoutées à la trace du
                        journal (graine fixe)
  --json                sortie JSON
```

## `fygo surveillance`

```text
usage: fygo surveillance [-h] [--base BASE] [--essai]
                         {collecte,etat,incidents,integrite,notifier,purge}
                         [dossier]

positional arguments:
  {collecte,etat,incidents,integrite,notifier,purge}
  dossier               integrite : dossier ~/backups/fygo-full-… à vérifier

options:
  -h, --help            show this help message and exit
  --base BASE           chemin de surveillance.db (défaut :
                        var/surveillance.db)
  --essai               notifier : affiche le message sans rien envoyer
```
