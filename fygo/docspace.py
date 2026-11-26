"""Espace documentaire contrôlé (nuit du 18/11, EXPÉRIMENTAL) : inventaire, préparation tracée et analyse isolée d'un
dossier de fichiers (texte, Markdown, CSV, Excel, PDF, Word, Python, JSON).

Règles :
- **Pas d'accès général au système de fichiers** : seuls les dossiers sous les racines autorisées ([docspace] roots,
  défaut var/docspace) sont lus ; liens symboliques et chemins qui en sortent sont refusés.
- **Aucun code du dossier n'est exécuté** : un fichier .py est analysé par `ast` (fonctions, imports) et marqué « non approuvé ».
- Conversions (PDF, DOCX, XLSX) par les convertisseurs existants de `fygo.ingest`, sous bwrap sans réseau.
- Traçabilité : `stage` copie les fichiers dans un espace de travail avec un manifeste (empreinte SHA-256, origine,
  conversion) ; `analyze` exécute un code d'analyse **fourni par l'utilisateur ou l'agent analyste** via
  `Guardian.run_python` (bwrap, sans réseau, espace de travail seul), et journalise l'empreinte du code et des entrées.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .guardian import Denied

KINDS = {".csv": "tableau", ".tsv": "tableau", ".xlsx": "classeur", ".xls": "classeur", ".pdf": "pdf", ".docx": "bureautique",
         ".pptx": "bureautique", ".odt": "bureautique", ".md": "texte", ".txt": "texte", ".rst": "texte", ".json": "données",
         ".jsonl": "données", ".py": "python"}
MAX_FILES, MAX_BYTES = 200, 50 * 2**20

_XLSX_TO_CSV = ("import sys, csv, openpyxl\nwb = openpyxl.load_workbook(sys.argv[1], read_only=True, data_only=True)\n"
                "w = csv.writer(sys.stdout)\nfor ws in wb.worksheets:\n    w.writerow(['#feuille', ws.title])\n"
                "    for row in ws.iter_rows(values_only=True):\n        w.writerow(['' if v is None else v for v in row])\n")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class DocSpace:
    def __init__(self, system):
        self.s = system
        root = Path(__file__).resolve().parent.parent
        self.roots = [Path(os.path.expanduser(str(r))).resolve() for r in
                      (system.cfg.get("docspace.roots", None) or [str(system.cfg.data_dir / "docspace"), str(root / "evals" / "docspace_demo")])]
        # V0.22 : « var/docspace » = dossier de DONNÉES (identique en production) ; avant, le var/ du dossier de code

    # --- périmètre -------------------------------------------------------------------
    def check_dir(self, folder) -> Path:
        p = Path(os.path.expanduser(str(folder)))
        if not p.is_absolute():                                    # « integ » : relatif aux racines, jamais au dossier courant
            if ".." in p.parts:                                    # 20/11 : refusé AVANT la recherche dans les racines (sinon
                raise Denied(f"remontée « .. » refusée : {folder}")  # « ../../etc » pouvait finir en « nom ambigu »)
            hits = [r / p for r in self.roots if (r / p).is_dir() or (r / p).is_symlink()]
            if len(hits) > 1:
                raise ValueError(f"nom ambigu, présent sous plusieurs racines : {', '.join(map(str, hits))}")
            p = hits[0] if hits else self.roots[0] / p
        if p.is_symlink():
            raise Denied(f"lien symbolique refusé : {p}")
        p = p.resolve()
        if not any(p == r or r in p.parents for r in self.roots):
            raise Denied(f"dossier hors des racines autorisées ({', '.join(map(str, self.roots))}) : {p}")
        if not p.is_dir():
            raise ValueError(f"dossier introuvable : {p}")
        return p

    def files(self, folder: Path) -> list[Path]:
        out = []
        for f in sorted(folder.rglob("*")):
            if f.is_symlink():
                continue                                  # jamais suivi (pourrait sortir du périmètre)
            if f.is_file() and not any(part.startswith(".") for part in f.relative_to(folder).parts):
                out.append(f)
        if len(out) > MAX_FILES:
            raise ValueError(f"{len(out)} fichiers > {MAX_FILES} : dossier trop gros pour ce prototype")
        return out

    # --- inventaire (aucune exécution) ---------------------------------------------------
    def describe(self, f: Path) -> dict:
        ext = f.suffix.lower()
        d = {"fichier": f.name, "type": KINDS.get(ext, "inconnu"), "octets": f.stat().st_size, "sha256": sha256(f)}
        if d["octets"] > MAX_BYTES:
            d["note"] = "trop gros, non lu"
            return d
        try:
            if ext in (".csv", ".tsv", ".xlsx"):
                # V0.10 : lecteurs de fygo/dataset.py (bibliothèque standard, limites, aucune exécution) — séparateur détecté
                # (un CSV « ; » n'est plus lu comme une seule colonne) ; XLSX lu sans le convertisseur openpyxl
                from . import dataset
                lim = dataset.Limits.from_cfg(self.s.cfg)
                clock = dataset.Clock(lim.delai_s)
                data = f.read_bytes()
                tab = (dataset._read_xlsx(data, lim, clock, None) if ext == ".xlsx"
                       else dataset._read_csv(data, lim, clock, tsv=ext == ".tsv"))
                d.update(colonnes=tab.columns, lignes=len(tab.rows))
                if ext == ".xlsx":
                    d["feuilles"] = tab.meta.get("feuilles", [])
                else:
                    d["separateur"] = tab.meta.get("delimiteur")
            elif ext == ".py":
                tree = ast.parse(f.read_text(errors="replace"))
                d.update(fonctions=[n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))],
                         imports=sorted({(a.name if isinstance(n, ast.Import) else (n.module or "")).split(".")[0]
                                         for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}),
                         execution="interdite : code non approuvé (analyse statique seulement)")
            elif ext in (".json",):
                obj = json.loads(f.read_text(errors="replace"))
                d.update(structure=type(obj).__name__, elements=len(obj) if hasattr(obj, "__len__") else None)
            elif ext in (".md", ".txt", ".rst"):
                t = f.read_text(errors="replace")
                d.update(caracteres=len(t), lignes=t.count("\n") + 1)
            elif ext in (".pdf", ".docx", ".pptx", ".odt"):
                t = self.convert(f)
                d.update(caracteres=len(t), conversion="convertisseur isolé (bwrap, sans réseau)" if self.s.guardian.bwrap_ok()
                         else "convertisseur NON isolé (bwrap indisponible ici)")
        except Exception as e:                            # fichier malformé : décrit, pas bloquant
            d["erreur"] = f"{type(e).__name__}: {str(e)[:160]}"
        return d

    def convert(self, f: Path) -> str:
        if f.suffix.lower() == ".xlsx":
            py = os.path.expanduser(str(self.s.cfg.get("ingest.converter_python", "") or ""))
            if not py or not os.path.exists(py):
                raise ValueError("convertisseur XLSX absent ([ingest] converter_python)")
            cmd = [py, "-I", "-c", _XLSX_TO_CSV, str(f)]
            g = self.s.guardian
            if g.bwrap_ok():
                venv = str(Path(py).parent.parent)
                cmd = g.bwrap_cmd() + ["--ro-bind", venv, venv, "--ro-bind", str(f), str(f)] + cmd
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                raise ValueError(r.stderr.strip()[-200:])
            return r.stdout
        from .ingest import convert
        return convert(f, self.s.cfg, self.s.guardian)

    def inventory(self, folder) -> dict:
        root = self.check_dir(folder)
        items = [dict(self.describe(f), fichier=str(f.relative_to(root))) for f in self.files(root)]
        by = {}
        for i in items:
            by[i["type"]] = by.get(i["type"], 0) + 1
        out = {"dossier": str(root), "fichiers": len(items), "par_type": by, "elements": items}
        self.s.store.event("docspace_inventory", {"dossier": str(root), "fichiers": len(items), "par_type": by}, actor="docspace")
        return out

    # --- préparation tracée ----------------------------------------------------------------
    def stage(self, folder, dest: Path) -> dict:
        """Copie le dossier dans `dest/donnees` (+ conversions en texte / CSV) et écrit `dest/donnees/MANIFESTE.json`."""
        root = self.check_dir(folder)
        out = Path(dest) / "donnees"
        out.mkdir(parents=True, exist_ok=True)
        man = {"origine": str(root), "date": time.strftime("%Y-%m-%d %H:%M:%S"), "fichiers": []}
        for f in self.files(root):
            rel = f.relative_to(root)
            tgt = out / rel
            tgt.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, tgt)
            e = {"fichier": str(rel), "sha256": sha256(f), "octets": f.stat().st_size}
            if f.suffix.lower() in (".xlsx", ".pdf", ".docx", ".pptx", ".odt"):
                try:
                    conv = tgt.with_suffix(tgt.suffix + (".csv" if f.suffix.lower() == ".xlsx" else ".md"))
                    conv.write_text(self.convert(f))
                    e["conversion"] = str(conv.relative_to(out))
                except Exception as ex:
                    e["conversion_erreur"] = str(ex)[:200]
            if f.suffix.lower() == ".py":
                e["execution"] = "interdite (code non approuvé)"
            man["fichiers"].append(e)
        (out / "MANIFESTE.json").write_text(json.dumps(man, ensure_ascii=False, indent=1))
        self.s.store.event("docspace_stage", {"origine": str(root), "dest": str(out), "fichiers": len(man["fichiers"])}, actor="docspace")
        return man

    # --- analyse isolée ---------------------------------------------------------------------
    def analyze(self, folder, code: str, timeout: float = 30) -> dict:
        """Prépare le dossier dans un espace de travail neuf puis exécute `code` sous bwrap sans réseau (Guardian.run_python).
        Le code lit `donnees/…` ; il ne voit ni le reste du disque ni le réseau. Empreintes du code et des entrées journalisées."""
        ws_root = self.s.cfg.workspace / "docspace" / time.strftime("%Y%m%d-%H%M%S")
        ws_root.mkdir(parents=True, exist_ok=True)
        man = self.stage(folder, ws_root)
        g = self.s.guardian
        prev = g.ws
        g.ws = ws_root
        try:
            t0 = time.time()
            rc, output = g.run_python(code, timeout=timeout)
            secs = round(time.time() - t0, 2)
        finally:
            g.ws = prev
        rec = {"espace": str(ws_root), "code_sha256": hashlib.sha256(code.encode()).hexdigest(), "code": code[:4000],
               "entrees": [(e["fichier"], e["sha256"][:16]) for e in man["fichiers"]], "code_retour": rc, "secondes": secs,
               "isolation": "bwrap sans réseau" if g.bwrap_ok() else "dérogation explicite (pas de bwrap)", "sortie": output[-4000:]}
        self.s.store.event("docspace_analysis", {k: v for k, v in rec.items() if k != "code"}, actor="docspace")
        (ws_root / "ANALYSE.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        return rec
