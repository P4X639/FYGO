#!/usr/bin/env python3
"""Tirage des extraits candidats du jeu n° 7 (protocole palier 5). Lecture seule de la COPIE de la base.
Usage : python3 evals/tirage_jeu7.py BASE N [GRAINE]   (graines utilisées : 20261123 puis 20261124 ; choix des extraits retenus : à la main)."""
import json,random,sqlite3,glob,sys
from pathlib import Path
E=Path('/home/compte-dev/experiments/fygo-v019-rag/evals')
c=sqlite3.connect('file:/home/compte-dev/experiments/fygo-p5-eval/var/fygo.db?mode=ro',uri=True)
old=set()
for p in list(E.glob('validation_set*.json'))+[E/'audit_set.json',E/'assistant_v08_heldout.json']:
    if not p.exists() or p.name=='validation_set_7.json': continue
    d=json.load(open(p)); d=d.get('questions',d) if isinstance(d,dict) else d
    for q in d:
        if isinstance(q,dict): old|=set(q.get('oracle') or [])
excl=set()
for i in old:
    r=c.execute('select doc_id,n from kb_chunks where id=?',(i,)).fetchone()
    if r:
        for x in c.execute('select id from kb_chunks where doc_id=? and abs(n-?)<=2',r): excl.add(x[0])
print('oracles anciens',len(old),'exclus avec voisins',len(excl),file=sys.stderr)
rnd=random.Random(int(sys.argv[3]) if len(sys.argv)>3 else 20261123)
kb=sys.argv[1]; n=int(sys.argv[2])
ids=[r[0] for r in c.execute('select id from kb_chunks where kb=? and length(text)>400 order by id',(kb,)) if r[0] not in excl]
for i in rnd.sample(ids,n):
    d,t,s=c.execute('select doc_id,text,section from kb_chunks where id=?',(i,)).fetchone()
    print(f'=== {i} [{kb}] doc={d} sec={s}\n{t[:650]}\n')
