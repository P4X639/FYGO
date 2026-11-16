"""Ingestion de documents dans la mémoire persistante, avec de quoi citer la source.

Conversion : les formats texte sont lus tels quels ; les autres (PDF, DOCX, XLSX, PPTX, HTML…)
passent par MarkItDown (MIT) — pypdf (BSD) pour les PDF —, installés dans un environnement virtuel à part et exécuté en
processus séparé, sans réseau (bwrap), le fichier monté en lecture seule. Le noyau reste sans
dépendance : sans convertisseur, seuls les formats texte sont acceptés.

Découpage : par titres puis par paragraphes, en morceaux de taille bornée ; chaque morceau
garde le fil des titres qui le précèdent. Un document déjà ingéré (même empreinte) est ignoré ;
une nouvelle version du même chemin remplace l'ancienne.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

TEXT = {".md", ".txt", ".rst", ".py", ".toml", ".json", ".csv", ".yaml", ".yml", ".log", ".ini", ".sh", ".tex", ".mdx", ".html.md"}
# PDF : pypdf (BSD) — mesuré le 2026-11-16, le convertisseur PDF de MarkItDown (pdfminer) perdait
# toutes les espaces d'un document de référence ; pypdf les conserve. Autres formats : MarkItDown.
_CONVERT = ("import sys\n"
            "if sys.argv[1].lower().endswith('.pdf'):\n"
            "    from pypdf import PdfReader\n"
            "    print('\\n\\n'.join((pg.extract_text() or '') for pg in PdfReader(sys.argv[1]).pages))\n"
            "else:\n"
            "    from markitdown import MarkItDown\n"
            "    print(MarkItDown(enable_plugins=False).convert(sys.argv[1]).text_content)")


class IngestError(Exception):
    pass


_DOCLING = ("import sys\nfrom docling.document_converter import DocumentConverter\n"
            "print(DocumentConverter().convert(sys.argv[1]).document.export_to_markdown())")


def convert(path: Path, cfg, guardian=None, timeout: float = 180, quality: bool = False) -> str:
    """`quality` : PDF par Docling (MIT ; titres et tableaux restitués, ≈ 2 s par page sur CPU) s'il est installé."""
    path = Path(path).resolve()
    if not path.is_file():
        raise IngestError(f"fichier introuvable : {path}")
    if path.suffix.lower() in TEXT:
        return path.read_text(errors="replace")
    dpy = os.path.expanduser(str(cfg.get("ingest.docling_python", "") or ""))
    if quality and path.suffix.lower() == ".pdf" and dpy and os.path.exists(dpy):
        cache = os.path.expanduser(str(cfg.get("ingest.docling_cache", "~/models/docling/hf")))
        cmd = [dpy, "-I", "-c", _DOCLING, str(path)]
        env = {"PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "HF_HOME": cache, "HF_HUB_OFFLINE": "1"}
        if guardian is not None and guardian.bwrap_ok():
            venv = str(Path(dpy).parent.parent)
            cmd = guardian.bwrap_cmd() + ["--ro-bind", venv, venv, "--ro-bind", cache, cache, "--ro-bind", str(path), str(path)] + cmd
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=max(timeout, 900), env=env)
        except subprocess.TimeoutExpired:
            raise IngestError(f"conversion Docling trop longue : {path.name}") from None
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
        raise IngestError(f"conversion Docling en échec : {path.name} — {r.stderr.strip()[-300:]}")
    py = os.path.expanduser(str(cfg.get("ingest.converter_python", "") or ""))
    if not py or not os.path.exists(py):
        raise IngestError(f"format {path.suffix or '(sans extension)'} : convertisseur absent ([ingest] converter_python)")
    cmd = [py, "-I", "-c", _CONVERT, str(path)]
    if guardian is not None and guardian.bwrap_ok():      # document = donnée non fiable : ni réseau ni écriture
        venv = str(Path(py).parent.parent)
        cmd = guardian.bwrap_cmd() + ["--ro-bind", venv, venv, "--ro-bind", str(path), str(path)] + cmd
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise IngestError(f"conversion trop longue (> {timeout:.0f} s) : {path.name}") from None
    if r.returncode != 0 or not r.stdout.strip():
        raise IngestError(f"conversion en échec : {path.name} — {r.stderr.strip()[-200:]}")
    return r.stdout


def chunks(text: str, size: int = 1500, overlap: int = 150) -> list[str]:
    """Morceaux d'au plus ~`size` caractères, coupés aux titres et aux paragraphes."""
    out, trail, buf = [], [], []

    def head() -> str:
        return " > ".join(t for t in trail if t)

    def flush():
        body = "\n\n".join(buf).strip()
        if body:
            out.append((f"[{head()}]\n" if head() else "") + body)
        buf.clear()

    for para in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        para = para.strip()
        if not para:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", para)
        if m:
            flush()
            level = len(m.group(1))
            del trail[level - 1:]
            trail.extend([""] * (level - 1 - len(trail)) + [m.group(2).split("\n")[0].strip()[:80]])
            rest = para.split("\n", 1)[1].strip() if "\n" in para else ""
            if not rest:
                continue
            para = rest
        while len(para) > size:          # paragraphe géant (tableau, texte sans saut de ligne)
            flush()
            cut = max(para.rfind("\n", 0, size), para.rfind(". ", 0, size) + 1)
            cut = cut if cut > size // 2 else size
            buf.append(para[:cut])
            flush()
            para = para[max(0, cut - overlap):].strip()
        if sum(len(b) + 2 for b in buf) + len(para) > size:
            flush()
        buf.append(para)
    flush()
    return out


def ingest(path, cfg, store, memory, guardian=None, quality: bool = False) -> dict:
    path = Path(path).resolve()
    text = convert(path, cfg, guardian, quality=quality)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    src = str(path)
    olds = store.rows("SELECT id, meta FROM memories WHERE kind='doc' AND json_extract(meta,'$.source')=?", (src,))
    if olds and all(f'"{sha}"' in o["meta"] for o in olds):
        return {"source": src, "status": "inchangé", "chunks": len(olds)}
    for o in olds:                       # nouvelle version du même fichier
        store.execute("DELETE FROM memories WHERE id=?", (o["id"],))
    parts = chunks(text, int(cfg.get("ingest.chunk_chars", 1500)))
    if not parts:
        raise IngestError(f"aucun texte dans {path.name}")
    for i, part in enumerate(parts):
        memory.add("doc", part, {"source": src, "name": path.name, "chunk": i + 1, "of": len(parts), "sha256": sha})
    store.event("ingest", {"source": src, "chunks": len(parts), "chars": len(text), "replaced": len(olds)}, actor="ingest")
    return {"source": src, "status": "remplacé" if olds else "ingéré", "chunks": len(parts), "chars": len(text)}
