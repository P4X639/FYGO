"""Réindexation parallèle et bascule atomique d'une base RAG (V0.20, docs/V020-FYGO-DOCS.md).

Trois opérations, sans dépendance hors bibliothèque standard :

- `amorcer(principale, preparation, base, fichiers, modele)` : prépare la future version de la base dans un fichier SQLite
  À PART (jamais visible du chat pendant la construction). Les documents inchangés — même chemin relatif (`url`) et même
  empreinte SHA-256 que dans la base en service — y sont COPIÉS avec leurs extraits et leurs vecteurs : ils ne sont pas
  réembarqués. Le reste est ensuite indexé normalement (`Knowledge.add` sur le fichier de préparation). Si le modèle
  d'embedding de la base en service diffère de `modele`, rien n'est copié (réindexation complète).
- `basculer(principale, source, base, archives)` : ARCHIVE d'abord la version en service dans un fichier SQLite autonome
  (`archives/<base>-AAAAMMJJ-HHMMSS.db`, droits 600, manifeste JSON à côté), puis remplace la base par celle de `source`
  en UNE transaction (`BEGIN IMMEDIATE` … `COMMIT`) : un lecteur voit l'ancienne ou la nouvelle version, jamais un
  mélange ; en cas d'erreur, rien n'est changé. Les déclencheurs FTS5 tiennent l'index lexical à jour.
- Retour arrière : `basculer(principale, archive, base, archives)` — la même opération, depuis l'archive ; la version
  remplacée est elle-même archivée, donc le retour arrière est lui aussi réversible.

`etat(db, base)` résume une base (documents, extraits, vecteurs, empreinte des contenus) et vérifie l'index FTS5.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from .knowledge import SCHEMA

DOC_COLS = "kb, source, name, sha256, ts, chars, license, url, meta"
CHUNK_COLS = "kb, n, of, section, text, thash, embedding"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _conn(path: Path, lecture: bool = False) -> sqlite3.Connection:
    uri = f"file:{Path(path)}?mode=ro" if lecture else f"file:{Path(path)}"
    c = sqlite3.connect(uri, uri=True, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=30000")
    return c


def etat(db: Path, base: str) -> dict:
    c = _conn(db, lecture=True)
    try:
        kb = c.execute("SELECT embed_model FROM kb WHERE name=?", (base,)).fetchone()
        docs = c.execute("SELECT url, sha256 FROM kb_docs WHERE kb=? ORDER BY url", (base,)).fetchall()
        n, emb = c.execute("SELECT COUNT(*), COUNT(embedding) FROM kb_chunks WHERE kb=?", (base,)).fetchone()
        empreinte = hashlib.sha256("\n".join(f"{d['url']} {d['sha256']}" for d in docs).encode()).hexdigest()
        return {"base": base, "existe": kb is not None, "modele": kb["embed_model"] if kb else None, "documents": len(docs),
                "extraits": n, "vecteurs": emb, "empreinte_contenus": empreinte}
    finally:
        c.close()


def _fts_ok(c: sqlite3.Connection) -> bool:
    """Contrôle d'intégrité de l'index FTS5 (table à contenu externe) par rapport à kb_chunks."""
    try:
        c.execute("INSERT INTO kb_fts(kb_fts) VALUES('integrity-check')")
        return True
    except sqlite3.DatabaseError:
        return False


def _copier(c: sqlite3.Connection, src: str, dst: str, base: str, source_de=None) -> tuple[int, int]:
    """Copie les documents (et leurs extraits) de `base` du schéma `src` vers `dst` ; nouveaux identifiants.
    `source_de(doc)` : None = document non copié ; sinon le chemin `source` à enregistrer."""
    nd = nc = 0
    for d in c.execute(f"SELECT id, {DOC_COLS} FROM {src}.kb_docs WHERE kb=? ORDER BY id", (base,)).fetchall():
        source = d["source"] if source_de is None else source_de(d)
        if source is None:
            continue
        new = c.execute(f"INSERT INTO {dst}.kb_docs({DOC_COLS}) VALUES(?,?,?,?,?,?,?,?,?)",
                        (d["kb"], source, d["name"], d["sha256"], d["ts"], d["chars"], d["license"], d["url"], d["meta"])).lastrowid
        cur = c.execute(f"INSERT INTO {dst}.kb_chunks(doc_id, {CHUNK_COLS}) SELECT ?, {CHUNK_COLS} FROM {src}.kb_chunks "
                        "WHERE doc_id=? ORDER BY n", (new, d["id"]))
        nd, nc = nd + 1, nc + cur.rowcount
    return nd, nc


def _schema(path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    c = _conn(path)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
    finally:
        c.close()


def amorcer(principale: Path, preparation: Path, base: str, fichiers: dict[str, Path], modele: str | None) -> dict:
    """Crée `preparation` (écrasé s'il existe) et y copie les documents inchangés de `base`. `fichiers` : {chemin relatif :
    chemin absolu} des documents à indexer. Retour : réutilisés, extraits copiés, motif si rien n'est réutilisé."""
    for suffixe in ("", "-wal", "-shm"):
        Path(f"{preparation}{suffixe}").unlink(missing_ok=True)
    Path(preparation).parent.mkdir(parents=True, exist_ok=True)
    _schema(preparation)
    os.chmod(preparation, 0o600)
    c = _conn(preparation)
    try:
        c.execute("ATTACH DATABASE ? AS p", (str(principale),))         # lecture seule en pratique : aucun ordre n'y écrit
        kb = c.execute("SELECT name, description, created, embed_model FROM p.kb WHERE name=?", (base,)).fetchone()
        if kb is None:
            return {"reutilises": 0, "extraits_copies": 0, "motif": "base absente de la base principale"}
        if modele and kb["embed_model"] and kb["embed_model"] != modele:
            return {"reutilises": 0, "extraits_copies": 0, "motif": f"modèle d'embedding changé ({kb['embed_model']} → {modele})"}
        empreintes = {rel: sha256(p) for rel, p in fichiers.items()}
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT INTO main.kb(name, description, created, embed_model) VALUES(?,?,?,?)",
                  (kb["name"], kb["description"], kb["created"], kb["embed_model"]))
        nd, nc = _copier(c, "p", "main", base, lambda d: str(Path(fichiers[d["url"]]).resolve())
                         if d["url"] in empreintes and empreintes[d["url"]] == d["sha256"] else None)
        c.execute("COMMIT")
        return {"reutilises": nd, "extraits_copies": nc}
    finally:
        c.close()


def exporter(principale: Path, base: str, dest: Path) -> dict:
    """Archive autonome de `base` (identifiants conservés), droits 600, manifeste JSON à côté."""
    if Path(dest).exists():
        raise FileExistsError(dest)
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    _schema(dest)
    os.chmod(dest, 0o600)
    c = _conn(dest)
    try:
        c.execute("ATTACH DATABASE ? AS p", (str(principale),))
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT INTO main.kb SELECT name, description, created, embed_model FROM p.kb WHERE name=?", (base,))
        c.execute(f"INSERT INTO main.kb_docs(id, {DOC_COLS}) SELECT id, {DOC_COLS} FROM p.kb_docs WHERE kb=?", (base,))
        c.execute(f"INSERT INTO main.kb_chunks(id, doc_id, {CHUNK_COLS}) SELECT id, doc_id, {CHUNK_COLS} FROM p.kb_chunks WHERE kb=?", (base,))
        c.execute("COMMIT")
        c.execute("DETACH DATABASE p")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        c.close()
    info = etat(dest, base) | {"archive": str(dest), "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    Path(f"{dest}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    return info


def basculer(principale: Path, source: Path, base: str, archives: Path) -> dict:
    """Archive la version en service, puis installe celle de `source` en une transaction. Retour : archive, avant, après."""
    src = etat(source, base)
    if not src["existe"] or not src["documents"]:
        raise ValueError(f"{source} : base {base} absente ou vide — bascule refusée")
    avant = etat(principale, base)
    archive = exporter(principale, base, Path(archives) / f"{base}-{time.strftime('%Y%m%d-%H%M%S')}.db") if avant["existe"] else None
    c = _conn(principale)
    try:
        c.execute("ATTACH DATABASE ? AS s", (str(source),))
        c.execute("BEGIN IMMEDIATE")
        try:
            c.execute("DELETE FROM main.kb_chunks WHERE kb=?", (base,))
            c.execute("DELETE FROM main.kb_docs WHERE kb=?", (base,))
            c.execute("DELETE FROM main.kb WHERE name=?", (base,))
            c.execute("INSERT INTO main.kb(name, description, created, embed_model) SELECT name, description, created, embed_model "
                      "FROM s.kb WHERE name=?", (base,))
            nd, nc = _copier(c, "s", "main", base)
            if (nd, nc) != (src["documents"], src["extraits"]):
                raise RuntimeError(f"copie incomplète : {nd}/{src['documents']} documents, {nc}/{src['extraits']} extraits")
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("DETACH DATABASE s")
        fts = _fts_ok(c)
    finally:
        c.close()
    apres = etat(principale, base)
    return {"base": base, "source": str(source), "archive": archive["archive"] if archive else None, "avant": avant,
            "apres": apres, "fts_integre": fts, "identique_a_la_source": apres["empreinte_contenus"] == src["empreinte_contenus"]}
