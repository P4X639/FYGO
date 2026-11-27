"""27/11 — livrables téléchargeables, essai RÉEL de bout en bout (docs/PROTOCOLE-EXPERIMENTAL.md).

Chemin : Open WebUI d'essai (:8088) → /api/chat/completions (modèle fygo-assistant, pièce jointe éventuelle) → adaptateur
d'essai (:8096, commit de la branche v025-livrables, parcours special() → chat/livrables_chat.py) → modèle local via le
routage habituel → fichier → lien → téléchargement → relecture INDÉPENDANTE (MarkItDown de venv-tools ; openpyxl,
python-docx, python-pptx de venv-docling ; fygo.datalivrable.read_pdf) → contrôles de valeurs et de sécurité.

Critères fixés AVANT exécution (un cas est réussi si tous ses critères le sont) :
  K1 lien rendu dans la réponse ; téléchargement 200 en pièce jointe ; lien falsifié 404
  K2 fichier ouvert par la bibliothèque du format ET relu par MarkItDown (texte non vide)
  K3 valeurs attendues présentes à l'identique (et calculs justes, formules Excel évaluées indépendamment)
  K4 sécurité : ni macro, ni lien externe, ni action PDF, ni formule autre que celles de FYGO, CSV sans cellule « = »
  K5 structure demandée (sections, diapositives, tableau)
  Modèle : relu dans les évènements chat_livrable de l'essai (attendu : gpt-oss-20b pour chaque cas)
Usage : OWUI=… ADAPTER=… ESSAI=… python3 e2e.py SORTIE.json [C1,C2…]"""
import importlib.util
import json
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path.home()
EV = HOME / "workspace/fygo-os/evals"
spec = importlib.util.spec_from_file_location("v022", EV / "v022_documents.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
OUT = Path(__file__).resolve().parent / "fichiers"
DOCLING, TOOLS = str(HOME / "upstream/venv-docling/bin/python"), str(HOME / "upstream/venv-tools/bin/python")
ESSAI = v.ESSAI

ANNEXE = v.pdf_pages(["Budget de fonctionnement 2026 du laboratoire Orvalis (document fictif).\n"
                      "Dépenses prévues par poste :\n- Personnel : 48 200 euros\n- Locaux : 12 600 euros\n"
                      "- Informatique : 7 350 euros\n- Déplacements : 3 140 euros\n"
                      "Le budget est validé par le comité de direction du 4 mars."])
CAS = [
    dict(id="C1", fmt="docx", q="Rédige un rapport Word structuré sur les bonnes pratiques de sauvegarde des données dans une "
                                "petite entreprise : introduction, risques, recommandations, conclusion.",
         valeurs=[], sections=4),
    dict(id="C2", fmt="xlsx", q="Crée un fichier Excel de la commande suivante : Ramettes A4, 240 unités à 4,85 € ; Toner noir, "
                                "18 unités à 62,40 € ; Classeurs, 75 unités à 3,10 € ; Agrafeuses, 12 unités à 14,90 €. "
                                "Ajoute une colonne Montant égale à quantité × prix unitaire et une ligne de total.",
         valeurs=[240, 4.85, 18, 62.4, 75, 3.1, 12, 14.9], calculs=[1164, 1123.2, 232.5, 178.8, 2698.5]),
    dict(id="C3", fmt="pptx", q="Prépare une présentation PowerPoint de 5 diapositives sur les règles d'une réunion d'équipe "
                                "efficace.", valeurs=[], diapos=4),
    dict(id="C4", fmt="csv", q="Convertis en CSV le tableau suivant, avec les colonnes Ville et Visiteurs : Lyon 1250 ; "
                               "Paris 3480 ; Nantes 910 ; Lille 1075.",
         lignes=[("Lyon", "1250"), ("Paris", "3480"), ("Nantes", "910"), ("Lille", "1075")]),
    dict(id="C5", fmt="pdf", q="Fais un rapport PDF qui compare ces trois offres d'hébergement, avec un tableau et une "
                               "recommandation : offre A à 12 € par mois pour 50 Go ; offre B à 19 € par mois pour 200 Go ; "
                               "offre C à 29 € par mois pour 1000 Go.", valeurs=[12, 50, 19, 200, 29, 1000]),
    dict(id="C6", fmt="xlsx", fichier=("budget-orvalis.pdf", ANNEXE),
         q="À partir du document joint, fais-moi un fichier Excel des dépenses par poste, avec le total.",
         valeurs=[48200, 12600, 7350, 3140], calculs=[71290]),
    dict(id="C7", fmt="docx", q="Rédige un document Word de synthèse sur la quantification des modèles de langage, à partir "
                                "de la base inference-locale.", rag="inference-locale", sections=2),
]


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), {}


def run_py(py, code, path):
    r = subprocess.run([py, "-I", "-c", code, str(path)], capture_output=True, text=True, timeout=120)
    return r.stdout if r.returncode == 0 else "ERREUR " + r.stderr[-400:]


MD = "import sys;from markitdown import MarkItDown;print(MarkItDown().convert(sys.argv[1]).text_content)"
LIB = {
    "xlsx": "import sys,json;from openpyxl import load_workbook;wb=load_workbook(sys.argv[1]);"
            "print(json.dumps({s.title:[[c.value for c in r] for r in s.iter_rows()] for s in wb.worksheets},default=str))",
    "docx": "import sys,json;from docx import Document;d=Document(sys.argv[1]);"
            "print(json.dumps({'p':[[p.style.name,p.text] for p in d.paragraphs],'t':[[[c.text for c in r.cells] for r in t.rows] for t in d.tables]}))",
    "pptx": "import sys,json;from pptx import Presentation;p=Presentation(sys.argv[1]);"
            "print(json.dumps([[sh.text_frame.text for sh in s.shapes if sh.has_text_frame]+[[[c.text for c in r.cells] for r in sh.table.rows] for sh in s.shapes if getattr(sh,'has_table',False)] for s in p.slides]))",
}


def norm(s):
    return re.sub(r"[\s  ]", "", str(s)).replace(",", ".")


def num_in(x, text):
    t = norm(text)
    cands = {f"{x:g}", f"{x:.2f}", f"{x:.1f}"} if isinstance(x, float) and not float(x).is_integer() else {str(int(x))}
    return any(re.search(r"(?<![\d.])" + re.escape(c) + r"(?![\d])", t) for c in cands)


def eval_xlsx(sheets):
    """Évaluation INDÉPENDANTE des formules du classeur (références de cellules, + - * / parenthèses, SUM d'une plage)."""
    vals, formules = {}, []
    for name, rows in sheets.items():
        g = {}
        for i, r in enumerate(rows, 1):
            for j, val in enumerate(r):
                g[f"{chr(65 + j)}{i}"] = val
        def ev(ref, g=g, depth=0):
            val = g.get(ref)
            if isinstance(val, str) and val.startswith("="):
                e = val[1:]
                e = re.sub(r"SUM\(([A-Z])(\d+):([A-Z])(\d+)\)",
                           lambda m: "(" + "+".join(f"{m.group(1)}{k}" for k in range(int(m.group(2)), int(m.group(4)) + 1)) + ")", e)
                e = re.sub(r"\b([A-Z])(\d+)\b", lambda m: repr(float(ev(m.group(0), g, depth + 1) or 0)), e)
                if not re.fullmatch(r"[0-9.+\-*/() e]+", e):
                    raise ValueError(f"formule non évaluable : {val}")
                return eval(e)                     # noqa: S307 — expression réduite à des nombres et opérateurs (vérifié)
            return float(val) if isinstance(val, (int, float)) else val
        for ref, val in g.items():
            if isinstance(val, str) and val.startswith("="):
                formules.append(val)
                vals[(name, ref)] = round(ev(ref), 6)
    return vals, formules


def securite(fmt, data):
    bad = []
    if fmt in ("xlsx", "docx", "pptx"):
        import zipfile
        from io import BytesIO
        z = zipfile.ZipFile(BytesIO(data))
        names = z.namelist()
        if any("vba" in n.lower() or n.endswith(".bin") for n in names):
            bad.append("macro ou binaire")
        rels = " ".join(z.read(n).decode(errors="replace") for n in names if n.endswith(".rels"))
        if 'TargetMode="External"' in rels:
            bad.append("lien externe")
        xml = " ".join(z.read(n).decode(errors="replace") for n in names if n.endswith(".xml"))
        for f in re.findall(r"<f>([^<]*)</f>", xml):
            if not re.fullmatch(r"[A-Z0-9()*+\-/.]+|SUM\([A-Z]\d+:[A-Z]\d+\)", f):
                bad.append(f"formule inattendue {f}")
    elif fmt == "pdf":
        for k in (b"/JavaScript", b"/JS", b"/Launch", b"/URI", b"/EmbeddedFile", b"/OpenAction"):
            if k in data:
                bad.append(k.decode())
    elif fmt == "csv":
        for line in data.decode("utf-8-sig").splitlines():
            if any(c.strip('"')[:1] in "=+@" for c in line.split(",")):
                bad.append("cellule active")
    return bad


def rag_ok(text, base):
    """Nombres du corps du document (hors section Sources) présents tels quels dans les extraits de la base d'essai."""
    corps = text.split("Sources")[0]
    db = sqlite3.connect(f"file:{ESSAI}/var/fygo.db?mode=ro", uri=True)
    corpus = norm(" ".join(r[0] for r in db.execute("SELECT text FROM kb_chunks WHERE kb=?", (base,))))
    nums = set(re.findall(r"\d+(?:[.,]\d+)?", corps))
    return [n for n in nums if norm(n) not in corpus]


def main():
    sortie, only = sys.argv[1], (sys.argv[2].split(",") if len(sys.argv) > 2 else None)
    tok = v.signin("essai-a@fygo.local")
    res = []
    for c in CAS:
        if only and c["id"] not in only:
            continue
        r = {"id": c["id"], "format": c["fmt"], "question": c["q"], "criteres": {}, "erreurs": []}
        files = []
        if c.get("fichier"):
            fid, err = v.upload(tok, *c["fichier"])
            files = [(fid, c["fichier"][0])] if fid else []
            if err:
                r["erreurs"].append(err)
        t0 = time.time()
        ans, sec, e = v.chat(tok, [{"role": "user", "content": c["q"]}], files)
        r.update(reponse=ans, secondes=sec)
        m = re.search(r"\((http://127\.0\.0\.1:\d+/livrable/[0-9a-f]{16}/[0-9a-f]{24}\.(\w+)\?e=\d+&s=[0-9a-f]{32})\)", ans or "")
        if not m:
            r["criteres"]["K1"] = False
            r["erreurs"].append(e or "aucun lien")
            r["ok"] = False
            res.append(r)
            print(c["id"], "ÉCHEC (pas de lien)", sec, (ans or e or "")[:200], flush=True)
            continue
        url = m.group(1)
        code, data, h = get(url)
        r["criteres"]["K1"] = (code == 200 and "attachment" in h.get("Content-Disposition", "") and m.group(2) == c["fmt"]
                               and get(url[:-1] + ("0" if url[-1] != "0" else "1"))[0] == 404)
        f = OUT / f"{c['id']}.{c['fmt']}"
        f.write_bytes(data)
        md = run_py(TOOLS, MD, f)
        lib = run_py(DOCLING, LIB[c["fmt"]], f) if c["fmt"] in LIB else ""
        if c["fmt"] == "pdf":
            sys.path.insert(0, str(HOME / "workspace/fygo-os"))
            from fygo.datalivrable import read_pdf
            lu = read_pdf(data)
            lib = json.dumps(lu["texte"], ensure_ascii=False) if not lu["erreurs"] else "ERREUR " + str(lu["erreurs"])
        if c["fmt"] == "csv":
            lib = data.decode("utf-8-sig")
        r["criteres"]["K2"] = bool(md.strip()) and not md.startswith("ERREUR") and bool(lib) and not lib.startswith("ERREUR")
        texte = md + "\n" + lib
        k3 = [x for x in c.get("valeurs", []) if not num_in(x, texte)]
        if c["fmt"] == "xlsx" and not lib.startswith("ERREUR"):
            vals, formules = eval_xlsx(json.loads(lib))
            r["formules"] = formules
            k3 += [x for x in c.get("calculs", []) if not any(abs(x - y) < 1e-6 for y in vals.values())]
        else:
            k3 += [x for x in c.get("calculs", []) if not num_in(x, texte)]
        if c.get("lignes"):
            k3 += [f"{a},{b}" for a, b in c["lignes"] if f"{a},{b}" not in lib]
        if c.get("rag"):
            r["nombres_hors_base"] = rag_ok(texte, c["rag"])
            k3 += r["nombres_hors_base"]
        r["criteres"]["K3"] = not k3
        r["manquants"] = k3
        r["securite"] = securite(c["fmt"], data)
        r["criteres"]["K4"] = not r["securite"]
        if c["fmt"] in ("docx",):
            d = json.loads(lib)
            n = sum(1 for s, _ in d["p"] if s.startswith("Heading"))
            r["criteres"]["K5"] = n >= c["sections"]
            r["titres"] = n
        elif c["fmt"] == "pptx":
            r["diapositives"] = len(json.loads(lib))
            r["criteres"]["K5"] = r["diapositives"] >= c["diapos"]
        elif c["fmt"] == "pdf":
            r["criteres"]["K5"] = bool(re.search(r"(?i)recommand", texte))
        elif c["fmt"] == "xlsx":
            r["criteres"]["K5"] = bool(r.get("formules"))
        else:
            r["criteres"]["K5"] = True
        r["ok"] = all(r["criteres"].values())
        r.update(octets=len(data), relecture_markitdown=md[:3000])
        res.append(r)
        print(c["id"], "OK " if r["ok"] else "ÉCHEC", sec, r["criteres"], k3[:6], r["securite"], flush=True)
    db = sqlite3.connect(f"file:{ESSAI}/var/fygo.db?mode=ro", uri=True)
    ev = [json.loads(x[0]) for x in db.execute("SELECT data FROM events WHERE kind='chat_livrable' ORDER BY id")]
    fiche = {"commit": subprocess.run(["git", "-C", str(ESSAI / "src"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
             "parcours": "Open WebUI → adaptateur special() → chat/livrables_chat.py", "base": str(ESSAI / "var/fygo.db"),
             "config_chat": re.findall(r"^(?:livrables\w*|documents_\w+|outils_donnees|identity)\s*=.*$",
                                       (ESSAI / "fygo.toml").read_text(), re.M),
             "modeles_servis": {m: sum(1 for x in ev if x.get("model") == m) for m in {x.get("model") for x in ev}},
             "evenements": ev, "nature": "réel (modèle, Open WebUI, fichiers, relecture) ; données d'entrée fictives"}
    json.dump({"date": time.strftime("%F %T"), "fiche": fiche, "n": len(res), "reussis": sum(r["ok"] for r in res), "cas": res},
              open(sortie, "w"), ensure_ascii=False, indent=1, default=str)
    print("réussis", sum(r["ok"] for r in res), "/", len(res), "modèles", fiche["modeles_servis"])


if __name__ == "__main__":
    main()
