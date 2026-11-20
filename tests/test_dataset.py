"""Tests de l'assistant d'analyse de données (fygo/dataset.py) — critères CA-01 à CA-14 de docs/DONNEES.md.

Les statistiques attendues sont calculées à la main (détail en commentaire), pas recopiées depuis le module."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from fygo import dataset as D
from fygo.guardian import Denied

ROOT = Path(__file__).resolve().parent.parent


def xlsx_bytes(rows_xml: str, shared=(), styles: str | None = None, extra: dict | None = None, sheets=("donnees",),
               workbook_pr: str = "") -> bytes:
    """Classeur minimal écrit à la main (aucune bibliothèque) : une ou plusieurs feuilles, chaînes partagées, styles."""
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", f"<workbook {ns} {rns}>{workbook_pr}<sheets>" + "".join(
            f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                       f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml" Type="x"/>' for i in range(1, len(sheets) + 1))
                   + "</Relationships>")
        for i in range(1, len(sheets) + 1):
            body = rows_xml if i == 1 else '<row r="1"><c r="A1" t="inlineStr"><is><t>autre</t></is></c></row>' \
                                           '<row r="2"><c r="A2"><v>7</v></c></row>'
            z.writestr(f"xl/worksheets/sheet{i}.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")
        if shared:
            z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>")
        if styles:
            z.writestr("xl/styles.xml", f"<styleSheet {ns}>{styles}</styleSheet>")
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "donnees"
        self.root.mkdir()
        self.outside = Path(self._tmp.name).resolve() / "dehors"
        self.outside.mkdir()
        self.roots = [self.root]

    def tearDown(self):
        self._tmp.cleanup()

    def put(self, name: str, content, folder: Path | None = None) -> Path:
        p = (folder or self.root) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
        return p

    def load(self, name, content, **kw):
        return D.load(self.put(name, content), self.roots, **kw)

    def run_op(self, **op):
        return D.run(op, self.roots, op.pop("limits", None) if "limits" in op else None)

    def col(self, result, name):
        return next(c for c in result["resultat"]["colonnes"] if c["nom"] == name)


# --- CA-01 : CSV ---------------------------------------------------------------------------------------------------
class CsvTests(Base):
    def test_comma(self):
        t = self.load("a.csv", "x,y\n1,a\n2,b\n")
        self.assertEqual(t.columns, ["x", "y"])
        self.assertEqual(t.rows, [["1", "a"], ["2", "b"]])
        self.assertEqual(t.provenance["delimiteur"], ",")
        self.assertEqual(t.provenance["encodage"], "utf-8")

    def test_semicolon_and_decimal_comma(self):
        t = self.load("a.csv", "nom;montant\nA;1,5\nB;2,25\nC;3\n")
        self.assertEqual(t.meta["delimiteur"], ";")
        self.assertTrue(t.decimal_comma)
        r = self.run_op(type="profil", fichier=str(self.root / "a.csv"))
        c = self.col(r, "montant")
        self.assertEqual(c["type"], "decimal")
        self.assertAlmostEqual(c["somme"], 6.75)            # 1,5 + 2,25 + 3

    def test_comma_decimal_not_accepted_with_comma_delimiter(self):
        self.assertEqual(D.classify("1,5", decimal_comma=False), "texte")

    def test_tsv_and_pipe(self):
        self.assertEqual(self.load("a.tsv", "a\tb\n1\t2\n").columns, ["a", "b"])
        self.assertEqual(self.load("p.csv", "a|b|c\n1|2|3\n4|5|6\n").meta["delimiteur"], "|")

    def test_bom_utf8(self):
        t = self.load("b.csv", "﻿col,v\nx,1\n".encode("utf-8"))
        self.assertEqual(t.columns, ["col", "v"])
        self.assertEqual(t.provenance["encodage"], "utf-8 (BOM)")

    def test_cp1252(self):
        t = self.load("c.csv", "ville\nBézier\n".encode("cp1252"))
        self.assertEqual(t.rows[0][0], "Bézier")
        self.assertTrue(t.provenance["encodage"].startswith("cp1252"))

    def test_utf16_bom(self):
        t = self.load("u.csv", "a,b\n1,é\n".encode("utf-16"))
        self.assertEqual(t.rows, [["1", "é"]])

    def test_short_and_long_rows(self):
        t = self.load("s.csv", "a,b,c\n1,2\n1,2,3,4\n1,2,3\n")
        self.assertEqual(t.rows[0], ["1", "2", ""])
        self.assertEqual(t.rows[1], ["1", "2", "3"])
        self.assertEqual(t.meta["lignes_courtes"]["enregistrements"], [1])
        self.assertEqual(t.meta["lignes_longues"]["enregistrements"], [2])

    def test_duplicate_and_empty_headers(self):
        t = self.load("h.csv", "a,a,\n1,2,3\n")
        self.assertEqual(t.columns, ["a", "a_2", "colonne_3"])

    def test_quoted_multiline(self):
        t = self.load("q.csv", 'a,b\n"ligne 1\nligne 2",x\n')
        self.assertEqual(t.rows, [["ligne 1\nligne 2", "x"]])

    def test_empty_and_binary(self):
        with self.assertRaises(D.DataError):
            self.load("vide.csv", "")
        with self.assertRaises(D.DataError):
            self.load("bin.csv", b"a,b\n\x00\x01\x02")

    def test_malformed_csv_cell_limit(self):
        with self.assertRaises(D.DataError):
            self.load("m.csv", "a,b\n" + "x" * 200 + ",1\n", limits=D.Limits(max_cellule=100))


# --- CA-02 : JSON ---------------------------------------------------------------------------------------------------
class JsonTests(Base):
    def test_array_of_objects_and_nesting(self):
        t = self.load("a.json", json.dumps([{"a": 1, "b": {"c": "x"}, "l": [1, 2]}, {"a": 2.5, "d": True, "b": {"c": None}}]))
        self.assertEqual(t.columns, ["a", "b.c", "l", "d"])
        self.assertEqual(t.rows, [["1", "x", "[1, 2]", ""], ["2.5", "", "", "true"]])
        self.assertEqual(t.provenance["format"], "json")

    def test_json_lines(self):
        t = self.load("a.jsonl", '{"a": 1}\n\n{"a": 2, "b": "z"}\n')
        self.assertEqual(t.columns, ["a", "b"])
        self.assertEqual(t.rows, [["1", ""], ["2", "z"]])
        self.assertEqual(t.provenance["format"], "jsonl")

    def test_json_lines_detected_in_json_extension(self):
        self.assertEqual(self.load("b.json", '{"a": 1}\n{"a": 2}\n').provenance["format"], "jsonl")

    def test_refused_structures(self):
        for name, txt in (("o.json", '{"a": 1}'), ("n.json", "[1, 2]"), ("s.json", '"x"'), ("m.json", "[{\"a\": 1},"),
                          ("bad.jsonl", '{"a": 1}\n{oups}\n'), ("nan.json", '[{"a": NaN}]')):
            with self.subTest(name), self.assertRaises(D.DataError):
                self.load(name, txt)

    def test_depth_limit(self):
        deep = '[{"a": ' + '{"b": ' * 25 + "1" + "}" * 25 + "}]"
        with self.assertRaises(D.LimitError):
            self.load("deep.json", deep)
        self.load("ok.json", '[{"a": ' + '{"b": ' * 5 + "1" + "}" * 5 + "}]")

    def test_extreme_depth_no_crash(self):              # profondeur qui ferait échouer le décodeur (RecursionError)
        with self.assertRaises(D.LimitError):
            self.load("abyss.json", "[" * 200_000 + "]" * 200_000)


# --- CA-03 : XLSX -------------------------------------------------------------------------------------------------
class XlsxTests(Base):
    STYLES = ('<numFmts><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="165" formatCode="0.00&quot;d&quot;"/></numFmts>'
              '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs>')

    def sample(self):
        rows = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="inlineStr"><is><t>jour</t></is></c>'
                '<c r="D1" t="inlineStr"><is><t>ok</t></is></c></row>'
                '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>10</v></c><c r="C2" s="1"><v>45658</v></c><c r="D2" t="b"><v>1</v></c></row>'
                '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><f>B2*2</f><v>20</v></c><c r="C3" s="2"><v>45659</v></c><c r="D3" t="b"><v>0</v></c></row>'
                '<row r="4"><c r="A4" t="str"><f>"=A1"</f><v>=HYPERLINK("x")</v></c><c r="B4" s="3"><v>3.5</v></c><c r="D4" t="e"><v>#DIV/0!</v></c></row>'
                '<row r="5"><c r="A5" t="s"><v>2</v></c><c r="B5"><f>SUM(B2:B4)</f></c></row>')
        return xlsx_bytes(rows, shared=("nom", "valeur", "Nord", "Sud"), styles=self.STYLES, sheets=("donnees", "notes"))

    def test_values_formulas_dates(self):
        t = self.load("c.xlsx", self.sample())
        self.assertEqual(t.columns, ["nom", "valeur", "jour", "ok"])
        self.assertEqual(t.rows[0], ["Nord", "10", "2025-01-01", "true"])     # 45658 = 1er janvier 2025 (base 1899-12-30)
        self.assertEqual(t.rows[1], ["Sud", "20", "2025-01-02", "false"])     # formule B2*2 : valeur en cache 20, NON évaluée
        self.assertEqual(t.rows[2][0], '=HYPERLINK("x")')                      # texte en cache, jamais interprété
        self.assertEqual(t.rows[2][1], "3.5")                                  # format « 0.00"d" » : le d entre guillemets n'en fait pas une date
        self.assertEqual(t.rows[3][1], "")                                     # formule sans valeur en cache : vide
        self.assertEqual(t.meta["formules"], 3)
        self.assertEqual(t.meta["formules_sans_cache"], 1)
        self.assertEqual(t.meta["feuilles"], ["donnees", "notes"])
        self.assertTrue(any("NON évaluée" in n for n in t.meta["notes"]))

    def test_sheet_selection(self):
        t = self.load("c.xlsx", self.sample(), sheet="notes")
        self.assertEqual((t.columns, t.rows), (["autre"], [["7"]]))
        with self.assertRaises(D.DataError):
            self.load("c2.xlsx", self.sample(), sheet="absente")

    def test_date1904(self):
        b = xlsx_bytes('<row r="1"><c r="A1" t="inlineStr"><is><t>d</t></is></c></row><row r="2"><c r="A2" s="1"><v>0</v></c></row>',
                       styles=self.STYLES, workbook_pr='<workbookPr date1904="1"/>')
        self.assertEqual(self.load("d.xlsx", b).rows, [["1904-01-01"]])

    def test_existing_demo_workbook(self):              # classeur réel du dépôt (évals docspace), lu sans openpyxl
        t = D.load(ROOT / "evals" / "docspace_demo" / "objectifs.xlsx", [ROOT / "evals" / "docspace_demo"])
        self.assertEqual(t.columns, ["region", "objectif_trimestre"])
        self.assertEqual(t.rows, [["Nord", "5000"], ["Sud", "3500"]])

    def test_macros_refused(self):
        b = xlsx_bytes('<row r="1"><c r="A1"><v>1</v></c></row>', extra={"xl/vbaProject.bin": b"\x00macro"})
        with self.assertRaises(Denied):
            self.load("m.xlsx", b)
        with self.assertRaises(Denied):
            self.load("m.xlsm", xlsx_bytes('<row r="1"><c r="A1"><v>1</v></c></row>'))

    def test_doctype_refused(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("xl/workbook.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><workbook>&a;</workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", "<Relationships/>")
        with self.assertRaises(D.DataError):
            self.load("e.xlsx", b.getvalue())

    def test_malformed(self):
        for name, content in (("x.xlsx", b"pas un zip"), ("y.xls", b"\xd0\xcf\x11\xe0"), ("z.csv", xlsx_bytes("<row/>"))):
            with self.subTest(name), self.assertRaises(D.DataError):
                self.load(name, content)
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("autre.txt", "x")
        with self.assertRaises(D.DataError):
            self.load("w.xlsx", b.getvalue())

    def test_decompressed_size_limit(self):              # bombe ZIP : contrôle des tailles déclarées avant lecture
        b = xlsx_bytes('<row r="1"><c r="A1"><v>1</v></c></row>', extra={"xl/media/gros.bin": b"0" * 300_000})
        with self.assertRaises(D.LimitError):
            self.load("g.xlsx", b, limits=D.Limits(max_decompresse=100_000))


# --- CA-05 : typage -------------------------------------------------------------------------------------------------
class TypingTests(unittest.TestCase):
    def test_classify(self):
        cases = {"12": "entier", "-3": "entier", "+4": "entier", "007": "texte", "0": "entier", "1.5": "decimal",
                 "-.5": "decimal", "1e3": "decimal", "1e999": "texte", "nan": "texte", "inf": "texte", "": "vide",
                 "  ": "vide", "true": "booleen", "Oui": "booleen", "faux": "booleen", "2025-02-28": "date",
                 "2025-02-30": "texte", "28/02/2025": "date", "2025-02-28T10:30:00": "date", "2025-02-28 10:30": "date",
                 "2026-01": "texte", "abc": "texte", "1 000": "texte", "1" * 31: "texte", "9" * 30: "entier"}
        for s, want in cases.items():
            with self.subTest(s):
                self.assertEqual(D.classify(s), want)

    def test_column_type(self):
        self.assertEqual(D.column_type({"entier": 3, "vide": 2}), "entier")
        self.assertEqual(D.column_type({"entier": 3, "decimal": 1}), "decimal")
        self.assertEqual(D.column_type({"entier": 3, "texte": 1}), "texte")
        self.assertEqual(D.column_type({"vide": 4}), "vide")
        self.assertEqual(D.column_type({"date": 2}), "date")
        self.assertEqual(D.column_type({"booleen": 1, "entier": 1}), "texte")


# --- CA-06 / CA-07 : profil et anomalies ---------------------------------------------------------------------------
class ProfileTests(Base):
    def setUp(self):
        super().setUp()
        # x = 2 4 4 4 5 5 7 9 (+ une valeur manquante) ; moyenne 40/8 = 5 ; médiane (4+5)/2 = 4,5 ;
        # écart-type échantillon = racine(Σ(x−5)² / 7) = racine((9+1+1+1+0+0+4+16)/7) = racine(32/7) ≈ 2,13809 ;
        # quartiles « inclusive » : Q1 en position 1,75 → 4 ; Q3 en position 5,25 → 5 + 0,25×(7−5) = 5,5 ;
        # IQR 1,5 → bornes [1,75 ; 7,75] → 9 est aberrant (enregistrement 8).
        rows = [("2", "a", "2025-01-03", "oui", "k"), ("4", "b", "2025-01-01", "non", "k"), ("4", "b", "", "oui", "k"),
                ("4", "b", "2025-02-10", "oui", "k"), ("5", "c", "2024-12-31", "", "k"), ("5", "c", "2025-01-02", "non", "k"),
                ("7", "=cmd|' /C calc'!A0", "2025-01-05", "oui", "k"), ("9", "a", "2025-01-04", "oui", "k"),
                ("", "a", "2025-01-06", "non", "k"), ("4", "b", "", "oui", "k")]
        self.path = self.put("p.csv", "x,t,d,b,k,vide\n" + "".join(",".join(r) + ",\n" for r in rows))
        self.r = D.run({"type": "profil", "fichier": str(self.path)}, self.roots)

    def test_numeric_by_hand(self):
        c = self.col(self.r, "x")
        # 10 enregistrements : 9 valeurs (2 4 4 4 5 5 7 9 4), 1 manquante — la dernière ligne est un doublon de la 3ᵉ.
        # Avec le 4 supplémentaire : 2 4 4 4 4 5 5 7 9 ; somme 44 ; moyenne 44/9 ; médiane 4 ;
        # Q1 position 2 → 4 ; Q3 position 6 → 5 ; IQR 1 → bornes [2,5 ; 6,5] : 2, 7 et 9 aberrants.
        self.assertEqual(c["type"], "entier")
        self.assertEqual((c["compte"], c["manquants"], c["distincts"]), (9, 1, 5))
        self.assertEqual((c["min"], c["max"], c["somme"]), (2, 9, 44))
        self.assertAlmostEqual(c["moyenne"], 44 / 9)
        self.assertEqual(c["mediane"], 4)
        ss = sum((v - 44 / 9) ** 2 for v in (2, 4, 4, 4, 4, 5, 5, 7, 9))
        self.assertAlmostEqual(c["ecart_type"], math.sqrt(ss / 8))
        self.assertEqual((c["q1"], c["q3"]), (4, 5))
        ab = self.r["resultat"]["anomalies"]["aberrantes"]["x"]
        self.assertEqual((ab["borne_basse"], ab["borne_haute"]), (2.5, 6.5))
        self.assertEqual([v["enregistrement"] for v in ab["valeurs"]], [1, 7, 8])

    def test_classic_series_by_hand(self):
        p = self.put("s.csv", "x\n" + "\n".join(["2", "4", "4", "4", "5", "5", "7", "9"]) + "\n")
        c = self.col(D.run({"type": "profil", "fichier": str(p)}, self.roots), "x")
        self.assertEqual((c["moyenne"], c["mediane"], c["q1"], c["q3"]), (5.0, 4.5, 4.0, 5.5))
        self.assertAlmostEqual(c["ecart_type"], math.sqrt(32 / 7))
        ab = D.run({"type": "profil", "fichier": str(p)}, self.roots)["resultat"]["anomalies"]["aberrantes"]["x"]
        self.assertEqual((ab["borne_basse"], ab["borne_haute"], ab["compte"]), (1.75, 7.75, 1))

    def test_text_dates_bools(self):
        t = self.col(self.r, "t")
        self.assertEqual(t["valeurs_frequentes"][:2], [["b", 4], ["a", 3]])   # b ×4, a ×3, c ×2
        self.assertEqual(t["distincts"], 4)
        d = self.col(self.r, "d")
        self.assertEqual((d["type"], d["min"], d["max"], d["manquants"]), ("date", "2024-12-31", "2025-02-10", 2))
        b = self.col(self.r, "b")
        self.assertEqual((b["type"], b["vrai"], b["faux"], b["manquants"]), ("booleen", 6, 3, 1))

    def test_anomalies(self):
        a = self.r["resultat"]["anomalies"]
        self.assertEqual(a["doublons"]["lignes_en_trop"], 1)
        self.assertEqual(a["doublons"]["exemples"], [[3, 10]])
        self.assertEqual(a["constantes"], ["k"])
        self.assertEqual(a["vides"], ["vide"])
        self.assertEqual(self.col(self.r, "vide")["type"], "vide")


# --- CA-08 / CA-09 : agrégations et filtres -------------------------------------------------------------------------
class GroupFilterTests(Base):
    def setUp(self):
        super().setUp()
        self.path = self.put("v.csv", "region,produit,unites,prix,date\nNord,A,10,1.5,2025-01-01\nSud,A,5,2,2025-01-02\n"
                                      "Nord,B,7,,2025-02-01\nNord,A,3,4.5,2025-03-01\nSud,B,,1,2025-03-02\n")

    def gb(self, by, agg, filtres=()):
        return D.run({"type": "groupby", "fichier": str(self.path), "by": by, "agg": agg, "filtres": list(filtres)}, self.roots)

    def test_sum_mean_count(self):
        r = self.gb(["region"], ["somme:unites", "moyenne:prix", "compte", "compte:prix", "min:date", "max:unites"])
        res = r["resultat"]
        self.assertEqual(res["colonnes"], ["region", "somme(unites)", "moyenne(prix)", "compte(*)", "compte(prix)", "min(date)", "max(unites)"])
        # Nord : unités 10+7+3 = 20 ; prix (1,5+4,5)/2 = 3 (une valeur vide) ; 3 lignes ; 2 prix ; 1ʳᵉ date 2025-01-01 ; max 10
        # Sud  : unités 5 (une vide) ; prix (2+1)/2 = 1,5 ; 2 lignes ; 2 prix ; 2025-01-02 ; max 5
        self.assertEqual(res["lignes"], [["Nord", 20, 3.0, 3, 2, "2025-01-01", 10], ["Sud", 5, 1.5, 2, 2, "2025-01-02", 5]])
        self.assertEqual(res["valeurs_vides_ignorees"], {"somme(unites)": 1, "moyenne(prix)": 1, "compte(prix)": 1, "max(unites)": 1})

    def test_multi_by(self):
        res = self.gb(["region", "produit"], ["somme:unites"])["resultat"]
        self.assertEqual(res["lignes"], [["Nord", "A", 13], ["Nord", "B", 7], ["Sud", "A", 5], ["Sud", "B", None]])  # aucune valeur : None (comme SQL), pas 0

    def test_errors(self):
        with self.assertRaises(D.DataError):
            self.gb(["region"], ["somme:produit"])          # non numérique
        with self.assertRaises(D.DataError):
            self.gb(["inconnue"], ["compte"])
        with self.assertRaises(D.DataError):
            D.parse_agg("centile:x")                        # (mediane est un agrégat depuis la V0.9)
        with self.assertRaises(D.DataError):
            D.parse_agg("somme")

    def test_filters(self):
        cols = ["region", "produit", "unites", "prix", "date"]
        self.assertEqual(D.parse_filter("unites >= 5", cols), {"colonne": "unites", "op": ">=", "valeur": "5"})
        self.assertEqual(D.parse_filter("region contient or", cols), {"colonne": "region", "op": "contient", "valeur": "or"})
        self.assertEqual(D.parse_filter("prix vide", cols)["op"], "vide")
        cases = {"unites >= 5": [1, 2, 3], "unites > 5": [1, 3], "region = Sud": [2, 5], "region != Sud": [1, 3, 4],
                 "prix vide": [3], "unites non_vide": [1, 2, 3, 4], "date >= 2025-02-01": [3, 4, 5],
                 "produit commence_par B": [3, 5], "prix < 2": [1, 5], "unites = 7": [3]}
        for expr, want in cases.items():
            with self.subTest(expr):
                r = D.run({"type": "profil", "fichier": str(self.path), "filtres": [expr]}, self.roots)
                self.assertEqual(r["enregistrements_utilises"]["liste"], want)
        r = self.gb(["region"], ["somme:unites"], ["produit = A", "unites > 3"])
        self.assertEqual(r["resultat"]["lignes"], [["Nord", 10], ["Sud", 5]])

    def test_filter_refusals_and_no_eval(self):
        cols = ["region", "unites"]
        for expr in ("__import__('os').system('id')", "unites ~ 3", "absente = 1"):
            with self.subTest(expr), self.assertRaises(D.DataError):
                D.parse_filter(expr, cols)
        with self.assertRaises(D.DataError):                 # valeur non numérique sur colonne numérique
            D.run({"type": "profil", "fichier": str(self.path), "filtres": ["unites > abc"]}, self.roots)
        import ast                                            # aucun appel eval / exec / compile / __import__ dans le module
        tree = ast.parse((ROOT / "fygo" / "dataset.py").read_text())
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertFalse(called & {"eval", "exec", "compile", "__import__"})


# --- CA-10 : provenance et recalcul ---------------------------------------------------------------------------------
class VerifyTests(Base):
    def test_provenance_and_verify(self):
        p = self.put("v.csv", "a,b\nx,1\ny,2\nx,3\n")
        r = D.run({"type": "groupby", "fichier": str(p), "by": ["a"], "agg": ["somme:b"], "filtres": ["b > 1"]}, self.roots)
        import hashlib
        self.assertEqual(r["provenance"]["sha256"], hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(r["enregistrements_utilises"]["liste"], [2, 3])
        self.assertEqual(r["operation"]["filtres"], [{"colonne": "b", "op": ">", "valeur": "1"}])
        self.assertEqual(r["resultat"]["lignes"], [["x", 3], ["y", 2]])
        self.assertTrue(D.verify(json.loads(json.dumps(r)), self.roots)["conforme"])
        forged = json.loads(json.dumps(r))
        forged["resultat"]["lignes"][0][1] = 4
        v = D.verify(forged, self.roots)
        self.assertFalse(v["conforme"])
        self.assertFalse(v["verifications"][0]["resultat_identique"])
        p.write_text("a,b\nx,1\ny,2\nx,30\n")
        v = D.verify(r, self.roots)
        self.assertFalse(v["conforme"])
        self.assertIn("changé", v["verifications"][0]["raison"])

    def test_verify_respects_roots(self):
        p = self.put("v.csv", "a\n1\n")
        r = D.run({"type": "profil", "fichier": str(p)}, self.roots)
        v = D.verify(r, [self.outside])
        self.assertFalse(v["conforme"])


# --- CA-04 : limites ------------------------------------------------------------------------------------------------
class LimitTests(Base):
    def test_size_rows_columns(self):
        with self.assertRaises(D.LimitError):
            self.load("big.csv", "a\n" + "1\n" * 600, limits=D.Limits(max_octets=1000))
        with self.assertRaises(D.LimitError):
            self.load("rows.csv", "a\n" + "1\n" * 11, limits=D.Limits(max_lignes=10))
        self.assertEqual(len(self.load("rows10.csv", "a\n" + "1\n" * 10, limits=D.Limits(max_lignes=10)).rows), 10)
        with self.assertRaises(D.LimitError):
            self.load("cols.csv", ",".join(f"c{i}" for i in range(11)) + "\n", limits=D.Limits(max_colonnes=10))
        with self.assertRaises(D.LimitError):
            self.load("rows.jsonl", '{"a":1}\n' * 11, limits=D.Limits(max_lignes=10))
        with self.assertRaises(D.LimitError):
            self.load("cols.json", json.dumps([{f"k{i}": i for i in range(11)}]), limits=D.Limits(max_colonnes=10))

    def test_timeout(self):
        p = self.put("t.csv", "a,b\n1,2\n")
        with self.assertRaises(D.LimitError):
            D.run({"type": "profil", "fichier": str(p)}, self.roots, D.Limits(delai_s=-1))

    def test_limits_from_config(self):
        from fygo.config import Config
        lim = D.Limits.from_cfg(Config(overrides={"data.max_lignes": 5, "data.delai_s": 3}))
        self.assertEqual((lim.max_lignes, lim.delai_s, lim.max_colonnes), (5, 3.0, 500))

    def test_memory_cap_in_subprocess(self):
        code = ("import sys; sys.path.insert(0, %r)\nfrom fygo.dataset import apply_memory_limit\napply_memory_limit(300)\n"
                "try:\n    b = bytearray(600 * 2**20)\n    print('alloue')\nexcept MemoryError:\n    print('MemoryError')\n") % str(ROOT)
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertIn("MemoryError", p.stdout, p.stderr)


# --- CA-12 : périmètre -----------------------------------------------------------------------------------------------
class PathTests(Base):
    def test_outside_root(self):
        p = self.put("x.csv", "a\n1\n", folder=self.outside)
        with self.assertRaises(Denied):
            D.load(p, self.roots)

    def test_dotdot(self):
        self.put("x.csv", "a\n1\n")
        with self.assertRaises(Denied):
            D.load(f"{self.root}/sous/../x.csv", self.roots)

    def test_symlink_out_and_in(self):
        target = self.put("secret.csv", "a\n1\n", folder=self.outside)
        (self.root / "lien.csv").symlink_to(target)
        with self.assertRaises(Denied):
            D.load(self.root / "lien.csv", self.roots)
        inside = self.put("ok.csv", "a\n1\n")
        (self.root / "lien2.csv").symlink_to(inside)             # même un lien interne est refusé
        with self.assertRaises(Denied):
            D.load(self.root / "lien2.csv", self.roots)

    def test_symlinked_directory(self):
        self.put("s.csv", "a\n1\n", folder=self.outside)
        (self.root / "rep").symlink_to(self.outside)
        with self.assertRaises(Denied):
            D.load(self.root / "rep" / "s.csv", self.roots)
        sub = self.root / "vrai"
        sub.mkdir()
        self.put("t.csv", "a\n1\n", folder=sub)
        (self.root / "rep2").symlink_to(sub)
        with self.assertRaises(Denied):
            D.load(self.root / "rep2" / "t.csv", self.roots)

    def test_root_reached_through_symlinked_parent(self):     # un lien AU-DESSUS de la racine ne concerne pas le périmètre
        alias = Path(self._tmp.name).resolve() / "alias"
        alias.symlink_to(self._tmp.name)
        self.put("ok.csv", "a\n1\n")
        self.assertEqual(D.load(alias / "donnees" / "ok.csv", self.roots).rows, [["1"]])

    def test_not_regular_and_missing(self):
        os.mkfifo(self.root / "fifo.csv")
        with self.assertRaises(Denied):
            D.load(self.root / "fifo.csv", self.roots)
        with self.assertRaises(D.DataError):
            D.load(self.root / "absent.csv", self.roots)
        with self.assertRaises(Denied):
            D.load(self.root, self.roots)

    def test_roots_default_to_docspace(self):
        from fygo.config import Config
        from fygo.docspace import DocSpace
        from types import SimpleNamespace
        cfg = Config()
        self.assertEqual(D.allowed_roots(cfg), DocSpace(SimpleNamespace(cfg=cfg)).roots)
        self.assertEqual(D.allowed_roots(Config(overrides={"data.roots": [str(self.root)]})), [self.root])


# --- CA-11 / CA-13 : sorties ------------------------------------------------------------------------------------------
class OutputTests(Base):
    HOSTILE = ["=SUM(A1)", "+1", "-2+3", "@cmd", "\tx", "\rx", "<script>alert(1)</script>", "a|b"]

    def test_neutralize(self):
        for v in self.HOSTILE[:6]:
            self.assertTrue(D.neutralize(v).startswith("'"), v)
        self.assertEqual(D.neutralize("normal"), "normal")
        self.assertEqual(D.neutralize(-5), -5)                   # nombre calculé : intact
        self.assertEqual(D.md_cell("=1+1"), "'=1+1")
        self.assertEqual(D.md_cell("a|b"), "a\\|b")
        self.assertEqual(D.md_cell("<b>"), "&lt;b&gt;")
        rows = list(__import__("csv").reader(io.StringIO(D.to_csv(["=h"], [["=x"], [-3], ["@y"]]))))
        self.assertEqual(rows, [["'=h"], ["'=x"], ["-3"], ["'@y"]])

    def test_svg_escaped_and_valid(self):
        svg = D.bar_svg('Titre <script>&"', ["<script>alert(1)</script>", "a\x01b"], [3, 1.5])
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertNotIn("<script>", svg)
        texts = [e.text for e in root.iter() if e.tag.endswith("text")]
        self.assertIn('Titre <script>&"', texts)
        self.assertIn("ab", texts)
        self.assertEqual(D.histogram([1, 2, 3, 4], 2), [(1, 2.5, 2), (2.5, 4, 2)])
        self.assertEqual(D.histogram([5, 5], 4), [(5, 5, 2)])

    def test_report(self):
        p = self.put("r.csv", "nom,montant,cat\n" + "".join(f"{v},{i},{'ab'[i % 2]}\n" for i, v in enumerate(self.HOSTILE)))
        out = Path(self._tmp.name) / "sortie"
        info = D.report(str(p), out, self.roots, by=["cat"], aggs=["somme:montant"])
        names = set(os.listdir(out))
        self.assertTrue({"rapport.md", "rapport.json", "groupby.svg"} <= names)
        self.assertTrue(any(n.startswith("histogramme_") for n in names))
        md = (out / "rapport.md").read_text()
        self.assertIn("'=SUM(A1)", md)
        self.assertNotIn("| =SUM", md)
        self.assertNotIn("<script>", md)
        self.assertIn(info["sha256"], md)
        for n in names:
            if n.endswith(".svg"):
                ET.fromstring((out / n).read_text())
        doc = json.loads((out / "rapport.json").read_text())
        self.assertEqual(len(doc["resultats"]), 2)
        self.assertEqual(doc["resultats"][1]["resultat"]["lignes"], [["a", 12], ["b", 16]])   # 0+2+4+6 ; 1+3+5+7
        self.assertTrue(D.verify(doc, self.roots)["conforme"])

    def test_report_refuses_symlink_out(self):
        p = self.put("r.csv", "a\n1\n")
        (Path(self._tmp.name) / "lienout").symlink_to(self.outside)
        with self.assertRaises(Denied):
            D.report(str(p), Path(self._tmp.name) / "lienout", self.roots)


# --- CA-14 : CLI ------------------------------------------------------------------------------------------------------
class CliTests(Base):
    def setUp(self):
        super().setUp()
        self.cfg = Path(self._tmp.name) / "fygo.toml"
        self.cfg.write_text(f'[data]\nroots = ["{self.root}"]\nmemoire_mo = 0\n')
        self.path = self.put("v.csv", "region,unites\nNord,3\nSud,4\nNord,5\n")

    def main(self, *argv):
        from fygo.__main__ import main
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"FYGO_CONFIG": str(self.cfg)}), contextlib.redirect_stdout(buf):
            rc = main(["data", *argv])
        return rc, buf.getvalue()

    def test_profile_groupby_report_verify(self):
        rc, txt = self.main("profile", str(self.path))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(txt)["resultat"]["lignes"], 3)
        rc, txt = self.main("groupby", str(self.path), "--by", "region", "--agg", "somme:unites", "--format", "csv")
        self.assertEqual(txt.splitlines(), ["region,somme(unites)", "Nord,8", "Sud,4"])
        rc, txt = self.main("groupby", str(self.path), "--by", "region", "--agg", "somme:unites")
        res = Path(self._tmp.name) / "res.json"
        res.write_text(txt)
        self.assertEqual(self.main("verify", str(res))[0], 0)
        out = Path(self._tmp.name) / "rap"
        rc, txt = self.main("report", str(self.path), "--out", str(out), "--by", "region", "--agg", "moyenne:unites")
        self.assertEqual(rc, 0)
        self.assertEqual(self.main("verify", str(out / "rapport.json"))[0], 0)
        self.path.write_text("region,unites\nNord,3\n")
        self.assertEqual(self.main("verify", str(out / "rapport.json"))[0], 2)

    def test_refusals_are_clean(self):
        bad = self.put("x.csv", "a\n1\n", folder=self.outside)
        with self.assertRaises(SystemExit) as e:
            self.main("profile", str(bad))
        self.assertIn("refusé", str(e.exception.code))
        with self.assertRaises(SystemExit):
            self.main("groupby", str(self.path))                  # --by manquant

    def test_existing_commands_still_listed(self):
        p = subprocess.run([sys.executable, "-m", "fygo", "--help"], capture_output=True, text=True, cwd=ROOT, timeout=60)
        self.assertEqual(p.returncode, 0)
        for cmd in ("status", "docspace", "kb", "skills", "pipeline", "intel", "backup", "data"):
            self.assertIn(cmd, p.stdout)


if __name__ == "__main__":
    unittest.main()
