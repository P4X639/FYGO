#!/usr/bin/env python3
"""Construit les bases de connaissances de démonstration à partir du corpus public (kb/demo-sources.tsv).

Rejouable : un document inchangé n'est pas retraité. Trois bases cloisonnées :
  ia-recherche (articles scientifiques), inference-locale (llama.cpp, AMD, spécifications), python-docs.
Usage : python3 scripts/kb-demo-build.py [dossier du corpus]
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.system import System

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "experiments/kb-demo")
KB = {"papers": ("ia-recherche", "Articles scientifiques : LLM, RAG, agents, LoRA, quantification, inférence"),
      "llamacpp": ("inference-locale", "Documentation llama.cpp, AMD (ROCm, Lemonade, GAIA), MCP, Agent Skills"),
      "specs": ("inference-locale", ""), "amd": ("inference-locale", ""),
      "python": ("python-docs", "Documentation officielle de Python 3.14 (tutoriel, guides, bibliothèque standard choisie)")}
PY = ["tutorial/*.txt", "howto/*.txt", "faq/programming.txt", "faq/design.txt", "glossary.txt", "reference/datamodel.txt", "reference/import.txt"] + \
     [f"library/{m}.txt" for m in "sqlite3 asyncio asyncio-task json re pathlib subprocess unittest argparse logging collections itertools functools dataclasses "
      "typing concurrent.futures threading multiprocessing urllib.request http.server hashlib tomllib ast venv shutil tempfile csv statistics math array".split()]

s = System()
meta = {}
for line in (Path(__file__).resolve().parent.parent / "kb/demo-sources.tsv").read_text().splitlines():
    if line and not line.startswith("#"):
        d, name, url, lic = line.split("\t")
        meta[(d, name)] = (url, lic)
for kb, desc in {v[0]: v[1] for v in KB.values() if v[1]}.items():
    s.knowledge.create(kb, desc)
t0, stats = time.time(), {}
files = [(d, f) for d in ("papers", "llamacpp", "specs", "amd") for f in sorted((SRC / d).glob("*")) if f.is_file()]
files += [("python", f) for pat in PY for f in sorted((SRC / "python/text").glob(pat))]
for d, f in files:
    url, lic = meta.get((d, f.name), ("https://docs.python.org/3.14/" + str(f.relative_to(SRC / "python/text")).replace(".txt", ".html"), "PSF-2.0") if d == "python" else ("", ""))
    try:
        r = s.knowledge.add(KB[d][0], f, license=lic, url=url)
    except Exception as e:
        r = {"status": "échec", "error": str(e)[:160]}
    stats[r["status"]] = stats.get(r["status"], 0) + 1
    print(f"{time.time() - t0:6.0f}s {KB[d][0]:17} {f.name[:44]:44} {r['status']} {r.get('chunks', '')} {r.get('error', '')}", flush=True)
print(stats, [(k["name"], k["docs"], k["chunks"], k["embedded"]) for k in s.knowledge.list()], f"{time.time() - t0:.0f} s")
