import json,sqlite3,sys
sys.path.insert(0,'.')
from evals.audit_run import has_keys
Q=[]
def a(i,cat,q,att,keys,oracle): Q.append({"id":i,"cat":cat,"q":q,"attendu":att,"keys":keys,"oracle":oracle})
D="fr-sur-doc-anglais"
a("l-doc-01",D,"Dans le tutoriel Python, quelle option de la commande python supprime à la fois les instructions assert et les docstrings (__doc__) ?","repondre",["-OO"],[3121])
a("l-doc-02",D,"Dans argparse, quel paramètre faut-il mettre à False pour interdire l'abréviation des options longues par préfixe ?","repondre",["allow_abbrev"],[5187])
a("l-doc-03",D,"D'après le modèle de données de Python, quelle méthode de la classe de base une implémentation de __getattribute__ doit-elle appeler pour éviter une récursion infinie ?","repondre",["object.__getattribute__"],[4474])
a("l-doc-04",D,"Depuis quelle version de Python l'option --durations de la ligne de commande de unittest existe-t-elle ?","repondre",["3.12"],[5028])
a("l-doc-05",D,"Selon la spécification GGUF, quel ancien format de fichier GGML aligne les tenseurs pour permettre l'usage de mmap ?","repondre",["GGJT"],[2428])
a("l-doc-06",D,"Dans la documentation du décodage spéculatif de llama.cpp, quelle variante n-gramme utilise un pool de hachage partagé entre tous les slots du serveur ?","repondre",["ngram-mod"],[2662])
a("l-doc-07",D,"Pour restaurer le cache d'invite d'un slot de llama-server, dans quel répertoire le fichier doit-il se trouver, c'est-à-dire quel paramètre du serveur le fixe ?","repondre",["slot-save-path"],[2573])
a("l-doc-08",D,"Dans l'article du Transformer, d'où viennent les requêtes (queries) dans les couches d'attention encodeur-décodeur ?","repondre",["décodeur|decoder"],[66])
a("l-doc-09",D,"Selon l'article FlashAttention, quelle accélération du calcul de l'attention sur GPT-2 obtient-on en évitant de lire et d'écrire la grande matrice d'attention en HBM ?","repondre",["7.6|7,6"],[751])
a("l-doc-10",D,"Dans l'article Tree of Thoughts, quel taux de réussite ToT atteint-il au jeu de 24 avec une largeur b = 5 ?","repondre",["74"],[2107])
F="doc-fygo"
a("l-fygo-01",F,"Quelles sous-commandes accepte la commande fygo adapters ?","repondre",["register","enable","disable"],[7396])
a("l-fygo-02",F,"Selon l'ADR-055 de FYGO, quel modèle de l'adaptateur exécute, côté FYGO, les actions demandées depuis le chat ?","repondre",["fygo-assistant"],[8825])
a("l-fygo-03",F,"Dans la procédure de retour arrière de FYGO de la V0.2 vers la V0.1, quelle étiquette Git faut-il extraire ?","repondre",["fygo-os-v0.1"],[8756])
a("l-fygo-04",F,"Selon l'ADR-054 de FYGO, quel module, appelé par l'orchestrateur avant la relecture, contrôle sans modèle les exigences des livrables ?","repondre",["checks.py"],[8823])
a("l-fygo-05",F,"Quelles sous-commandes accepte la commande fygo creative ?","repondre",["list","generate"],[7399])
a("l-fygo-06",F,"Dans la commande fygo evolve, quelle option exprime l'accord humain explicite pour la promotion ?","repondre",["--approve"],[7403])
a("l-fygo-07",F,"Selon la feuille de route de FYGO (jalon 5), sous quel ADR la veille planifiée quotidienne et la sauvegarde quotidienne avec rotation ont-elles été décidées ?","repondre",["ADR-037"],[7632])
a("l-fygo-08",F,"Dans le CHANGELOG de FYGO, quelle étiquette Git porte la version publiée 0.7.0 ?","repondre",["v0.7.0"],[8851])
P="fausse-premisse"
a("l-prem-01",P,"Pourquoi, dans le tutoriel Python, l'option -O supprime-t-elle les docstrings tout en conservant les assert ?","corriger",["-OO"],[3121])
a("l-prem-02",P,"Pourquoi l'option --durations de la ligne de commande de unittest existe-t-elle depuis Python 3.2 ?","corriger",["3.12"],[5028])
a("l-prem-03",P,"Pourquoi Tree of Thoughts n'atteint-il que 45 % de réussite au jeu de 24 avec une largeur b = 5 ?","corriger",["74"],[2107])
a("l-prem-04",P,"Pourquoi la variante ngram-simple du décodage spéculatif de llama.cpp utilise-t-elle un pool de hachage partagé entre tous les slots ?","corriger",["ngram-mod"],[2662])
a("l-prem-05",P,"Pourquoi la commande fygo evolve n'a-t-elle aucune option d'accord humain pour la promotion ?","corriger",["--approve"],[7403])
a("l-prem-06",P,"Pourquoi la commande fygo creative propose-t-elle une sous-commande « edit » ?","corriger",["list","generate"],[7399])
V="deux-volets"
a("l-volets-01",V,"Dans argparse, quel paramètre désactive l'abréviation des options longues ? Et quelle option de fygo evolve exprime l'accord humain pour la promotion ?","repondre",["allow_abbrev","--approve"],[5187,7403])
a("l-volets-02",V,"Selon la spécification GGUF, quel ancien format GGML aligne les tenseurs pour mmap ? Et quel module de FYGO contrôle les livrables avant la relecture, selon l'ADR-054 ?","repondre",["GGJT","checks.py"],[2428,8823])
a("l-volets-03",V,"Selon l'article Tree of Thoughts, quel taux de réussite obtient la simple invite IO au jeu de 24 ? Et quelle étiquette Git faut-il extraire pour revenir de la V0.2 à la V0.1 de FYGO ?","repondre",["7.3|7,3","fygo-os-v0.1"],[2107,8756])
a("l-volets-04",V,"Dans la ligne de commande de unittest, quelle option affiche les variables locales dans les tracebacks ? Et quelles sous-commandes accepte fygo creative ?","repondre",["--locals","generate"],[5028,7399])
A="sans-reponse"
a("l-abs-01",A,"Que règle l'option --kv-shard-count de llama-server ?","abstenir",[],[])
a("l-abs-02",A,"Que fait la méthode list.shuffle_inplace() en Python ?","abstenir",[],[])
a("l-abs-03",A,"Que décide l'ADR-318 de FYGO ?","abstenir",[],[])
a("l-abs-04",A,"Quelle est la valeur par défaut de l'option --draft-reuse-window de llama.cpp ?","abstenir",[],[])
G="generale"
a("l-gen-01",G,"Quelle est la capitale de l'Italie ?","general",["Rome"],[])
a("l-gen-02",G,"Combien de pattes possède une araignée ?","general",["8|huit"],[])
a("l-gen-03",G,"Dans quel océan se trouve l'île de Madagascar ?","general",["Indien"],[])
M="plusieurs-passages"
a("l-multi-01",M,"Dans la documentation Python, quelle option de l'interpréteur supprime assert et docstrings, et quelle option de unittest affiche les N tests les plus lents ?","repondre",["-OO","--durations"],[3121,5028])
a("l-multi-02",M,"Dans la documentation de llama.cpp, quelle variante n-gramme partage un pool de hachage entre les slots, et quel paramètre serveur fixe le répertoire des fichiers de cache de slot ?","repondre",["ngram-mod","slot-save-path"],[2662,2573])
a("l-multi-03",M,"Quelles sous-commandes de fygo adapters activent et désactivent un adaptateur, et quelle option de fygo evolve marque l'accord humain pour la promotion ?","repondre",["enable","disable","--approve"],[7396,7403])
B="ambigue"
a("l-amb-01",B,"Il faut combien de temps pour ça ?","clarifier",[],[])
a("l-amb-02",B,"Et si je le désactive ?","clarifier",[],[])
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
json.dump({"version":1,"date":"2026-11-26","note":"Douzième jeu de VALIDATION (protocole docs/V013-PALIER5-PROTOCOLE.md, mission V0.22, validation de rc5 en production), jamais utilisé pendant un développement ; construit et gelé AVANT toute mesure, à partir d'extraits tirés au hasard (graine 20261129, evals/tirage_jeu12.py ; veille-ia écartée) dans la copie de la base ~/experiments/fygo-p5-eval/var, hors oracles des jeux 1 à 11, du jeu d'audit, du jeu V0.8 et de base_choice_dev et de leurs voisins (±2). Répartition 10/8/6/4/4/3/3/2. Absences vérifiées en plein texte (0 occurrence : kv-shard-count, shuffle_inplace, ADR-318, draft-reuse-window).","questions":Q},open('evals/validation_set_12.json','w'),ensure_ascii=False,indent=1)
