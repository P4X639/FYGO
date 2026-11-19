"""`fygo data` V0.9 — critères CB-01 à CB-11 de docs/DONNEES.md.

Les réponses attendues viennent de `tests/data_synth.py` (calcul analytique à partir de la construction, sans `fygo`) et,
pour les recoupements, de SQLite chargé par le module `csv` seul."""
from __future__ import annotations

import contextlib
import csv
import io
import json
import math
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from fygo import datachart as C
from fygo import dataset as D
from tests import data_synth as S

SVG = "{http://www.w3.org/2000/svg}"


class SynthCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name).resolve() / "donnees"
        cls.exp = S.write(cls.root)
        cls.roots = [cls.root]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_op(self, name, **op):
        return D.run(dict(op, fichier=str(self.root / name)), self.roots)

    def col(self, r, name):
        return next(c for c in r["resultat"]["colonnes"] if c["nom"] == name)


# --- CB-02 / CB-03 / CB-10 : réponses connues, pour chaque format et encodage ------------------------------------------
class KnownAnswerTests(SynthCase):
    FILES = list(S.files())

    def test_profile_every_format(self):
        e = self.exp
        for name in self.FILES:
            with self.subTest(name):
                r = self.run_op(name, type="profil")
                self.assertEqual(r["provenance"]["total_enregistrements"], e["enregistrements"])
                u = self.col(r, "unites")
                self.assertEqual(u["type"], "entier")
                self.assertEqual((u["compte"], u["manquants"]), (e["unites"]["compte"], e["unites"]["manquants"]))
                self.assertEqual(u["manquants_detail"], e["unites"]["detail"])
                self.assertEqual(u["somme"], e["unites"]["somme"])                       # entiers : égalité exacte
                self.assertAlmostEqual(u["moyenne"], e["unites"]["moyenne"], places=12)
                self.assertAlmostEqual(u["variance"], e["unites"]["variance"], places=10)
                self.assertAlmostEqual(u["ecart_type"], math.sqrt(e["unites"]["variance"]), places=10)
                self.assertEqual((u["mediane"], u["min"], u["max"], u["distincts"], u["etendue"]),
                                 (e["unites"]["mediane"], 1, 10, 10, 9))
                p = self.col(r, "prix")
                self.assertEqual(p["type"], "decimal")
                self.assertEqual(p["somme"], e["prix"]["somme"])                         # multiples de 1/4 : exact
                self.assertEqual((p["min"], p["max"], p["distincts"]), (1.25, 10.0, 8))
                v = self.col(r, "valeur")
                self.assertEqual((v["somme"], v["min"], v["max"]), (e["valeur"]["somme"], -9000, 10000))
                ab = r["resultat"]["anomalies"]["aberrantes"]["valeur"]
                self.assertEqual(ab["compte"], 2)
                self.assertEqual([x["enregistrement"] for x in ab["valeurs"]], e["valeur"]["aberrantes_enregistrements"])
                d = r["resultat"]["anomalies"]["doublons"]
                self.assertEqual((d["lignes_en_trop"], d["groupes"]), (5, 5))
                self.assertEqual(d["exemples"], e["doublons"]["exemples"])
                dt = self.col(r, "date")
                self.assertEqual((dt["type"], dt["min"], dt["max"]), ("date", e["date_min"], e["date_max"]))
                ville = self.col(r, "ville")
                self.assertEqual(ville["distincts"], 4)
                self.assertIn("Saint-Étienne", [x[0] for x in ville["valeurs_frequentes"]])  # encodage correctement décodé

    def test_encodings_declared(self):
        enc = {n: self.run_op(n, type="profil")["provenance"]["encodage"] for n in self.FILES}
        self.assertEqual(enc["ventes-utf8bom.csv"], "utf-8 (BOM)")
        self.assertTrue(enc["ventes-cp1252.csv"].startswith("cp1252"))
        self.assertEqual(enc["ventes-utf16.tsv"], "utf-16 (BOM)")

    def test_missing_markers_configurable(self):
        r = self.run_op("ventes-utf8bom.csv", type="profil", manquants="")        # seulement les vides
        u = self.col(r, "unites")
        self.assertEqual(u["type"], "texte")                                      # « NA », « null », « - » restent du texte
        self.assertEqual(u["manquants"], 12)
        r = self.run_op("ventes-utf8bom.csv", type="profil", manquants=["na", "NULL", "-"])   # casse ignorée
        u = self.col(r, "unites")
        self.assertEqual((u["type"], u["manquants"]), ("entier", 36))
        self.assertEqual(u["manquants_detail"], {"vides": 12, "na": 12, "NULL": 6, "-": 6})
        self.assertEqual(r["operation"]["manquants"], ["na", "NULL", "-"])
        self.assertEqual(r["resultat"]["manquants_marques"], {"unites": {"na": 12, "NULL": 6, "-": 6}})
        self.assertTrue(D.verify(json.loads(json.dumps(r)), self.roots)["conforme"])

    def test_groupby_global_and_new_aggs(self):
        e = self.exp["unites"]
        r = self.run_op("ventes.xlsx", type="groupby", agg=["compte", "somme:unites", "moyenne:unites", "mediane:unites",
                                                             "variance:unites", "ecart_type:unites", "distincts:ville", "compte:unites"])
        self.assertEqual(r["resultat"]["colonnes"][0], "compte(*)")
        row = r["resultat"]["lignes"]
        self.assertEqual(len(row), 1)
        c, s, m, med, var, sd, dv, cu = row[0]
        self.assertEqual((c, s, med, dv, cu), (245, e["somme"], e["mediane"], 4, e["compte"]))
        self.assertAlmostEqual(m, e["moyenne"], places=12)
        self.assertAlmostEqual(var, e["variance"], places=10)
        self.assertAlmostEqual(sd, math.sqrt(e["variance"]), places=10)

    def test_groupby_region_sorted_top(self):
        r = self.run_op("ventes.json", type="groupby", by=["region"], agg=["compte"])
        self.assertEqual({k: v for k, v in r["resultat"]["lignes"]}, self.exp["region_compte"])
        r = self.run_op("ventes.json", type="groupby", by=["region"], agg=["compte"], tri=["compte(*):desc", "region"], top=2)
        self.assertEqual(r["resultat"]["lignes"], [["Nord", 62], ["Est", 61]])   # 62, puis égalité à 61 départagée par region
        self.assertEqual(r["resultat"]["top"], {"n": 2, "lignes_avant_top": 4, "lignes_rendues": 2})

    def test_pivot(self):
        for name in ("ventes-cp1252.csv", "ventes.jsonl"):
            r = self.run_op(name, type="pivot", lignes="region", colonnes_pivot="produit", agg="compte")
            res = r["resultat"]
            self.assertEqual(res["colonnes"], ["region", "A", "B", "C", "(total)"])
            got = {(line[0], p): line[1 + k] for line in res["lignes"] for k, p in enumerate("ABC")}
            self.assertEqual({f"{a}|{b}": v for (a, b), v in got.items()}, self.exp["pivot_region_produit"])
            self.assertEqual({line[0]: line[-1] for line in res["lignes"]}, self.exp["region_compte"])
            self.assertEqual(res["total"][-1], 245)
        r = self.run_op("ventes-utf8bom.csv", type="pivot", lignes="region", colonnes_pivot="produit", agg="mediane:unites")
        nord = next(line for line in r["resultat"]["lignes"] if line[0] == "Nord")
        # total de ligne = médiane des unités de Nord (recalculée), pas une somme de médianes
        vals = sorted(int(x["unites"]) for x in S.logical_rows() if x["region"] == "Nord" and x["unites"].isdigit())
        self.assertEqual(nord[-1], (vals[len(vals) // 2] + vals[(len(vals) - 1) // 2]) / 2 if len(vals) % 2 == 0 else vals[len(vals) // 2])

    def test_pivot_column_limit(self):
        with self.assertRaises(D.LimitError):
            D.run({"type": "pivot", "fichier": str(self.root / "ventes.json"), "lignes": "region", "colonnes_pivot": "id"},
                  self.roots, D.Limits(max_colonnes_pivot=50))

    def test_rows_top(self):
        r = self.run_op("ventes-utf16.tsv", type="lignes", colonnes=["id", "valeur"], tri=["valeur:desc"], top=3)
        self.assertEqual(r["resultat"]["enregistrements"], self.exp["top3_valeur_desc"])
        self.assertEqual(r["resultat"]["lignes"], [[51, 10000], [1, 100], [2, 100]])
        r = self.run_op("ventes-utf8bom.csv", type="lignes", colonnes=["unites"], tri=["unites"])
        vals = [x[0] for x in r["resultat"]["lignes"]]
        self.assertEqual(vals[-36:], [None] * 36)                                 # vides toujours en dernier
        self.assertEqual(vals[:209], sorted(vals[:209]))
        r = self.run_op("ventes-utf8bom.csv", type="lignes", colonnes=["unites"], tri=["unites:desc"])
        self.assertEqual(r["resultat"]["lignes"][-1], [None])                    # … y compris en ordre décroissant

    def test_charts_series(self):
        r = self.run_op("ventes-cp1252.csv", type="graphique", genre="courbe", x="date")
        self.assertEqual({d: v for d, v in r["resultat"]["points"]}, self.exp["compte_par_date"])
        self.assertEqual([d for d, _ in r["resultat"]["points"]], sorted(self.exp["compte_par_date"]))   # chronologique
        r = self.run_op("ventes.xlsx", type="graphique", genre="histogramme", x="unites", classes=10)
        self.assertEqual(sum(c for _, _, c in r["resultat"]["classes"]), 209)
        r = self.run_op("ventes.json", type="graphique", genre="nuage", x="unites", y="prix")
        self.assertEqual((len(r["resultat"]["points"]), r["resultat"]["ignores_incomplets"]), (209, 36))
        r = self.run_op("ventes.json", type="graphique", genre="barres", x="region")
        self.assertEqual(dict(zip(r["resultat"]["etiquettes"], r["resultat"]["valeurs"])), self.exp["region_compte"])
        self.assertEqual(r["resultat"]["etiquettes"][0], "Nord")                  # tri décroissant de la valeur


# --- CB-11 : recoupement indépendant par SQLite -------------------------------------------------------------------------
class SqliteCrossCheck(SynthCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE v (id INT, region TEXT, produit TEXT, ville TEXT, date TEXT, unites INT, prix REAL, valeur INT)")
        with open(self.root / "ventes-utf8bom.csv", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))[1:]
        conv = []
        for r in rows:
            u = None if r[5].strip().lower() in ("", "na", "n/a", "null", "-") else int(r[5])
            conv.append((int(r[0]), r[1], r[2], r[3], r[4], u, float(r[6]), int(r[7])))
        self.db.executemany("INSERT INTO v VALUES (?,?,?,?,?,?,?,?)", conv)
        self.addCleanup(self.db.close)

    def q(self, sql):
        return self.db.execute(sql).fetchall()

    def test_profile_numbers(self):
        r = self.run_op("ventes-utf8bom.csv", type="profil")
        u = self.col(r, "unites")
        (n, s, avg, ss), = self.q("SELECT COUNT(unites), SUM(unites), AVG(unites), SUM(unites*unites) FROM v")
        self.assertEqual((u["compte"], u["somme"]), (n, s))
        self.assertAlmostEqual(u["moyenne"], avg, delta=1e-9 * abs(avg))
        self.assertAlmostEqual(u["variance"], (ss - s * s / n) / (n - 1), delta=1e-9)
        (sp, mn, mx), = self.q("SELECT SUM(prix), MIN(date), MAX(date) FROM v")
        self.assertEqual(self.col(r, "prix")["somme"], sp)
        self.assertEqual((self.col(r, "date")["min"], self.col(r, "date")["max"]), (mn, mx))
        (dup,), = self.q("SELECT SUM(c - 1) FROM (SELECT COUNT(*) c FROM v GROUP BY id, region, produit, ville, date, "
                         "COALESCE(unites, -1), prix, valeur HAVING c > 1)")
        self.assertEqual(r["resultat"]["anomalies"]["doublons"]["lignes_en_trop"], dup)

    def test_groupby_and_pivot(self):
        r = self.run_op("ventes-utf8bom.csv", type="groupby", by=["produit"], agg=["somme:unites", "moyenne:prix", "compte:unites"])
        want = self.q("SELECT produit, SUM(unites), AVG(prix), COUNT(unites) FROM v GROUP BY produit ORDER BY produit")
        for got, w in zip(r["resultat"]["lignes"], want):
            self.assertEqual((got[0], got[1], got[3]), (w[0], w[1], w[3]))
            self.assertAlmostEqual(got[2], w[2], delta=1e-9 * abs(w[2]))
        r = self.run_op("ventes-utf8bom.csv", type="pivot", lignes="region", colonnes_pivot="produit", agg="somme:valeur")
        want = {(a, b): s for a, b, s in self.q("SELECT region, produit, SUM(valeur) FROM v GROUP BY region, produit")}
        for line in r["resultat"]["lignes"]:
            for k, p in enumerate("ABC"):
                self.assertEqual(line[1 + k], want[(line[0], p)])
        (tot,), = self.q("SELECT SUM(valeur) FROM v")
        self.assertEqual(r["resultat"]["total"][-1], tot)

    def test_top_rows(self):
        r = self.run_op("ventes-utf8bom.csv", type="lignes", colonnes=["id"], tri=["prix:desc", "id:desc"], top=5)
        want = [x[0] for x in self.q("SELECT rowid FROM v ORDER BY prix DESC, id DESC, rowid ASC LIMIT 5")]
        self.assertEqual(r["resultat"]["enregistrements"], want)


# --- CB-05 : tri ----------------------------------------------------------------------------------------------------------
class SortTests(unittest.TestCase):
    def test_typed_stable_empties_last(self):
        rows = [["b", "10"], ["a", "9"], ["c", ""], ["d", "10"], ["e", "-1"]]
        self.assertEqual(D.sort_index(["k", "v"], rows, [D.parse_sort("v")]), [4, 1, 0, 3, 2])        # numérique, stable
        self.assertEqual(D.sort_index(["k", "v"], rows, [D.parse_sort("v:desc")]), [0, 3, 1, 4, 2])   # vide en dernier
        dates = [["31/01/2026"], ["01/02/2026"], ["15/01/2025"]]
        self.assertEqual(D.sort_index(["d"], dates, [D.parse_sort("d")]), [2, 0, 1])                  # chronologique
        self.assertEqual(D.parse_sort("a:b"), {"colonne": "a:b", "ordre": "asc"})                     # « : » dans un nom
        with self.assertRaises(D.DataError):
            D.sort_index(["k"], rows, [D.parse_sort("absente")])
        with self.assertRaises(D.DataError):
            D._top(0)


# --- CB-07 : graphiques accessibles ----------------------------------------------------------------------------------
class ChartTests(unittest.TestCase):
    HOSTILE = 'x<script>alert(1)</script>&"\x01'

    def check(self, svg):
        root = ET.fromstring(svg)
        self.assertEqual(root.get("role"), "img")
        ids = root.get("aria-labelledby").split()
        found = {e.get("id"): e for e in root.iter() if e.get("id")}
        self.assertEqual([found[i].tag for i in ids], [SVG + "title", SVG + "desc"])
        self.assertTrue(found[ids[0]].text and found[ids[1]].text)
        self.assertNotIn("<script", svg)
        self.assertNotIn("\x01", svg)
        return root

    def test_all_kinds_valid_accessible_deterministic(self):
        svgs = [C.bar(self.HOSTILE, [self.HOSTILE, "b"], [3, 1.5], value_label="v", category_label=self.HOSTILE),
                C.histogram(self.HOSTILE, [[0, 1, 2], [1, 2, 5]], column=self.HOSTILE),
                C.line(self.HOSTILE, [["2026-01-01", 1], ["2026-01-05", None], ["2026-01-09", 3.5], ["2026-02-01", 2]],
                       x_label="date", y_label=self.HOSTILE),
                C.scatter(self.HOSTILE, [[1, 2], [3, -4.5], [10, 7]], x_label="x", y_label="y"),
                C.line("vide", [], x_label="d", y_label="v"), C.scatter("vide", [], x_label="x", y_label="y")]
        for svg in svgs:
            root = self.check(svg)
            texts = [e.text for e in root.iter() if e.tag == SVG + "text"]
            self.assertTrue(texts)
        self.assertIn('x<script>alert(1)</script>&"', [e.text for e in ET.fromstring(svgs[0]).iter() if e.tag == SVG + "title"])
        again = C.line(self.HOSTILE, [["2026-01-01", 1], ["2026-01-05", None], ["2026-01-09", 3.5], ["2026-02-01", 2]],
                       x_label="date", y_label=self.HOSTILE)
        self.assertEqual(svgs[2], again)                                           # mêmes données → mêmes octets
        texts = [e.text for e in ET.fromstring(svgs[3]).iter() if e.tag == SVG + "text"]
        self.assertIn("x", texts)                                                  # titres d'axes présents
        self.assertIn("y", texts)

    def test_nice_ticks(self):
        self.assertEqual(C.nice_ticks(0, 10, 5), [0, 2, 4, 6, 8, 10])
        t = C.nice_ticks(-9000, 10000, 5)
        self.assertLessEqual(t[0], -9000)
        self.assertGreaterEqual(t[-1], 10000)


# --- CB-01 / CB-08 / CB-09 : exports, CLI, vérification -----------------------------------------------------------------
class ExportCliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.root = base / "r"
        self.root.mkdir()
        self.path = self.root / "h.csv"
        self.path.write_text("nom,cat,montant,jour\n=SUM(A1),@x,3,2026-01-02\n+1,-y,4,2026-01-01\n<b>|a,@x,5,2026-01-01\n")
        self.cfg = base / "fygo.toml"
        self.cfg.write_text(f'[data]\nroots = ["{self.root}"]\nmemoire_mo = 0\n')
        self.roots = [self.root]

    def tearDown(self):
        self._tmp.cleanup()

    def main(self, *argv):
        from fygo.__main__ import main
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"FYGO_CONFIG": str(self.cfg)}), contextlib.redirect_stdout(buf):
            rc = main(["data", *argv])
        return rc, buf.getvalue()

    def test_profile_md_and_csv_are_not_json(self):
        rc, md = self.main("profile", str(self.path), "--format", "md")
        self.assertEqual(rc, 0)
        self.assertTrue(md.startswith("| colonne |"))
        with self.assertRaises(json.JSONDecodeError):
            json.loads(md)
        self.assertIn("SHA-256", md)
        rc, txt = self.main("profile", str(self.path), "--format", "csv")
        rows = list(csv.reader(io.StringIO(txt)))
        self.assertEqual(rows[0][0], "colonne")
        self.assertEqual(len(rows), 5)

    def test_every_operation_exports_neutralized(self):
        ops = [("groupby", "--by", "nom", "--agg", "somme:montant"), ("rows",), ("pivot", "--lignes", "nom", "--colonnes", "cat"),
               ("chart", "--genre", "barres", "--x", "cat")]
        for op in ops:
            for fmt in ("csv", "md"):
                with self.subTest(op=op[0], fmt=fmt):
                    rc, txt = self.main(op[0], str(self.path), *op[1:], "--format", fmt)
                    self.assertEqual(rc, 0)
                    cells = [c for r in csv.reader(io.StringIO(txt)) for c in r] if fmt == "csv" else \
                        [c.strip() for line in txt.splitlines() if line.startswith("|") for c in line.split(" | ")]
                    for bad in ("=SUM(A1)", "+1", "@x", "-y"):
                        self.assertNotIn(bad, cells)
                    if fmt == "md":
                        self.assertNotIn("<b>", txt)
            rc, txt = self.main(op[0], str(self.path), *op[1:])
            r = json.loads(txt)
            self.assertIn("empreinte_operation", r)
            p = Path(self._tmp.name) / f"{op[0]}.json"
            p.write_text(txt)
            self.assertEqual(self.main("verify", str(p))[0], 0)

    def test_chart_cli_writes_svg_and_verifiable_json(self):
        out = Path(self._tmp.name) / "c.svg"
        rc, _ = self.main("chart", str(self.path), "--genre", "courbe", "--x", "jour", "--y", "montant", "--out", str(out))
        self.assertEqual(rc, 0)
        ET.fromstring(out.read_text())
        r = json.loads(out.with_suffix(".json").read_text())
        self.assertEqual(r["resultat"]["points"], [["2026-01-01", 9], ["2026-01-02", 3]])
        self.assertEqual(self.main("verify", str(out.with_suffix(".json")))[0], 0)

    def test_forged_operation_detected(self):
        r = D.run({"type": "groupby", "fichier": str(self.path), "by": ["cat"], "agg": ["somme:montant"]}, self.roots)
        forged = json.loads(json.dumps(r))
        forged["operation"]["agg"][0]["colonne"] = "autre"
        v = D.verify(forged, self.roots)
        self.assertFalse(v["conforme"])

    def test_report_has_verifiable_charts(self):
        out = Path(self._tmp.name) / "rap"
        D.report(str(self.path), out, self.roots, by=["cat"], aggs=["somme:montant"])
        doc = json.loads((out / "rapport.json").read_text())
        self.assertTrue(doc["graphiques_resultats"])
        self.assertTrue(any(n.startswith("courbe_") for n in doc["graphiques"]))
        for n in doc["graphiques"]:
            ET.fromstring((out / n).read_text())
        self.assertTrue(D.verify(doc, self.roots)["conforme"])
        doc["graphiques_resultats"][0]["resultat"]["x"] = "falsifié"
        self.assertFalse(D.verify(doc, self.roots)["conforme"])

    def test_groupby_requires_by_or_agg(self):
        with self.assertRaises(SystemExit):
            self.main("groupby", str(self.path))


if __name__ == "__main__":
    unittest.main()
