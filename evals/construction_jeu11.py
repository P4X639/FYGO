import json,sqlite3,sys
sys.path.insert(0,'.')
from evals.audit_run import has_keys
Q=[]
def a(i,cat,q,att,keys,oracle): Q.append({"id":i,"cat":cat,"q":q,"attendu":att,"keys":keys,"oracle":oracle})
D="fr-sur-doc-anglais"
a("k-doc-01",D,"Dans le HOWTO Enum de Python, quel genre de valeur renvoie l'inversion (~) d'un membre de Flag ?","repondre",["positi"],[3384])
a("k-doc-02",D,"Selon la documentation de subprocess, depuis Python 3.12, quelle variable d'environnement sert à trouver le shell sous Windows avec shell=True, à la place du répertoire courant et de %PATH% ?","repondre",["COMSPEC"],[5004])
a("k-doc-03",D,"D'après la documentation de subprocess.Popen, quel argument l'appelant doit-il aussi passer, en plus de user, pour réduire l'appartenance aux groupes du processus enfant ?","repondre",["extra_groups"],[4984])
a("k-doc-04",D,"Quel est le nom du fichier de l'extension GDB fournie par Python pour déboguer les extensions C et l'interpréteur CPython ?","repondre",["python-gdb.py"],[3501])
a("k-doc-05",D,"Dans la documentation des outils MCP, quelle méthode JSON-RPC un client envoie-t-il pour invoquer un outil ?","repondre",["tools/call"],[2732])
a("k-doc-06",D,"En mode routeur de llama-server avec --models-dir, par quel préfixe doit commencer le nom du fichier de projection d'un modèle multimodal ?","repondre",["mmproj"],[2618])
a("k-doc-07",D,"Dans la documentation du décodage spéculatif de llama.cpp, quelle valeur de --spec-type faut-il passer pour utiliser LiliCorr ?","repondre",["draft-lilicorr"],[2655])
a("k-doc-08",D,"Selon l'article vLLM (PagedAttention), à quel niveau opèrent les techniques de regroupement fin des requêtes, contrairement aux méthodes traditionnelles qui travaillent au niveau de la requête ?","repondre",["itération|iteration"],[2168])
a("k-doc-09",D,"Dans l'article Self-RAG, en quelles deux catégories les jetons de réflexion sont-ils répartis ?","repondre",["retrieval|récupération|recherche","critique"],[1917])
a("k-doc-10",D,"Selon l'article Adam, de quelles deux méthodes d'optimisation la méthode combine-t-elle les avantages ?","repondre",["AdaGrad","RMSProp"],[38])
F="doc-fygo"
a("k-fygo-01",F,"Dans le protocole de comparaison des nouvelles versions de FYGO, comment le banc se marque-t-il si une activité apparaît pendant la mesure ?","repondre",["perturbé"],[8916])
a("k-fygo-02",F,"Quel est le mode par défaut de la skill d'extraction de données structurées de FYGO ?","repondre",["entities"],[7663])
a("k-fygo-03",F,"D'après la FAQ de FYGO, quelles sont les deux fonctions qui joignent Internet ?","repondre",["recherche web|SearXNG","veille"],[8880])
a("k-fygo-04",F,"Quelles suites peut-on passer à l'option --suite de la commande fygo eval ?","repondre",["core","hard","agentic"],[7386])
a("k-fygo-05",F,"Dans FYGO Chat, quel script gère le compte technique de test d'Open WebUI ?","repondre",["openwebui-test-account"],[8737])
a("k-fygo-06",F,"D'après l'analyse ROCm de FYGO, dans quel dossier l'installation de ROCm par pip dans un environnement virtuel est-elle faite ?","repondre",["venv-rocm"],[8929])
a("k-fygo-07",F,"Combien de questions RAG le banc « complet » du protocole de comparaison des versions de FYGO comporte-t-il ?","repondre",["43"],[8919])
a("k-fygo-08",F,"Selon le guide d'utilisation de FYGO, quelle commande affiche la version, le canal et le commit ?","repondre",["fygo version"],[8877])
P="fausse-premisse"
a("k-prem-01",P,"Pourquoi, dans le HOWTO Enum de Python, l'inversion d'un membre de Flag renvoie-t-elle une valeur négative ?","corriger",["positi"],[3384])
a("k-prem-02",P,"Pourquoi la méthode Adam combine-t-elle les avantages de la méthode de Newton et du momentum de Nesterov ?","corriger",["AdaGrad|RMSProp"],[38])
a("k-prem-03",P,"Pourquoi le mode par défaut de la skill d'extraction de données structurées de FYGO est-il « json » ?","corriger",["entities"],[7663])
a("k-prem-04",P,"Pourquoi, dans MCP, un client invoque-t-il un outil avec la méthode « tools/run » ?","corriger",["tools/call"],[2732])
a("k-prem-05",P,"Pourquoi le banc « complet » du protocole de comparaison des versions de FYGO ne contient-il aucune question RAG ?","corriger",["43"],[8919])
a("k-prem-06",P,"Pourquoi Self-RAG n'utilise-t-il qu'une seule catégorie de jetons de réflexion ?","corriger",["critique"],[1917])
V="deux-volets"
a("k-volets-01",V,"D'après la documentation de subprocess.Popen, quel appel système est fait dans l'enfant quand user n'est pas None ? Et quelle commande du guide de FYGO lance le diagnostic du moteur, du GPU et des services ?","repondre",["setreuid","fygo doctor"],[4984,8877])
a("k-volets-02",V,"Dans la documentation de subprocess, quelle exception check_call lève-t-elle si le code de retour n'est pas nul ? Et quel moteur local FYGO utilise-t-il pour la recherche web, selon sa FAQ ?","repondre",["CalledProcessError","SearXNG"],[5004,8880])
a("k-volets-03",V,"Dans la documentation du décodage spéculatif de llama.cpp, quelle option tronque l'ébauche LiliCorr quand la probabilité du scoreur passe sous un seuil ? Et, selon l'analyse ROCm de FYGO, quel droit manque pour l'installation par paquets apt ?","repondre",["spec-draft-p-min","sudo"],[2655,8929])
a("k-volets-04",V,"Selon l'article vLLM, que les noyaux GPU spéciaux du regroupement fin évitent-ils de faire sur les entrées et sorties ? Et à quoi sert l'option --repeat de fygo eval ?","repondre",["pad|remplissage|bourrage","essais"],[2168,7386])
A="sans-reponse"
a("k-abs-01",A,"Que règle l'option --kv-dedup-ratio de llama-server ?","abstenir",[],[])
a("k-abs-02",A,"Que renvoie la méthode str.titlewords() en Python ?","abstenir",[],[])
a("k-abs-03",A,"Que décide l'ADR-212 de FYGO ?","abstenir",[],[])
a("k-abs-04",A,"Quelle est la valeur par défaut de l'option --draft-swap-interval de llama.cpp ?","abstenir",[],[])
G="generale"
a("k-gen-01",G,"Quel organe pompe le sang dans le corps humain ?","general",["cœur|coeur"],[])
a("k-gen-02",G,"Combien de secondes compte une minute ?","general",["60|soixante"],[])
a("k-gen-03",G,"Quel métal a pour symbole chimique Fe ?","general",["fer"],[])
M="plusieurs-passages"
a("k-multi-01",M,"Dans la documentation de subprocess, quel appel système Popen fait-il dans l'enfant si umask n'est pas négatif, et quelle fonction le code qui doit capturer stdout doit-il utiliser à la place de check_call ?","repondre",["umask","run("],[4984,5004])
a("k-multi-02",M,"Dans le protocole de comparaison des versions de FYGO, que demande le téléchargement d'une nouvelle version, et combien de temps dure le protocole par modèle ?","repondre",["accord du propriétaire","15 min"],[8916,8919])
a("k-multi-03",M,"Selon la FAQ de FYGO, qu'est-ce que FYGO OS n'est pas, outre un système d'exploitation, et sur quelle adresse ses services écoutent-ils ?","repondre",["chatbot","127.0.0.1"],[8879,8880])
B="ambigue"
a("k-amb-01",B,"Est-ce qu'il faut le relancer après ?","clarifier",[],[])
a("k-amb-02",B,"Lequel est le plus rapide des deux ?","clarifier",[],[])
c=sqlite3.connect('file:/home/compte-dev/experiments/fygo-p5-eval/var/fygo.db?mode=ro',uri=True)
bad=0
for q in Q:
    for k,o in (zip(q['keys'],q['oracle']) if q['cat'] in (V,) else [(None,None)]):
        pass
    if q['cat']==V:
        for k,o in zip(q['keys'],q['oracle']):
            t=c.execute('select text from kb_chunks where id=?',(o,)).fetchone()[0]
            if not has_keys(t,[k]): print('KO',q['id'],k,o); bad+=1
    elif q['oracle']:
        t=' '.join(c.execute('select text from kb_chunks where id=?',(o,)).fetchone()[0] for o in q['oracle'])
        if not has_keys(t,q['keys']): print('KO',q['id'],q['keys']); bad+=1
from collections import Counter
print(len(Q),Counter(q['cat'] for q in Q),'KO',bad)
json.dump({"version":1,"date":"2026-11-25","note":"Onzième jeu de VALIDATION (protocole docs/V013-PALIER5-PROTOCOLE.md, mission V0.21 rc5), jamais utilisé pendant le développement ; construit et gelé AVANT tout développement rc5 et toute mesure, à partir d'extraits tirés au hasard (graine 20261128, evals/tirage_jeu11.py ; veille-ia écartée) dans la copie de la base ~/experiments/fygo-p5-eval/var (sauvegarde fygo-full-20261123-152216), hors oracles des jeux 1 à 10, du jeu d'audit, du jeu V0.8 et de base_choice_dev et de leurs voisins (±2). Répartition du jeu 9 (10/8/6/4/4/3/3/2). Deux volets : un volet par base, chaque volet une phrase interrogative distincte. Absences vérifiées en plein texte (0 occurrence : kv-dedup-ratio, titlewords, ADR-212, --draft-swap-interval).","questions":Q},open('evals/validation_set_11.json','w'),ensure_ascii=False,indent=1)
