#!/usr/bin/env python3
"""Tirage des extraits candidats du jeu n° 14 (protocole palier 5). Lecture seule de la COPIE de la base.
Usage : python3 evals/tirage_jeu12.py BASE N [GRAINE]   (graine utilisée : 20261128 pour toutes les bases, oracles des jeux 1 à 12 exclus ; veille-ia écartée, exclue du choix automatique ; choix des extraits retenus : à la main)."""
import json,random,sqlite3,glob,sys
from pathlib import Path
E=Path(__file__).resolve().parent
import os
sys.path.insert(0, str(E))
from fiab2_score import base_evaluee            # M1-C (M1-R3) : base désignée explicitement, jamais la production
c=sqlite3.connect(f'file:{base_evaluee()}?mode=ro',uri=True)
old=set()
for p in list(E.glob('validation_set*.json'))+[E/'audit_set.json',E/'assistant_v08_heldout.json',E/'base_choice_dev.json']:
    if not p.exists() or 'independance' in p.name: continue
    d=json.load(open(p)); d=d.get('questions',d) if isinstance(d,dict) else d
    for q in d:
        if isinstance(q,dict): old|=set(q.get('oracle') or [])
excl=set()
for i in old:
    r=c.execute('select doc_id,n from kb_chunks where id=?',(i,)).fetchone()
    if r:
        for x in c.execute('select id from kb_chunks where doc_id=? and abs(n-?)<=2',r): excl.add(x[0])
print('oracles anciens',len(old),'exclus avec voisins',len(excl),file=sys.stderr)
rnd=random.Random(int(sys.argv[3]) if len(sys.argv)>3 else 20261128)
kb=sys.argv[1]; n=int(sys.argv[2])
if kb=='veille-ia': sys.exit('veille-ia est écartée du tirage (exclue du choix automatique)')
ids=[r[0] for r in c.execute('select id from kb_chunks where kb=? and length(text)>400 order by id',(kb,)) if r[0] not in excl]
for i in rnd.sample(ids,n):
    d,t,s=c.execute('select doc_id,text,section from kb_chunks where id=?',(i,)).fetchone()
    print(f'=== {i} [{kb}] doc={d} sec={s}\n{t[:420].replace(chr(10),' ')}\n')
