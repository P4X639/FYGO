"""V0.24 — essai réel isolé des livrables téléchargeables (critères L1 à L5 fixés avant mesure, docs/V024-LIVRABLES.md § 6.2).

Montage : adaptateur d'ESSAI (code de la branche) sur 127.0.0.1:8097, dans ce processus ; copie de la base de production
(lecture seule de la source, sauvegarde SQLite) dans ~/experiments/v024-livrables-essai/var ; espace documentaire d'essai
(données FICTIVES) ; identité jwt avec deux comptes d'essai (alice, bob, rôle « chat ») ; `[chat] livrables`,
`outils_donnees` et `documents_ocr` activés pour CETTE instance seulement. Le modèle est remplacé par un faux serveur local
qui joue des appels d'outil écrits d'avance (la mesure porte sur l'outil, pas sur le modèle). Tout le reste est réel :
requêtes HTTP, outils de données, OCR, sous-processus isolé (bwrap), fichiers, liens, téléchargement.

Relecture indépendante : MarkItDown (~/upstream/venv-tools, l'extracteur du chat) pour tous les formats, plus openpyxl
(même environnement) pour les XLSX. Valeurs attendues et nombres admis : calculés ici, depuis le JSON des résultats
d'outils, sans le code de chat/livrables.py. Usage (hors bac à sable : bwrap imbriqué et port local) :
  python3 evals/v024_livrables/essai.py [SORTIE]"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["FYGO_CHAT_MISSIONS"] = "thread"
ESSAI = Path("~/experiments/v024-livrables-essai").expanduser()
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "evals" / "v024_livrables" / "resultats"
PORT = 8097
TOOLS_PY = Path("~/upstream/venv-tools/bin/python").expanduser()
DOCLING_PY = Path("~/upstream/venv-docling/bin/python").expanduser()
CORPUS = Path("~/experiments/v024-ocr-corpus").expanduser()
PROD_DB = Path("~/workspace/fygo-os/var/fygo.db").expanduser()

from tests.fake import FakeLLM, make_cfg, tool_call      # noqa: E402
from tests.test_chat_identity import jwt                 # noqa: E402

# --- nombres (analyse propre à l'essai, indépendante de chat/livrables.py) --------------------------------------------
NB = re.compile(r"(?<![\w.,])-?\d+(?:[.,]\d+)?(?![\w])")
FR_FULL = re.compile(r"^-?\d{1,3}(?:[   ]\d{3})+(?:,\d+)?$|^-?\d+(?:[.,]\d+)?$")


def nums(text: str) -> list[float]:
    text = re.sub(r"\b\d{4}-\d{2}(?:-\d{2})?\b", " ", text)      # dates ISO et mois « 2026-01 » : libellés, pas des nombres
    text = re.sub(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{12,64}\b", " ", text)   # empreintes (au moins une lettre : « 93,333333333333 » reste un nombre)
    return [float(m.group().replace(",", ".")) for m in NB.finditer(text)]


def as_num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if FR_FULL.match(s):
        return float(re.sub(r"[   ]", "", s).replace(",", "."))
    return None


def leaf_numbers(obj, acc):
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.append(float(obj))
    elif isinstance(obj, str):
        acc += nums(obj)
        n = as_num(obj)
        if n is not None:
            acc.append(n)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            acc += nums(str(k))
            leaf_numbers(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            leaf_numbers(v, acc)


def md_rounded(shown, v):
    """MarkItDown (pandas) affiche les décimaux des XLSX à 6 décimales : « 93.333333 » pour 93,33333333333333. La valeur
    exacte est vérifiée par openpyxl ; ici, on accepte l'affichage arrondi à 6 décimales (et seulement celui-là)."""
    return not float(v).is_integer() and abs(shown - round(v, 6)) <= 1e-9


def close(a, b):
    return abs(a - b) <= 1e-9 * max(1.0, abs(b))


def admitted(n, pool):
    """n admis s'il figure dans les résultats d'outils, à l'arrondi d'affichage près (1 à 4 décimales)."""
    for v in pool:
        if close(n, v):
            return True
        for k in range(1, 7):
            if abs(n * 10**k - round(n * 10**k)) < 1e-6 and abs(n - v) <= 0.5 * 10**-k + 1e-9:
                return True
        if abs(v) >= 100 and n == round(v):
            return True
    return False


# --- montage ----------------------------------------------------------------------------------------------------------
def setup():
    if ESSAI.exists():
        shutil.rmtree(ESSAI)
    (ESSAI / "var").mkdir(parents=True)
    ds = ESSAI / "docspace"
    ds.mkdir()
    src = sqlite3.connect(f"file:{PROD_DB}?mode=ro", uri=True)       # copie de base : la source n'est jamais écrite
    dst = sqlite3.connect(ESSAI / "var" / "fygo.db")
    src.backup(dst)
    src.close()
    dst.close()
    for f in ("ventes.csv", "objectifs.xlsx"):
        shutil.copy(ROOT / "evals" / "docspace_demo" / f, ds / f)
    if not (CORPUS / "O3-tableau.pdf").exists():
        subprocess.run([str(DOCLING_PY), "-I", str(ROOT / "evals" / "v024_ocr" / "gen_corpus.py"), str(CORPUS)], check=True)
    for f in ("O3-tableau.pdf", "O5-tableau-bruite-incline.pdf", "O1-propre.pdf"):
        shutil.copy(CORPUS / f, ds / f)
    subprocess.run([str(DOCLING_PY), "-I", str(ROOT / "evals" / "v024_livrables" / "fixtures.py"), str(ds)], check=True,
                   capture_output=True)
    return ds


class Script:
    def __init__(self):
        self.queue, self.lock = [], threading.Lock()

    def __call__(self, p):
        if "FYGO Assistant" in p["messages"][0]["content"]:
            with self.lock:
                return self.queue.pop(0) if self.queue else {"content": "Terminé."}
        return {"content": "fait"}


def build(ds, fake):
    from fygo.system import System
    from chat.adapter import Adapter, make_server
    guardian = {"allow_unsandboxed_exec": False, "exec_timeout_s": 10, "max_output_bytes": 4000, "max_tool_calls_per_run": 6,
                "roles": {"chat": ["kb", "mcp"], "planner": ["memory"]}}
    cfg = make_cfg(str(ESSAI), fake.url, guardian=guardian,
                   ingest={"converter_python": "~/upstream/venv-tools/bin/python"},
                   docspace={"roots": [str(ds)]},
                   chat={"livrables": True, "outils_donnees": True, "documents_ocr": True, "documents_office": True,
                         "identity": "jwt", "users": {"alice@essai.local": "chat", "bob@essai.local": "chat"}})
    s = System(cfg)
    ad = Adapter(s, f"http://127.0.0.1:{PORT}")
    srv = make_server(ad, "127.0.0.1", PORT)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return s, ad, srv


# --- appels -------------------------------------------------------------------------------------------------------------
def ask(ad, secret, who, question):
    tok = jwt(secret, f"sub-{who}", f"{who}@essai.local")
    body = json.dumps({"model": "fygo-assistant", "messages": [{"role": "user", "content": question}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {ad.key}",
                                          "X-OpenWebUI-User-Jwt": tok})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        e.read()
        return e.code, b""


READ = r"""
import json, sys, warnings
warnings.filterwarnings("ignore")
from markitdown import MarkItDown
p = sys.argv[1]
out = {"markitdown": MarkItDown().convert(p).text_content}
if p.endswith(".xlsx"):
    from openpyxl import load_workbook
    wb = load_workbook(p, read_only=True)
    out["cellules"] = [[ws.title, v] for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for v in row if v is not None]
print(json.dumps(out, ensure_ascii=False, default=str))
"""


def relire(path):
    r = subprocess.run([str(TOOLS_PY), "-I", "-c", READ, str(path)], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def strip_structure(text, fmt):
    """Retire les marques de structure qui ne sont pas du contenu : numéro de diapositive ajouté par MarkItDown (PPTX) et
    pied de page « Page N / M - titre » écrit par fygo.datalivrable (PDF). Compté à part dans les résultats."""
    removed = re.findall(r"<!--\s*Slide number:\s*\d+\s*-->", text) + re.findall(r"Page \d+ / \d+ - [^\n]*", text)
    text = re.sub(r"<!--\s*Slide number:\s*\d+\s*-->", " ", text)
    text = re.sub(r"Page \d+ / \d+ - [^\n]*", " ", text)
    return text, len(removed)


# --- cas ----------------------------------------------------------------------------------------------------------------
V = "ventes.csv"
G = lambda **k: tool_call("data_query", dict({"fichier": V, "operation": "groupby"}, **k))     # noqa: E731
RES = lambda o: o["resultat"]["lignes"]                                                       # noqa: E731
PROFIL = lambda o: [[c.get(k) for k in ("nom", "min", "max", "moyenne", "mediane", "somme") if k in c]   # noqa: E731
                    for c in o["colonnes"]]


def TAB(k=0):
    return lambda o: o["tableaux"][k]["lignes"]


def P(fmt, titre, sections):
    return tool_call("produire_fichier", {"format": fmt, "titre": titre, "sections": sections}, "cp")


def sec(titre="", texte="", *tabs):
    return {"titre": titre, "texte": texte, "tableaux": list(tabs)}


CASES = [
    {"id": "C01", "theme": "agrégation", "fmt": "csv", "q": "CSV des unités par région",
     "calls": [G(by=["region"], agg=["somme:unites"])], "attendu": [(1, RES)],
     "prod": P("csv", "Unités par région", [sec("", "", {"resultat": 1})])},
    {"id": "C02", "theme": "Excel multi-feuilles", "fmt": "xlsx", "q": "Classeur : unités par région, par produit, par mois",
     "calls": [G(by=["region"], agg=["somme:unites"]), G(by=["produit"], agg=["somme:unites"]), G(by=["mois"], agg=["somme:unites"])],
     "attendu": [(1, RES), (2, RES), (3, RES)],
     "prod": P("xlsx", "Ventes en unités", [sec("Unités", "Trois regroupements des ventes.", {"resultat": 1, "titre": "Par région"},
                                               {"resultat": 2, "titre": "Par produit"}, {"resultat": 3, "titre": "Par mois"})])},
    {"id": "C03", "theme": "statistiques", "fmt": "xlsx", "q": "Statistiques des colonnes de ventes.csv en Excel",
     "calls": [tool_call("data_profile", {"fichier": V})], "attendu": [(1, PROFIL)],
     "prod": P("xlsx", "Statistiques des ventes", [sec("Profil", "Statistiques descriptives par colonne.",
                                                       {"resultat": 1, "titre": "Profil des colonnes"})])},
    {"id": "C04", "theme": "rapport (données structurées)", "fmt": "docx", "q": "Rapport Word sur les ventes par région",
     "calls": [G(by=["region"], agg=["somme:unites", "moyenne:prix_unitaire"])], "attendu": [(1, RES)],
     "prod": P("docx", "Rapport des ventes", [sec("Contexte", "Rapport produit à partir du fichier de ventes."),
                                              sec("Résultats", "Unités vendues et prix moyen par région.", {"resultat": 1})])},
    {"id": "C05", "theme": "colonne calculée", "fmt": "pptx", "q": "Présentation du chiffre d'affaires par région",
     "calls": [G(by=["region"], agg=["somme:ca"], calculs=["ca = unites * prix_unitaire"])], "attendu": [(1, RES)],
     "prod": P("pptx", "Chiffre d'affaires par région", [sec("Chiffre d'affaires", "Calculé comme unités × prix unitaire.",
                                                            {"resultat": 1})])},
    {"id": "C06", "theme": "filtrage + agrégation", "fmt": "pdf", "q": "PDF des unités du Nord par produit",
     "calls": [G(by=["produit"], agg=["somme:unites"], filtres=["region = Nord"])], "attendu": [(1, RES)],
     "prod": P("pdf", "Nord : unités par produit", [sec("Région Nord", "Filtre : région Nord.", {"resultat": 1})])},
    {"id": "C07", "theme": "filtrage + agrégation", "fmt": "xlsx", "q": "Excel des unités par mois pour les lignes ≥ 100 unités",
     "calls": [G(by=["mois"], agg=["somme:unites", "compte"], filtres=["unites >= 100"])], "attendu": [(1, RES)],
     "prod": P("xlsx", "Grosses lignes par mois", [sec("Filtre", "Lignes d'au moins cent unités.", {"resultat": 1})])},
    {"id": "C08", "theme": "classement", "fmt": "csv", "q": "CSV des cinq plus grosses lignes",
     "calls": [tool_call("data_query", {"fichier": V, "operation": "lignes", "tri": ["unites:desc"], "top": 5})],
     "attendu": [(1, RES)], "prod": P("csv", "Plus grosses lignes", [sec("", "", {"resultat": 1})])},
    {"id": "C09", "theme": "tableau croisé", "fmt": "docx", "q": "Word : tableau croisé région × produit",
     "calls": [tool_call("data_query", {"fichier": V, "operation": "pivot", "lignes": "region", "colonnes_pivot": "produit",
                                        "agg": ["somme:unites"]})], "attendu": [(1, RES)],
     "prod": P("docx", "Croisement région et produit", [sec("Tableau croisé", "Unités par région et produit.", {"resultat": 1})])},
    {"id": "C10", "theme": "comparaison de deux documents", "fmt": "xlsx", "q": "Compare les budgets 2025 et 2026 dans un Excel",
     "calls": [tool_call("data_query", {"fichier": "budget_2025.csv", "operation": "lignes"}),
               tool_call("data_query", {"fichier": "budget_2026.csv", "operation": "lignes"}, "c2")],
     "attendu": [(1, RES), (2, RES)],
     "prod": P("xlsx", "Comparaison des budgets", [sec("Comparaison", "Postes des deux versions, côte à côte.",
                                                       {"comparer": [1, 2], "cle": "poste"}), sec("Sources", "", {"resultat": 1, "titre": "Version A"},
                                                                                                    {"resultat": 2, "titre": "Version B"})])},
    {"id": "C11", "theme": "comparaison de deux documents", "fmt": "pdf", "q": "Même comparaison en PDF",
     "calls": [tool_call("data_query", {"fichier": "budget_2025.csv", "operation": "lignes"}),
               tool_call("data_query", {"fichier": "budget_2026.csv", "operation": "lignes"}, "c2")],
     "attendu": [(1, RES), (2, RES)],
     "prod": P("pdf", "Comparaison des budgets", [sec("Comparaison", "Postes des deux versions.", {"comparer": [1, 2], "cle": "poste"})])},
    {"id": "C12", "theme": "extraction depuis PDF numérisé", "fmt": "xlsx", "q": "Extrais le tableau du PDF numérisé dans un Excel",
     "calls": [tool_call("document_tableaux", {"fichier": "O3-tableau.pdf"})], "attendu": [(1, TAB(0))],
     "prod": P("xlsx", "Commande extraite", [sec("Extraction", "Tableau lu par OCR sur le document numérisé.", {"resultat": 1})])},
    {"id": "C13", "theme": "extraction depuis PDF numérisé (bruité, incliné)", "fmt": "docx", "q": "Même chose en Word depuis le scan de travers",
     "calls": [tool_call("document_tableaux", {"fichier": "O5-tableau-bruite-incline.pdf"})], "attendu": [(1, TAB(0))],
     "prod": P("docx", "Commande extraite du scan", [sec("Extraction", "Tableau lu par OCR.", {"resultat": 1})])},
    {"id": "C14", "theme": "extraction depuis PDF numérisé", "fmt": "csv", "q": "CSV du tableau du PDF numérisé",
     "calls": [tool_call("document_tableaux", {"fichier": "O3-tableau.pdf"})], "attendu": [(1, TAB(0))],
     "prod": P("csv", "Commande", [sec("", "", {"resultat": 1})])},
    {"id": "C15", "theme": "comparaison de deux documents (scan / Word)", "fmt": "xlsx",
     "q": "Compare la commande numérisée et la commande révisée (Word)",
     "calls": [tool_call("document_tableaux", {"fichier": "O3-tableau.pdf"}),
               tool_call("document_tableaux", {"fichier": "commande_revisee.docx"}, "c2")],
     "attendu": [(1, TAB(0)), (2, TAB(0))],
     "prod": P("xlsx", "Commande initiale et révisée", [sec("Comparaison", "Articles des deux versions.",
                                                            {"comparer": [1, 2], "cle": "Article"})])},
    {"id": "C16", "theme": "Excel source", "fmt": "xlsx", "q": "Reprends objectifs.xlsx par région",
     "calls": [tool_call("data_query", {"fichier": "objectifs.xlsx", "operation": "lignes"})], "attendu": [(1, RES)],
     "prod": P("xlsx", "Objectifs", [sec("Objectifs", "Repris du classeur source.", {"resultat": 1})])},
    {"id": "C17", "theme": "statistiques", "fmt": "pptx", "q": "Diapositives des statistiques des ventes",
     "calls": [tool_call("data_profile", {"fichier": V})], "attendu": [(1, PROFIL)],
     "prod": P("pptx", "Statistiques des ventes", [sec("Profil", "Statistiques par colonne.", {"resultat": 1})])},
    {"id": "C18", "theme": "rapport (données structurées)", "fmt": "pdf", "q": "Rapport PDF : région et produit",
     "calls": [G(by=["region"], agg=["somme:unites"]), G(by=["produit"], agg=["somme:unites"])],
     "attendu": [(1, RES), (2, RES)],
     "prod": P("pdf", "Rapport des ventes", [sec("Par région", "Totaux des unités par région.", {"resultat": 1}),
                                             sec("Par produit", "Totaux des unités par produit.", {"resultat": 2})])},
    {"id": "C19", "theme": "texte chiffré (valeurs des résultats)", "fmt": "docx", "q": "Note Word avec les chiffres clés",
     "calls": [G(agg=["somme:unites", "moyenne:prix_unitaire", "compte"])], "attendu": [(1, RES)], "texte_chiffre": True,
     "prod": None},
    {"id": "C20", "theme": "grand tableau", "fmt": "xlsx", "q": "Excel de toutes les lignes de ventes",
     "calls": [tool_call("data_query", {"fichier": "ventes_detail.csv", "operation": "lignes", "top": 1000})], "attendu": [(1, RES)],
     "prod": P("xlsx", "Toutes les ventes", [sec("Données", "Toutes les lignes du fichier.", {"resultat": 1})])},
]


def tool_outputs(fake):
    last = [r for r in fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]
    return [m["content"] for m in last["messages"] if m["role"] == "tool"]


def strip_annonce(out):
    return out.split("\n[Résultat R")[0]


def run_case(c, s, ad, fake, script, secret, files):
    calls = list(c["calls"])
    prod = c["prod"]
    if c.get("texte_chiffre"):                     # C19 : le texte reprend des valeurs du résultat (calculées au préalable)
        from fygo.dataset import run as _run
        from fygo.docspace import DocSpace
        from chat.tools import _data_limits
        r = _run({"type": "groupby", "fichier": str(ESSAI / "docspace" / V), "by": [], "agg": ["somme:unites", "moyenne:prix_unitaire", "compte"],
                  "filtres": [], "normaliser": True}, DocSpace(s).roots, _data_limits())
        row = r["resultat"]["lignes"][0]
        prod = P("docx", "Chiffres clés des ventes", [sec("Chiffres clés", f"Total des unités : {row[0]}. Nombre de lignes : {row[2]}.",
                                                           {"resultat": 1})])
    script.queue[:] = calls + [prod, {"content": "Voici votre fichier."}]
    t0 = time.time()
    answer = ask(ad, secret, "alice", c["q"])
    wall = time.time() - t0
    outs = tool_outputs(fake)
    prod_out = json.loads(outs[-1])
    srcs = [json.loads(strip_annonce(o)) for o in outs[:-1]]
    code, data = get(prod_out["lien"])
    f = files / f"{c['id']}.{c['fmt']}"
    f.write_bytes(data)
    rb = relire(f)
    md, removed = strip_structure(rb["markitdown"], c["fmt"])
    # L1 : fidélité des valeurs
    expected = [v for n, sel in c["attendu"] for row in sel(srcs[n - 1]) for v in (row if isinstance(row, list) else [row])]
    found = nums(md)
    cells = [float(v) for _, v in rb.get("cellules", []) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    cell_str = " ".join(str(v) for _, v in rb.get("cellules", []))
    flat = re.sub(r"\s+", " ", md.replace("\\_", "_"))           # MarkItDown échappe « _ » en Markdown
    miss_md, miss_xl, n_vals = [], [], 0
    pool_md, pool_xl = list(found), list(cells)
    for v in expected:
        if v is None or str(v).strip() == "":
            continue
        n_vals += 1
        x = as_num(v)
        if x is not None:
            k = next((i for i, y in enumerate(pool_md) if close(y, x) or md_rounded(y, x)), None)
            if k is None:
                miss_md.append(v)
            else:
                pool_md.pop(k)
            if c["fmt"] == "xlsx":
                k = next((i for i, y in enumerate(pool_xl) if close(y, x)), None)
                if k is None:
                    miss_xl.append(v)
                else:
                    pool_xl.pop(k)
        else:
            if str(v).strip() not in flat:
                miss_md.append(v)
            if c["fmt"] == "xlsx" and str(v).strip() not in cell_str:
                miss_xl.append(v)
    # L2 : aucun nombre hors résultats d'outils
    pool = []
    for o in srcs:
        leaf_numbers(o, pool)
    hors = [n for n in found + cells if not admitted(n, pool)]
    return {"id": c["id"], "theme": c["theme"], "format": c["fmt"], "http": code, "octets": len(data),
            "valeurs_attendues": n_vals, "manquantes_markitdown": miss_md, "manquantes_openpyxl": miss_xl if c["fmt"] == "xlsx" else None,
            "nombres_relus": len(found) + len(cells), "hors_resultats": hors, "marques_structure_retirees": removed,
            "generation_s": prod_out.get("secondes"), "requete_s": round(wall, 2), "lien": prod_out["lien"].split("?")[0],
            "fichier": str(f.relative_to(OUT)), "reponse": answer[:400]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = OUT / "fichiers"
    files.mkdir(exist_ok=True)
    ds = setup()
    script = Script()
    fake = FakeLLM(script)
    s, ad, srv = build(ds, fake)
    secret = (ESSAI / "var" / "chat-identity-key").read_text().strip()
    res = {"date": time.strftime("%Y-%m-%d %H:%M"), "bwrap": s.guardian.bwrap_ok(), "port": PORT, "cas": [], "negatifs": {}}
    try:
        for c in CASES:
            try:
                r = run_case(c, s, ad, fake, script, secret, files)
            except Exception as e:                       # noqa: BLE001 — un cas en échec est un échec, pas un arrêt
                r = {"id": c["id"], "theme": c["theme"], "format": c["fmt"], "erreur": f"{type(e).__name__}: {str(e)[:300]}",
                     "sorties": [o[:300] for o in tool_outputs(fake)]}
            res["cas"].append(r)
            print(r["id"], r["format"], "ERREUR " + r["erreur"] if "erreur" in r else
                  f"http {r['http']} valeurs {r['valeurs_attendues']} manquantes {len(r['manquantes_markitdown'])}/"
                  f"{len(r['manquantes_openpyxl'] or [])} hors {len(r['hors_resultats'])} gen {r['generation_s']} s", flush=True)
        res["negatifs"] = negatifs(s, ad, fake, script, secret)
        print(json.dumps(res["negatifs"], ensure_ascii=False, indent=1))
    finally:
        srv.shutdown()
        srv.server_close()
        fake.close()
    ok = [r for r in res["cas"] if "erreur" not in r]
    res["criteres"] = {
        "L1_fidelite": {"cas": len(res["cas"]), "cas_sans_erreur": len(ok), "valeurs": sum(r["valeurs_attendues"] for r in ok),
                        "manquantes_markitdown": sum(len(r["manquantes_markitdown"]) for r in ok),
                        "manquantes_openpyxl": sum(len(r["manquantes_openpyxl"] or []) for r in ok)},
        "L2_hors_resultats": sum(len(r["hors_resultats"]) for r in ok) + (0 if res["negatifs"].get("invente_refuse") else 1),
        "L3_acces_autrui": res["negatifs"].get("acces_autrui_reussis"),
        "L4_lien_expire_refuse": res["negatifs"].get("expire_refuse"),
        "L5_generation_max_s": max((r["generation_s"] or 99) for r in ok) if ok else None,
    }
    L1 = res["criteres"]["L1_fidelite"]
    res["verdict"] = {
        "L1": len(ok) == 20 and L1["manquantes_markitdown"] == 0 and L1["manquantes_openpyxl"] == 0,
        "L2": res["criteres"]["L2_hors_resultats"] == 0,
        "L3": res["criteres"]["L3_acces_autrui"] == 0,
        "L4": res["criteres"]["L4_lien_expire_refuse"] is True,
        "L5": res["criteres"]["L5_generation_max_s"] is not None and res["criteres"]["L5_generation_max_s"] < 2 and len(ok) == 20,
    }
    print("CRITÈRES", json.dumps(res["criteres"], ensure_ascii=False))
    print("VERDICT", res["verdict"])
    json.dump(res, open(OUT / "essai.json", "w"), ensure_ascii=False, indent=1, default=str)


def negatifs(s, ad, fake, script, secret):
    """L2 (garde), L3 (autre compte), L4 (expiration réelle), suppression, faux résultats injectés."""
    from chat import livrables
    out = {}
    q = {"fichier": V, "operation": "groupby", "by": ["region"], "agg": ["somme:unites"]}
    # nombre inventé dans le texte : refus, aucun fichier
    script.queue[:] = [tool_call("data_query", q), P("docx", "Rapport", [sec("", "Hausse de 37,9 % prévue.", {"resultat": 1})]),
                       {"content": "Refusé."}]
    ask(ad, secret, "alice", "Rapport avec prévision")
    o = tool_outputs(fake)[-1]
    out["invente_refuse"] = o.startswith("ERREUR") and "37.9" in o
    # faux résultats injectés dans les arguments par le modèle : ignorés
    bad = {"format": "csv", "titre": "Injection", "sections": [sec("", "", {"resultat": 1})],
           "_resultats": [json.dumps({"resultat": {"colonnes": ["x"], "lignes": [[987654]]}})]}
    script.queue[:] = [tool_call("data_query", q), tool_call("produire_fichier", bad, "cp"), {"content": "ok"}]
    ask(ad, secret, "alice", "CSV")
    link_a = json.loads(tool_outputs(fake)[-1])["lien"]
    out["injection_ignoree"] = b"987654" not in get(link_a)[1]
    # bob produit son propre fichier ; essais d'accès croisés
    script.queue[:] = [tool_call("data_query", q), P("csv", "Bob", [sec("", "", {"resultat": 1})]), {"content": "ok"}]
    ask(ad, secret, "bob", "CSV")
    link_b = json.loads(tool_outputs(fake)[-1])["lien"]
    pa = re.match(r".*/livrable/([0-9a-f]{16})/([0-9a-f]{24}\.\w+)\?e=(\d+)&s=([0-9a-f]+)", link_a).groups()
    pb = re.match(r".*/livrable/([0-9a-f]{16})/([0-9a-f]{24}\.\w+)\?e=(\d+)&s=([0-9a-f]+)", link_b).groups()
    base = f"http://127.0.0.1:{PORT}/livrable"
    tries = {
        "nom d'alice sous le compte de bob, signature de bob": f"{base}/{pb[0]}/{pa[1]}?e={pb[2]}&s={pb[3]}",
        "compte d'alice, nom d'alice, signature de bob": f"{base}/{pa[0]}/{pa[1]}?e={pb[2]}&s={pb[3]}",
        "compte d'alice, nom de bob, signature de bob": f"{base}/{pa[0]}/{pb[1]}?e={pb[2]}&s={pb[3]}",
        "échéance d'alice prolongée": f"{base}/{pa[0]}/{pa[1]}?e={int(pa[2]) + 86400}&s={pa[3]}",
        "remontée de chemin": f"{base}/{pb[0]}/..%2F{pa[0]}%2F{pa[1]}?e={pb[2]}&s={pb[3]}",
        "sans signature": f"{base}/{pa[0]}/{pa[1]}?e={pa[2]}",
        "métadonnées d'alice": f"{base}/{pa[0]}/{pa[1].split('.')[0]}.json?e={pa[2]}&s={pa[3]}",
    }
    codes = {k: get(u)[0] for k, u in tries.items()}
    out["acces_croises"] = codes
    out["acces_autrui_reussis"] = sum(c == 200 for c in codes.values())
    out["liens_legitimes"] = {"alice": get(link_a)[0], "bob": get(link_b)[0]}
    # bob supprime ses documents : seuls les siens disparaissent
    gone = ask(ad, secret, "bob", "supprime mes documents")
    out["suppression_bob"] = {"reponse": gone[:200], "lien_bob_apres": get(link_b)[0], "lien_alice_apres": get(link_a)[0]}
    # L4 : expiration réelle (lien de 3 s), puis lien signé mais échu
    s.cfg.raw["chat"]["livrables_lien_s"] = 3
    script.queue[:] = [tool_call("data_query", q), P("csv", "Court", [sec("", "", {"resultat": 1})]), {"content": "ok"}]
    ask(ad, secret, "alice", "CSV")
    link_c = json.loads(tool_outputs(fake)[-1])["lien"]
    before = get(link_c)[0]
    time.sleep(4.5)
    after = get(link_c)[0]
    s.cfg.raw["chat"]["livrables_lien_s"] = 3600
    pc = re.match(r".*/livrable/([0-9a-f]{16})/([0-9a-f]{24}\.\w+)\?e=(\d+)&s=([0-9a-f]+)", link_c).groups()
    dep = livrables.depot(ad)
    past = int(time.time()) - 10
    forged_past = f"{base}/{pc[0]}/{pc[1]}?e={past}&s={dep._sig(pc[0], pc[1], past)}"
    out["expiration"] = {"avant": before, "apres_4_5_s": after, "lien_signe_echu": get(forged_past)[0]}
    out["expire_refuse"] = before == 200 and after == 404 and get(forged_past)[0] == 404
    # droits des fichiers
    modes = {oct(p.stat().st_mode & 0o777) for p in (ESSAI / "var" / "chat-livrables").glob("*/*")}
    dmodes = {oct(p.stat().st_mode & 0o777) for p in (ESSAI / "var" / "chat-livrables").glob("*") if p.is_dir()}
    out["droits"] = {"fichiers": sorted(modes), "dossiers": sorted(dmodes)}
    return out


if __name__ == "__main__":
    main()
