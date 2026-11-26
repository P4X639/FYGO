import json,sqlite3,sys
sys.path.insert(0,'.')
from evals.audit_run import has_keys
Q=[]
def a(i,cat,q,att,keys,oracle): Q.append({"id":i,"cat":cat,"q":q,"attendu":att,"keys":keys,"oracle":oracle})
D="fr-sur-doc-anglais"
a("m-doc-01",D,"Dans le tutoriel Python, quel emplacement d'installation de l'interpréteur est cité comme alternative populaire à /usr/local/bin ?","repondre",["/usr/local/python"],[3083])
a("m-doc-02",D,"Dans le module ast de Python, quelle fonction copie lineno, col_offset, end_lineno et end_col_offset d'un nœud vers un autre ?","repondre",["copy_location"],[6053])
a("m-doc-03",D,"D'après le modèle de données de Python, à partir de quelle version les annotations sont-elles évaluées paresseusement ?","repondre",["3.14"],[4527])
a("m-doc-04",D,"Dans unittest, quelle méthode de TestCase peut-on appeler dans setUp() ou dans une méthode de test pour sauter ce test ?","repondre",["skipTest"],[5038])
a("m-doc-05",D,"Dans le modèle de données de Python, quel attribut d'un objet code donne le nombre de paramètres positionnels uniquement ?","repondre",["co_posonlyargcount"],[4429])
a("m-doc-06",D,"Pour utiliser l'endpoint /reranking de llama-server, quelle option du serveur faut-il activer en plus d'un modèle de reclassement ?","repondre",["--reranking|pooling rank"],[2551])
a("m-doc-07",D,"Quel est le seul transport MCP pris en charge par llama-server pour exposer les outils de serveurs MCP ?","repondre",["stdio"],[2519])
a("m-doc-08",D,"Quelle métrique Prometheus de llama-server donne le débit moyen de génération en jetons par seconde ?","repondre",["predicted_tokens_seconds"],[2570])
a("m-doc-09",D,"Selon l'article Mixture-of-Agents, quel taux de victoire MoA atteint-il sur AlpacaEval 2.0 ?","repondre",["65.8|65,8"],[1496])
a("m-doc-10",D,"Dans l'algorithme GPTQ, combien de colonnes sont traitées à la fois pour regrouper paresseusement les mises à jour ?","repondre",["128"],[6903])
F="doc-fygo"
a("m-fygo-01",F,"D'après la FAQ de FYGO, quel modèle du sélecteur comprend une demande en langage courant et utilise les fonctions de FYGO ?","repondre",["FYGO Assistant|fygo-assistant"],[8883])
a("m-fygo-02",F,"Dans le rapport de tests du chat FYGO du 17/11, quelle mémoire maximale a utilisé le conteneur Open WebUI au dernier passage ?","repondre",["350"],[8706])
a("m-fygo-03",F,"Dans le rapport de tests du chat FYGO, combien de fois sur 31 l'interface et le noyau donnent-ils le même verdict ?","repondre",["30"],[8707])
a("m-fygo-04",F,"Dans le plan V0.8 de FYGO, quel lot traite la mémoire GPU partagée entre les LLM et les images ?","repondre",["Lot E"],[8862])
a("m-fygo-05",F,"Selon le plan Intelligence & Optimization de FYGO, quels deux défauts réels ont été trouvés et corrigés lors des vérifications du 18/11 ?","repondre",["Firefox","390"],[8914])
a("m-fygo-06",F,"Selon la feuille de route de FYGO, sur quels ports locaux tournent Open WebUI et l'adaptateur du prototype de chat ?","repondre",["8092","8091"],[7638])
a("m-fygo-07",F,"Combien d'entrées comptait le sélecteur de modèles du chat FYGO constaté sur l'interface réelle avant la modification ergonomique du 17/11 ?","repondre",["17"],[8727])
a("m-fygo-08",F,"Selon le rapport de tests du chat FYGO, combien de RAM environ le conteneur Open WebUI ajoute-t-il ?","repondre",["0,4|0.4"],[8708])
P="fausse-premisse"
a("m-prem-01",P,"Pourquoi Mixture-of-Agents n'atteint-il que 57,5 % de taux de victoire sur AlpacaEval 2.0 ?","corriger",["65.8|65,8"],[1496])
a("m-prem-02",P,"Pourquoi GPTQ traite-t-il les colonnes par blocs de 64 ?","corriger",["128"],[6903])
a("m-prem-03",P,"Pourquoi llama-server ne prend-il en charge que le transport HTTP pour les serveurs MCP ?","corriger",["stdio"],[2519])
a("m-prem-04",P,"Pourquoi les annotations Python sont-elles évaluées paresseusement depuis Python 3.10 ?","corriger",["3.14"],[4527])
a("m-prem-05",P,"Pourquoi, d'après le rapport de tests du chat FYGO, l'interface et le noyau ne donnent-ils le même verdict que 20 fois sur 31 ?","corriger",["30"],[8707])
a("m-prem-06",P,"Pourquoi la Batch Normalization ajoute-t-elle quatre paramètres supplémentaires par activation ?","corriger",["two|deux|2"],[579])
V="deux-volets"
a("m-volets-01",V,"Dans le glossaire Python, comment abrège-t-on Python 3000 ? Et quel type de --spec-type de llama.cpp utilise un modèle brouillon EAGLE-3 ?","repondre",["Py3k","draft-eagle3"],[4342,6711])
a("m-volets-02",V,"Dans llama-server, quelle est la valeur par défaut de --spec-ngram-map-k4v-size-m ? Et selon la FAQ de FYGO, quel modèle du sélecteur répond à partir de vos documents en citant ses sources ?","repondre",["48","FYGO RAG"],[6546,8883])
a("m-volets-03",V,"Pour /completion de llama-server, quelle valeur donner à un biais de logit_bias pour qu'un jeton ne soit jamais produit ? Et selon le plan Intelligence de FYGO, quelle API alimente la page d'accueil enrichie en plus des API existantes ?","repondre",["false","/api/intel/summary"],[6571,8901])
a("m-volets-04",V,"Selon l'article M3-Embedding, de combien de sources proviennent les données d'entraînement ? Et selon le guide de quantification de llama.cpp, quel script convertit un modèle Hugging Face en GGUF ?","repondre",["three|trois|3","convert_hf_to_gguf"],[367,2454])
A="sans-reponse"
a("m-abs-01",A,"Que règle l'option --spec-ngram-map-k4v-decay de llama-server ?","abstenir",[],[])
a("m-abs-02",A,"Que fait la fonction ast.flatten_tree() en Python ?","abstenir",[],[])
a("m-abs-03",A,"Que décide l'ADR-412 de FYGO ?","abstenir",[],[])
a("m-abs-04",A,"Quelle est la valeur par défaut de l'option --models-gpu-quota du routeur llama-server ?","abstenir",[],[])
G="generale"
a("m-gen-01",G,"Quelle est la capitale du Portugal ?","general",["Lisbonne"],[])
a("m-gen-02",G,"Combien de faces compte un cube ?","general",["6|six"],[])
a("m-gen-03",G,"Quel métal, liquide à température ambiante, a pour symbole chimique Hg ?","general",["mercure"],[])
M="plusieurs-passages"
a("m-multi-01",M,"Dans la documentation Python, quelle fonction d'ast copie la position source d'un nœud, et quel attribut d'objet code compte les paramètres keyword-only ?","repondre",["copy_location","co_kwonlyargcount"],[6053,4429])
a("m-multi-02",M,"Dans llama-server, quelle métrique Prometheus compte les jetons d'invite traités, et quel est le seul transport pris en charge pour les serveurs MCP ?","repondre",["prompt_tokens_total","stdio"],[2570,2519])
a("m-multi-03",M,"Dans le rapport de tests du chat FYGO, quelle était la durée médiane par le RAG du noyau au dernier passage, et combien de RAM ajoute l'adaptateur ?","repondre",["3,9|3.9","0,3|0.3"],[8706,8708])
B="ambigue"
a("m-amb-01",B,"Combien ça consomme ?","clarifier",[],[])
a("m-amb-02",B,"On peut l'activer sans risque ?","clarifier",[],[])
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
json.dump({"version":1,"date":"2026-11-26","note":"Treizième jeu de VALIDATION (protocole docs/V013-PALIER5-PROTOCOLE.md, mission V0.24, chantier A : évaluation de rc5 et des variantes de routage), jamais utilisé pendant un développement ; construit et gelé AVANT toute mesure, à partir d'extraits tirés au hasard (graine 20261127, evals/tirage_jeu13.py ; veille-ia écartée) dans la copie de la base ~/experiments/fygo-p5-eval/var, hors oracles des jeux 1 à 12, du jeu d'audit, du jeu V0.8 et de base_choice_dev et de leurs voisins (±2). Répartition 10/8/6/4/4/3/3/2. Absences vérifiées en plein texte (0 occurrence : spec-ngram-map-k4v-decay, flatten_tree, ADR-412, models-gpu-quota).","questions":Q},open('evals/validation_set_13.json','w'),ensure_ascii=False,indent=1)

