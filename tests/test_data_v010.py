"""FYGO Data V0.10 : colonnes calculées sans eval, dédoublonnage, anomalies IQR + z-score, export HTML, analyse traçable
avec journal de calcul, et cas pratique « ventes » comparé à un ORACLE indépendant (demo-v010/, n'importe pas fygo).

Valeurs attendues calculées à la main (commentaires) ou par l'oracle, jamais recopiées depuis le module."""
from __future__ import annotations

import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from fygo import dataanalyse as A
from fygo import dataexpr as X
from fygo import dataset as D
from tests.test_dataset import Base

ROOT = Path(__file__).resolve().parent.parent


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GEN = _module(ROOT / "demo-v010" / "generer_ventes.py", "generer_ventes")
ORACLE = _module(ROOT / "demo-v010" / "oracle_ventes.py", "oracle_ventes")
CMP = _module(ROOT / "demo-v010" / "comparer.py", "comparer_ventes")

# commande;date;region;quantite;prix;remise — 6 lignes, dont 1 doublon exact (n° 4 = n° 1), 1 remise manquante (n° 5)
# CA (ligne) : 1 → 2 × 10 × 0,9 = 18 ; 2 → 1 × 50 × 1 = 50 ; 3 → 3 × 4 × 0,5 = 6 ; 5 → manquant ; 6 → 10 × 1,5 × 1 = 15
SMALL = ("commande;date;region;quantite;prix;remise\n"
         "A;15/01/2025;Nord;2;10;0,1\n"
         "B;20/01/2025;Sud;1;50;0\n"
         "C;03/02/2025;Nord;3;4;0,5\n"
         "A;15/01/2025;Nord;2;10;0,1\n"
         "D;04/02/2025;Sud;7;2;NA\n"
         "E;;Sud;10;1,5;0\n")
CA = "ca = quantite * prix * (1 - remise)"


class ExprTests(unittest.TestCase):
    COLS = ["quantite", "prix", "remise", "date", "nom avec espace"]

    def ev(self, spec, row):
        c = X.parse_calc(spec, self.COLS)
        return X.evaluate(c["arbre"], lambda k: row.get(k))

    def test_arithmetic_precedence_and_functions(self):
        from datetime import datetime
        r = {"quantite": 3, "prix": 2.5, "remise": 0.2, "date": datetime(2025, 11, 30)}
        self.assertAlmostEqual(self.ev("x = quantite * prix * (1 - remise)", r), 6.0)        # 3 × 2,5 × 0,8
        self.assertEqual(self.ev("x = 2 + 3 * 4", r), 14)
        self.assertEqual(self.ev("x = (2 + 3) * 4", r), 20)
        self.assertEqual(self.ev("x = -quantite + 1", r), -2)
        self.assertEqual(self.ev("x = mois(date)", r), "2025-11")
        self.assertEqual(self.ev("x = trimestre(date)", r), "2025-T4")
        self.assertEqual(self.ev("x = annee(date)", r), 2025)
        self.assertEqual(self.ev("x = arrondi(prix / 3, 2)", r), 0.83)
        self.assertEqual(self.ev("x = [nom avec espace] * 2", {"nom avec espace": 4}), 8)

    def test_missing_propagates_and_is_attributed(self):
        with self.assertRaises(X.Missing) as cm:
            self.ev("x = quantite * prix * (1 - remise)", {"quantite": 1, "prix": None, "remise": None})
        self.assertEqual(cm.exception.cause, "prix")                    # première variable manquante dans l'ordre de calcul
        self.assertEqual(self.ev("x = quantite * (1 - defaut(remise, 0))", {"quantite": 4, "remise": None}), 4)
        with self.assertRaises(X.Missing) as cm:
            self.ev("x = quantite / prix", {"quantite": 1, "prix": 0})
        self.assertEqual(cm.exception.cause, "division par zéro")

    def test_hostile_expressions_refused(self):
        for bad in ("x = __import__('os')", "x = quantite.__class__", "x = open('f')", "x = quantite ** 2",
                    "x = 'texte'", "x = quantite; y", "x = inconnue + 1", "x = quantite +", "x = lambda: 1",
                    "x = " + "+".join(["quantite"] * 80), "1x = quantite", "quantite = prix", "pas de signe égal",
                    "x = defaut(quantite)", "x = eval(quantite)"):
            with self.assertRaises(X.ExprError, msg=bad):
                X.parse_calc(bad, self.COLS)

    def test_to_cell_is_lossless(self):
        for v in (0.1 + 0.2, 1e-7, 123456789.123, 18.0, -3):
            self.assertEqual(float(X.to_cell(v)), v)
        self.assertEqual(X.to_cell(None), "")


class CalcDedupTests(Base):
    def test_groupby_on_calculated_column_with_dedup(self):
        f = self.put("v.csv", SMALL)
        r = self.run_op(type="groupby", fichier=str(f), by=["region"], agg=["somme:ca", "compte:ca"], calculs=[CA],
                        dedoublonner=True)
        rows = {x[0]: x[1:] for x in r["resultat"]["lignes"]}
        self.assertAlmostEqual(rows["Nord"][0], 24.0)                   # 18 + 6 (le doublon n° 4 est retiré)
        self.assertEqual(rows["Nord"][1], 2)
        self.assertAlmostEqual(rows["Sud"][0], 65.0)                    # 50 + 15 ; D (remise NA) exclu
        self.assertEqual(rows["Sud"][1], 2)
        res = r["resultat"]
        self.assertEqual(res["dedoublonnage"]["retirees_du_fichier"], 1)
        self.assertEqual(res["dedoublonnage"]["enregistrements_retires"], [4])
        self.assertEqual(res["colonnes_calculees"]["ca"]["manquantes_dans_selection"], {"remise": 1})
        self.assertEqual(r["enregistrements_utilises"]["compte"], 5)
        self.assertIn("calculs ca = quantite * prix * (1 - remise)", D.describe_op(r["operation"]))
        self.assertTrue(D.verify(r, self.roots)["conforme"])
        forged = json.loads(json.dumps(r))
        forged["operation"]["calculs"] = ["ca = quantite * prix"]        # formule modifiée après coup → détectée
        self.assertFalse(D.verify(forged, self.roots)["conforme"])

    def test_without_dedup_duplicate_counts(self):
        f = self.put("v.csv", SMALL)
        r = self.run_op(type="groupby", fichier=str(f), by=["region"], agg=["somme:ca"], calculs=[CA])
        self.assertAlmostEqual(dict((x[0], x[1]) for x in r["resultat"]["lignes"])["Nord"], 42.0)   # 18 + 6 + 18
        self.assertNotIn("dedoublonnage", r["resultat"])

    def test_month_column_and_filter_on_calculated(self):
        f = self.put("v.csv", SMALL)
        r = self.run_op(type="groupby", fichier=str(f), by=["mois"], agg=["somme:ca"], dedoublonner=True,
                        calculs=[CA, "mois = mois(date)"], filtres=["ca >= 10"])
        self.assertEqual([x[0] for x in r["resultat"]["lignes"]], ["2025-01", "(vide)"])  # C (6) filtré ; E sans date
        self.assertAlmostEqual(r["resultat"]["lignes"][0][1], 68.0)                       # 18 + 50
        self.assertAlmostEqual(r["resultat"]["lignes"][1][1], 15.0)

    def test_bad_calc_is_a_data_error(self):
        f = self.put("v.csv", SMALL)
        with self.assertRaises(D.DataError):
            self.run_op(type="profil", fichier=str(f), calculs=["ca = __import__('os').system('id')"])
        with self.assertRaises(D.DataError):
            self.run_op(type="profil", fichier=str(f), calculs=["region = 1"])       # masquerait une colonne

    def test_previous_results_unchanged(self):
        """Sans calcul ni dédoublonnage, l'opération et le résultat ont la même forme qu'en V0.9 (vérifiables)."""
        f = self.put("v.csv", SMALL)
        r = self.run_op(type="groupby", fichier=str(f), by=["region"], agg=["compte"])
        self.assertNotIn("calculs", r["operation"])
        self.assertNotIn("dedoublonner", r["operation"])
        self.assertEqual(set(r["resultat"]) - {"manquants_marques"}, {"colonnes", "lignes", "groupes", "valeurs_vides_ignorees"})


class AnomalyTests(Base):
    def test_iqr_and_zscore(self):
        # série 1..19 puis 100 : n = 20 ; moyenne = (190 + 100) / 20 = 14,5
        # écart-type (n − 1) : Σ(x − 14,5)² = Σ_{1..19}(x − 14,5)² + 85,5² ; z(100) = 85,5 / σ
        vals = list(range(1, 20)) + [100]
        f = self.put("a.csv", "x\n" + "\n".join(map(str, vals)) + "\n")
        r = self.run_op(type="anomalies", fichier=str(f), seuil_z=3)
        d = r["resultat"]["colonnes"]["x"]
        m = 14.5
        sd = math.sqrt((sum((v - m) ** 2 for v in vals)) / 19)
        self.assertAlmostEqual(d["zscore"]["ecart_type"], sd)
        self.assertEqual([v["enregistrement"] for v in d["zscore"]["valeurs"]], [20])
        self.assertAlmostEqual(d["zscore"]["valeurs"][0]["z"], 85.5 / sd)
        # quartiles inclusifs : positions 4,75 et 14,25 → Q1 = 5,75, Q3 = 15,25, IQR 9,5 → bornes −8,5 et 29,5
        self.assertAlmostEqual(d["iqr"]["borne_basse"], -8.5)
        self.assertAlmostEqual(d["iqr"]["borne_haute"], 29.5)
        self.assertEqual(d["iqr"]["compte"], 1)
        self.assertTrue(D.verify(r, self.roots)["conforme"])
        self.assertIn("z_compte", D.export(r, "csv").splitlines()[0])
        with self.assertRaises(D.DataError):
            self.run_op(type="anomalies", fichier=str(f), seuil_z=0)


class HtmlExportTests(Base):
    def test_html_is_standalone_and_escaped(self):
        f = self.put("h.csv", "nom,v\n<script>alert(1)</script>,1\n=HYPERLINK(\"x\"),2\n")
        r = self.run_op(type="groupby", fichier=str(f), by=["nom"], agg=["somme:v"])
        h = D.export(r, "html")
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("&#x27;=HYPERLINK", h)                              # neutralisé (apostrophe) puis échappé
        self.assertIn("default-src 'none'", h)
        self.assertNotIn("http://", h.replace('http-equiv', ''))
        self.assertNotIn("https://", h)


class SalesCaseTests(unittest.TestCase):
    """Cas pratique : jeu synthétique (graine fixe) en CSV et XLSX, comparé chiffre par chiffre à l'oracle indépendant."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name).resolve()
        (cls.root / "ventes.csv").write_text(GEN.csv_text(), encoding="utf-8")
        (cls.root / "ventes.xlsx").write_bytes(GEN.xlsx_bytes())
        cls.att = ORACLE.main(str(cls.root / "ventes.csv"))
        cls.out = {}
        for ext in ("csv", "xlsx"):
            cls.out[ext] = A.analyse(cls.root / f"ventes.{ext}", cls.root / f"rapport-{ext}", [cls.root],
                                     mesure="ca = quantite * prix_unitaire * (1 - remise)", dimensions=["region"],
                                     periode="date", dedoublonner=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_generator_is_deterministic_with_planted_defects(self):
        self.assertEqual(GEN.csv_text(), GEN.csv_text())
        self.assertEqual(GEN.xlsx_bytes(), GEN.xlsx_bytes())
        self.assertEqual(self.att["lignes_fichier"], 612)
        self.assertEqual(self.att["doublons_retires"], 12)
        self.assertEqual(self.att["ca_manquant_par_cause"], {"quantite": 5, "prix_unitaire": 4, "remise": 6})

    def test_every_figure_matches_oracle_csv_and_xlsx(self):
        for ext in ("csv", "xlsx"):
            j = self.out[ext]["journal"]
            bad = [(n, a, f) for n, a, f, _ in CMP.rows(self.att, j)
                   if not (CMP.close(a, f) if not isinstance(a, (list, dict)) else
                           (a == f if isinstance(a, list) else set(a) == set(f or {}) and all(a[k] == f[k] for k in a)))]
            self.assertEqual(bad, [], ext)

    def test_journal_traceability_and_verify(self):
        j = json.loads((self.root / "rapport-csv" / "journal.json").read_text())
        ids = [e["id"] for e in j["calculs"]]
        self.assertEqual(ids, [f"C{k:02d}" for k in range(1, len(ids) + 1)])
        for e in j["calculs"]:
            for k in ("libelle", "formule", "operation", "filtres", "lignes", "sha256_fichier", "empreinte_resultat"):
                self.assertIn(k, e)
            self.assertEqual(e["sha256_fichier"], j["sha256"])
            ln = e["lignes"]
            self.assertEqual(ln["fichier"], ln["retenues"] + ln["exclues_doublons"] + ln["exclues_filtres"])
        self.assertTrue(D.verify(j, [self.root])["conforme"])
        j["calculs"][2]["resultat"]["resultat"]["lignes"][0][1] += 1        # chiffre falsifié → détecté
        self.assertFalse(D.verify(j, [self.root])["conforme"])

    def test_report_numbers_carry_calc_ids(self):
        md = (self.root / "rapport-csv" / "rapport.md").read_text()
        key = md.split("## Chiffres clés")[1].split("## Règles")[0]
        lines = [x for x in key.splitlines() if x.startswith("- ")]
        self.assertTrue(lines)
        self.assertTrue(all(x.rstrip().endswith("]") and "[C0" in x for x in lines))
        self.assertIn("638 976,82", md)                 # CA total de l'oracle, arrondi au centime
        h = (self.root / "rapport-csv" / "rapport.html").read_text()
        self.assertNotIn("<script", h)
        for name in self.out["csv"]["fichiers"]:
            if name.endswith(".svg"):
                ET.fromstring((self.root / "rapport-csv" / name).read_text())   # SVG valide

    def test_output_dir_symlink_refused(self):
        link = self.root / "lien"
        link.symlink_to(self.root / "rapport-csv")
        with self.assertRaises(Exception):
            A.analyse(self.root / "ventes.csv", link, [self.root], mesure="quantite")


if __name__ == "__main__":
    unittest.main()


# --- outils du chat (V0.10) : data_query avec calculs, data_analyse ---------------------------------------------------------
from tests.fake import tool_call                                   # noqa: E402
from tests.test_chat_data import ChatDataCase                      # noqa: E402
from chat import tools as T                                        # noqa: E402


class ChatDataV010(ChatDataCase):
    def setUp(self):
        super().setUp()
        self.enable()
        self.docs = Path(self.tmp.name).resolve() / "docs"
        self.docs.mkdir()
        (self.docs / "ventes.xlsx").write_bytes(GEN.xlsx_bytes())
        (self.docs / "ventes.csv").write_text(GEN.csv_text(), encoding="utf-8")
        self.sys.cfg.raw.setdefault("docspace", {})["roots"] = [str(self.docs)]
        self.att = ORACLE.main(str(self.docs / "ventes.csv"))

    def test_query_with_calculated_column(self):
        a = self.adapter.assistant
        out = json.loads(T._data_query(a, {"fichier": str(self.docs / "ventes.xlsx"), "operation": "groupby", "by": ["region"],
                                           "agg": ["somme:ca"], "calculs": ["ca = quantite * prix_unitaire * (1 - remise)"],
                                           "dedoublonner": True, "tri": ["somme(ca):desc"]}, ""))
        got = {k: v for k, v in out["resultat"]["lignes"]}
        for r in self.att["ca_par_region"]:
            self.assertTrue(math.isclose(got[r["region"]], r["ca"], rel_tol=1e-9), r)
        self.assertEqual(out["resultat"]["dedoublonnage"]["retirees_de_la_selection"], 12)
        with self.assertRaises(Exception):
            T._data_query(a, {"fichier": str(self.docs / "ventes.csv"), "operation": "groupby", "agg": ["somme:x"],
                              "calculs": ["x = __import__('os')"]}, "")

    def test_analyse_tool_figures_ids_and_files(self):
        a = self.adapter.assistant
        out = json.loads(T._data_analyse(a, {"fichier": str(self.docs / "ventes.csv"), "mesure": "ca = quantite * prix_unitaire * (1 - remise)",
                                             "dimensions": ["region"], "periode": "date"}, ""))
        self.assertTrue(math.isclose(out["total"]["somme(ca)"], self.att["ca_total"], rel_tol=1e-9))
        self.assertEqual(out["total"]["id"], "C03")
        self.assertEqual([x["valeur"] for x in out["classements"][0]["lignes"]], [r["region"] for r in self.att["ca_par_region"]])
        self.assertEqual(len(out["mensuel"]["lignes"]), 13)
        self.assertEqual([v["enregistrement"] for v in out["anomalies"]["zscore_sup_seuil"]], self.att["zscore"]["aberrantes"])
        html_path = Path(out["rapport"]["html"])
        self.assertTrue(html_path.is_file())
        self.assertTrue(str(html_path).startswith(str(Path(self.sys.cfg.path("data", "var")).resolve())) or
                        str(html_path).startswith(str(self.sys.cfg.path("data", "var"))))
        self.assertLessEqual(len(json.dumps(out, ensure_ascii=False)), T.DATA_OUT_CHARS)
        self.assertFalse(any(p.name != "ventes.csv" and p.name != "ventes.xlsx" for p in self.docs.iterdir()))   # source intacte
        # par la boucle du chat
        self.script = [tool_call("data_analyse", {"fichier": str(self.docs / "ventes.xlsx"), "mesure": "ca = quantite * prix_unitaire * (1 - remise)",
                                                  "dimensions": ["region"], "periode": "date"}), {"content": "Rapport [C03]."}]
        text = self.talk(("user", "Analyse les ventes"))
        self.assertIn("`data_analyse` — ok", text)
        self.assertIn("data_analyse dès qu'on te demande d'analyser des données", self.sysmsg())

    def test_analyse_refused_outside_docspace_and_disabled(self):
        self.script = [tool_call("data_analyse", {"fichier": "/etc/hostname", "mesure": "x"}), {"content": "Refusé."}]
        self.assertIn("`data_analyse` — refusé", self.talk(("user", "Analyse /etc/hostname")))
        self.enable(False)
        self.talk(("user", "Bonjour"))
        self.assertNotIn("data_analyse", self.tools_seen())


class XlsxForgedSizeTests(Base):
    def test_lying_declared_size_is_a_clean_data_error(self):
        """Bombe ZIP qui MENT sur sa taille décompressée : lecture arrêtée à la taille déclarée, CRC faux → DataError."""
        import io
        import struct
        import zipfile
        from tests.test_dataset import xlsx_bytes
        rows = '<row r="1"><c r="A1" t="inlineStr"><is><t>x</t></is></c></row>' + '<row r="2"><c r="A2"><v>1</v></c></row>' * 50000
        b = bytearray(xlsx_bytes(rows))
        name = "xl/worksheets/sheet1.xml"
        info = zipfile.ZipFile(io.BytesIO(bytes(b))).getinfo(name)
        struct.pack_into("<I", b, info.header_offset + 22, 1000)            # en-tête local
        i = 0
        while (i := bytes(b).find(b"PK\x01\x02", i)) >= 0:                  # répertoire central
            n = struct.unpack_from("<H", b, i + 28)[0]
            if bytes(b[i + 46:i + 46 + n]) == name.encode():
                struct.pack_into("<I", b, i + 24, 1000)
            i += 4
        with self.assertRaises(D.DataError):
            self.load("bombe.xlsx", bytes(b), limits=D.Limits(max_decompresse=100_000))


class ReportDocFromJournalTests(unittest.TestCase):
    def test_report_doc_builds_from_journal(self):
        from fygo import docreport as R
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            (d / "ventes.csv").write_text(GEN.csv_text(), encoding="utf-8")
            A.analyse(d / "ventes.csv", d / "src" / "analyse", [d], mesure="ca = quantite * prix_unitaire * (1 - remise)",
                      dimensions=["region"], periode="date")
            (d / "src" / "spec.json").write_text(json.dumps({"titre": "Ventes", "sections": [
                {"titre": "Journal", "source": {"type": "data", "fichier": "analyse/journal.json"}}]}), encoding="utf-8")
            R.build(d / "src" / "spec.json", d / "doc", date="2026-11-20T10:00:00")
            md = (d / "doc" / "rapport.md").read_text()
            for cid in ("[C01]", "[C03]", "[C04]", "[C05]"):
                self.assertIn(cid, md)
            self.assertTrue(R.verify(d / "doc", rebuild=True)["conforme"])


class ChatDataV010Fixes(ChatDataV010):
    """Défauts trouvés par l'essai réel du 20/11 (essai 1) : chemin relatif refusé, agrégat écrit « somme(col) »."""

    def test_relative_path_and_label_form_aggregate(self):
        a = self.adapter.assistant
        for f in ("ventes.csv", "ventes/../ventes.csv"):
            if ".." in f:
                with self.assertRaises(Exception):
                    T._data_query(a, {"fichier": f, "operation": "groupby", "agg": ["compte"]}, "")
                continue
            out = json.loads(T._data_query(a, {"fichier": f, "operation": "groupby", "by": ["region"], "agg": ["somme(ca)", "compte(*)"],
                                               "calculs": ["ca = quantite * prix_unitaire * (1 - remise)"], "dedoublonner": True}, ""))
            self.assertEqual(out["resultat"]["colonnes"], ["region", "somme(ca)", "compte(*)"])
        for sub in ("autre", "encore"):
            (self.docs / sub).mkdir()
            (self.docs / sub / "x.csv").write_text("a\n1\n", encoding="utf-8")
        with self.assertRaises(ValueError):                      # nom ambigu : jamais de choix au hasard
            T._data_query(a, {"fichier": "x.csv", "operation": "groupby", "agg": ["compte"]}, "")
        out = json.loads(T._data_query(a, {"fichier": "autre/x.csv", "operation": "groupby", "agg": ["compte"]}, ""))
        self.assertEqual(out["resultat"]["lignes"], [[1]])
        self.assertEqual(D.parse_agg("somme(ca)"), D.parse_agg("somme:ca"))
        self.assertEqual(D.parse_agg("compte(*)"), D.parse_agg("compte"))


class OutlierImpactTests(SalesCaseTests):
    def test_outlier_impact_against_oracle(self):
        j = self.out["csv"]["journal"]
        self.assertEqual([x["enregistrement"] for x in j["alertes"] if "enregistrement" in x], self.att["zscore"]["aberrantes"])   # [309]
        self.assertFalse([x for x in j["alertes"] if "colonnes" in x])          # la mesure utilise toutes les colonnes numériques
        rec = j["alertes"][0]
        # oracle : CA de la ligne aberrante / CA de sa région (Centre) et de son mois (2025-10)
        centre = next(r["ca"] for r in self.att["ca_par_region"] if r["region"] == "Centre")
        octobre = next(m["ca"] for m in self.att["ca_mensuel"] if m["mois"] == "2025-10")
        self.assertIn(A.fr(100 * rec["valeur"] / centre, 1) + " % de ca de region = Centre", rec["texte"])
        self.assertIn(A.fr(100 * rec["valeur"] / octobre, 1) + " % de ca du mois 2025-10", rec["texte"])
        self.assertEqual(rec["calculs"], ["C02", "C04", "C05"])
        self.assertIn("## Points d'attention", (self.root / "rapport-csv" / "rapport.md").read_text())


class UnusedColumnsAlertTests(unittest.TestCase):
    def test_measure_ignoring_a_numeric_column_is_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            (d / "v.csv").write_text(GEN.csv_text(), encoding="utf-8")
            j = A.analyse(d / "v.csv", d / "o", [d], mesure="brut = quantite * prix_unitaire", dimensions=["region"],
                          periode="date", ecrire=False)["journal"]
            cols = [x for x in j["alertes"] if "colonnes" in x]
            self.assertEqual(cols[0]["colonnes"], ["remise"])
            self.assertIn("NON utilisées", j and A.render_md(j))


class ChatDataV012Tolerance(unittest.TestCase):
    """Essai réel du 21/11 : gpt-oss écrit « Prix unitaire » sans crochets, `Prix unitaire` ou "Prix unitaire", et
    « somme(X) desc » pour le tri. Un seul nouvel essai, réécriture déclarée ; seuls des noms existants sont encadrés."""

    def setUp(self):
        self.base = ChatDataV010("setUp")
        self.base.setUp()
        self.addCleanup(getattr(self.base, "tearDown", lambda: None))
        self.addCleanup(self.base.doCleanups)          # M1-C : nettoyages de l'instance auxiliaire (profil rc5 restauré, plus de fuite)
        self.adapter, self.docs = self.base.adapter, self.base.docs
        (self.docs / "v12.csv").write_text("Année;Quantité;Prix unitaire;Remise\n2024;2;10,0;0\n2024;1;20,0;50\n2025;3;10,0;0\n",
                                           encoding="utf-8")

    def test_pure_rewrites(self):
        names = ["Année", "Quantité", "Prix unitaire", "Remise"]
        self.assertEqual(T._expr_brackets("ca = Quantité * Prix unitaire * (1 - Remise/100)", names),
                         "ca = Quantité * [Prix unitaire] * (1 - Remise/100)")
        self.assertEqual(T._expr_brackets("ca = Quantité * `Prix unitaire`", names), "ca = Quantité * [Prix unitaire]")
        self.assertEqual(T._expr_brackets('ca = "Prix unitaire" * 2', names), "ca = [Prix unitaire] * 2")
        self.assertEqual(T._expr_brackets("x = [Prix unitaire] * Prix inconnu", names), "x = [Prix unitaire] * Prix inconnu")
        self.assertEqual(T._sort_spec("somme(ca) desc"), "somme(ca):desc")
        self.assertEqual(T._sort_spec("-ca"), "ca:desc")
        self.assertEqual(T._sort_spec("ca"), "ca")

    def test_query_retries_once_and_declares(self):
        a = self.adapter.assistant
        out = json.loads(T._data_query(a, {"fichier": "v12.csv", "operation": "groupby", "by": ["Année"], "agg": ["somme(ca)"],
                                           "calculs": ["ca = Quantité * `Prix unitaire` * (1 - Remise/100)"],
                                           "tri": ["somme(ca) desc"]}, ""))
        self.assertEqual(out["expressions_reecrites"]["calculs"], ["ca = Quantité * [Prix unitaire] * (1 - Remise/100)"])
        vals = {str(r[0]): float(str(r[1]).replace(",", ".")) for r in out["resultat"]["lignes"]}
        self.assertEqual(vals, {"2024": 30.0, "2025": 30.0})

    def test_unknown_column_still_refused(self):
        a = self.adapter.assistant
        with self.assertRaises(Exception):
            T._data_query(a, {"fichier": "v12.csv", "operation": "groupby", "agg": ["somme(x)"], "calculs": ["x = Prix total * 2"]}, "")

    def test_expressions_named(self):
        a = self.adapter.assistant
        (self.docs / "v12d.csv").write_text("Date;Quantité;Prix unitaire\n15/03/2024;2;10,0\n02/05/2024;1;20,0\n10/01/2025;3;10,0\n",
                                            encoding="utf-8")
        out = json.loads(T._data_query(a, {"fichier": "v12d.csv", "operation": "groupby", "by": ["annee(Date)"],
                                           "agg": ["somme:Quantité * Prix unitaire"]}, ""))
        self.assertIn("by", out["expressions_reecrites"])
        vals = {str(r[0]): float(str(r[1]).replace(",", ".")) for r in out["resultat"]["lignes"]}
        self.assertEqual(vals, {"2024": 40.0, "2025": 30.0})
        args, changed = {"mesure": "Quantité * Prix unitaire"}, {}
        T._name_expressions(args, ["Quantité", "Prix unitaire"], analyse=True, changed=changed)
        self.assertEqual(changed["mesure"], ["mesure = Quantité * Prix unitaire"])
        changed = {}
        T._name_expressions({"by": ["Date"], "agg": ["somme(Quantité)"]}, ["Date", "Quantité"], analyse=False, changed=changed)
        self.assertEqual(changed, {})                                      # formes valides : rien n'est réécrit
