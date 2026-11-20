"""FYGO Data V0.11 — assistant analyste de données : formats français (« 1 234,50 € », unités, dates JJ/MM/AAAA et ISO),
manquants, doublons exacts sur le texte d'origine et quasi-doublons signalés, colonnes ambiguës REFUSÉES ou signalées,
évolutions mensuelles et trimestrielles (%), graphiques adaptés, export CSV français, valeurs dérivées vérifiées.

Chaque test vise une correction et échoue sans elle (code V0.10). Valeurs attendues calculées à la main (commentaires) ou
par l'oracle indépendant evals/data_v011/oracle.py (n'importe pas fygo)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from fygo import dataanalyse as A
from fygo import dataset as D
from tests.test_dataset import Base

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evals" / "data_v011"


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# Achats : 5 lignes + 1 doublon exact (n° 6 = n° 1) + 1 quasi-doublon (n° 7 = n° 2 écrit « 1234,50 » sans espace).
# Montant HT : 1 234,50 + 980,00 + manquant (NA) + 2 500,25 + 10,00 = 4 724,75 (n° 6 retiré ; n° 7 = 1 234,50 compté → 5 959,25)
FR = ("Date;Fournisseur;Poids;Montant HT;Montant TTC\n"
      "15/01/2025;Atelier Bresle;12 kg;980,00 €;1 176,00 €\n"
      "2025-01-20;Papeterie Lunel;3,5 kg;1 234,50 €;1 481,40 €\n"
      "03/02/2025;Atelier Bresle;1 250 kg;NA;-\n"
      "2025-03-10;ATELIER BRESLE ;7 kg;2 500,25;3 000,30\n"
      "11/04/2025;Papeterie Lunel;-;10,00 €;12,00 €\n"
      "15/01/2025;Atelier Bresle;12 kg;980,00 €;1 176,00 €\n"
      "20/01/2025;Papeterie Lunel;3,5 kg;1234,50 €;1 481,40 €\n")


class NumberParsingTests(unittest.TestCase):
    def test_french_numbers_units_and_codes(self):
        P = D.parse_number_fr
        self.assertEqual(P("1 234,50 €"), (1234.5, "€", True))
        self.assertEqual(P("1 234,50"), (1234.5, None, True))
        self.assertEqual(P("1 234"), (1234, None, False))
        self.assertEqual(P("1.234,5"), (1234.5, None, True))
        self.assertEqual(P("12 kg"), (12, "kg", False))
        self.assertEqual(P("-3,5 h"), (-3.5, "h", True))
        self.assertEqual(P("3.5"), (3.5, None, True))
        for bad in ("007", "1 23", "12.345.678", "06 12 34 56 78", "CMD-1", "1,2,3", "12 kilogrammes", "", "abc"):
            self.assertIsNone(P(bad), bad)

    def test_french_dates(self):
        self.assertEqual(D.parse_date_fr("05/03/2025")[1], "2025-03-05")       # jour/mois, jamais mois/jour
        self.assertEqual(D.parse_date_fr("5/3/2025")[1], "2025-03-05")
        self.assertEqual(D.parse_date_fr("2025-03-05")[1], "2025-03-05")
        self.assertIsNone(D.parse_date_fr("31/02/2025"))


class NormalisationTests(Base):
    def prof(self, content=FR, **kw):
        self.put("achats.csv", content)
        return D.run(dict({"type": "profil", "fichier": str(self.root / "achats.csv"), "normaliser": True}, **kw), self.roots)

    def test_types_units_and_legacy_unchanged(self):
        r = self.prof()
        cols = {c["nom"]: c for c in r["resultat"]["colonnes"]}
        self.assertEqual(cols["Montant HT"]["type"], "decimal")
        self.assertEqual(cols["Montant HT"]["unite"], "€")
        self.assertEqual(cols["Poids"]["type"], "decimal")
        self.assertEqual(cols["Poids"]["unite"], "kg")
        self.assertEqual(cols["Date"]["type"], "date")
        self.assertTrue(r["operation"]["normaliser"])
        legacy = D.run({"type": "profil", "fichier": str(self.root / "achats.csv")}, self.roots)
        self.assertNotIn("normaliser", legacy["operation"])                       # V0.10 : résultats vérifiables à l'identique
        self.assertEqual({c["nom"]: c["type"] for c in legacy["resultat"]["colonnes"]}["Montant HT"], "texte")

    def test_sum_of_french_amounts(self):
        r = D.run({"type": "groupby", "fichier": str(self.root / "a.csv") if False else str(self.put("a.csv", FR)), "by": [],
                   "agg": ["somme:Montant HT"], "dedoublonner": True, "normaliser": True}, self.roots)
        self.assertTrue(math.isclose(r["resultat"]["lignes"][0][0], 5959.25))      # 980 + 1234,5 + 2500,25 + 10 + 1234,5

    def test_exact_duplicates_use_original_text_and_quasi_reported(self):
        r = self.prof(dedoublonner=True)
        self.assertEqual(r["resultat"]["dedoublonnage"]["enregistrements_retires"], [6])   # pas le n° 7 (écriture différente)
        q = r["resultat"]["quasi_doublons"]
        self.assertEqual((q["lignes_en_trop"], q["exemples"]), (1, [[2, 7]]))
        self.assertEqual(r["resultat"]["anomalies"]["doublons"]["lignes_en_trop"], 0)

    def test_heterogeneous_units_and_almost_numeric_not_guessed(self):
        r = self.prof("duree;note\n1,5 h;1\n45 min;2\n2 h;3\n30 min;4\n1 h;environ 5\n")
        n = r["resultat"]["normalisation"]
        self.assertEqual(n["unites_heterogenes"], {"duree": ["h", "min"]})
        self.assertEqual(n["presque_numeriques"]["note"]["exemples"], ["environ 5"])
        self.assertEqual({c["nom"]: c["type"] for c in r["resultat"]["colonnes"]}, {"duree": "texte", "note": "texte"})
        with self.assertRaisesRegex(D.DataError, "mélange des unités \\(h, min\\)"):
            A.analyse(self.root / "achats.csv", None, self.roots, mesure="duree", ecrire=False)
        with self.assertRaisesRegex(D.DataError, "presque numérique.*environ 5"):
            A.analyse(self.root / "achats.csv", None, self.roots, mesure="note", ecrire=False)

    def test_french_filter_value_on_normalised_column(self):
        self.put("achats.csv", FR)
        r = D.run({"type": "groupby", "fichier": str(self.root / "achats.csv"), "by": [], "agg": ["compte"], "dedoublonner": True,
                   "normaliser": True, "filtres": ["Montant HT >= 1 000,00", "Date >= 01/02/2025"]}, self.roots)
        self.assertEqual(r["resultat"]["lignes"][0][0], 1)                         # seul 2 500,25 (10/03)
        self.assertEqual(r["operation"]["filtres"][0]["valeur"], "1 000,00")        # filtre enregistré tel que donné

    def test_csv_fr_export(self):
        self.put("achats.csv", FR)
        r = D.run({"type": "groupby", "fichier": str(self.root / "achats.csv"), "by": ["Fournisseur"], "agg": ["somme:Montant HT"],
                   "normaliser": True, "dedoublonner": True}, self.roots)
        txt = D.export(r, "csv-fr")
        self.assertTrue(txt.startswith("﻿Fournisseur;somme(Montant HT)\r\n"))
        self.assertIn("Papeterie Lunel;2479,0\r\n", txt)                           # 1 234,50 + 1 234,50 + 10,00


class AmbiguityTests(Base):
    def test_ambiguous_measure_refused_with_candidates(self):
        self.put("achats.csv", FR)
        with self.assertRaisesRegex(D.DataError, "ambiguë.*« Montant HT », « Montant TTC »"):
            A.analyse(self.root / "achats.csv", None, self.roots, mesure="montant", ecrire=False)
        s = A.analyse(self.root / "achats.csv", None, self.roots, mesure="montant ht", ecrire=False)   # casse seule : unique
        self.assertEqual(s["journal"]["mesure"], "Montant HT")
        amb = [a for a in s["journal"]["alertes"] if a.get("type") == "colonnes_ambigues"]
        self.assertEqual(amb[0]["autres"], ["Montant TTC"])

    def test_repeated_header_refused_even_when_exact(self):
        self.put("m.csv", "region;montant;montant\nNord;10;12\nSud;20;24\n")
        with self.assertRaisesRegex(D.DataError, "apparaît 2 fois.*« montant », « montant_2 »"):
            A.analyse(self.root / "m.csv", None, self.roots, mesure="montant", ecrire=False)
        with self.assertRaisesRegex(D.DataError, "apparaît 2 fois"):
            A.analyse(self.root / "m.csv", None, self.roots, mesure="x = montant * 2", ecrire=False)
        s = A.analyse(self.root / "m.csv", None, self.roots, mesure="montant_2", ecrire=False)
        self.assertEqual(s["journal"]["calculs"][2]["valeurs_cles"]["somme(montant_2)"], 36)

    def test_dimension_variants_reported(self):
        self.put("achats.csv", FR)
        s = A.analyse(self.root / "achats.csv", None, self.roots, mesure="Montant HT", dimensions=["Fournisseur"], ecrire=False)
        v = [a for a in s["journal"]["alertes"] if a.get("type") == "variantes_dimension"]
        self.assertEqual(v[0]["groupes"], [["ATELIER BRESLE", "Atelier Bresle"]])


class TemporalTests(Base):
    # janvier 100, février 150 (+50 %), mars absent, avril 90 (précédent absent → None), (vide) 5 ; T1 250, T2 90 (−64 %)
    CSV = ("date;v\n05/01/2025;100\n2025-02-03;100\n20/02/2025;50\n02/04/2025;90\n;5\n")

    def setUp(self):
        super().setUp()
        self.put("t.csv", self.CSV)
        self.s = A.analyse(self.root / "t.csv", self.root / "out", self.roots, mesure="v", periode="date")
        self.j = self.s["journal"]

    def series(self, suffix):
        return next(e for e in self.j["calculs"] if e["libelle"].endswith(suffix))

    def test_monthly_and_quarterly_evolution(self):
        m = {x["mois"]: x for x in self.series("mensuel")["valeurs_cles"]}
        self.assertEqual([m[k]["somme"] for k in ("2025-01", "2025-02", "2025-04", "(vide)")], [100, 150, 90, 5])
        self.assertIsNone(m["2025-01"]["evolution_pct"])
        self.assertTrue(math.isclose(m["2025-02"]["evolution_pct"], 50.0))
        self.assertIsNone(m["2025-04"]["evolution_pct"])                          # mars absent : pas de comparaison inventée
        self.assertIsNone(m["2025-04"]["precedent"])
        self.assertNotIn("evolution_pct", m["(vide)"])
        q = {x["trimestre"]: x for x in self.series("trimestriel")["valeurs_cles"]}
        self.assertEqual((q["2025-T1"]["somme"], q["2025-T2"]["somme"]), (250, 90))
        self.assertTrue(math.isclose(q["2025-T2"]["evolution_pct"], -64.0))
        self.assertEqual(q["2025-T2"]["precedent"], "2025-T1")

    def test_charts_fit_the_data_and_verify_covers_derived_values(self):
        names = {g["calcul"]: g["fichier"] for g in self.j["graphiques"]}
        quarter = self.series("trimestriel")["id"]
        svg = (self.root / "out" / names[quarter]).read_text()
        ET.fromstring(svg)
        self.assertNotIn("<polyline", svg)                                          # trimestres : barres, pas une courbe
        md = (self.root / "out" / "rapport.md").read_text()
        self.assertIn("↘ −64,0 %", md)
        self.assertNotIn("'-", md)
        self.assertTrue(D.verify(self.j, self.roots)["conforme"])
        bad = json.loads(json.dumps(self.j))
        e = next(e for e in bad["calculs"] if e["libelle"].endswith("trimestriel"))
        e["valeurs_cles"][1]["evolution_pct"] = 12.0                                # évolution falsifiée, résultat intact
        v = D.verify(bad, self.roots)
        self.assertFalse(v["conforme"])
        self.assertIn("valeurs dérivées", json.dumps(v, ensure_ascii=False))
        self.assertTrue((self.root / "out" / f"{quarter}.fr.csv").read_text(encoding="utf-8").startswith("﻿"))

    def test_two_months_drawn_as_bars(self):
        self.put("u.csv", "date;v\n05/01/2025;1\n05/02/2025;2\n")
        s = A.analyse(self.root / "u.csv", self.root / "o2", self.roots, mesure="v", periode="date")
        g = next(g for g in s["journal"]["graphiques"] if g["titre"].startswith("v mensuel"))
        self.assertNotIn("<polyline", (self.root / "o2" / g["fichier"]).read_text())

    def test_dimension_chart_truncation_declared(self):
        self.put("w.csv", "k;v\n" + "".join(f"g{i};{i}\n" for i in range(35)))
        s = A.analyse(self.root / "w.csv", None, self.roots, mesure="v", dimensions=["k"], ecrire=False)
        self.assertIn("30 premières valeurs sur 35", s["journal"]["graphiques"][0]["titre"])   # 35 groupes (g0 : somme 0)


class OracleCaseTests(unittest.TestCase):
    """Les trois jeux synthétiques de evals/data_v011 (CSV « ; », XLSX, JSON) : chaque valeur de l'oracle indépendant."""

    def test_all_expected_values_match_oracle(self):
        gen = _module(EV / "generer.py", "gen_v011")
        oracle = _module(EV / "oracle.py", "oracle_v011")
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp).resolve()
            with contextlib.redirect_stdout(io.StringIO()):
                gen.main(["generer", str(d)])
            for name in ("achats.csv", "stocks.xlsx", "interventions.json"):      # fichiers versionnés = générateur
                self.assertEqual((d / name).read_bytes(), (EV / "jeux" / name).read_bytes(), name)
            qs = json.loads((EV / "questions.json").read_text(encoding="utf-8"))["questions"]
            mes = _module(EV / "mesurer.py", "mesurer_v011")
            bad, n = [], 0
            for q in qs:
                att = oracle.answer(q, d)
                for label, exp, got, ok in mes.checks(q, att):
                    n += 1
                    if not ok:
                        bad.append((q["id"], label, exp, got))
            self.assertEqual(bad, [])
            self.assertGreaterEqual(n, 170)


# --- outil du chat ----------------------------------------------------------------------------------------------------
from tests.test_chat_data import ChatDataCase                      # noqa: E402
from chat import tools as T                                        # noqa: E402


class ChatDataV011(ChatDataCase):
    def setUp(self):
        super().setUp()
        self.enable()
        self.docs = Path(self.tmp.name).resolve() / "docs"
        self.docs.mkdir()
        for f in (EV / "jeux").iterdir():
            (self.docs / f.name).write_bytes(f.read_bytes())
        self.sys.cfg.raw.setdefault("docspace", {})["roots"] = [str(self.docs)]

    def test_analyse_tool_on_three_formats(self):
        a = self.adapter.assistant
        for f, m, dim, per in (("achats.csv", "Montant HT", "Fournisseur", "Date"), ("stocks.xlsx", "Valeur", "Entrepôt", "Date"),
                               ("interventions.json", "cout", "technicien", "date")):
            out = json.loads(T._data_analyse(a, {"fichier": f, "mesure": m, "dimensions": [dim], "periode": per}, ""))
            self.assertIn("trimestriel", out, f)
            self.assertIn("evolution_pct", out["mensuel"]["lignes"][1], f)
            self.assertEqual(out["normalisation"][m].get("unite"), "€", f)
            self.assertLessEqual(len(json.dumps(out, ensure_ascii=False)), T.DATA_OUT_CHARS)
        out = json.loads(T._data_analyse(a, {"fichier": "achats.csv", "mesure": "Montant HT", "periode": "Date"}, ""))
        self.assertEqual(out["quasi_doublons"]["lignes_en_trop"], 3)
        with self.assertRaisesRegex(Exception, "ambiguë.*Montant TTC"):
            T._data_analyse(a, {"fichier": "achats.csv", "mesure": "montant"}, "")
        with self.assertRaisesRegex(Exception, "montant_2"):
            T._data_analyse(a, {"fichier": "stocks.xlsx", "mesure": "montant"}, "")

    def test_profile_and_query_read_french_formats(self):
        a = self.adapter.assistant
        p = json.loads(T._data_profile(a, {"fichier": "interventions.json"}, ""))
        cols = {c["nom"]: c for c in p["colonnes"]}
        self.assertEqual((cols["cout"]["type"], cols["cout"]["unite"]), ("decimal", "€"))
        self.assertEqual(p["anomalies"]["unites_heterogenes"], {"duree": ["h", "min"]})
        q = json.loads(T._data_query(a, {"fichier": "achats.csv", "operation": "groupby", "agg": ["somme:Poids"],
                                         "dedoublonner": True}, ""))
        self.assertIsInstance(q["resultat"]["lignes"][0][0], float)


if __name__ == "__main__":
    unittest.main()


class TestQueryAmbiguity(unittest.TestCase):
    """V0.11, essai réel : « montant total » → le modèle choisissait Montant TTC seul. Le refus nomme les candidates."""
    def test_ambiguous_column_refused_with_candidates(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from chat import tools as T
        from fygo.dataset import DataError
        d = Path(tempfile.mkdtemp())
        (d / "a.csv").write_text("Fournisseur;Montant HT;Montant TTC\nX;10,00;12,00\nY;20,00;24,00\n", encoding="utf-8")
        with mock.patch.object(T, "_data_roots", lambda a: [d]), mock.patch.object(T, "_data_file", lambda a, f: str(d / "a.csv")):
            with self.assertRaises(DataError) as cm:
                T._data_query(None, {"fichier": "a.csv", "operation": "groupby", "by": [], "agg": ["somme:montant"]}, "")
        self.assertIn("AMBIGUË", str(cm.exception))
        self.assertIn("Montant HT", str(cm.exception))
        self.assertIn("Montant TTC", str(cm.exception))


class TestQueryDuplicatesWarning(unittest.TestCase):
    def test_groupby_with_duplicates_warns(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        from chat import tools as T
        d = Path(tempfile.mkdtemp())
        (d / "a.csv").write_text("F;M\nX;10\nX;10\nY;5\n", encoding="utf-8")
        with mock.patch.object(T, "_data_roots", lambda a: [d]), mock.patch.object(T, "_data_file", lambda a, f: str(d / "a.csv")):
            out = T._data_query(None, {"fichier": "a.csv", "operation": "groupby", "by": ["F"], "agg": ["somme:M"]}, "")
            self.assertIn("double exact", out)
            out2 = T._data_query(None, {"fichier": "a.csv", "operation": "groupby", "by": ["F"], "agg": ["somme:M"],
                                        "dedoublonner": "true"}, "")
            self.assertNotIn("double exact", out2)


class TestToleranceArgs(unittest.TestCase):
    def test_stringified_list_and_function_syntax(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from chat import tools as T
        self.assertEqual(T._strs("['Fournisseur', 'Mois']", "by"), ["Fournisseur", "Mois"])
        self.assertEqual(T._strs("[__import__('os')]", "by"), ["[__import__('os')]"])     # rien n'est exécuté
        d = Path(tempfile.mkdtemp())
        (d / "a.csv").write_text("F;M\nX;10\nY;5\n", encoding="utf-8")
        with mock.patch.object(T, "_data_roots", lambda a: [d]), mock.patch.object(T, "_data_file", lambda a, f: str(d / "a.csv")):
            out = T._data_query(None, {"fichier": "a.csv", "operation": "groupby", "by": "['F']", "agg": "['somme(M)']"}, "")
        self.assertIn("somme", out)
        self.assertIn("10", out)
