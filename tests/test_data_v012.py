"""FYGO Data V0.12 — cas réalistes et livrables traçables : comparaison N / N−1 (mois, trimestre, année), valeurs
aberrantes les plus fortes signalées en premier, une seule lecture et chaînes partagées (fichiers volumineux), classeur
XLSX et rapport PDF écrits en bibliothèque standard, relus et vérifiés contre le journal, lui-même recalculé.

Chaque test de correction échoue sur le code V0.11 (vérifié). Valeurs attendues : calcul à la main (commentaires) ou
oracle indépendant evals/data_v012/oracle.py (n'importe pas fygo)."""
from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from fygo import dataanalyse as A
from fygo import datalivrable as L
from fygo import dataset as D
from tests.test_chat_data import ChatDataCase
from tests.test_dataset import Base

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evals" / "data_v012"
CA = "ca = [Quantité] * [Prix unitaire] * (1 - defaut([Remise], 0) / 100)"


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# Ventes : 2024-01 = 100, 2024-02 = 200, 2025-01 = 150, 2025-02 = 150, 2025-03 = 60 (pas de mars 2024).
# N−1 : 2025-01 vs 2024-01 = +50 % ; 2025-02 vs 2024-02 = −25 % ; 2025-03 : référence absente → None.
# Trimestres : 2024-T1 = 300, 2025-T1 = 360 → +20 %. Années : 2024 = 300, 2025 = 360 → +20 %.
N1 = ("Date;Montant\n15/01/2024;100,00 €\n10/02/2024;200,00 €\n2025-01-05;150,00 €\n20/02/2025;150,00 €\n"
      "2025-03-01;60,00 €\n")


class SeriesN1Tests(Base):
    def analyse(self, text=N1, **kw):
        p = self.put("ventes.csv", text)
        return A.analyse(str(p), None, self.roots, mesure="Montant", periode="Date", ecrire=False, **kw)["journal"]

    def series(self, j, suffix):
        return {next(iter(x.values())): x for x in next(e for e in j["calculs"] if e["libelle"].endswith(suffix))["valeurs_cles"]}

    def test_year_over_year_month_quarter_and_year(self):
        j = self.analyse()
        m = self.series(j, "mensuel")
        self.assertAlmostEqual(m["2025-01"]["evolution_n1_pct"], 50.0)
        self.assertEqual(m["2025-01"]["precedent_n1"], "2024-01")
        self.assertAlmostEqual(m["2025-02"]["evolution_n1_pct"], -25.0)
        self.assertIsNone(m["2025-03"]["evolution_n1_pct"])           # mars 2024 absent : pas d'évolution inventée
        self.assertIsNone(m["2025-03"]["precedent_n1"])
        self.assertIsNone(m["2024-01"]["evolution_n1_pct"])
        self.assertAlmostEqual(m["2025-02"]["evolution_pct"], 0.0)     # l'évolution sur la période précédente reste là
        t = self.series(j, "trimestriel")
        self.assertAlmostEqual(t["2025-T1"]["evolution_n1_pct"], 20.0)
        y = self.series(j, "annuel")
        self.assertEqual(sorted(y), ["2024", "2025"])
        self.assertAlmostEqual(y["2025"]["evolution_n1_pct"], 20.0)
        self.assertEqual(y["2025"]["somme"], 360.0)
        md = A.render_md(j)
        self.assertIn("Évolution N−1", md)
        self.assertIn("année (2025) vs N−1 (2024)", md)
        self.assertTrue(any(g["fichier"].endswith("_n1.svg") for g in j["graphiques"]))

    def test_verify_covers_n1_and_old_derivations_unchanged(self):
        j = self.analyse()
        self.assertTrue(D.verify(j, self.roots)["conforme"])
        forged = json.loads(json.dumps(j))
        e = next(e for e in forged["calculs"] if e["libelle"].endswith("annuel"))
        e["valeurs_cles"][1]["evolution_n1_pct"] = 35.0
        v = D.verify(forged, self.roots)
        self.assertFalse(v["conforme"])
        # une dérivation V0.11 (sans « n1 ») est recalculée à l'identique : pas de clé N−1 ajoutée
        res = {"lignes": [["2024-01", 100.0, 1], ["2024-02", 200.0, 1]]}
        out = A.derive({"fonction": "serie", "periode": "mois"}, res)
        self.assertNotIn("evolution_n1_pct", out[1])
        self.assertAlmostEqual(out[1]["evolution_pct"], 100.0)

    def test_compare_chart_is_valid_svg_with_two_series(self):
        out = Path(self._tmp.name) / "sortie"
        p = self.put("ventes.csv", N1)
        s = A.analyse(str(p), out, self.roots, mesure="Montant", periode="Date")
        svg = next(f for f in s["fichiers"] if f.endswith("_n1.svg"))
        root = ET.fromstring((out / svg).read_text(encoding="utf-8"))
        rects = [r for r in root.iter("{http://www.w3.org/2000/svg}rect") if r.find("{http://www.w3.org/2000/svg}title") is not None]
        self.assertEqual(len(rects), 6)                                # 3 mois × (2024, 2025)
        self.assertIn("2025 comparé à 2024", root.find("{http://www.w3.org/2000/svg}title").text)


class OutlierOrderTests(Base):
    def test_strongest_outliers_reported_first(self):
        # 200 lignes : 190 valeurs ≈ 10, 9 valeurs modérées (60, en tête du fichier), 1 valeur énorme (5 000) en DERNIER.
        # V0.11 : les 5 premières aberrantes dans l'ordre du fichier (les modérées) ; la plus forte n'était jamais signalée.
        rows = ["Date;Montant"] + [f"2025-01-{1 + k % 28:02d};60" for k in range(9)] + \
               [f"2025-02-{1 + k % 28:02d};{10 + k % 3}" for k in range(190)] + ["2025-03-01;5000"]
        p = self.put("m.csv", "\n".join(rows) + "\n")
        j = A.analyse(str(p), None, self.roots, mesure="Montant", periode="Date", ecrire=False)["journal"]
        shown = [a["enregistrement"] for a in j["alertes"] if "enregistrement" in a]
        self.assertEqual(shown[0], 200)
        an = next(e for e in j["calculs"] if e["libelle"].startswith("Valeurs aberrantes"))
        zs = an["resultat"]["resultat"]["colonnes"]["Montant"]["zscore"]["valeurs"]
        self.assertEqual([abs(z["z"]) for z in zs], sorted((abs(z["z"]) for z in zs), reverse=True))
        self.assertEqual(an["resultat"]["operation"]["ordre"], "ecart")
        self.assertTrue(D.verify(j, self.roots)["conforme"])           # l'ordre est rejoué par verify

    def test_order_flag_absent_keeps_v011_results(self):
        p = self.put("m.csv", "x\n1\n1\n1\n1\n1\n1\n1\n1\n1\n100\n")
        r = D.run({"type": "anomalies", "fichier": str(p)}, self.roots)
        self.assertNotIn("ordre", r["operation"])
        with self.assertRaises(D.DataError):
            D.run({"type": "anomalies", "fichier": str(p), "ordre": "hasard"}, self.roots)


class LargeFileTests(Base):
    def test_repeated_cells_share_one_string(self):
        text = "Canal;Retour;Id\n" + "".join(f"Web;non;{k}\n" for k in range(50))
        t = self.load("v.csv", text)
        self.assertTrue(all(r[0] is t.rows[0][0] and r[1] is t.rows[0][1] for r in t.rows))
        self.assertEqual([r[2] for r in t.rows], [str(k) for k in range(50)])

    def test_analyse_reads_the_file_once(self):
        p = self.put("ventes.csv", N1)
        with mock.patch.object(D, "load", wraps=D.load) as spy:
            A.analyse(str(p), None, self.roots, mesure="Montant", periode="Date", ecrire=False)
        self.assertEqual(spy.call_count, 1)

    def test_limits_refuse_explicitly(self):
        p = self.put("v.csv", "a\n" + "1\n" * 30)
        with self.assertRaisesRegex(D.LimitError, "lignes"):
            A.analyse(str(p), None, self.roots, D.Limits(max_lignes=20), mesure="a", ecrire=False)


class OracleCaseTests(unittest.TestCase):
    def test_all_expected_values_match_oracle(self):
        m = _module(EV / "mesurer.py", "mesurer_v012")
        qs = {q["id"]: q for q in json.loads((EV / "questions.json").read_text(encoding="utf-8"))["questions"]}
        att = json.loads((EV / "attendu.json").read_text(encoding="utf-8"))["attendus"]
        bad, n = [], 0
        for a in att:
            for label, exp, got, ok in m.checks(qs[a["id"]], a):
                n += 1
                if not ok:
                    bad.append((a["id"], label, exp, got))
        self.assertGreaterEqual(n, 880)
        self.assertEqual(bad[:10], [])

    def test_oracle_is_independent_and_reproducible(self):
        src = (EV / "oracle.py").read_text(encoding="utf-8")
        self.assertNotIn("import fygo", src)
        self.assertNotIn("from fygo", src)
        out = subprocess.run(["python3", str(EV / "oracle.py")], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), json.loads((EV / "attendu.json").read_text(encoding="utf-8")))

    def test_four_encodings_same_results(self):
        res = []
        for f in ("ventes.csv", "ventes_utf8.csv", "ventes_cp1252.csv", "ventes_latin1.csv"):
            j = A.analyse(str(EV / "jeux" / f), None, [EV / "jeux"], mesure=CA, dimensions=["Région"], ecrire=False)["journal"]
            reg = next(e for e in j["calculs"] if e["libelle"].endswith("(classement)"))
            res.append({x["valeur"]: round(x["somme"] or 0, 6) for x in reg["valeurs_cles"]})
        self.assertIn("Île-de-France", res[0])
        self.assertIn("Provence-Alpes-Côte d'Azur", res[0])
        self.assertTrue(all(r == res[0] for r in res[1:]))


class DeliverableTests(Base):
    def setUp(self):
        super().setUp()
        shutil.copy(EV / "jeux" / "releves_magasins.csv", self.root / "releves.csv")
        self.out = Path(self._tmp.name) / "sortie"
        self.s = A.analyse(str(self.root / "releves.csv"), self.out, self.roots, mesure="Montant TTC",
                           dimensions=["Magasin", "Rayon"], periode="Horodatage")
        self.j = self.s["journal"]

    def test_files_and_manifest(self):
        for f in ("rapport.xlsx", "rapport.pdf", "tracabilite.csv", "livrables.json", "journal.json"):
            self.assertIn(f, self.s["fichiers"])
        m = json.loads((self.out / "livrables.json").read_text(encoding="utf-8"))
        self.assertEqual(m["source"]["sha256"], self.j["sha256"])
        names = {x["fichier"] for x in m["livrables"]}
        self.assertTrue({"rapport.xlsx", "rapport.pdf", "C04.csv", "tracabilite.csv"} <= names)
        v = D.verify_file(self.out / "journal.json", self.roots)
        self.assertTrue(v["conforme"], [c for c in v["verifications"] if not c["conforme"]])
        self.assertTrue(any(c.get("livrable") == "rapport.pdf" for c in v["verifications"]))

    def test_xlsx_rereads_with_two_independent_readers(self):
        data = (self.out / "rapport.xlsx").read_bytes()
        r = L.read_xlsx(data)
        self.assertEqual(r["erreurs"], [])
        self.assertIn(self.j["sha256"], r["proprietes"]["subject"])
        tot = next(e for e in self.j["calculs"] if e["libelle"].startswith("Total"))
        sheet = r["feuilles"][next(n for n in r["feuilles"] if n.startswith(tot["id"]))]
        self.assertIn(tot["valeurs_cles"]["somme(Montant TTC)"], sheet[-1])          # nombre exact, cellule numérique
        # deuxième lecteur : celui des données (fygo.dataset), feuille « Traçabilité » lue comme une table
        t = D.load(self.out / "rapport.xlsx", [self.out], sheet="Traçabilité")
        self.assertEqual(t.columns[0], "Calcul")
        self.assertEqual(t.rows[0][0], "C01")
        self.assertEqual(t.rows[2][9], tot["empreinte_resultat"])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            self.assertFalse(any("vba" in n.lower() for n in z.namelist()))
            self.assertNotIn(b"<f>", b"".join(z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/")))

    def test_pdf_structure_text_and_tamper_detection(self):
        data = (self.out / "rapport.pdf").read_bytes()
        r = L.read_pdf(data)
        self.assertEqual(r["erreurs"], [])
        self.assertGreaterEqual(r["pages"], 3)
        text = "\n".join("\n".join(p) for p in r["texte"])
        self.assertIn(self.j["sha256"], text)
        self.assertIn("Traçabilité", text)
        self.assertIn("Magasin", r["texte"][0][-1] + "".join(r["texte"][0]))
        self.assertEqual(L.check_pdf(data, self.j, json.loads((self.out / "livrables.json").read_text())["journal"]["sha256"]), [])
        # falsification : un chiffre clé modifié (même longueur, /Length et xref restent justes) → détecté
        tot = next(e for e in self.j["calculs"] if e["libelle"].startswith("Total"))
        shown = L._pdfstr(A.fr(tot["valeurs_cles"]["somme(Montant TTC)"]))[1:-1]       # tel qu'écrit dans le flux
        i = data.find(shown.encode("latin-1"))
        self.assertGreater(i, 0)
        forged = data[:i] + (b"9" if data[i:i + 1] != b"9" else b"8") + data[i + 1:]
        (self.out / "rapport.pdf").write_bytes(forged)
        v = D.verify_file(self.out / "journal.json", self.roots)
        c = next(c for c in v["verifications"] if c.get("livrable") == "rapport.pdf")
        self.assertFalse(c["conforme"])
        self.assertIn("chiffre clé", c["raison"])
        # structure cassée (un octet ajouté avant la table xref) → décalages faux
        broken = data.replace(b"\nendobj\n", b"\n endobj\n", 1)
        self.assertTrue(any("xref" in e for e in L.read_pdf(broken)["erreurs"]))
        # décalage d'un seul objet faux dans la table xref → nommé
        xs = data.rfind(b"xref\n0 ")
        k = data.index(b" 00000 n", xs)
        bad = data[:k - 1] + bytes([(data[k - 1] - 48 + 1) % 10 + 48]) + data[k:]
        self.assertTrue(any("décalage xref faux" in e for e in L.read_pdf(bad)["erreurs"]))

    def test_xlsx_tamper_detected(self):
        p = self.out / "rapport.xlsx"
        src = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in src.namelist():
                b = src.read(n)
                if n == "xl/worksheets/sheet4.xml":                  # C03 Total : la somme modifiée
                    b = b.replace(b"<v>994430.65</v>", b"<v>994431.65</v>")
                z.writestr(n, b)
        self.assertNotEqual(buf.getvalue(), p.read_bytes())
        sha = json.loads((self.out / "livrables.json").read_text())["journal"]["sha256"]
        self.assertTrue(any("C03" in e for e in L.check_xlsx(buf.getvalue(), self.j, sha)))

    def test_missing_deliverable_or_changed_source_not_conform(self):
        (self.out / "tracabilite.csv").unlink()
        v = D.verify_file(self.out / "journal.json", self.roots)
        self.assertFalse(v["conforme"])
        self.assertTrue(any(c.get("livrable") == "tracabilite.csv" and not c["conforme"] for c in v["verifications"]))

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext absent")
    def test_external_reader_if_present(self):
        out = subprocess.run(["pdftotext", "-layout", str(self.out / "rapport.pdf"), "-"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(self.j["sha256"], out.stdout)
        self.assertIn("Chiffres clés", out.stdout)

    def test_no_deliverables_when_disabled(self):
        out = Path(self._tmp.name) / "sans"
        s = A.analyse(str(self.root / "releves.csv"), out, self.roots, mesure="Montant TTC", livrables=False)
        self.assertNotIn("rapport.xlsx", s["fichiers"])
        self.assertTrue(D.verify_file(out / "journal.json", self.roots)["conforme"])


class ChatDataV012(ChatDataCase):
    def setUp(self):
        super().setUp()
        self.enable()
        self.docs = Path(self.tmp.name).resolve() / "docs"
        self.docs.mkdir()
        shutil.copy(EV / "jeux" / "ventes.csv", self.docs / "ventes.csv")
        self.sys.cfg.raw.setdefault("docspace", {})["roots"] = [str(self.docs)]

    def test_analyse_tool_gives_n1_and_deliverables(self):
        from chat import tools as T
        out = json.loads(T._data_analyse(self.adapter.assistant, {"fichier": "ventes.csv", "mesure": CA,
                                                                  "dimensions": ["Région"], "periode": "Date",
                                                                  "filtres": ["Retour = non"]}, ""))
        self.assertIn("annuel", out)
        last = [x for x in out["mensuel"]["lignes"] if x["mois"] != "(vide)"][-1]
        self.assertEqual(last["mois"], "2025-12")
        self.assertIn("evolution_n1_pct", last)
        self.assertTrue(out["troncature"]["reductions"])                # réductions déclarées (24 mois + N−1)
        self.assertTrue(out["rapport"]["xlsx"].endswith("rapport.xlsx"))
        self.assertTrue(Path(out["rapport"]["pdf"]).is_file())
        self.assertLessEqual(len(json.dumps(out, ensure_ascii=False)), T.DATA_OUT_CHARS)


if __name__ == "__main__":
    unittest.main()
