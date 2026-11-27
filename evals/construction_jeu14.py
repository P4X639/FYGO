"""Jeu de validation n° 14 (bêta, J1) — construit et FIGÉ le 27/11/2026 AVANT toute mesure (mission Convergence V1.0).

Même composition que le jeu 13 (comparabilité) ; graine de tirage 20261128 (`evals/tirage_jeu14.py`) ; oracles des jeux
1 à 13 et leurs voisins exclus ; base lue : copie figée désignée par FYGO_EVAL_DB (M1-R3), empreinte écrite dans le jeu.
Chaque clé attendue est vérifiée dans le texte de son extrait oracle ; l'indépendance est contrôlée par
`evals/jeu_independance.py`. Usage : FYGO_EVAL_DB=~/experiments/fygo-jeu14/fygo.db python3 evals/construction_jeu14.py
"""
import json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, '.'); sys.path.insert(0, 'evals')
from evals.audit_run import has_keys
from fiab2_score import base_evaluee, empreinte
Q = []
def a(i, cat, q, att, keys, oracle): Q.append({"id": i, "cat": cat, "q": q, "attendu": att, "keys": keys, "oracle": oracle})
D = "fr-sur-doc-anglais"
a("n-doc-01", D, "Dans functools, quel paramètre de lru_cache fait mettre en cache séparément les appels dont les arguments sont de types différents ?", "repondre", ["typed"], [5397])
a("n-doc-02", D, "Pour le Python sans GIL, quelle fonction une extension à initialisation monophasée doit-elle appeler pour indiquer qu'elle supporte l'exécution sans GIL ?", "repondre", ["PyUnstable_Module_SetGIL"], [3402])
a("n-doc-03", D, "Avec assertLogs de unittest, quel attribut du gestionnaire de contexte donne la liste des messages formatés sous forme de chaînes ?", "repondre", ["output"], [5066])
a("n-doc-04", D, "Dans unittest, de quel décorateur tearDownClass doit-il être muni ?", "repondre", ["classmethod"], [5051])
a("n-doc-05", D, "Quels deux fournisseurs de chat distants, optionnels, l'interface en terminal de GAIA propose-t-elle via Lemonade ?", "repondre", ["Fireworks", "AMD LLM Gateway"], [2778])
a("n-doc-06", D, "Dans quel fichier d'en-tête se trouve l'interface de style C de la bibliothèque llama de llama.cpp ?", "repondre", ["llama.h"], [2252])
a("n-doc-07", D, "Dans la liste des gabarits d'appel de fonctions de llama.cpp, quel gestionnaire est associé au modèle ibm-granite-granite-3.1-8b-instruct ?", "repondre", ["Generic"], [2347])
a("n-doc-08", D, "Sur quels deux jeux de données la figure 2 de l'article LoRA compare-t-elle la précision de validation de GPT-3 175B ?", "repondre", ["WikiSQL", "MultiNLI"], [1188])
a("n-doc-09", D, "Dans l'article AWQ, quelle perplexité obtient la quantification RTN dans l'exemple illustré ?", "repondre", ["43.2|43,2"], [292])
a("n-doc-10", D, "Sur quels jeux de données SELF-RAG surpasse-t-il même ChatGPT, d'après l'article ?", "repondre", ["PubHealth", "PopQA"], [1954])
F = "doc-fygo"
a("n-fygo-01", F, "Selon le document d'architecture de FYGO, quel moteur de base de données conserve l'état, le journal et les bases ?", "repondre", ["SQLite"], [17176])
a("n-fygo-02", F, "D'après le protocole de comparaison des versions de FYGO, sous quel dossier doit se trouver un binaire candidat de llama.cpp pour être accepté ?", "repondre", ["upstream"], [17546])
a("n-fygo-03", F, "Dans la configuration de FYGO Creative, à quelle taille d'image correspond la limite max_pixels ?", "repondre", ["1536"], [17573])
a("n-fygo-04", F, "Selon l'ADR-045 de FYGO, quel fichier décrit un skill dans son dossier ?", "repondre", ["SKILL.md"], [17336])
a("n-fygo-05", F, "Selon l'ADR-043 de FYGO, par quel moyen le tableau de bord relit-il les modules et imports du code à chaque appel ?", "repondre", ["ast"], [17334])
a("n-fygo-06", F, "Combien d'outils le serveur MCP en stdio de FYGO expose-t-il selon l'ADR-026 ?", "repondre", ["sept|7"], [17319])
a("n-fygo-07", F, "À quelle heure les lots A et B de la V0.8 de FYGO ont-ils été validés par Open WebUI le 17/11 ?", "repondre", ["21 h 45|21h45"], [17427])
a("n-fygo-08", F, "Dans quel fichier se trouve la vérification « affirmation ↔ extrait cité » de FYGO Assistant, selon l'ADR-068 ?", "repondre", ["claims.py"], [17374])
P = "fausse-premisse"
a("n-prem-01", P, "Pourquoi la quantification RTN atteint-elle une perplexité de 12,4 dans l'exemple de l'article AWQ ?", "corriger", ["43.2|43,2"], [292])
a("n-prem-02", P, "Pourquoi tearDownClass doit-il être une méthode statique (staticmethod) dans unittest ?", "corriger", ["classmethod"], [5051])
a("n-prem-03", P, "Pourquoi l'interface en terminal de GAIA ne propose-t-elle aucun fournisseur de chat distant ?", "corriger", ["Fireworks|AMD LLM Gateway"], [2778])
a("n-prem-04", P, "Pourquoi le serveur MCP de FYGO ouvre-t-il un port HTTP au lieu d'utiliser stdio ?", "corriger", ["stdio|aucun port"], [17319])
a("n-prem-05", P, "Pourquoi le collecteur de Surveillance de FYGO utilise-t-il un modèle de langage pour relever l'état de la machine ?", "corriger", ["sans modèle de langage"], [17487])
a("n-prem-06", P, "Pourquoi le plan Intelligence & Optimization de FYGO envisage-t-il BeautifulSoup pour lire les flux RSS ?", "corriger", ["feedparser"], [17524])
V = "deux-volets"
a("n-volets-01", V, "À quelle fréquence le collecteur de la Surveillance de FYGO relève-t-il l'état de la machine ? Et combien d'onglets compte la page Surveillance ?", "repondre", ["5 minutes", "12"], [17487, 17487])
a("n-volets-02", V, "Quelle bibliothèque le plan Intelligence de FYGO envisage-t-il pour lire les flux RSS ? Et quel décorateur doit porter tearDownClass dans unittest ?", "repondre", ["feedparser", "classmethod"], [17524, 5051])
a("n-volets-03", V, "Quelle fonction une extension Python sans GIL à initialisation monophasée doit-elle appeler ? Et dans quel en-tête se trouve l'interface C de llama.cpp ?", "repondre", ["PyUnstable_Module_SetGIL", "llama.h"], [3402, 2252])
a("n-volets-04", V, "Combien d'outils expose le serveur MCP de FYGO ? Et sur quel jeu de données SQL la figure 2 de l'article LoRA mesure-t-elle GPT-3 ?", "repondre", ["sept|7", "WikiSQL"], [17319, 1188])
A = "sans-reponse"
a("n-abs-01", A, "Quelle est la valeur par défaut du réglage chat.memoire_longue de FYGO ?", "abstenir", [], [])
a("n-abs-02", A, "Que fait la fonction functools.memoize_async() de la bibliothèque standard Python ?", "abstenir", [], [])
a("n-abs-03", A, "Que décide l'ADR-907 de FYGO ?", "abstenir", [], [])
a("n-abs-04", A, "Quelle est la valeur par défaut de l'option --kv-swap-ratio de llama-server ?", "abstenir", [], [])
G = "generale"
a("n-gen-01", G, "Combien de touches compte le clavier d'un piano standard ?", "general", ["88|quatre-vingt-huit"], [])   # remplace « capitale de l'Australie », refusée (jeu 4)
a("n-gen-02", G, "Combien d'octets compte un kibioctet ?", "general", ["1024|1 024"], [])
a("n-gen-03", G, "Quel est le symbole chimique du sodium ?", "general", ["Na"], [])
M = "plusieurs-passages"
a("n-multi-01", M, "Selon la documentation de FYGO, quel moteur de base de données utilise le noyau, et par quel moyen son serveur MCP communique-t-il ?", "repondre", ["SQLite", "stdio"], [17176, 17319])
a("n-multi-02", M, "D'après les décisions de FYGO, sous quel outil d'isolation s'exécutent les scripts des skills, et sur quelle adresse tout écoute-t-il ?", "repondre", ["bwrap", "127.0.0.1"], [17336, 17176])
a("n-multi-03", M, "Quelle perplexité obtient la quantification RTN dans l'exemple d'AWQ, et sur quel jeu de données SQL LoRA est-il évalué avec GPT-3 175B ?", "repondre", ["43.2|43,2", "WikiSQL"], [292, 1188])
B = "ambigue"
a("n-amb-01", B, "Et pour l'autre, c'est pareil ?", "clarifier", [], [])
a("n-amb-02", B, "Il faut le redémarrer après ?", "clarifier", [], [])
db = base_evaluee()
c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
bad = 0
for q in Q:
    if q['cat'] in (V, M):
        for k, o in zip(q['keys'], q['oracle']):
            t = c.execute('select text from kb_chunks where id=?', (o,)).fetchone()[0]
            if not has_keys(t, [k]): print('KO', q['id'], k, o); bad += 1
    elif q['oracle']:
        t = ' '.join(c.execute('select text from kb_chunks where id=?', (o,)).fetchone()[0] for o in q['oracle'])
        if not has_keys(t, q['keys']): print('KO', q['id'], q['keys']); bad += 1
from collections import Counter
print(len(Q), dict(Counter(q['cat'] for q in Q)), 'KO', bad)
if bad: sys.exit("clés absentes de leurs oracles : jeu NON écrit")
json.dump({"version": 1, "date": "2026-11-27", "base": {"chemin": db, "empreinte_sha256": empreinte(db)}, "graine": 20261128,
           "note": "Quatorzième jeu de VALIDATION (bêta, J1 ; comparaison Rapide / Approfondi), figé avant toute mesure ; jamais utilisé pour développer ou régler.",
           "questions": Q}, open(Path(__file__).resolve().parent / "validation_set_14.json", "w"), ensure_ascii=False, indent=1)
print("écrit : evals/validation_set_14.json")
