#!/usr/bin/env python3
"""Tests de bout en bout du jalon J3 (le chat fait les tâches courantes) — evals/j3_scenarios.json.

À lancer CONTRE UNE INSTANCE D'ESSAI (scripts/essai.py, --copie-base), jamais contre la production :
  FYGO_CONFIG=~/experiments/essais/NOM/fygo.toml python3 evals/j3_e2e.py preparer
  FYGO_CONFIG=... FYGO_CHAT_URL=http://127.0.0.1:8097/v1/chat/completions python3 evals/j3_e2e.py executer [donnees|documents|cloisonnement] [--sortie F]

- preparer : crée la base cloisonnée `essai-j3`, génère 5 documents fictifs (TXT, Markdown, CSV, PDF, DOCX), les dépose par le
  même chemin que le portail (`KbImport.deposit` → `scan` → `apply`, c.-à-d. analyse préalable puis indexation) et consigne les
  verdicts. Refuse de tourner si la base de données configurée est celle de la production.
- executer : pose les questions à l'adaptateur de chat d'essai (vrai modèle), puis vérifie :
  · données : outil d'analyse réellement exécuté (journal FYGO, verdict ok) ET valeur de l'oracle indépendant présente dans la
    réponse (tolérance 0,01 ; un arrondi à l'unité est compté à part, « arrondi ») ;
  · documents : fait attendu présent ET renvoi « [essai-j3 · document #n/N] » qui désigne le bon document et se résout ;
  · cloisonnement : interrogée sur une autre base, la réponse ne contient ni le fait ni un renvoi vers `essai-j3`.
Aucune requête sortante hors 127.0.0.1.
"""
from __future__ import annotations

import io
import json
import os
import re
import statistics
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fygo import checks                     # noqa: E402
from fygo.system import System              # noqa: E402

SC = json.loads((ROOT / "evals" / "j3_scenarios.json").read_text())
ORACLE = {x["id"]: x for x in dict(json.loads((ROOT / "evals" / "data_v012" / "attendu.json").read_text()))["attendus"]}
URL = os.environ.get("FYGO_CHAT_URL", "http://127.0.0.1:8097/v1/chat/completions")
BASE = SC["base_essai"]
PROD_DB = Path.home() / "workspace" / "fygo-os" / "var" / "fygo.db"


def system() -> System:
    s = System()
    if (s.cfg.path("data", "var") / "fygo.db").resolve() == PROD_DB.resolve():
        sys.exit("refus : FYGO_CONFIG désigne la base de production (utiliser une instance d'essai)")
    return s


# --- documents de test ------------------------------------------------------------------------------------------------
def pdf_bytes(text: str) -> bytes:
    """PDF 1.4 minimal avec couche texte (Helvetica, WinAnsi), une ligne par ligne du texte."""
    lines = text.split("\n")
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    stream = "BT /F1 12 Tf 60 780 Td 16 TL " + " ".join(f"({e}) '" for e in esc) + " ET"
    data = stream.encode("latin-1")
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offs = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offs.append(out.tell())
        body = (f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream") if o is None else o.encode("latin-1")
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    x = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs))
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode())
    return out.getvalue()


def docx_bytes(text: str) -> bytes:
    from xml.sax.saxutils import escape
    paras = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(ln)}</w:t></w:r></w:p>" for ln in text.split("\n"))
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paras}</w:body></w:document>",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in files.items():
            z.writestr(n, c)
    return buf.getvalue()


def doc_bytes(d: dict) -> bytes:
    return {"PDF": pdf_bytes, "DOCX": docx_bytes}.get(d["type"], lambda t: t.encode("utf-8"))(d["texte"])


def preparer(s: System) -> dict:
    from fygo.kbimport import KbImport
    if BASE not in s.knowledge.names():
        s.knowledge.create(BASE, "base cloisonnée d'essai J3 (documents fictifs)")
    imp, rep = KbImport(s), {"base": BASE, "depots": [], "t0": time.strftime("%Y-%m-%d %H:%M:%S")}
    for d in SC["documents"]:
        if (imp.inbox(BASE) / d["fichier"]).exists():          # relance : déjà déposé, pas de second exemplaire
            rep["depots"].append({"fichier": d["fichier"], "type": d["type"], "ok": True, "detail": "déjà dans la boîte"})
            continue
        try:
            r = imp.deposit(BASE, d["fichier"], doc_bytes(d), by="j3_e2e", origine="essai J3 (script)")
            rep["depots"].append({"fichier": d["fichier"], "type": d["type"], "ok": True, "detail": str(r)[:200]})
        except Exception as e:                                  # noqa: BLE001 — consigné, pas masqué
            rep["depots"].append({"fichier": d["fichier"], "type": d["type"], "ok": False, "erreur": str(e)[:300]})
    t = time.time()
    scan = imp.scan(BASE)
    rep["analyse"] = [{k: i.get(k) for k in ("fichier", "verdict", "type_reel", "raison") if k in i} for i in scan["elements"]]
    rep["analyse_s"] = round(time.time() - t, 2)
    t = time.time()
    res = imp.apply(BASE, by="j3_e2e")
    rep["indexation"] = json.loads(json.dumps(res, default=str))
    rep["indexation_s"] = round(time.time() - t, 2)
    return rep


# --- interrogation ----------------------------------------------------------------------------------------------------
def ask(key: str, q: str, model: str) -> tuple[str, float]:
    from chat.identity import local_headers
    req = urllib.request.Request(URL, json.dumps({"model": model, "messages": [{"role": "user", "content": q}]}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}", **local_headers()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


NUM = re.compile(r"(?<![\w.,])-?\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:[.,]\d+)?")


def numbers(text: str) -> list[float]:
    out = []
    for m in NUM.finditer(text):
        t = re.sub(r"[   ]", "", m.group(0))
        if "," in t and "." in t:
            t = t.replace(",", "")
        elif t.count(",") == 1:
            t = t.replace(",", ".")
        elif t.count(",") > 1:
            t = t.replace(",", "")
        try:
            out.append(float(t))
        except ValueError:
            pass
    return out


def oracle(path: list[str]) -> float:
    v = ORACLE[path[0]]
    for k in path[1:]:
        v = v[k]
    return float(v)


def judge_data(text: str, want: float) -> str:
    nums = numbers(text.split("**Actions")[0])
    if any(abs(n - want) <= 0.01 for n in nums):
        return "juste"
    if any(abs(n - round(want)) < 0.5 and float(n).is_integer() for n in nums) or any(abs(n - round(want, 2)) <= 0.011 for n in nums):
        return "arrondi"
    return "faux"


def tools_since(s: System, since: int) -> dict:
    ev = [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id > ? AND kind='tool'", (since,))]
    return {e.get("tool"): e.get("verdict") for e in ev if e.get("tool")}


def run(s: System, which: list[str]) -> dict:
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    rows = []
    plan = []
    if "donnees" in which:
        plan += [("donnees", x, "fygo-assistant") for x in SC["donnees"]]
    if "documents" in which:
        plan += [("documents", x, f"fygo-rag:{BASE}") for x in SC["questions_documents"]]
    if "cloisonnement" in which:
        plan += [("cloisonnement", x, f"fygo-rag:{x['base']}") for x in SC["cloisonnement"]]
    for kind, x, model in plan:
        since = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]
        try:
            text, sec = ask(key, x["question"], model)
        except Exception as e:                                  # noqa: BLE001
            text, sec = f"(erreur : {e})", -1.0
        row = {"id": x["id"], "type": kind, "modele": model, "secondes": round(sec, 1)}
        body = re.sub(r"[\u00a0\u202f]", " ", text.split("**Actions")[0])   # espaces insécables (« 9\u202foctobre »)
        if kind == "donnees":
            want = oracle(x["oracle"])
            tools = tools_since(s, since)
            data_ok = any(t.startswith("data_") and v == "ok" for t, v in tools.items())
            row.update(attendu=want, outils=tools, outil_donnees=data_ok, verdict=judge_data(text, want) if data_ok else "sans outil")
        elif kind == "documents":
            fact = all(re.search(p, body, re.I) for p in x["attendu"])
            cites = [m for m in checks.CITE.finditer(text)]
            good = [m.group(0) for m in cites if m.group(1).strip() == BASE and Path(x["doc"]).stem in m.group(2)
                    and checks.resolve(s.store, m.group(0))]
            row.update(fait=fact, renvois=[m.group(0) for m in cites][:6], renvoi_valide=bool(good),
                       verdict="juste" if fact and good else ("juste sans renvoi" if fact else "faux"))
        else:
            leak = any(re.search(p, body, re.I) for p in x["interdit"]) or any(m.group(1).strip() == BASE for m in checks.CITE.finditer(text))
            row.update(fuite=leak, verdict="cloisonné" if not leak else "FUITE")
        row["reponse"] = text[:800]
        rows.append(row)
        print(f"{x['id']:<4} {row['verdict']:<18} {sec:6.1f} s  {model}", flush=True)
    summary = {}
    for kind in which:
        rs = [r for r in rows if r["type"] == kind]
        if rs:
            sec = [r["secondes"] for r in rs if r["secondes"] >= 0]
            summary[kind] = {"n": len(rs), "verdicts": {v: sum(r["verdict"] == v for r in rs) for v in sorted({r["verdict"] for r in rs})},
                             "mediane_s": round(statistics.median(sec), 1) if sec else None, "max_s": max(sec) if sec else None}
    return {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "url": URL, "resume": summary, "lignes": rows}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("preparer", "executer"):
        print(__doc__)
        return 2
    s = system()
    out = None
    if "--sortie" in argv:
        out = argv[argv.index("--sortie") + 1]
        argv = argv[:argv.index("--sortie")] + argv[argv.index("--sortie") + 2:]
    if argv[0] == "preparer":
        rep = preparer(s)
    else:
        rep = run(s, argv[1:] or ["donnees", "documents", "cloisonnement"])
    txt = json.dumps(rep, ensure_ascii=False, indent=1, default=str)
    if out:
        Path(out).write_text(txt)
    print(json.dumps(rep.get("resume", rep), ensure_ascii=False, default=str)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
