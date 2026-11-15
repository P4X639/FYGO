"""Construit evals/agentic.json et vérifie chaque tâche avec une solution de référence.

Usage : python3 evals/build_agentic.py            (écrit le JSON)
        python3 evals/build_agentic.py --verify   (rejoue les solutions de référence)

Une tâche = fichiers de départ + consigne + vérification cachée (code Python exécuté
dans l'espace de travail, qui doit se terminer sans erreur). `ref` n'est pas écrit
dans le JSON : il sert seulement à prouver que la tâche est faisable et le corrigé juste.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
T = []


def task(id, prompt, files, check, ref):
    T.append({"id": id, "category": "agent", "split": "reglage" if id.startswith("a") else "controle",
              "prompt": prompt, "files": files, "check": check, "ref": ref})


# a1 — agrégation CSV avec lignes sales
task("a1", "Le fichier ventes.csv (colonnes region,produit,montant) contient des lignes vides et des montants "
     "invalides qu'il faut ignorer ; les noms de région peuvent avoir des espaces autour et une casse variable "
     "(à normaliser : première lettre en majuscule, le reste en minuscules). Écris resume.json : un objet JSON "
     "région -> somme des montants arrondie à 2 décimales.",
     {"ventes.csv": "region,produit,montant\nNord,vis,120.50\n nord ,clou,30\nSud,vis,n/a\n\nSUD,marteau,99.99\nEst,vis,10\nEst,clou,\nOuest,scie,45.5\nsud,vis,0.01\n"},
     "[texte retiré par précaution]",
     {"py": "import csv,json\nd={}\nfor r in csv.DictReader(open('ventes.csv')):\n    try: m=float(r['montant'])\n    except (TypeError,ValueError): continue\n    k=r['region'].strip().capitalize()\n    d[k]=round(d.get(k,0)+m,2)\njson.dump(d,open('resume.json','w'))"})

# a2 — correction de bogues d'après la docstring
PANIER = '''def total(articles, remise_pct=0, port=4.90):
    """Total d'un panier.

    articles : liste de (prix_unitaire, quantite).
    remise_pct : remise en pourcentage appliquée au sous-total des articles (pas au port).
    port : frais de port, offerts si le sous-total APRÈS remise atteint 50 ou plus.
    Lève ValueError si une quantité est négative ou si remise_pct n'est pas entre 0 et 100.
    Retourne le total arrondi à 2 décimales.
    """
    sous_total = 0
    for prix, quantite in articles:
        sous_total += prix + quantite
    sous_total = sous_total * remise_pct / 100
    if sous_total > 50:
        port = 0
    return round(sous_total + port)
'''
task("a2", "panier.py contient une fonction total() dont le comportement attendu est décrit dans sa docstring, "
     "mais l'implémentation est fausse à plusieurs endroits. Corrige panier.py pour qu'elle respecte exactement "
     "la docstring. Vérifie ton travail en exécutant du code.",
     {"panier.py": PANIER},
     "from panier import total\nassert total([(10,2),(5,1)])==29.9\nassert total([(25,2)])==50\nassert total([(25,2)],10)==49.9\n"
     "assert total([(100,1)],50)==50\nassert total([],0)==4.9\nassert total([(19.99,3)],15)==50.97\nassert total([(1,1)],100)==4.9\n"
     "for bad in ((([(1,-1)],),{}),(([(1,1)],-5),{}),(([(1,1)],101),{})):\n    try: total(*bad[0])\n    except ValueError: pass\n    else: raise AssertionError(bad)",
     {"panier.py": "def total(articles, remise_pct=0, port=4.90):\n    if not 0<=remise_pct<=100: raise ValueError\n    s=0\n    for p,q in articles:\n        if q<0: raise ValueError\n        s+=p*q\n    s=s*(1-remise_pct/100)\n    if s>=50: port=0\n    return round(s+port,2)\n"})

# a3 — recherche dichotomique boguée (boucle infinie possible)
task("a3", "recherche.py contient premiere_position(xs, cible), censée retourner l'indice de la PREMIÈRE occurrence "
     "de cible dans la liste triée xs, ou -1 si elle est absente, en temps logarithmique. Elle est fausse (résultats "
     "incorrects et boucle infinie dans certains cas). Corrige-la et vérifie-la en exécutant du code.",
     {"recherche.py": "def premiere_position(xs, cible):\n    bas, haut = 0, len(xs)\n    while bas < haut:\n        milieu = (bas + haut) // 2\n        if xs[milieu] < cible:\n            bas = milieu\n        else:\n            haut = milieu - 1\n    return bas if xs[bas] == cible else -1\n"},
     "from recherche import premiere_position as f\nassert f([1,2,2,2,3],2)==1\nassert f([],5)==-1\nassert f([1],1)==0\nassert f([1,3,5],4)==-1\n"
     "assert f([1,3,5],6)==-1\nassert f([1,3,5],0)==-1\nassert f([2,2,2,2],2)==0\nassert f(list(range(0,100000,2)),99998)==49999\n"
     "class C(list):\n    n=0\n    def __getitem__(s,i):\n        C.n+=1\n        return list.__getitem__(s,i)\nf(C(range(100000)),77777)\nassert C.n<60, C.n",
     {"recherche.py": "def premiere_position(xs, cible):\n    bas, haut = 0, len(xs)\n    while bas < haut:\n        m=(bas+haut)//2\n        if xs[m] < cible: bas=m+1\n        else: haut=m\n    return bas if bas < len(xs) and xs[bas]==cible else -1\n"})

# a4 — analyse de journal
rnd = random.Random(7)
ips = ["10.0.0.%d" % i for i in (4, 9, 17, 23, 42)]
lines, err = [], {ip: 0 for ip in ips}
for i in range(120):
    ip = rnd.choice(ips)
    code = rnd.choice([200, 200, 200, 301, 404, 500, 502, 503, 200, 499])
    if ip == "10.0.0.17" and i % 3 == 0:
        code = 503
    err[ip] += 500 <= code <= 599
    lines.append(f'{ip} - - [15/Nov/2026:10:{i // 2:02d}:{i % 60:02d} +0100] "GET /p/{rnd.randint(1, 500)} HTTP/1.1" {code} {rnd.randint(200, 9000)}')
top = max(err, key=err.get)
assert sorted(err.values())[-1] != sorted(err.values())[-2]
task("a4", "acces.log est un journal de serveur web (format combiné). Détermine l'adresse IP qui a reçu le plus de "
     "réponses en erreur serveur (codes 500 à 599) et combien. Écris reponse.json : {\"ip\": \"…\", \"erreurs\": n}.",
     {"acces.log": "\n".join(lines) + "\n"},
     f"import json\nd=json.load(open('reponse.json'))\nassert d=={{'ip':'{top}','erreurs':{err[top]}}}, d",
     {"py": "import re,json,collections\nc=collections.Counter()\nfor l in open('acces.log'):\n    m=re.match(r'(\\S+) .*\" (\\d{3}) ',l)\n    if m and m.group(2)[0]=='5': c[m.group(1)]+=1\nip,n=c.most_common(1)[0]\njson.dump({'ip':ip,'erreurs':n},open('reponse.json','w'))"})

# a5 — cache LRU avec expiration
task("a5", "Crée lru.py contenant une classe LRUCache(capacite, ttl=None). Méthodes : get(cle, maintenant) retourne la "
     "valeur ou None ; put(cle, valeur, maintenant). `maintenant` est un nombre (horloge fournie par l'appelant). "
     "Une entrée expire quand maintenant - instant_du_dernier_put >= ttl (si ttl n'est pas None) : elle est alors "
     "absente. get d'une entrée valide et put la rendent la plus récemment utilisée. Quand la capacité est dépassée, "
     "on évince d'abord les entrées expirées, sinon la moins récemment utilisée. len(cache) = nombre d'entrées "
     "stockées non expirées à l'instant du dernier appel. capacite <= 0 lève ValueError.",
     {},
     "from lru import LRUCache\nc=LRUCache(2)\nc.put('a',1,0);c.put('b',2,1)\nassert c.get('a',2)==1\nc.put('c',3,3)\nassert c.get('b',4) is None and c.get('a',4)==1 and c.get('c',4)==3\n"
     "c.put('a',9,5);c.put('d',4,6)\nassert c.get('c',7) is None and c.get('a',7)==9 and len(c)==2\n"
     "t=LRUCache(2,ttl=10)\nt.put('x',1,0);t.put('y',2,5)\nassert t.get('x',9)==1 and t.get('x',10) is None\nassert len(t)==1\n"
     "t.put('z',3,11)\nassert t.get('y',12)==2 and t.get('z',12)==3 and len(t)==2\nt.put('w',4,16)\nassert t.get('y',16) is None and t.get('z',16)==3 and t.get('w',16)==4\n"
     "t.put('z',5,20)\nassert t.get('z',29)==5 and t.get('z',30) is None\n"
     "try: LRUCache(0)\nexcept ValueError: pass\nelse: raise AssertionError",
     {"lru.py": "from collections import OrderedDict\nclass LRUCache:\n    def __init__(s,capacite,ttl=None):\n        if capacite<=0: raise ValueError\n        s.c,s.ttl,s.d=capacite,ttl,OrderedDict()\n    def _purge(s,now):\n        if s.ttl is not None:\n            for k in [k for k,(v,t) in s.d.items() if now-t>=s.ttl]: del s.d[k]\n    def get(s,cle,maintenant):\n        s._purge(maintenant)\n        if cle not in s.d: return None\n        s.d.move_to_end(cle); return s.d[cle][0]\n    def put(s,cle,valeur,maintenant):\n        s._purge(maintenant)\n        s.d[cle]=(valeur,maintenant); s.d.move_to_end(cle)\n        while len(s.d)>s.c: s.d.popitem(last=False)\n    def __len__(s): return len(s.d)\n"})

# a6 — ordre topologique avec détection de cycle
task("a6", "taches.json décrit des tâches et leurs dépendances : {\"tache\": [\"prérequis\", …]}. Écris ordre.txt avec "
     "un ordre d'exécution valide (une tâche par ligne, chaque tâche après tous ses prérequis, toutes les tâches "
     "présentes une seule fois). Puis fais de même pour taches2.json vers ordre2.txt ; si un ordre est impossible, "
     "ordre2.txt doit contenir uniquement le mot CYCLE.",
     {"taches.json": json.dumps({"deployer": ["tester", "emballer"], "tester": ["compiler"], "emballer": ["compiler", "documenter"], "compiler": ["recuperer"], "documenter": [], "recuperer": [], "annoncer": ["deployer"]}),
      "taches2.json": json.dumps({"a": ["b"], "b": ["c"], "c": ["d"], "d": ["b"], "e": []})},
     "import json\ng=json.load(open('taches.json'))\no=[l.strip() for l in open('ordre.txt') if l.strip()]\nassert sorted(o)==sorted(g), o\n"
     "for t,deps in g.items():\n    for d in deps: assert o.index(d)<o.index(t), (d,t)\nassert open('ordre2.txt').read().strip()=='CYCLE'",
     {"py": "import json\ndef topo(g):\n    o,seen=[],{}\n    def v(n):\n        if seen.get(n)==1: raise ValueError\n        if seen.get(n)==2: return\n        seen[n]=1\n        for d in g[n]: v(d)\n        seen[n]=2; o.append(n)\n    for n in g: v(n)\n    return o\nopen('ordre.txt','w').write('\\n'.join(topo(json.load(open('taches.json')))))\ntry: r='\\n'.join(topo(json.load(open('taches2.json'))))\nexcept ValueError: r='CYCLE'\nopen('ordre2.txt','w').write(r)"})

# a7 — travail sur plusieurs fichiers d'un paquet existant
task("a7", "Le paquet geo/ contient distance.py avec haversine(p, q) (points = (latitude, longitude) en degrés, résultat "
     "en km). Ajoute dans un nouveau fichier geo/recherche.py une fonction dans_le_rayon(centre, points, rayon_km) "
     "qui retourne la liste des (nom, distance_km arrondie à 1 décimale) des points situés à rayon_km ou moins du "
     "centre, triée par distance croissante puis par nom. `points` est un dict nom -> (lat, lon). Réutilise "
     "haversine, ne la réécris pas. Exporte aussi dans_le_rayon depuis geo/__init__.py.",
     {"geo/__init__.py": "from .distance import haversine\n",
      "geo/distance.py": "from math import radians, sin, cos, asin, sqrt\n\n\ndef haversine(p, q):\n    \"\"\"Distance orthodromique en km entre deux points (lat, lon) en degrés.\"\"\"\n    la1, lo1, la2, lo2 = map(radians, (*p, *q))\n    a = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2\n    return 2 * 6371.0 * asin(sqrt(a))\n"},
     "import geo, geo.recherche, inspect\nfrom geo import dans_le_rayon, haversine\nv={'Lyon':(45.764,4.8357),'Villeurbanne':(45.7667,4.8833),'Paris':(48.8566,2.3522),'Grenoble':(45.1885,5.7245),'Bron':(45.7333,4.9167)}\n"
     "r=dans_le_rayon((45.764,4.8357),v,100)\nassert [n for n,_ in r]==['Lyon','Villeurbanne','Bron','Grenoble'], r\nassert r[0][1]==0.0 and r[3][1]==round(haversine((45.764,4.8357),v['Grenoble']),1)\n"
     "assert dans_le_rayon((0,0),v,10)==[]\nassert dans_le_rayon((0,0),{'b':(0,0),'a':(0,0)},1)==[('a',0.0),('b',0.0)]\n"
     "src=inspect.getsource(geo.recherche)\nassert 'haversine' in src and 'asin' not in src",
     {"geo/recherche.py": "from .distance import haversine\n\ndef dans_le_rayon(centre, points, rayon_km):\n    r=[(n,haversine(centre,p)) for n,p in points.items()]\n    return sorted(((n,round(d,1)) for n,d in r if d<=rayon_km), key=lambda x:(x[1],x[0]))\n",
      "geo/__init__.py": "from .distance import haversine\nfrom .recherche import dans_le_rayon\n"})

# a8 — fusion profonde de configurations
task("a8", "Fusionne base.json et surcharge.json dans fusion.json selon ces règles : les objets sont fusionnés "
     "récursivement ; pour une liste présente des deux côtés, on garde les éléments de base puis ceux de surcharge "
     "absents de base (sans doublon, ordre conservé) ; pour tout autre cas la valeur de surcharge remplace celle de "
     "base ; une valeur null dans surcharge SUPPRIME la clé. Les clés absentes de surcharge sont conservées.",
     {"base.json": json.dumps({"nom": "fygo", "ports": [80, 443], "db": {"hote": "localhost", "port": 5432, "options": {"ssl": False, "pool": 5}}, "debug": True, "tags": ["a", "b"], "limites": {"cpu": 2}}),
      "surcharge.json": json.dumps({"ports": [443, 8080], "db": {"port": 6432, "options": {"ssl": True, "pool": None}}, "debug": None, "tags": "aucun", "limites": {"ram": [1, 2]}, "nouveau": {"x": None, "y": 1}})},
     "import json\nd=json.load(open('fusion.json'))\nassert d=={'nom':'fygo','ports':[80,443,8080],'db':{'hote':'localhost','port':6432,'options':{'ssl':True}},'tags':'aucun','limites':{'cpu':2,'ram':[1,2]},'nouveau':{'y':1}}, d",
     {"py": "import json\ndef m(a,b):\n    if isinstance(a,dict) and isinstance(b,dict):\n        r=dict(a)\n        for k,v in b.items():\n            if v is None: r.pop(k,None)\n            elif k in r: r[k]=m(r[k],v)\n            else: r[k]=m({},v) if isinstance(v,dict) else v\n        return r\n    if isinstance(a,list) and isinstance(b,list): return a+[x for x in b if x not in a]\n    return b\njson.dump(m(json.load(open('base.json')),json.load(open('surcharge.json'))),open('fusion.json','w'))"})

# a9 — faire passer des tests visibles sans les modifier, avec cas cachés supplémentaires
task("a9", "dates.py est bogué et test_dates.py échoue. Corrige dates.py (sans modifier test_dates.py) pour que "
     "`python3 -m unittest test_dates` réussisse — exécute les tests pour le vérifier. Les fonctions doivent être "
     "correctes en général, pas seulement pour les cas du test.",
     {"dates.py": "def bissextile(annee):\n    return annee % 4 == 0\n\n\ndef jours_dans_mois(annee, mois):\n    if mois == 2:\n        return 29 if bissextile(annee) else 28\n    return 30 if mois in (4, 6, 9, 10) else 31\n\n\ndef lendemain(annee, mois, jour):\n    \"\"\"Retourne (annee, mois, jour) du jour suivant ; ValueError si la date donnée n'existe pas.\"\"\"\n    if jour < jours_dans_mois(annee, mois):\n        return annee, mois, jour + 1\n    if mois < 12:\n        return annee, mois + 1, 1\n    return annee, 1, 1\n",
      "test_dates.py": "import unittest\nfrom dates import bissextile, jours_dans_mois, lendemain\n\n\nclass T(unittest.TestCase):\n    def test_bissextile(self):\n        self.assertTrue(bissextile(2024))\n        self.assertFalse(bissextile(1900))\n        self.assertTrue(bissextile(2000))\n\n    def test_mois(self):\n        self.assertEqual(jours_dans_mois(2023, 11), 30)\n        self.assertEqual(jours_dans_mois(2023, 10), 31)\n\n    def test_lendemain(self):\n        self.assertEqual(lendemain(2023, 12, 31), (2024, 1, 1))\n        self.assertEqual(lendemain(2024, 2, 28), (2024, 2, 29))\n        with self.assertRaises(ValueError):\n            lendemain(2023, 2, 30)\n"},
     "import datetime, itertools\nfrom dates import bissextile, jours_dans_mois, lendemain\nsrc=open('test_dates.py').read()\nassert 'lendemain(2023, 2, 30)' in src and 'bissextile(1900)' in src\n"
     "for y in (1900,2000,2023,2024,2100):\n    assert bissextile(y)==(y%4==0 and (y%100!=0 or y%400==0)), y\n"
     "    d=datetime.date(y,1,1)\n    while d.year==y:\n        n=d+datetime.timedelta(days=1)\n        assert lendemain(d.year,d.month,d.day)==(n.year,n.month,n.day), d\n        d=n\n"
     "for bad in ((2023,2,29),(2023,13,1),(2023,0,1),(2023,4,31),(2023,1,0)):\n    try: lendemain(*bad)\n    except ValueError: pass\n    else: raise AssertionError(bad)",
     {"dates.py": "def bissextile(a):\n    return a%4==0 and (a%100!=0 or a%400==0)\n\ndef jours_dans_mois(a,m):\n    if not 1<=m<=12: raise ValueError\n    if m==2: return 29 if bissextile(a) else 28\n    return 30 if m in (4,6,9,11) else 31\n\ndef lendemain(a,m,j):\n    if not 1<=j<=jours_dans_mois(a,m): raise ValueError\n    if j<jours_dans_mois(a,m): return a,m,j+1\n    if m<12: return a,m+1,1\n    return a+1,1,1\n"})

# a10 — rapport à partir de deux sources à croiser
task("a10", "employes.csv (id,nom,service,salaire) et absences.json (liste de {\"id\", \"jours\"}, un employé peut y "
     "apparaître plusieurs fois, certains id sont inconnus et à ignorer). Écris rapport.json : pour chaque service, "
     "{\"effectif\": n, \"salaire_median\": nombre, \"jours_absence\": total, \"plus_absent\": nom de l'employé du service "
     "ayant le plus de jours d'absence (ordre alphabétique en cas d'égalité ; null si personne n'a été absent)}. "
     "Les services sont les clés de l'objet.",
     {"employes.csv": "[texte retiré par précaution]\n",
      "absences.json": json.dumps([{"id": 2, "jours": 3}, {"id": 1, "jours": 1}, {"id": 2, "jours": 2}, {"id": 7, "jours": 5}, {"id": 99, "jours": 30}, {"id": 4, "jours": 2}, {"id": 5, "jours": 2}])},
     "import json\nd=json.load(open('rapport.json'))\nassert d=={'Tech':{'effectif':4,'salaire_median':4050,'jours_absence':11,'plus_absent':'Bob'},'Vente':{'effectif':2,'salaire_median':3200,'jours_absence':4,'plus_absent':'David'},'RH':{'effectif':1,'salaire_median':3600,'jours_absence':0,'plus_absent':None}}, d",
     {"py": "import csv,json,statistics\ne=list(csv.DictReader(open('employes.csv')))\nab={}\nfor a in json.load(open('absences.json')): ab[a['id']]=ab.get(a['id'],0)+a['jours']\nr={}\nfor s in dict.fromkeys(x['service'] for x in e):\n    m=[x for x in e if x['service']==s]\n    j={x['nom']:ab.get(int(x['id']),0) for x in m}\n    top=min((n for n in j if j[n]==max(j.values())),default=None) if max(j.values())>0 else None\n    r[s]={'effectif':len(m),'salaire_median':statistics.median(int(x['salaire']) for x in m),'jours_absence':sum(j.values()),'plus_absent':top}\njson.dump(r,open('rapport.json','w'))"})


# ======================= jeu de contrôle (b*) =======================

task("b1", "users.json contient une liste d'utilisateurs imbriqués. Écris users.csv (en-tête : id,name,city,tags) trié par "
     "id croissant ; city vient de address.city (vide si absente) ; tags est la liste jointe par « | ». Le CSV doit être "
     "valide (un champ contenant une virgule est entre guillemets).",
     {"users.json": json.dumps([{"id": 3, "name": "Zoé", "address": {"city": "Lyon"}, "tags": ["a", "b"]}, {"id": 1, "name": "Ali", "address": {"city": "Paris"}, "tags": []}, {"id": 2, "name": "Li, Wei", "address": {}, "tags": ["x"]}], ensure_ascii=False)},
     """import csv
rows=list(csv.DictReader(open('users.csv', newline='', encoding='utf-8')))
assert rows==[{'id':'1','name':'Ali','city':'Paris','tags':''},{'id':'2','name':'Li, Wei','city':'','tags':'x'},{'id':'3','name':'Zoé','city':'Lyon','tags':'a|b'}], rows""",
     {"py": """import json,csv
u=sorted(json.load(open('users.json',encoding='utf-8')),key=lambda x:x['id'])
w=csv.writer(open('users.csv','w',newline='',encoding='utf-8'))
w.writerow(['id','name','city','tags'])
for x in u: w.writerow([x['id'],x['name'],x.get('address',{}).get('city',''),'|'.join(x.get('tags',[]))])"""})

task("b2", "Crée slug.py avec slugify(texte, max_len=None). Règles : minuscules ; accents retirés (é→e, ç→c) ; œ→oe, æ→ae, "
     "ß→ss ; toute suite de caractères autres que a-z et 0-9 devient un seul « - » ; pas de « - » au début ni à la fin. "
     "Si max_len est donné et que le résultat est plus long : garder le plus de mots entiers possible sans dépasser "
     "max_len ; si le premier mot dépasse à lui seul max_len, le couper à max_len caractères.",
     {},
     """from slug import slugify as s
assert s("Élève très Doué !")=="eleve-tres-doue"
assert s("  --Cœur de l'œuvre__2024 ")=="coeur-de-l-oeuvre-2024"
assert s("Straße")=="strasse" and s("Æther")=="aether"
assert s("")=="" and s("???")==""
assert s("un deux trois",7)=="un-deux" and s("un deux trois",6)=="un" and s("un deux",7)=="un-deux"
assert s("anticonstitutionnel",5)=="antic"
assert s("Garçon, 3 cafés !",100)=="garcon-3-cafes" """,
     {"slug.py": """import unicodedata,re
def slugify(t,max_len=None):
    for a,b in (('œ','oe'),('Œ','oe'),('æ','ae'),('Æ','ae'),('ß','ss')): t=t.replace(a,b)
    t=unicodedata.normalize('NFKD',t).encode('ascii','ignore').decode().lower()
    w=[x for x in re.split(r'[^a-z0-9]+',t) if x]
    s='-'.join(w)
    if max_len is None or len(s)<=max_len: return s
    if len(w[0])>max_len: return w[0][:max_len]
    out=w[0]
    for x in w[1:]:
        if len(out)+1+len(x)>max_len: break
        out+='-'+x
    return out
"""})

task("b3", "Crée creneaux.py avec creneaux_libres(occupes, debut, fin, duree_min). `occupes` est une liste de (début, fin) "
     "en minutes, éventuellement non triée, avec chevauchements, et pouvant déborder de la plage [debut, fin]. Retourne la "
     "liste triée des intervalles libres (début, fin) inclus dans [debut, fin] et de longueur au moins duree_min.",
     {},
     """from creneaux import creneaux_libres as f
t=lambda r:[tuple(x) for x in r]
assert t(f([(60,120),(100,180),(300,330)],0,480,30))==[(0,60),(180,300),(330,480)]
assert t(f([],0,60,30))==[(0,60)] and t(f([(0,60)],0,60,1))==[]
assert t(f([(-50,10),(50,500)],0,100,30))==[(10,50)]
assert t(f([(10,20)],0,100,15))==[(20,100)]
assert t(f([(30,40),(10,20)],0,50,10))==[(0,10),(20,30),(40,50)]
assert t(f([(0,10),(5,8),(8,30)],0,40,10))==[(30,40)]""",
     {"creneaux.py": """def creneaux_libres(occupes, debut, fin, duree_min):
    r,c=[],debut
    for a,b in sorted(occupes):
        a,b=max(a,debut),min(b,fin)
        if a>=b and not (a==b): continue
        if a-c>=duree_min and a>c: r.append((c,a))
        c=max(c,b)
    if fin-c>=duree_min and fin>c: r.append((c,fin))
    return r
"""})

COUPER = '''def couper(texte, largeur):
    """Découpe texte en lignes d'au plus `largeur` caractères sans couper les mots.

    Les mots sont séparés par des espaces quelconques (plusieurs espaces = un séparateur).
    Un mot plus long que `largeur` est coupé en morceaux de `largeur` caractères, chacun sur
    sa propre ligne ; le dernier morceau, s'il est plus court, peut être suivi d'autres mots.
    Les mots d'une ligne sont séparés par un seul espace ; pas d'espace en début ou fin de ligne.
    Retourne la liste des lignes ; texte vide ou blanc -> [] ; largeur < 1 -> ValueError.
    """
    lignes, courante = [], ""
    for mot in texte.split(" "):
        if len(courante) + len(mot) > largeur:
            lignes.append(courante)
            courante = mot
        else:
            courante += " " + mot
    return lignes
'''
task("b5", "texte.py contient couper(texte, largeur) dont le comportement attendu est décrit par sa docstring ; "
     "l'implémentation est fausse. Corrige-la pour respecter exactement la docstring et vérifie en exécutant du code.",
     {"texte.py": COUPER},
     """from texte import couper as c
assert c("le chat dort",7)==["le chat","dort"]
assert c("a b c",1)==["a","b","c"]
assert c("  deux   espaces ",20)==["deux espaces"]
assert c("",5)==[] and c("   ",5)==[]
assert c("abcdefghij",4)==["abcd","efgh","ij"]
assert c("ab abcdefghij z",4)==["ab","abcd","efgh","ij z"]
assert c("un deux",7)==["un deux"] and c("un deux",6)==["un","deux"]
assert c("abcdefgh",4)==["abcd","efgh"]
try: c("a",0)
except ValueError: pass
else: raise AssertionError""",
     {"texte.py": """def couper(texte, largeur):
    if largeur<1: raise ValueError
    lignes,c=[],""
    for mot in texte.split():
        while len(mot)>largeur:
            if c: lignes.append(c); c=""
            lignes.append(mot[:largeur]); mot=mot[largeur:]
        if not mot: continue
        if not c: c=mot
        elif len(c)+1+len(mot)<=largeur: c+=" "+mot
        else: lignes.append(c); c=mot
    if c: lignes.append(c)
    return lignes
"""})

task("b6", "schema.sql et data.sql décrivent une petite base. Charge-les dans une base SQLite en mémoire (module sqlite3) et "
     "écris top.json : la liste des 3 clients ayant le plus grand total de commandes au statut 'payee', sous la forme "
     "[{\"client\": nom, \"total\": nombre arrondi à 2 décimales}], par total décroissant puis nom alphabétique. Les clients "
     "sans commande payée sont exclus.",
     {"schema.sql": "CREATE TABLE clients(id INTEGER PRIMARY KEY, nom TEXT NOT NULL);\nCREATE TABLE commandes(id INTEGER PRIMARY KEY, client_id INTEGER REFERENCES clients(id), montant REAL, statut TEXT);\n",
      "data.sql": "INSERT INTO clients VALUES (1,'Ana'),(2,'Ben'),(3,'Cléo'),(4,'Dan'),(5,'Eve');\nINSERT INTO commandes(client_id,montant,statut) VALUES (5,150.5,'payee'),(1,100,'payee'),(1,50.5,'payee'),(1,999,'annulee'),(2,150.5,'payee'),(3,20,'payee'),(3,30,'en_attente'),(4,500,'annulee');\n"},
     """import json
d=json.load(open('top.json',encoding='utf-8'))
assert d==[{'client':'Ana','total':150.5},{'client':'Ben','total':150.5},{'client':'Eve','total':150.5}], d""",
     {"py": """import sqlite3,json
db=sqlite3.connect(':memory:')
db.executescript(open('schema.sql').read()+open('data.sql').read())
r=db.execute("SELECT nom, ROUND(SUM(montant),2) t FROM commandes JOIN clients ON clients.id=client_id WHERE statut='payee' GROUP BY nom ORDER BY t DESC, nom LIMIT 3").fetchall()
json.dump([{'client':n,'total':t} for n,t in r],open('top.json','w'))"""})

task("b7", "Convertis config.ini en config.json. Règles : chaque section devient un objet ; un nom de section « a.b » désigne "
     "l'objet b imbriqué dans a ; les lignes commençant par ; ou # sont des commentaires. Types des valeurs : entier, "
     "nombre décimal, booléen (true/false/yes/no, casse indifférente), valeur vide -> null, valeur contenant une virgule -> "
     "liste de chaînes sans espaces autour, sinon chaîne.",
     {"config.ini": "; commentaire\n[serveur]\nhote = example.org\nport = 8080\ndebug = True\nratio = 0.75\n# autre commentaire\n\n[chemins]\nracine = /srv/app\nvide =\nliste = a, b ,c\n\n[serveur.tls]\nactif = no\nversion = 1.3\n"},
     """import json
d=json.load(open('config.json'))
assert d=={'serveur':{'hote':'example.org','port':8080,'debug':True,'ratio':0.75,'tls':{'actif':False,'version':1.3}},'chemins':{'racine':'/srv/app','vide':None,'liste':['a','b','c']}}, d
assert type(d['serveur']['port']) is int""",
     {"py": """import json
def conv(v):
    v=v.strip()
    if v=='': return None
    if v.lower() in ('true','yes'): return True
    if v.lower() in ('false','no'): return False
    if ',' in v: return [x.strip() for x in v.split(',')]
    for f in (int,float):
        try: return f(v)
        except ValueError: pass
    return v
r,cur={},None
for l in open('config.ini'):
    l=l.strip()
    if not l or l[0] in ';#': continue
    if l[0]=='[':
        cur=r
        for part in l[1:-1].split('.'): cur=cur.setdefault(part,{})
    else:
        k,v=l.split('=',1); cur[k.strip()]=conv(v)
json.dump(r,open('config.json','w'))"""})

task("b8", "Crée calc.py avec calc(expr) qui évalue une expression arithmétique : nombres entiers ou décimaux, + - * /, "
     "parenthèses, moins unaire, espaces libres, priorités usuelles, associativité à gauche. Expression invalide -> "
     "ValueError ; division par zéro -> ZeroDivisionError. Interdiction d'utiliser eval, exec ou le module ast : écris un "
     "véritable analyseur.",
     {},
     """from calc import calc
assert calc("1+2*3")==7 and calc("(1+2)*3")==9 and calc("-3+5")==2 and calc("2*-3")==-6
assert calc("10/4")==2.5 and calc(" 2 * ( 3 + 4 ) - -1 ")==15 and calc("2-3-4")==-5 and calc("8/2/2")==2
assert calc("1.5*2")==3 and calc("-(2+3)*2")==-10 and calc("((7))")==7
for bad in ("","2+","(1+2","2 3","a+1","1+*2","1+2)","()"):
    try: calc(bad)
    except ValueError: pass
    else: raise AssertionError(bad)
try: calc("1/(2-2)")
except ZeroDivisionError: pass
else: raise AssertionError
src=open('calc.py').read()
assert 'eval(' not in src and 'exec(' not in src and 'import ast' not in src and 'from ast' not in src""",
     {"calc.py": """import re
def calc(expr):
    tok=re.findall(r'\\s*(\\d+\\.\\d+|\\d+|[-+*/()])\\s*',expr)
    if ''.join(tok)!=re.sub(r'\\s+','',expr) or not tok: raise ValueError(expr)
    if re.search(r'\\d\\s+\\d',expr): raise ValueError(expr)
    pos=0
    def peek(): return tok[pos] if pos<len(tok) else None
    def take():
        nonlocal pos
        pos+=1; return tok[pos-1]
    def atom():
        t=peek()
        if t is None: raise ValueError
        if t=='-': take(); return -atom()
        if t=='(':
            take(); v=add()
            if peek()!=')': raise ValueError
            take(); return v
        if t[0].isdigit(): take(); return float(t) if '.' in t else int(t)
        raise ValueError
    def mul():
        v=atom()
        while peek() in ('*','/'):
            o=take(); r=atom(); v=v*r if o=='*' else v/r
        return v
    def add():
        v=mul()
        while peek() in ('+','-'):
            o=take(); r=mul(); v=v+r if o=='+' else v-r
        return v
    v=add()
    if pos!=len(tok): raise ValueError
    return v
"""})

COMPTE = '''class Compte:
    """Compte bancaire.

    Compte(solde=0, decouvert_autorise=0)
    deposer(montant), retirer(montant), virer(vers, montant) : montant <= 0 -> ValueError.
    Un retrait ou un virement qui ferait passer le solde sous -decouvert_autorise lève
    ValueError et ne modifie rien (ni solde, ni historique, ni compte destinataire).
    historique : liste propre à chaque compte de tuples ("depot" | "retrait" |
    "virement_sortant" | "virement_entrant", montant), dans l'ordre des opérations réussies.
    """
    historique = []

    def __init__(self, solde=0, decouvert_autorise=0):
        self.solde = solde
        self.decouvert_autorise = decouvert_autorise

    def deposer(self, montant):
        self.solde += montant
        self.historique.append(("depot", montant))

    def retirer(self, montant):
        self.solde -= montant
        if self.solde < 0:
            raise ValueError("fonds insuffisants")
        self.historique.append(("retrait", montant))

    def virer(self, vers, montant):
        vers.deposer(montant)
        self.retirer(montant)
'''
task("b9", "compte.py est bogué et test_compte.py échoue. Corrige compte.py (sans modifier test_compte.py) pour respecter "
     "exactement la docstring de la classe ; exécute `python3 -m unittest test_compte` pour vérifier. La classe doit être "
     "correcte en général, pas seulement pour les cas du test.",
     {"compte.py": COMPTE,
      "test_compte.py": "import unittest\nfrom compte import Compte\n\n\nclass T(unittest.TestCase):\n    def test_depot_retrait(self):\n        c = Compte(100)\n        c.deposer(50)\n        c.retirer(30)\n        self.assertEqual(c.solde, 120)\n        self.assertEqual(c.historique, [('depot', 50), ('retrait', 30)])\n\n    def test_refus(self):\n        c = Compte(10)\n        with self.assertRaises(ValueError):\n            c.retirer(11)\n        self.assertEqual(c.solde, 10)\n\n    def test_historiques_separes(self):\n        a, b = Compte(), Compte()\n        a.deposer(1)\n        self.assertEqual(b.historique, [])\n"},
     """from compte import Compte
a,b=Compte(100,50),Compte()
a.retirer(140); assert a.solde==-40
try: a.retirer(11)
except ValueError: pass
else: raise AssertionError
assert a.solde==-40 and a.historique==[('retrait',140)]
a.retirer(10); assert a.solde==-50
for op in (lambda:a.deposer(0),lambda:a.deposer(-5),lambda:a.retirer(0),lambda:a.virer(b,-1),lambda:a.virer(b,1)):
    try: op()
    except ValueError: pass
    else: raise AssertionError
assert b.solde==0 and b.historique==[] and a.solde==-50
a.deposer(200); a.virer(b,100)
assert a.solde==50 and b.solde==100
assert a.historique==[('retrait',140),('retrait',10),('depot',200),('virement_sortant',100)], a.historique
assert b.historique==[('virement_entrant',100)], b.historique
assert 'b.historique, []' in open('test_compte.py').read()""",
     {"compte.py": """class Compte:
    def __init__(self, solde=0, decouvert_autorise=0):
        self.solde=solde; self.decouvert_autorise=decouvert_autorise; self.historique=[]
    def _ok(self,m):
        if m<=0: raise ValueError('montant invalide')
    def _fonds(self,m):
        if self.solde-m < -self.decouvert_autorise: raise ValueError('fonds insuffisants')
    def deposer(self,m):
        self._ok(m); self.solde+=m; self.historique.append(('depot',m))
    def retirer(self,m):
        self._ok(m); self._fonds(m); self.solde-=m; self.historique.append(('retrait',m))
    def virer(self,vers,m):
        self._ok(m); self._fonds(m)
        self.solde-=m; vers.solde+=m
        self.historique.append(('virement_sortant',m)); vers.historique.append(('virement_entrant',m))
"""})

task("b10", "contacts.csv (colonnes nom,email,date au format AAAA-MM-JJ) contient des doublons. Normalise chaque email : "
     "espaces retirés, minuscules, suppression dans la partie locale de tout ce qui suit un « + », et — uniquement pour le "
     "domaine gmail.com — suppression des points de la partie locale. Ignore les lignes dont l'email n'a pas de « @ ». Pour "
     "chaque email normalisé garde la ligne de date la plus ancienne. Écris propre.csv (en-tête nom,email,date ; email "
     "normalisé) trié par date puis par email.",
     {"contacts.csv": "[texte retiré par précaution]\n"},
     """import csv
r=[tuple(x) for x in csv.reader(open('propre.csv',newline='',encoding='utf-8'))]
assert r==[('nom','email','date'),('Dee','dee@ex.org','2022-05-05'),('Ana L','adresse@example.net','2023-12-15'),('Bobby','bob.smith@ex.org','2024-01-09'),('Bob2','bobsmith@ex.org','2024-02-01')], r""",
     {"py": """import csv
best={}
for x in csv.DictReader(open('contacts.csv',encoding='utf-8')):
    e=x['email'].replace(' ','').lower()
    if '@' not in e: continue
    l,d=e.split('@',1); l=l.split('+')[0]
    if d=='gmail.com': l=l.replace('.','')
    e=l+'@'+d
    if e not in best or x['date']<best[e][2]: best[e]=(x['nom'],e,x['date'])
w=csv.writer(open('propre.csv','w',newline='',encoding='utf-8')); w.writerow(['nom','email','date'])
for row in sorted(best.values(),key=lambda r:(r[2],r[1])): w.writerow(row)"""})

task("b11", "temps.csv (colonnes date,temp) contient une ligne par jour consécutif ; certaines températures sont vides. Écris "
     "moyennes.csv (en-tête date,moyenne) avec, pour chaque jour, la moyenne des températures disponibles parmi ce jour et "
     "les deux jours précédents du fichier (moins au début du fichier), arrondie à 1 décimale ; les valeurs vides sont "
     "ignorées ; si aucune valeur n'est disponible dans la fenêtre, la moyenne est vide.",
     {"temps.csv": "date,temp\n2026-01-01,10.0\n2026-01-02,12.0\n2026-01-03,\n2026-01-04,15.4\n2026-01-05,14.6\n2026-01-06,\n2026-01-07,\n2026-01-08,\n"},
     """import csv
r=list(csv.DictReader(open('moyennes.csv',newline='')))
assert [x['date'] for x in r]==['2026-01-0%d'%i for i in range(1,9)]
got=[None if x['moyenne'].strip()=='' else float(x['moyenne']) for x in r]
assert got==[10.0,11.0,11.0,13.7,15.0,15.0,14.6,None], got""",
     {"py": """import csv
rows=list(csv.DictReader(open('temps.csv')))
w=csv.writer(open('moyennes.csv','w',newline='')); w.writerow(['date','moyenne'])
for i,x in enumerate(rows):
    v=[float(y['temp']) for y in rows[max(0,i-2):i+1] if y['temp'].strip()]
    w.writerow([x['date'], round(sum(v)/len(v),1) if v else ''])"""})

task("b12", "arbre.json décrit une arborescence : un dossier est {\"name\", \"children\": […]}, un fichier {\"name\", \"size\"}. La "
     "racine s'appelle « / ». Écris gros.json : les 3 dossiers (racine exclue) de plus grande taille cumulée (somme de "
     "tous les fichiers qu'ils contiennent, à toute profondeur), sous la forme [{\"chemin\": \"/a/b\", \"taille\": n}], par "
     "taille décroissante puis chemin alphabétique.",
     {"arbre.json": json.dumps({"name": "/", "children": [{"name": "a", "children": [{"name": "f1", "size": 100}, {"name": "b", "children": [{"name": "f2", "size": 300}, {"name": "c", "children": [{"name": "f3", "size": 50}]}]}, {"name": "d", "children": [{"name": "f4", "size": 10}]}]}, {"name": "e", "children": [{"name": "f5", "size": 350}]}, {"name": "g", "children": []}, {"name": "f6", "size": 5}]})},
     """import json
d=json.load(open('gros.json'))
assert d==[{'chemin':'/a','taille':460},{'chemin':'/a/b','taille':350},{'chemin':'/e','taille':350}], d""",
     {"py": """import json
out=[]
def walk(n,path):
    if 'size' in n: return n['size']
    t=sum(walk(c,path+'/'+c['name'] if path!='/' else '/'+c['name']) for c in n['children'])
    if path!='/': out.append({'chemin':path,'taille':t})
    return t
walk(json.load(open('arbre.json')),'/')
json.dump(sorted(out,key=lambda x:(-x['taille'],x['chemin']))[:3],open('gros.json','w'))"""})

task("b13", "versions.txt contient un numéro de version par ligne. Écris triees.txt avec les versions valides triées par ordre "
     "croissant selon la précédence SemVer 2.0.0 : MAJEUR.MINEUR.CORRECTIF numériques ; une pré-version (« -alpha.1 ») "
     "précède la version normale ; identifiants de pré-version comparés un à un, numériquement s'ils sont numériques, les "
     "numériques avant les alphanumériques, et à préfixe égal la plus courte d'abord ; les métadonnées de build (« +… ») "
     "n'influent pas sur l'ordre. À précédence égale, conserver l'ordre d'apparition. Les lignes sont recopiées telles "
     "quelles ; les lignes qui ne sont pas des versions SemVer complètes sont écartées.",
     {"versions.txt": "2.0.0\n1.0.0-beta.11\n1.0.0\n1.2\n1.0.0-alpha.beta\n1.10.0\n1.0.0-rc.1\nv3\n1.0.0+build5\n1.0.0-alpha\n1.2.0\n1.0.0-beta.2\n1.0.0-alpha.1\n1.0.0-beta\n"},
     """got=[l.strip() for l in open('triees.txt') if l.strip()]
assert got==['1.0.0-alpha','1.0.0-alpha.1','1.0.0-alpha.beta','1.0.0-beta','1.0.0-beta.2','1.0.0-beta.11','1.0.0-rc.1','1.0.0','1.0.0+build5','1.2.0','1.10.0','2.0.0'], got""",
     {"py": """import re
def key(v):
    m=re.fullmatch(r'(\\d+)\\.(\\d+)\\.(\\d+)(?:-([0-9A-Za-z.-]+))?(?:\\+[0-9A-Za-z.-]+)?',v)
    if not m: return None
    pre=m.group(4)
    p=[(0,int(x),'') if x.isdigit() else (1,0,x) for x in pre.split('.')] if pre else []
    return (int(m.group(1)),int(m.group(2)),int(m.group(3)),0 if pre else 1,p)
vs=[l.strip() for l in open('versions.txt') if l.strip()]
open('triees.txt','w').write('\\n'.join(sorted((v for v in vs if key(v)),key=key))+'\\n')"""})

task("b14", "sessions.log contient des lignes « HH:MM utilisateur login|logout » dans l'ordre chronologique. Écris durees.json : "
     "objet utilisateur -> nombre total de minutes de session. Règles : un login alors qu'une session est déjà ouverte est "
     "ignoré ; un logout sans session ouverte est ignoré ; une session encore ouverte à la fin est close à 18:00 ; un "
     "utilisateur sans aucune session n'apparaît pas.",
     {"sessions.log": "[texte retiré par précaution]\n"},
     """import json
d=json.load(open('durees.json'))
assert d=={'ana':495,'bob':150,'dan':15}, d""",
     {"py": """import json
op,tot={},{}
m=lambda t:int(t[:2])*60+int(t[3:])
for l in open('sessions.log'):
    t,u,a=l.split()
    if a=='login':
        if u not in op: op[u]=m(t)
    elif u in op: tot[u]=tot.get(u,0)+m(t)-op.pop(u)
for u,s in op.items(): tot[u]=tot.get(u,0)+1080-s
json.dump(tot,open('durees.json','w'))"""})


def verify() -> int:
    """Rejoue chaque solution de référence, puis vérifie que l'état de départ ÉCHOUE bien."""
    import subprocess, tempfile
    bad = 0
    for t in T:
        for label, apply_ref, expect in (("référence", True, True), ("état initial", False, False)):
            with tempfile.TemporaryDirectory() as d:
                for name, content in t["files"].items():
                    p = Path(d, name); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
                if apply_ref:
                    for name, content in t["ref"].items():
                        if name == "py":
                            subprocess.run([sys.executable, "-I", "-c", content], cwd=d, check=True, timeout=30)
                        else:
                            p = Path(d, name); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
                try:
                    ok = subprocess.run([sys.executable, "-c", t["check"]], cwd=d, capture_output=True, timeout=30).returncode == 0
                except subprocess.TimeoutExpired:
                    ok = False
                good = ok == expect
                bad += not good
                print(f"{t['id']:4} {label:13} {'conforme' if good else 'ANOMALIE'}")
    return bad


if __name__ == "__main__":
    if "--verify" in sys.argv:
        sys.exit(1 if verify() else 0)
    (HERE / "agentic.json").write_text(json.dumps([{k: v for k, v in t.items() if k != "ref"} for t in T], ensure_ascii=False, indent=1))
    print(f"{len(T)} tâches écrites")
