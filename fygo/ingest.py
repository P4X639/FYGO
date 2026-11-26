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


TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


class IngestError(Exception):
    pass


_DOCLING = ("import sys\nfrom docling.document_converter import DocumentConverter\n"
            "print(DocumentConverter().convert(sys.argv[1]).document.export_to_markdown())")


def convert(path: Path, cfg, guardian=None, timeout: float = 180, quality: bool = False) -> str:
    """`quality` : PDF par Docling (MIT ; titres et tableaux restitués, ≈ 2 s par page sur CPU) s'il est installé."""
    path = Path(path).resolve()
    if not path.is_file():
        raise IngestError(f"fichier introuvable : {path}")
    if path.suffix.lower() == ".csv":
        return csv_table(read_text(path))                  # V0.12 : tableau Markdown (en-tête répété à chaque passage)
    if path.suffix.lower() in TEXT:
        return read_text(path)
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
    return isolated(_CONVERT, path, cfg, guardian, timeout, what="conversion")


def converter_available(cfg) -> bool:
    py = os.path.expanduser(str(cfg.get("ingest.converter_python", "") or ""))
    return bool(py) and os.path.exists(py)


def isolated(script: str, path: Path, cfg, guardian=None, timeout: float = 180, what: str = "conversion",
             python: str | None = None, memory_mb: int = 0) -> str:
    """Exécute `script` (code de FYGO, jamais celui du document) par l'interpréteur des convertisseurs, sur `path` monté en
    lecture seule, sous bwrap sans réseau quand il est disponible. Retour : la sortie standard (non vide).
    V0.23 : `python` = autre interpréteur (OCR : venv-docling) ; `memory_mb` > 0 = plafond de mémoire virtuelle (RLIMIT_AS)."""
    path = Path(path).resolve()
    py = os.path.expanduser(str(python if python is not None else (cfg.get("ingest.converter_python", "") or "")))
    if not py or not os.path.exists(py):
        raise IngestError(f"format {path.suffix or '(sans extension)'} : convertisseur absent ([ingest] converter_python)")
    cmd = [py, "-I", "-c", script, str(path)]
    if guardian is not None and guardian.bwrap_ok():      # document = donnée non fiable : ni réseau ni écriture
        venv = str(Path(py).parent.parent)
        cmd = guardian.bwrap_cmd() + ["--ro-bind", venv, venv, "--ro-bind", str(path), str(path)] + cmd
    try:
        pre = None
        if memory_mb > 0:
            def pre():
                import resource
                lim = memory_mb * 2**20
                resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, preexec_fn=pre)
    except subprocess.TimeoutExpired:
        raise IngestError(f"{what} trop longue (> {timeout:.0f} s) : {path.name}") from None
    if r.returncode != 0 or not r.stdout.strip():
        raise IngestError(f"{what} en échec : {path.name} — {r.stderr.strip()[-200:]}")
    return r.stdout


def decode(data: bytes) -> tuple[str, str]:
    """Texte et encodage : UTF-8 (avec ou sans BOM), sinon Windows-1252 (fichiers « Latin-1 » des tableurs et de Windows),
    au lieu de remplacer chaque accent par U+FFFD. Retour (texte, encodage)."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8 (BOM)"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    if b"\x00" not in data:
        try:
            return data.decode("cp1252"), "windows-1252"
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace"), "utf-8 (caractères invalides remplacés)"


def read_text(path: Path) -> str:
    return decode(Path(path).read_bytes())[0]


def csv_table(text: str, max_rows: int = 200000) -> str:
    """CSV → tableau Markdown (V0.12). Séparateur deviné parmi « , ; tabulation | » ; « | » des cellules échappé, sauts de
    ligne des cellules remplacés par des espaces. Le découpage répète l'en-tête à chaque passage (`chunks`) : un extrait
    garde le nom de ses colonnes."""
    import csv
    import io
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)][:max_rows]
    if len(rows) < 2 or max(len(r) for r in rows) < 2:
        return text                                       # pas un tableau : texte tel quel
    width = max(len(r) for r in rows)
    cell = lambda c: " ".join(str(c).replace("|", "\\|").split())
    line = lambda r: "| " + " | ".join(cell(c) for c in list(r) + [""] * (width - len(r))) + " |"
    return "\n".join([line(rows[0]), "| " + " | ".join(["---"] * width) + " |"] + [line(r) for r in rows[1:]]) + "\n"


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
        lines = para.split("\n", 3)
        table_head = ""
        if len(lines) > 2 and lines[0].lstrip().startswith("|") and TABLE_RULE.match(lines[1]):
            # en-tête vide (tableaux Word convertis par mammoth) : la première ligne de données sert d'en-tête
            n_head = 3 if not lines[0].replace("|", "").strip() and len(lines) > 3 else 2
            if sum(len(x) for x in lines[:n_head]) < size // 3:
                table_head = "\n".join(lines[:n_head])
        while len(para) > size:          # paragraphe géant (tableau, texte sans saut de ligne)
            flush()
            if table_head:               # V0.12 : tableau coupé aux lignes, en-tête répété, sans recouvrement
                cut = para.rfind("\n", 0, size)
                cut = cut if cut > len(table_head) else size
                buf.append(para[:cut])
                flush()
                para = table_head + "\n" + para[cut:].strip("\n")
                continue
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
