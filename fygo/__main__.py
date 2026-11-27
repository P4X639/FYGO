"""Ligne de commande : python3 -m fygo <commande>."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

from . import compute, discovery, evals
from .system import System


def out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fygo", description="FYGO OS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="état du système, des modèles et des points d'accès")
    sub.add_parser("version", help="version stable, version en développement, commit (source unique : fygo/__init__.py, ADR-057)")
    p = sub.add_parser("serve-llm", help="lance llama-server (mode routeur) au premier plan")
    p.add_argument("--profile")
    p.add_argument("--print", action="store_true", help="affiche la commande sans la lancer")
    p = sub.add_parser("bench", help="mesure llama-bench d'un modèle du registre")
    p.add_argument("model"); p.add_argument("--ngl", type=int, default=0); p.add_argument("--threads", type=int, default=16)
    p.add_argument("--prompt", type=int, default=512); p.add_argument("--gen", type=int, default=128)
    p = sub.add_parser("autotune", help="mesure CPU / Vulkan / ROCm pour chaque modèle et écrit le plan de calcul")
    p.add_argument("models", nargs="*")
    p = sub.add_parser("eval", help="évalue un modèle sur la suite locale et enregistre ses scores")
    p.add_argument("model"); p.add_argument("--suite", default="core", help="nom d'une suite de evals/ (core, hard, agentic, agentic_long)")
    p.add_argument("--repeat", type=int, default=1, help="agentic : nombre d'essais par tâche")
    p.add_argument("--split", choices=["reglage", "controle"], help="agentic : sous-ensemble (non enregistré)")
    p.add_argument("--only", help="agentic : identifiants séparés par des virgules (non enregistré)")
    p = sub.add_parser("ask", help="question simple, routée automatiquement")
    p.add_argument("question"); p.add_argument("--category", default="reasoning")
    p.add_argument("--prefer", default="quality", choices=["quality", "speed"]); p.add_argument("--check", action="store_true")
    p = sub.add_parser("plan", help="orchestrateur : ressources qui seraient retenues pour une demande, et pourquoi (rien n'est exécuté)")
    p.add_argument("request"); p.add_argument("--confidential", action="store_true", default=None)
    p = sub.add_parser("docspace", help="espace documentaire contrôlé : inventaire d'un dossier autorisé, analyse isolée (bwrap, sans réseau)")
    p.add_argument("folder")
    p.add_argument("--analyze", metavar="SCRIPT", help="code d'analyse APPROUVÉ (fichier) exécuté sur une copie tracée du dossier ; le code du dossier n'est jamais lancé")
    p = sub.add_parser("route", help="routage explicable : quel modèle pour cette demande, et pourquoi (décision seulement, aucun chargement)")
    p.add_argument("request", nargs="?", default="")
    p.add_argument("--profile", help="profil imposé (conversation, raisonnement, programmation, extraction, synthese, agent, embeddings, reranking, creatif)")
    p.add_argument("--model", help="mode manuel : modèle imposé (refusé, sans substitution, s'il n'est pas admissible)")
    p.add_argument("--tokens", type=int, help="taille de l'entrée en jetons (défaut : estimée sur la demande)")
    p.add_argument("--explain", action="store_true", help="explication en texte lisible (profil, capacité, qualité et latence mesurées, chargement, mémoire GPU, file)")
    p.add_argument("--tools", action="store_true", help="avec --explain : la demande transmet des outils (capacité tools exigée)")
    p.add_argument("--advisory-report", action="store_true", help="mode conseil : accord / désaccord entre le choix réel et le conseil, sur le journal")
    p.add_argument("--days", type=float, default=7.0, help="avec --advisory-report : période en jours (défaut 7)")
    p = sub.add_parser("labo", help="laboratoire de modèles : comparaison depuis les mesures enregistrées (lecture seule)")
    p.add_argument("--collecte", action="store_true", help="relit le journal du llama-server et la mémoire estimée par le routeur (aucune génération)")
    p.add_argument("--depuis", default="14 days ago", help="avec --collecte : début de la période du journal")
    p = sub.add_parser("mission", help="exécute une mission multi-agents")
    p.add_argument("goal", nargs="?", default="")
    p.add_argument("--resume", type=int, metavar="ID", help="reprend une mission interrompue ou en échec là où son journal s'arrête")
    p.add_argument("--repo", help="dépôt Git local : la mission travaille sur un clone, les tests décident de la fin, le résultat est un correctif")
    p.add_argument("--tests", help="commande de tests du dépôt (défaut : [missions] test_cmd)")
    p.add_argument("--verify", type=int, metavar="ID", help="contrôle a posteriori les livrables d'une mission (contrôles indépendants, ADR-054)")
    p.add_argument("--reclassify", type=int, metavar="ID", help="change le statut d'une mission terminée (décision humaine tracée ; livrables et journal conservés)")
    p.add_argument("--status", choices=["done", "needs_review", "failed"], help="avec --reclassify : nouveau statut")
    p.add_argument("--reason", default="", help="avec --reclassify : motif (obligatoire)")
    p.add_argument("--no-model", action="store_true", help="avec --verify : contrôles déterministes seulement, sans confrontation phrase / extrait")
    p.add_argument("--confirm", action="store_true", help="avec --resume : rejouer une étape interrompue qui avait déjà agi (écriture, exécution, réseau) — après vérification")
    p.add_argument("--cancel", type=int, metavar="ID", help="annule une mission (en cours : avant l'étape suivante) ; motif par --reason")
    p.add_argument("--history", type=int, metavar="ID", help="historique : états, plan, points de reprise, erreurs, décisions")
    p.add_argument("--interrompues", choices=["a_refaire", "faites", "constat"], default="a_refaire",
                   help="avec --resume --confirm : actions commencées sans résultat (effet inconnu) — « faites » si la vérification "
                        "constate leur effet (jamais réexécutées), « a_refaire » sinon (défaut), « constat » : selon l'empreinte observée du "
                        "fichier écrit (V0.12 ; refus si l'effet n'est pas constatable)")
    p.add_argument("--pause", type=int, metavar="ID", help="suspend une mission entre deux étapes (motif par --reason) ; reprise explicite par --resume ID")
    p.add_argument("--estimate", action="store_true", help="avec un objectif : ressources estimées avant lancement (modèles, outils, durée réelle des missions passées) ; rien n'est lancé")
    p.add_argument("--deliverables", type=int, metavar="ID", help="livrables d'une mission et leur emplacement")
    p.add_argument("--idempotence", action="store_true", help="registre des outils idempotents / non idempotents (contrôle de reprise)")
    p.add_argument("--data", metavar="DOSSIER", help="dossier autorisé de l'espace documentaire copié dans l'espace de travail "
                   "(donnees/, manifeste SHA-256 ; aucun code du dossier exécuté)")
    p.add_argument("--recover", action="store_true", help="V0.23 : reprend les missions orphelines (processus disparu), au plus "
                   "[missions] auto_resume_max fois chacune ; jamais celles dont l'étape interrompue avait agi")
    p.add_argument("--dry-run", action="store_true", help="avec --recover : décisions seulement, rien n'est repris")
    p.add_argument("--active", action="store_true", help="missions non terminées et état réel de leur processus (avant un redémarrage)")
    p.add_argument("--droits", metavar="R1,R2", help="liste blanche des droits accordés à la mission (read, write, exec, net, kb, memory, "
                   "mcp, media) : chaque rôle du plan reçoit au plus l'intersection avec sa configuration (défaut : celle des rôles)")
    p.add_argument("--bases", metavar="B1,B2", help="bases de connaissances accordées à la mission (défaut : celles des rôles ; « - » : aucune)")
    p.add_argument("--valider-plan", action="store_true", help="présente le plan (étapes, outils, droits) AVANT toute action sensible et "
                   "s'arrête jusqu'à son approbation (V0.12 ; défaut : [missions] plan_confirmation)")
    p.add_argument("--lance-par", metavar="ORIGINE", help="origine du lancement (« web:<étiquette> », « chat:<compte> ») : fixe qui voit "
                   "la mission dans la console web (V0.12)")
    p.add_argument("--doublon", action="store_true", help="autorise une mission au même objectif qu'une mission encore active "
                   "(V0.19 ; défaut : refusé)")
    p.add_argument("--adresse", action="append", default=[], metavar="URL", help="adresse https écrite par l'utilisateur du chat "
                   "(V0.23) : échappe aux seuls termes réservés si elle figure aussi dans l'objectif ; l'hôte reste soumis à net_allow_hosts")
    p.add_argument("--approuver-plan", metavar="EMPREINTE", help="avec --resume : approuve le plan présenté (empreinte affichée) et lance la mission")
    p.add_argument("--report", type=int, metavar="ID", help="rapport final avec preuves (étapes, contrôles, affirmations chiffrées, droits, livrables)")
    p = sub.add_parser("ingest", help="ingère des documents (texte, PDF, DOCX, XLSX, PPTX…) dans la mémoire, avec source citée")
    p.add_argument("paths", nargs="+")
    p.add_argument("--quality", action="store_true", help="PDF : conversion par Docling (titres, tableaux ; plus lent)")
    p = sub.add_parser("kb", help="bases de connaissances (RAG) : create, add, list, docs, search, ask, drop ; "
                                  "bilingual stats|clear|purge (cache de la requête bilingue expérimentale)")
    p.add_argument("action", choices=["create", "add", "list", "docs", "search", "ask", "remove", "drop", "bilingual", "import"])
    p.add_argument("name", nargs="?"); p.add_argument("args", nargs="*")
    p.add_argument("--license", default=""); p.add_argument("--url", default=""); p.add_argument("--quality", action="store_true")
    p.add_argument("-k", type=int, default=6); p.add_argument("--mode", choices=["hybrid", "lexical", "semantic"], default="hybrid")
    p.add_argument("--no-rerank", action="store_true"); p.add_argument("--model")
    p.add_argument("--bilingual", choices=["on", "off"], help="requête bilingue expérimentale pour cet appel (défaut : configuration)")
    p.add_argument("--apply", action="store_true", help="import : indexer les fichiers « prêt » de la boîte (sans --apply : analyse seule)")
    p.add_argument("--accept", nargs="*", default=[], choices=["nouvelle version", "quasi-doublon", "suspect", "homonyme"],
                   help="import --apply : accepter aussi ces verdicts (« homonyme » = « nouvelle version »)")
    p.add_argument("--deposer", action="store_true", help="import : déposer les fichiers donnés après BASE dans sa boîte (provenance enregistrée)")
    p.add_argument("--registre", action="store_true", help="import : registre de provenance (dépôts, verdicts, indexation, contrôle qualité)")
    p = sub.add_parser("skills", help="catalogue de skills : list, show, test, enable, disable, select, run")
    p.add_argument("action", choices=["list", "show", "test", "enable", "disable", "select", "run"])
    p.add_argument("name", nargs="?"); p.add_argument("text", nargs="?"); p.add_argument("--role"); p.add_argument("--params", default="{}")
    p = sub.add_parser("pipeline", help="pipelines de pré et post-traitement : list, run NOM TEXTE (ou --file), auto TEXTE")
    p.add_argument("action", choices=["list", "run", "auto"]); p.add_argument("name", nargs="?"); p.add_argument("text", nargs="?")
    p.add_argument("--file", help="lire le texte d'entrée dans ce fichier")
    p = sub.add_parser("mcp-client", help="serveurs MCP externes : list, discover, pin SERVEUR, call SERVEUR OUTIL JSON")
    p.add_argument("action", choices=["list", "discover", "pin", "call"]); p.add_argument("server", nargs="?"); p.add_argument("tool", nargs="?")
    p.add_argument("args", nargs="?", default="{}"); p.add_argument("--role", default="researcher")
    p = sub.add_parser("adapters", help="registre des adaptateurs LoRA : list, show, register, enable, disable")
    p.add_argument("action", choices=["list", "show", "register", "enable", "disable"]); p.add_argument("name", nargs="?"); p.add_argument("path", nargs="?")
    for opt in ("base-model", "specialty", "dataset", "license", "version", "gguf", "compatibility"):
        p.add_argument("--" + opt, default="")
    p = sub.add_parser("panel", help="délibération : deux modèles répondent, se critiquent, un arbitre tranche")
    p.add_argument("question")
    p = sub.add_parser("hybrid-demo", help="SIMULATION : parcourt les cinq modes et les budgets avec un faux fournisseur distant local")
    p = sub.add_parser("creative", help="FYGO Creative (expérimental) : list ; generate \"consigne\" --out DOSSIER ; "
                       "start --project NOM --source IMAGE ; edit \"consigne\" --project NOM --op variant|inpaint|outpaint|upscale ; history --project NOM")
    p.add_argument("action", choices=["list", "generate", "start", "edit", "history"]); p.add_argument("prompt", nargs="?", default="")
    p.add_argument("--project", default=""); p.add_argument("--source", default=""); p.add_argument("--op", default="variant")
    p.add_argument("--parent", default=""); p.add_argument("--strength", type=float, default=None); p.add_argument("--region", default="bas")
    p.add_argument("--frac", type=float, default=0.3); p.add_argument("--mask", default=""); p.add_argument("--direction", default="bas")
    p.add_argument("--pixels", type=int, default=256); p.add_argument("--scale", type=float, default=1.5); p.add_argument("--feather", type=int, default=0)
    p.add_argument("--out", default="var/creative"); p.add_argument("--file", default="image.png"); p.add_argument("--model", default="")
    p.add_argument("--width", type=int, default=0); p.add_argument("--height", type=int, default=0); p.add_argument("--steps", type=int, default=0); p.add_argument("--seed", type=int, default=42)
    p.add_argument("--task", default="txt2img"); p.add_argument("--frames", type=int, default=0)
    p = sub.add_parser("budget", help="état des budgets et du grand livre des appels distants")
    p = sub.add_parser("memory", help="mémoire persistante")
    p.add_argument("action", choices=["add", "search"]); p.add_argument("text")
    p = sub.add_parser("discover", help="veille open source")
    p.add_argument("query"); p.add_argument("--models", action="store_true")
    p = sub.add_parser("evolve", help="expérimentation contrôlée")
    p.add_argument("action", choices=["propose", "develop", "sync", "measure", "promote", "rollback", "list"])
    p.add_argument("name", nargs="?"); p.add_argument("--hypothesis", default="")
    p.add_argument("--approve", action="store_true", help="accord humain explicite pour la promotion")
    p.add_argument("--metric", help="commande affichant un JSON {\"score\": n} en dernière ligne")
    sub.add_parser("report", help="auto-diagnostic à partir du journal : échecs, refus, modèles non évalués")
    sub.add_parser("doctor", help="vérifie l'environnement : moteur, modèles, GPU, isolation, services")
    sub.add_parser("release-check", help="vérifie les critères objectifs de fin de la V0.1 (docs/V0.1.md)")
    sub.add_parser("ui", help="interface de supervision locale")
    p = sub.add_parser("ui-login", help="code de connexion à usage unique pour l'interface web (mode [ui] auth = \"session\")")
    p.add_argument("--role", required=True, help="proprietaire | utilisateur | test")
    p.add_argument("--label", default="", help="nom lisible de la session (journal)")
    p.add_argument("--ttl", type=int, help="durée de la session en secondes (défaut : [ui] session_ttl_s, 8 h)")
    sub.add_parser("ui-sessions", help="sessions web : actives, expirées, révoquées")
    p = sub.add_parser("ui-logout", help="révoque une session web, ou toutes")
    p.add_argument("id", nargs="?", type=int)
    p.add_argument("--compte", metavar="SUB", help="V0.24 : révoque les sessions ouvertes par le pont du chat pour ce compte Open WebUI (identifiant interne)")
    p.add_argument("--all", action="store_true")
    sub.add_parser("mcp", help="serveur MCP sur stdio (mémoire, missions, état, question routée)")
    sub.add_parser("watch", help="veille planifiée : versions des briques suivies, nouveaux dépôts et modèles ; rapport daté")
    sub.add_parser("backup", help="sauvegarde cohérente de la base dans le dossier de sauvegardes")
    p = sub.add_parser("intel", help="Intelligence & Optimization : inventaire, veille, analyse, résumés, exécution quotidienne (var/intel.db)")
    p.add_argument("action", choices=["inventory", "collect", "analyze", "summarize", "base", "run", "status", "bench", "compare", "candidate", "fiches", "observatoire", "sources"])
    p.add_argument("--json", action="store_true", help="fiches : sortie JSON (défaut : texte lisible)")
    p.add_argument("--sections", nargs="*", help="observatoire : github modeles benchmarks tarifs (défaut : toutes)")
    p.add_argument("--resume", action="store_true", help="observatoire : afficher l'état et le résumé sans collecter")
    p.add_argument("--dues", action="store_true", help="observatoire : collecte incrémentale, seulement les sections arrivées à échéance")
    p.add_argument("--controle", action="store_true", help="observatoire : contrôles de cohérence et de provenance, sans collecte")
    p.add_argument("--pistes", action="store_true", help="observatoire : pistes pour la feuille de route FYGO (propositions, sans collecte)")
    p.add_argument("--recommandations", action="store_true", help="observatoire : recommandations priorisées et explicables (V0.17, sans collecte)")
    p.add_argument("--audit", action="store_true", help="observatoire : audit chiffré de la qualité des données (V0.19, lecture seule)")
    p.add_argument("--only", nargs="*", help="collect : préfixes de sources (flux:, releases:, arxiv:, hf:, github:, searxng:)")
    p.add_argument("--phases", nargs="*", help="run : phases à exécuter (inventaire collecte analyse resumes base synthese)")
    p.add_argument("--trigger", default="manuel", help="run : minuterie | manuel | reprise")
    p.add_argument("--limit", type=int, default=25, help="summarize : nombre d'éléments")
    p.add_argument("--model", help="bench / summarize : modèle local")
    p.add_argument("--repeat", type=int, default=3, help="bench : répétitions")
    p.add_argument("--label", default="référence", help="bench : libellé de la mesure")
    p.add_argument("--profile", default="rapide", choices=["rapide", "complet"], help="bench : rapide (≈ 3 min) ou complet (≈ 15 min)")
    p.add_argument("--binary", help="candidate : dossier du llama-server candidat (dans ~/upstream), comparé au binaire de production")
    p.add_argument("--ids", nargs=2, type=int, help="compare : banc de référence puis banc candidat")
    from .dataset import add_parser as data_parser
    data_parser(sub)                                     # assistant d'analyse de données (fygo/dataset.py, EXPÉRIMENTAL)
    from .docreport import add_parser as doc_parser
    doc_parser(sub)                                      # documents produits reproductibles (fygo/docreport.py, EXPÉRIMENTAL)
    from .resources import add_parser as res_parser
    res_parser(sub)                                      # ressources GPU (fygo/resources.py, EXPÉRIMENTAL, lecture seule)
    from .surveillance import add_parser as surv_parser
    surv_parser(sub)                                     # V0.18 : centre de surveillance (fygo/surveillance/, lecture seule de la production)
    a = ap.parse_args(argv)
    if a.cmd == "surveillance":                          # n'ouvre pas System : bases en lecture seule, écrit var/surveillance.db
        from .surveillance import cli as surv_cli
        return surv_cli(a)
    if a.cmd == "resources":                             # ni base ni modèles : lectures de la machine, propositions, simulation
        from .resources import cli as res_cli
        return res_cli(a)
    if a.cmd == "data":                                  # n'ouvre ni la base, ni les modèles : configuration seule
        from .dataset import cli as data_cli
        return data_cli(a)
    if a.cmd == "report-doc":                            # idem : fichiers seulement, ni base ni modèles
        from .docreport import cli as doc_cli
        return doc_cli(a)
    if a.cmd == "version":                               # V0.22 : n'ouvre plus la base (audit « aucune écriture »)
        from .version import info
        v = info()
        print(v["label"])
        for p in v["problems"]:
            print("attention :", p, file=sys.stderr)
        return 0
    s = System()

    if a.cmd == "status":
        out(s.status())
    elif a.cmd == "serve-llm":
        cmd = compute.server_cmd(s.cfg, a.profile)
        if a.print:
            print(" ".join(cmd))
        else:
            s.store.db.close()
            os.execve(cmd[0], cmd, compute.llama_env(s.cfg, Path(cmd[0]).parent))  # remplace ce processus : un seul PID à superviser
    elif a.cmd == "bench":
        m = s.cfg.models()[a.model]
        res = compute.bench(s.cfg, s.cfg.path("models", "~/models") / m.file, ngl=a.ngl, threads=a.threads, prompt=a.prompt, gen=a.gen)
        for r in res:
            s.store.bench_add(a.model, r["backend"], r["test"], r["tps"], "t/s", r)
        out(res)
    elif a.cmd == "autotune":
        plan = compute.autotune(s.cfg, s.store, a.models or None, log=lambda line: print(line, file=sys.stderr))
        out({k: plan[k] for k in ("measured_at", "llama_bin", "skipped_backends", "models")})
    elif a.cmd == "eval":
        if a.suite in ("agentic", "agentic_long"):      # tâches longues : plus d'appels d'outils permis
            out(evals.run_agentic(s.brain, s.store, a.model, suite=evals.DEFAULT_SUITE.parent / f"{a.suite}.json",
                                  max_steps=40 if a.suite == "agentic_long" else 24,
                                  log=lambda line: print(line, file=sys.stderr), repeat=a.repeat,
                                  split=a.split, only=a.only.split(",") if a.only else None))
        else:
            out(evals.run_suite(s.brain, s.store, s.guardian, a.model, evals.DEFAULT_SUITE.parent / f"{a.suite}.json", max_tokens=4096))
    elif a.cmd == "ask":
        r = s.brain.chat(a.category, [{"role": "user", "content": a.question}], prefer=a.prefer)
        print(r["content"])
        print(f"\n[{r['model']} · {r['seconds']:.1f}s · {r['tps'] or 0:.1f} t/s]", file=sys.stderr)
        if a.check:
            v = s.brain.cross_check(a.question, r["content"], a.category, author=r["model"])
            print(f"[validation croisée par {v['judge']} (indépendant: {v['independent']}) : {'OK' if v['ok'] else 'KO'}]", file=sys.stderr)
    elif a.cmd == "plan":
        from .plan import explain
        out(explain(s, a.request, a.confidential, journal=False))   # V0.22 : consultation, rien n'est écrit
    elif a.cmd == "docspace":
        from .docspace import DocSpace
        ds = DocSpace(s)
        from .guardian import Denied
        try:
            out(ds.analyze(a.folder, Path(a.analyze).read_text()) if a.analyze else ds.inventory(a.folder))
        except (Denied, ValueError) as e:
            raise SystemExit(f"fygo docspace : refusé — {e}")
    elif a.cmd == "labo":
        from . import labo
        out(labo.collect(s, a.depuis) if a.collecte else labo.payload(s))
    elif a.cmd == "route":
        if a.advisory_report:
            from .advisory import enabled, report
            out(report(s.store, a.days) | {"mode_conseil_actif": enabled(s.cfg)})
        elif a.explain:
            from .advisory import explain
            print(explain(s, a.request, tools=a.tools))
        else:
            from .route import route
            out(route(s, a.request, profile=a.profile, model=a.model, tokens=a.tokens))
    elif a.cmd == "mission":
        if a.cancel is not None:
            out(s.orchestrator.cancel(a.cancel, a.reason))
            return 0
        if a.active:
            out({"missions_actives": s.orchestrator.active()})
            return 0
        if a.recover:
            out({"reprise_orphelines": s.orchestrator.recover(dry=a.dry_run)})
            return 0
        if a.pause is not None:
            out(s.orchestrator.pause(a.pause, a.reason))
            return 0
        if a.deliverables is not None:
            out(s.orchestrator.deliverables(a.deliverables))
            return 0
        if a.report is not None:
            out(s.orchestrator.report(a.report))
            return 0
        if a.idempotence:
            from .idempotence import table
            out(table())
            return 0
        if a.estimate:
            if not a.goal:
                raise SystemExit("fygo mission --estimate : un objectif est requis")
            from .missionestim import estimate
            out(estimate(s, a.goal))
            return 0
        if a.history is not None:
            out(s.orchestrator.history(a.history))
            return 0
        if a.reclassify is not None:
            out(s.orchestrator.reclassify(a.reclassify, a.status or "", a.reason))
            return 0
        if a.verify is not None:
            from . import checks
            row = s.store.rows("SELECT goal FROM missions WHERE id=?", (a.verify,))
            if not row:
                raise SystemExit(f"mission {a.verify} inconnue")
            r = checks.check(row[0]["goal"], s.cfg.workspace / f"mission-{a.verify}", s.store, brain=None if a.no_model else s.brain, mission_id=a.verify)
            s.store.event("checks", {"ok": r["ok"], "checks": r["checks"], "support": r["support"], "a_posteriori": True}, a.verify, "checker")
            print(checks.summary(r))
            for x in r["support"]:
                print(f"  {x['verdict']:<11} {x['cite']} « {x['sentence'][:90]} » — {x['why']}")
            raise SystemExit(0 if r["ok"] else 1)
        if a.resume is None and not a.goal:
            raise SystemExit("fygo mission : un objectif ou --resume ID est requis")
        prepare = None
        if a.data:
            from .docspace import DocSpace
            ds = DocSpace(s)
            try:
                ds.check_dir(a.data)                          # refus avant toute création de mission (périmètre)
            except Exception as e:
                raise SystemExit(f"fygo mission --data : {e}")
            prepare = lambda ws: ds.stage(a.data, ws)
        if a.resume is not None:
            out(s.orchestrator.resume(a.resume, confirm=a.confirm, interrupted=a.interrompues, approve_plan=a.approuver_plan))
        else:
            try:
                r = s.orchestrator.run(a.goal, repo=a.repo, test_cmd=a.tests, prepare=prepare,
                                       droits=None if a.droits is None else [x for x in a.droits.split(",") if x and x != "-"],
                                       bases=None if a.bases is None else [x for x in a.bases.split(",") if x and x != "-"],
                                       valider_plan=a.valider_plan, lance_par=a.lance_par, autoriser_doublon=a.doublon,
                                       adresses=a.adresse)
            except ValueError as e:                       # V0.19 : doublon refusé (ou dépôt invalide) : message, pas de trace
                raise SystemExit(f"fygo mission : {e}")
            out(r)
    elif a.cmd == "kb":
        kb = s.knowledge
        rr = False if a.no_rerank else None
        bi = {"on": True, "off": False}.get(a.bilingual)
        if a.action == "bilingual":
            from .bilingual import Bilingual
            b = Bilingual(s.cfg, s.store)
            if a.name in (None, "stats"):
                out({"active": bool(s.cfg.get("knowledge.bilingual.enabled", False)), "delai_s": b.timeout,
                     "cache": b.stats(), "journal_7_jours": b.journal()})
            elif a.name == "clear":
                out({"supprimees": b.clear()})
            elif a.name == "purge":
                out({"supprimees": b.purge(), **b.stats()})
            else:
                print("usage : fygo kb bilingual stats|clear|purge"); return 2
        elif a.action == "import":                          # V0.8 : boîte de dépôt var/kb-inbox/BASE, analyse puis indexation approuvée
            from .kbimport import KbImport
            ki = KbImport(s)
            if not a.name:
                out({"en_attente": ki.pending(), "usage": "fygo kb import BASE [--apply [--accept homonyme suspect]]"})
            else:
                if a.deposer:
                    import getpass
                    res = []
                    for f in a.args:
                        try:
                            res.append(ki.deposit(a.name, Path(f).name, Path(f).read_bytes(), f"ligne de commande ({getpass.getuser()})",
                                                  origine=f"ligne de commande : {Path(f).resolve()}"))
                        except (OSError, ValueError) as e:
                            res.append({"fichier": f, "refus": str(e)[:200]})
                    out(res)
                elif a.registre:
                    out(ki.registry(a.name))
                else:
                    out(ki.apply(a.name, accept=tuple(a.accept), license=a.license, url=a.url) if a.apply else ki.scan(a.name))
        elif a.action == "list":
            out(kb.list())
        elif a.action == "create":
            out(kb.create(a.name, " ".join(a.args)))
        elif a.action == "docs":
            out(kb.documents(a.name))
        elif a.action == "drop":
            kb.drop(a.name); print("supprimée")
        elif a.action == "remove":
            out({"removed": sum(kb.remove(a.name, x) for x in a.args)})
        elif a.action == "add":
            res = []
            for path in a.args:
                try:
                    res.append(kb.add(a.name, path, license=a.license, url=a.url, quality=a.quality))
                except Exception as e:                      # un document illisible n'arrête pas le lot
                    res.append({"source": path, "status": "échec", "error": str(e)[:200]})
            out(res)
        elif a.action == "search":
            r = kb.search(" ".join(a.args), a.name if a.name != "all" else None, k=a.k, mode=a.mode, rerank=rr, bilingual=bi)
            out({"timings": r["timings"], **({"bilingual": r["bilingual"]} if "bilingual" in r else {}), "hits": [{"cite": h["cite"], "section": h["section"], "rerank": h.get("rerank"), "found_by": h["found_by"],
                                                    "text": h["text"][:300]} for h in r["hits"]]})
        elif a.action == "ask":
            r = kb.answer(" ".join(a.args), a.name if a.name != "all" else None, k=a.k, mode=a.mode, rerank=rr, model=a.model, bilingual=bi)
            print(r["answer"]); print(); [print(f"[{x['n']}] {x['cite']} {x['url']}") for x in r["sources"]]
            print(f"\n[{r['model']} · {r['timings']}]")
    elif a.cmd == "skills":
        sk = s.skills
        if a.action == "list":
            out(sk.catalog())
        elif a.action == "show":
            x = sk.get(a.name); out(dict(x.public(), enabled=sk.enabled(a.name))); print(x.body)
        elif a.action == "test":
            res = [sk.test(n) for n in ([a.name] if a.name else sk.all())]
            out(res)
            return 0 if all(r["ok"] for r in res) else 1
        elif a.action in ("enable", "disable"):
            sk.set_enabled(a.name, a.action == "enable"); print(f"{a.name} : {'activé' if a.action == 'enable' else 'désactivé'}")
        elif a.action == "select":
            out(sk.select(a.name, role=a.role, k=5))
        elif a.action == "run":
            out(sk.run(a.name, a.text if a.text is not None else sys.stdin.read(), json.loads(a.params)))
    elif a.cmd == "pipeline":
        if a.action == "list":
            out(s.pipelines.catalog())
        else:
            text = Path(a.file).read_text() if a.file else (a.text if a.action == "run" else a.name) or sys.stdin.read()
            r = s.pipelines.run(a.name if a.action == "run" else s.pipelines.auto(text), text)
            print(r["output"]); print()
            out({k: v for k, v in r.items() if k != "output"})
            return 0 if r["ok"] else 1
    elif a.cmd == "mcp-client":
        try:
            if a.action == "discover":
                out(s.mcp.discover(a.server))
            elif a.action == "list":
                out(s.mcp.catalog())
            elif a.action == "pin":
                print(f"{s.mcp.pin(a.server)} outil(s) réapprouvé(s)")
            else:
                print(s.guardian.call(a.role, f"mcp__{a.server}__{a.tool}", json.loads(a.args)))
        finally:
            s.mcp.close()
    elif a.cmd == "adapters":
        ad = s.adapters
        if a.action == "list":
            out(ad.list())
        elif a.action == "show":
            out(ad.get(a.name))
        elif a.action == "register":
            out(ad.register(a.name, a.path, base_model=a.base_model, specialty=a.specialty, dataset=a.dataset, license=a.license,
                            version=a.version or "1", gguf=a.gguf, compatibility=a.compatibility))
        else:
            out(ad.set_enabled(a.name, a.action == "enable"))
    elif a.cmd == "panel":
        r = s.orchestrator.panel(a.question)
        out({k: r[k] for k in ("experts", "model", "agreement", "content", "critiques")})
    elif a.cmd == "hybrid-demo":
        # Démonstration étiquetée : faux fournisseur dans ce processus, plafonds changés en mémoire seulement (fygo.toml intact).
        from . import simprovider
        srv = simprovider.serve()
        s.cfg.raw.setdefault("endpoints", {})["sim-cloud"] = {"base_url": f"http://127.0.0.1:{srv.server_address[1]}/v1", "remote": True, "provider": "simulated"}
        msg = [{"role": "user", "content": "En une phrase : pourquoi borner le budget d'un modèle distant ?"}]
        rows = []
        for mode, budget, kw in (("local-only", 0.0, {"escalate": True}), ("offline", 1.0, {"escalate": True}), ("local-first", 0.0, {"escalate": True}),
                                 ("local-first", 0.01, {}), ("local-first", 0.01, {"escalate": True}), ("hybrid", 0.01, {}),
                                 ("hybrid", 0.01, {"confidential": True}), ("cloud-first", 0.01, {}), ("cloud-first", 0.01, {})):
            s.cfg.raw["brain"] = {"mode": mode, "remote_roles": ["expert"]}
            s.cfg.raw["budget"] = {"daily_eur": budget, "daily_requests": 3}
            r = s.brain.chat("reasoning", msg, actor="expert", max_tokens=300, **kw)
            rows.append({"mode": mode, "budget_jour_eur": budget, **kw, "servi_par": r["model"], "distant_simule": bool(r.get("simulated")),
                         "cout_fictif_eur": round(r.get("cost_eur", 0.0), 6), "debut": r["content"][:70]})
        srv.shutdown()
        out({"SIMULATION": "aucun fournisseur réel, prix fictifs, plafonds de démonstration en mémoire", "appels": rows,
             "grand_livre": s.brain.budget.status()["last"][:9]})
    elif a.cmd == "creative":
        if a.action == "list":
            out(s.creative.catalog())
        elif a.action in ("start", "edit", "history"):
            from .creative_edit import Editor
            ed = Editor(s.creative)
            if a.action == "start":
                out(ed.start(a.project, Path(a.source), actor="propriétaire"))
            elif a.action == "history":
                out(ed.history(a.project))
            else:
                r = ed.edit(a.project, a.op, a.prompt, parent=a.parent, strength=a.strength, seed=a.seed, region=a.region, frac=a.frac,
                            mask_file=Path(a.mask) if a.mask else None, direction=a.direction, pixels=a.pixels, scale=a.scale,
                            steps=a.steps, model=a.model or None, feather=a.feather, actor="propriétaire")
                r.pop("log_tail", None)
                out({**r, "comparaison": str(ed._dir(a.project) / "compare.html")})
        else:
            d = Path(a.out).resolve(); d.mkdir(parents=True, exist_ok=True)
            out(s.creative.generate(a.task, a.prompt, d, name=a.file, frames=a.frames, width=a.width, height=a.height, steps=a.steps, seed=a.seed, model=a.model or None, actor="propriétaire"))
    elif a.cmd == "budget":
        out({"mode": s.brain.mode, **s.brain.budget.status()})
    elif a.cmd == "ingest":
        from . import ingest
        res = []
        for path in a.paths:
            try:
                res.append(ingest.ingest(path, s.cfg, s.store, s.memory, s.guardian, quality=a.quality))
            except ingest.IngestError as e:
                res.append({"source": path, "status": "échec", "error": str(e)})
        out(res)
    elif a.cmd == "memory":
        out({"id": s.memory.add("note", a.text)} if a.action == "add" else s.memory.search(a.text))
    elif a.cmd == "discover":
        out(discovery.discover(a.query, s.store, s.memory, models=a.models))
    elif a.cmd == "evolve":
        ev = s.evolution
        if a.action == "list":
            out(ev.list())
        elif not a.name:
            ap.error("nom d'expérience requis")
        elif a.action == "propose":
            print(ev.propose(a.name, a.hypothesis))
        elif a.action == "develop":
            out(ev.develop(a.name, s.orchestrator, a.hypothesis or None))
        elif a.action == "sync":
            print(ev.sync(a.name))
        elif a.action == "measure":
            out(ev.measure(a.name, a.metric.split() if a.metric else None))
        elif a.action == "promote":
            print(ev.promote(a.name, human_approved=a.approve))
        elif a.action == "rollback":
            print(ev.rollback(a.name))
    elif a.cmd == "report":
        from .insight import report
        out(report(s.store))
    elif a.cmd == "doctor":
        from .doctor import run
        return run(s)
    elif a.cmd == "release-check":
        from .release import run
        return run(s)
    elif a.cmd == "mcp":
        from .mcp import Server
        Server(s).serve()
    elif a.cmd in ("ui-login", "ui-sessions", "ui-logout"):
        from .webauth import WebAuth
        port = int(s.cfg.get("ui.port", 8090))
        wa = WebAuth(s.cfg, s.store, port)
        if a.cmd == "ui-login":
            if wa.mode != "session":
                raise SystemExit("[ui] auth = \"off\" : l'identité par session n'est pas activée (docs/SECURITE-WEB.md)")
            code = wa.new_code(a.role, a.label, a.ttl)
            # le code est dans le fragment (#) : jamais envoyé au serveur dans l'URL ni écrit dans un journal
            print(f"Lien valable 2 minutes, une seule fois : http://127.0.0.1:{port}/connexion#code={code}")
        elif a.cmd == "ui-sessions":
            for r in wa.sessions():
                print(f"{r['id']:>4}  {r['etat']:<10} {r['role']:<13} {r['label'][:30]:<30} créée {r['creee']}  expire {r['expire']}")
        else:
            if getattr(a, "compte", None):
                print(f"{wa.revoke_account(a.compte)} session(s) du compte révoquée(s)")
                return 0
            if a.id is None and not a.all:
                raise SystemExit("préciser un numéro de session, --compte SUB ou --all")
            print(f"{wa.revoke(None if a.all else a.id)} session(s) révoquée(s)")
    elif a.cmd == "ui":
        from .web import make_server
        srv = make_server(s)
        print(f"FYGO OS — supervision sur http://{srv.server_address[0]}:{srv.server_address[1]}")
        srv.serve_forever()
    elif a.cmd == "intel" and a.action == "fiches":            # centre d'innovations : lecture seule de var/intel.db
        from .intel.fiches import fiches, texte
        res = fiches(s.cfg.data_dir / "intel.db")
        out(res) if a.json else print(texte(res))
    elif a.cmd == "intel" and a.action == "observatoire":      # V0.13 : collecte déterministe, sans LLM ni GPU
        from .intel.db import IntelDB
        from .intel.observatoire import Observatoire
        o = Observatoire(IntelDB.for_config(s.cfg))
        if a.controle:
            out(o.controle())
        elif a.audit:                                           # V0.19 : mesure de qualité, sans collecte ni écriture
            from .intel.obs_audit import audit_db, derives
            with o.db._lock:
                res = audit_db(o.db.db, o.clock())
            out(dict(res, derives=derives(o)))
        elif a.pistes:
            out(o.pistes())
        elif a.recommandations:
            out(o.recommendations())
        elif a.resume:
            out(o.summary())
        else:
            secs = o.due_sections() if a.dues else a.sections
            res = o.collect(secs) if secs != [] else {"etat": "rien à collecter : aucune section arrivée à échéance"}
            out(res)
            if res.get("etat") == "échec":                    # V0.17 : aucune section aboutie → systemd marque l'échec
                sys.exit(1)
    elif a.cmd == "intel" and a.action == "sources":           # V0.14 : audit des sources en échec, lecture seule
        from .intel.audit import audit
        from .intel.db import IntelDB
        out(audit(IntelDB.for_config(s.cfg)))
    elif a.cmd == "intel":
        from .intel.core import PHASES, Intel
        it = Intel(s)
        if a.action == "inventory":
            r = it.inventory()
            out({"sha": r["sha"], "premier": r["premier"], "changements": r["changements"][:50]})
        elif a.action == "collect":
            out(it.collect(a.only, progress=lambda n, st: print(f"  {n} — {st['nouveaux']} nouveaux", file=sys.stderr)))
        elif a.action == "analyze":
            out(it.analyze())
        elif a.action == "summarize":
            out(it.summarize(a.limit, a.model))
        elif a.action == "base":
            out(it.base())
        elif a.action == "run":
            out(it.run(tuple(a.phases or PHASES), a.trigger, log=lambda m: print(m, file=sys.stderr)))
        elif a.action == "bench":
            from .intel.bench import run_bench
            out(run_bench(it, model=a.model, repeat=a.repeat, label=a.label, profile=a.profile))
        elif a.action == "candidate":
            from .intel.candidate import protocol
            out(protocol(it, a.binary, model=a.model or "gpt-oss-20b", profile=a.profile, repeat=a.repeat,
                         log=lambda m: print(m, file=sys.stderr)))
        elif a.action == "compare":
            from .intel.bench import compare
            out(compare(it, *a.ids))
        else:
            out({"dernieres_executions": it.db.rows("SELECT id, day, status, trigger, phases, errors FROM runs ORDER BY id DESC LIMIT 5"),
                 "elements": it.db.rows("SELECT kind, COUNT(*) AS n FROM items GROUP BY kind"),
                 "recommandations": it.db.rows("SELECT status, COUNT(*) AS n FROM recos GROUP BY status"), "occupation": it.busy()})
    elif a.cmd == "watch":
        out(discovery.watch(s.cfg, s.store, s.memory))
    elif a.cmd == "backup":
        dest_dir = s.cfg.path("backups", "~/backups")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"fygo-{time.strftime('%Y%m%d-%H%M%S')}.db"
        with sqlite3.connect(dest) as dst:
            s.store.db.backup(dst)
        shutil.copy2(s.cfg.file, dest.with_suffix(".toml"))
        keep = int(s.cfg.get("backup.keep", 14))          # rotation : les `keep` sauvegardes les plus récentes
        for old in sorted(dest_dir.glob("fygo-*.db"))[:-keep] if keep > 0 else []:
            old.unlink()
            old.with_suffix(".toml").unlink(missing_ok=True)
        print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
