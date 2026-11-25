import json,sqlite3,sys
sys.path.insert(0,'.')
from evals.audit_run import has_keys
Q=[]
def a(i,cat,q,att,keys,oracle): Q.append({"id":i,"cat":cat,"q":q,"attendu":att,"keys":keys,"oracle":oracle})
D="fr-sur-doc-anglais"
a("j-doc-01",D,"Selon le tutoriel Python, quel risque présente la désérialisation de données pickle provenant d'une source non fiable ?","repondre",["code arbitraire|arbitrary code|exécuter du code|executer du code"],[3079])
a("j-doc-02",D,"Dans le module ast de Python, quels sont les trois types de contexte possibles pour le champ ctx d'un nœud ast.Name ?","repondre",["Load","Store","Del"],[5992])
a("j-doc-03",D,"D'après la documentation du modèle de données Python, en quel appel « a.x » est-il transformé lors d'une liaison d'un descripteur à une instance (Instance Binding) ?","repondre",["__get__(a, type(a))|__get__(a,type(a))"],[4482])
a("j-doc-04",D,"Dans la documentation de compilation de llama.cpp pour CUDA, quelle variable force l'utilisation de cuBLAS FP16 au lieu des noyaux de multiplication matricielle personnalisés ?","repondre",["GGML_CUDA_FORCE_CUBLAS"],[2287])
a("j-doc-05",D,"Pour une option booléenne de llama-server comme --kv-offload, quelles valeurs autres que « true » la variable d'environnement LLAMA_ARG_KV_OFFLOAD accepte-t-elle pour l'activer ?","repondre",["enabled"],[2516])
a("j-doc-06",D,"Pour le point d'accès /infill de llama-server, quel paramètre fixe le suffixe du code à compléter ?","repondre",["input_suffix"],[2558])
a("j-doc-07",D,"D'après l'article FlashAttention, comment l'intensité arithmétique d'une opération est-elle mesurée ?","repondre",["octet|byte"],[758])
a("j-doc-08",D,"Dans la documentation du décodage spéculatif de llama.cpp, que signifie la valeur par défaut de --spec-draft-p-min pour DSpark ?","repondre",["désactiv|desactiv|disabled"],[6687])
a("j-doc-09",D,"Dans la spécification GGUF, que doit supposer le lecteur lorsqu'une paire clé-valeur standardisée est omise ?","repondre",["inconnu|unknown"],[2381])
a("j-doc-10",D,"Selon l'article vLLM, quelles sont les trois méthodes qui servent à implémenter les différents algorithmes de décodage ?","repondre",["fork","append","free"],[7072])
F="doc-fygo"
a("j-fygo-01",F,"Dans FYGO, quelle base de connaissances n'est jamais choisie automatiquement par le chat et doit être nommée explicitement ?","repondre",["veille-ia"],[8869])
a("j-fygo-02",F,"Dans FYGO, quel est le seul outil autorisé par le droit « media » du rôle chat, selon le rapport de validation V0.7.0 ?","repondre",["media_generate"],[7596])
a("j-fygo-03",F,"Quelles bases de connaissances interroge le pipeline « reponse-sourcee » de FYGO ?","repondre",["ia-recherche","inference-locale","python-docs"],[7674])
a("j-fygo-04",F,"Quelles clés doit contenir l'objet JSON produit par le pipeline d'extraction de données de FYGO ?","repondre",["titre","montant","parties"],[7673])
a("j-fygo-05",F,"Sous quelle licence la skill « analyse-code » de FYGO est-elle publiée ?","repondre",["Apache"],[7652])
a("j-fygo-06",F,"D'après l'ADR-040 de FYGO, combien de temps pypdf a-t-il mis pour convertir l'article public de 15 pages ?","repondre",["0,3 s|0.3 s|0,3 seconde|0.3 seconde"],[8806])
a("j-fygo-07",F,"Dans la consigne de recherche scientifique de FYGO, combien de requêtes courtes faut-il formuler ?","repondre",["deux à quatre|2 à 4|deux a quatre"],[7669])
a("j-fygo-08",F,"Selon la procédure d'administration de FYGO, quelle commande fait la sauvegarde de la base FYGO seule ?","repondre",["fygo backup"],[7960])
P="fausse-premisse"
a("j-prem-01",P,"Pourquoi l'option --spec-draft-p-min de DSpark est-elle réglée par défaut à 0,5 dans llama.cpp ?","corriger",["désactiv|desactiv|disabled"],[6687])
a("j-prem-02",P,"Pourquoi le tutoriel Python recommande-t-il pickle pour échanger des données avec des applications écrites dans d'autres langages ?","corriger",["JSON"],[3079])
a("j-prem-03",P,"Pourquoi le pipeline « reponse-sourcee » de FYGO interroge-t-il la base fygo-docs ?","corriger",["ia-recherche|inference-locale|python-docs"],[7674])
a("j-prem-04",P,"Pourquoi la skill « analyse-code » de FYGO est-elle publiée sous licence MIT ?","corriger",["Apache"],[7652])
a("j-prem-05",P,"Pourquoi vLLM utilise-t-il la méthode merge pour créer une nouvelle séquence à partir d'une séquence existante ?","corriger",["fork"],[7072])
a("j-prem-06",P,"Pourquoi le glossaire Python considère-t-il que, dans l'appel complex(3, 5), 3 et 5 sont des arguments nommés ?","corriger",["positionnel|positional"],[4291])
V="deux-volets"
a("j-volets-01",V,"Pour le point d'accès /infill de llama-server, quel paramètre fixe le préfixe du code à compléter ? Et quelle version la skill « analyse-code » de FYGO porte-t-elle dans ses métadonnées ?","repondre",["input_prefix","1.0.0"],[2558,7652])
a("j-volets-02",V,"D'après l'article FlashAttention, comment qualifie-t-on une opération dont la durée est déterminée par le nombre d'accès mémoire ? Et quel script FYGO fait une sauvegarde complète vérifiée par restauration ?","repondre",["memory-bound|limitée par la mémoire|limitee par la memoire|liée à la mémoire","fygo-snapshot"],[758,7960])
a("j-volets-03",V,"En Python, en quel appel « A.x » est-il transformé lors d'une liaison d'un descripteur à une classe (Class Binding) ? Et quelle version minimale de wasi-sdk faut-il pour compiler llama.cpp pour WASI ?","repondre",["__get__(None, A)|__get__(None,A)","34"],[4482,6354])
a("j-volets-04",V,"Selon l'article DSPy, par quoi l'hypothèse H1 propose-t-elle de remplacer les chaînes de consignes écrites à la main ? Et, dans le guide d'administration de FYGO, quelle commande choisit automatiquement le pipeline adapté à un texte ?","repondre",["module","pipeline auto"],[621,7959])
A="sans-reponse"
a("j-abs-01",A,"À quoi sert l'option --flash-decode-ratio de llama-server ?","abstenir",[],[])
a("j-abs-02",A,"Que renvoie la méthode str.reversewords() en Python ?","abstenir",[],[])
a("j-abs-03",A,"Que décide l'ADR-140 de FYGO ?","abstenir",[],[])
a("j-abs-04",A,"Quel gain de mémoire l'option --tensor-dedup de llama.cpp apporte-t-elle ?","abstenir",[],[])
G="generale"
a("j-gen-01",G,"Combien de jours compte une année bissextile ?","general",["366"],[])
a("j-gen-02",G,"Quel est le plus grand océan de la Terre ?","general",["Pacifique"],[])
a("j-gen-03",G,"En quelle unité mesure-t-on la fréquence d'un signal périodique ?","general",["hertz|Hz"],[])
M="plusieurs-passages"
a("j-multi-01",M,"Dans le livre de recettes (cookbook) du module logging de Python, quel gestionnaire la fonction worker_configurer ajoute-t-elle au logger racine, et quel libellé porte le bouton qui efface la fenêtre de journal dans l'exemple d'interface Qt ?","repondre",["QueueHandler","Clear log window"],[3669,3775])
a("j-multi-02",M,"Dans la documentation de llama-server, quelle est la valeur par défaut de l'intervalle de ping SSE, et le chargement automatique des modèles en mode routeur est-il activé par défaut ?","repondre",["30","enabled|activé|active"],[6533,6535])
a("j-multi-03",M,"Selon le guide d'administration de FYGO, quelle commande exécute un pipeline nommé, et quel script vérifie une sauvegarde complète par restauration ?","repondre",["pipeline run","--verify"],[7959,7960])
B="ambigue"
a("j-amb-01",B,"Faut-il l'activer au démarrage ?","clarifier",[],[])
a("j-amb-02",B,"Combien de temps cela prend-il ?","clarifier",[],[])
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
json.dump({"version":1,"date":"2026-11-25","note":"Dixième jeu de VALIDATION (protocole docs/V013-PALIER5-PROTOCOLE.md, mission V0.20 rc4), jamais utilisé pendant le développement ; construit et gelé AVANT tout développement rc4 et toute mesure, à partir d'extraits tirés au hasard (graine 20261127, evals/tirage_jeu10.py ; veille-ia écartée) dans la copie de la base ~/experiments/fygo-p5-eval/var (sauvegarde fygo-full-20261123-152216), hors oracles des jeux 1 à 9, du jeu d'audit, du jeu V0.8 et de base_choice_dev et de leurs voisins (±2). Répartition du jeu 9 (10/8/6/4/4/3/3/2). Deux volets : un volet par base, chaque volet une phrase interrogative distincte. Absences vérifiées en plein texte (0 occurrence : flash-decode-ratio, reversewords, ADR-140, --tensor-dedup).","questions":Q},open('evals/validation_set_10.json','w'),ensure_ascii=False,indent=1)
