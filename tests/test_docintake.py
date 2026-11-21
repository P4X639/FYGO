"""Traitement documentaire de bout en bout (V0.12) : type réel, sécurité, PDF scanné, extraction, quasi-doublons, versions,
proposition de base, contrôle qualité, provenance, orientation."""
import json
import os
import zipfile
from pathlib import Path
from unittest import skipUnless

from evals import doc_corpus as dc
from fygo import docintake as di
from fygo.ingest import chunks, csv_table, decode
from fygo.kbimport import KbImport
from tests.fake import FakeLLM, make_cfg, tmpdir
from fygo.system import System
from tests.test_core import Base

VENV = Path(os.path.expanduser("~/upstream/venv-tools/bin/python"))


class TestIdentify(Base):
    def put(self, name, data):
        p = Path(self.tmp.name) / name
        p.write_bytes(data)
        return p

    def test_real_type_from_content_not_extension(self):
        cases = {
            "a.pdf": (dc.pdf([["Bonjour"]]), "pdf"),
            "a.docx": (dc.docx([("p", "texte")]), "docx"),
            "a.xlsx": (dc.xlsx({"F": [["a", 1]]}), "xlsx"),
            "a.md": (b"# Titre\n\nTexte avec [lien](http://x).\n", "markdown"),
            "a.csv": (b"a;b;c\n1;2;3\n4;5;6\n", "csv"),
            "a.txt": ("Texte simple accentué.".encode("cp1252"), "texte"),
        }
        for name, (data, kind) in cases.items():
            r = di.identify(self.put(name, data))
            self.assertEqual(r["type"], kind, name)
            self.assertIsNone(di.coherent(Path(name).suffix, r), name)
        self.assertEqual(di.identify(self.put("w.txt", "é".encode("cp1252") * 30))["encodage"], "windows-1252")

    def test_mismatches_and_executables_are_refused(self):
        exe = di.identify(self.put("facture.pdf", b"MZ\x90\x00" + b"\x00" * 64))
        self.assertEqual(exe["famille"], "exécutable")
        self.assertIn("exécutable", di.coherent(".pdf", exe))
        self.assertIn("exécutable", di.coherent(".txt", di.identify(self.put("x.txt", b"\x7fELF\x02\x01" + b"\x00" * 40))))
        self.assertIn("contenu réel : docx", di.coherent(".xlsx", di.identify(self.put("t.xlsx", dc.docx([("p", "x")])))))
        self.assertIn("contenu réel : pdf", di.coherent(".txt", di.identify(self.put("t.txt", dc.pdf([["x"]])))))
        self.assertIn("OLE2", di.identify(self.put("v.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100))["type"])
        self.assertIsNotNone(di.coherent(".pdf", di.identify(self.put("t.pdf", b"juste du texte, pas un PDF du tout"))))


class TestSecurity(Base):
    def put(self, name, data):
        p = Path(self.tmp.name) / name
        p.write_bytes(data)
        return p

    def levels(self, name, data):
        p = self.put(name, data)
        return di.security(p, di.identify(p), data)

    def test_macro_bomb_paths_and_embedded_executables(self):
        self.assertTrue(any(c["niveau"] == "bloquant" and "macro" in c["message"] for c in self.levels("m.docx", dc.docx([("p", "x")], macro=True))))
        old = di.ZIP_MAX_TOTAL
        di.ZIP_MAX_TOTAL = 4 * 2**20                                             # borne abaissée : test rapide
        try:
            bomb = self.levels("b.docx", dc.docx([("p", "x")], bomb_mib=6))
        finally:
            di.ZIP_MAX_TOTAL = old
        self.assertEqual(sum("archive piégée" in c["message"] for c in bomb), 2)  # taille décompressée et taux de compression
        trav = self.levels("t.docx", dc.docx([("p", "x")], extra={"../../evasion.txt": b"x"}))
        self.assertTrue(any("chemin dangereux" in c["message"] for c in trav))
        self.assertTrue(any("exécutable incorporé" in c["message"] for c in self.levels("e.docx", dc.docx([("p", "x")], extra={"word/outil.exe": b"MZ"}))))
        rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" Target="http://exemple.invalid/m.dotm" TargetMode="External"/></Relationships>')
        self.assertTrue(any("référence externe" in c["message"] for c in self.levels("r.docx", dc.docx([("p", "x")], extra={"word/_rels/settings.xml.rels": rels}))))
        self.assertEqual([c for c in self.levels("ok.docx", dc.docx([("p", "x")])) if c["niveau"] == "bloquant"], [])

    def test_active_pdf_is_blocked(self):
        self.assertTrue(any("JavaScript" in c["message"] for c in self.levels("f.pdf", dc.pdf([["x"]], javascript="app.alert(1)"))))
        self.assertEqual(self.levels("ok.pdf", dc.pdf([["Texte"]])), [])


class TestExtractionHelpers(Base):
    def test_csv_becomes_table_and_chunks_repeat_header(self):
        t = csv_table(dc.inventory_csv() * 3)
        parts = chunks(t, 600)
        self.assertGreater(len(parts), 3)
        self.assertTrue(all(p.startswith("| reference | designation") for p in parts))
        self.assertEqual(di.tables(t)["colonnes_max"], 5)
        word = "|  |  |\n| --- | --- |\n| Machine | Intervalle |\n" + "".join(f"| m{i} | {i} h |\n" for i in range(200))
        self.assertTrue(all("| Machine | Intervalle |" in p for p in chunks(word, 500)))   # en-tête vide (mammoth) : 1re ligne

    def test_language_readability_encoding(self):
        self.assertEqual(di.language(dc.NOTES)["code"], "fr")
        self.assertEqual(di.language("The workshop is open from Tuesday to Saturday and the tools must be returned within five days " * 3)["code"], "en")
        self.assertEqual(di.readability(dc.NOTES)["etat"], "lisible")
        self.assertEqual(di.readability(dc.MOJIBAKE)["etat"], "illisible")
        self.assertEqual(di.readability(csv_table("a;b\n" + "".join(f"{i};{i * 2}\n" for i in range(50))))["etat"], "lisible")
        self.assertEqual(decode(dc.LATIN1.encode("cp1252")), (dc.LATIN1, "windows-1252"))

    def test_near_duplicate_measure(self):
        self.assertTrue(di.is_near(di.resemblance(di.shingles(dc.NOTES), di.shingles(dc.NOTES_BIS))))
        self.assertFalse(di.is_near(di.resemblance(di.shingles(dc.NOTES), di.shingles(dc.GUIDE))))


class TestEndToEnd(Base):
    """Parcours complet sur les formats texte (sans convertisseur) : provenance, verdicts, versions, QC, orientation."""

    def setUp(self):
        super().setUp()
        self.kb = self.sys.knowledge
        self.kb.create("atelier", "Documents de l'atelier : règlement, maintenance, inventaire, budget, réunions")
        self.kb.create("technique", "Documentation llama.cpp, quantification GGUF, inférence locale")
        tech = Path(self.tmp.name) / "llama.md"
        tech.write_text("# llama.cpp\n\nllama.cpp quantification GGUF : Q4_K_M, Q8_0, perplexité, llama-quantize, inférence Vulkan.\n" * 4)
        self.kb.add("technique", tech)
        self.ki = KbImport(self.sys)

    def test_full_path_with_versions_quality_and_provenance(self):
        ki = self.ki
        by = "web (proprietaire, session 1)"
        for name, data in (("notes.txt", dc.NOTES), ("guide.md", dc.GUIDE), ("inventaire.csv", dc.inventory_csv()),
                           ("guide-copie.md", dc.GUIDE), ("notes-bis.txt", dc.NOTES_BIS), ("piege.md", dc.INJECTION),
                           ("quantification.md", dc.QUANT)):
            ki.deposit("atelier", name, data.encode(), by)
        with self.assertRaises(ValueError):
            ki.deposit("atelier", "facture.pdf", b"MZ\x90\x00" + b"\x00" * 50, by)         # exécutable refusé au dépôt
        before = self.sys.store.rows("SELECT COUNT(*) AS n FROM kb_docs")[0]["n"]
        rep = ki.scan("atelier")
        v = {e["fichier"]: e for e in rep["elements"]}
        self.assertEqual({k: e["verdict"] for k, e in v.items()},
                         {"notes.txt": "prêt", "guide.md": "prêt", "inventaire.csv": "prêt", "guide-copie.md": "doublon",
                          "notes-bis.txt": "quasi-doublon", "piege.md": "suspect", "quantification.md": "prêt"})
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM kb_docs")[0]["n"], before)   # l'analyse n'indexe rien
        self.assertEqual(v["notes.txt"]["provenance"]["depose_par"], by)
        self.assertEqual(v["inventaire.csv"]["extraction"]["tableaux"]["nombre"], 1)
        self.assertEqual(v["notes.txt"]["extraction"]["langue"]["code"], "fr")
        prop = v["quantification.md"]["proposition"]
        self.assertEqual(prop["classement"][0]["base"], "technique")
        self.assertTrue(any("llama" in r or "gguf" in r for r in prop["raisons"]))
        res = ki.apply("atelier", by=by)
        out = {r["fichier"]: r for r in res["resultats"]}
        self.assertEqual(out["notes.txt"]["resultat"], "ajouté")
        qc = out["notes.txt"]["controle"]
        self.assertEqual(qc["verdict"], "conforme")
        self.assertTrue(qc["recherches"] and qc["recherches"][0]["rang"])                       # retrouvé par la recherche
        self.assertEqual(out["notes-bis.txt"]["resultat"], "laissé dans la boîte")
        meta = json.loads(self.sys.store.rows("SELECT meta FROM kb_docs WHERE name='notes.txt'")[0]["meta"])
        self.assertEqual((meta["depose_par"], meta["controle"]["verdict"]), (by, "conforme"))
        self.assertEqual(len(meta["sha256"]), 64)
        # nouvelle version : même nom, contenu différent → gardée à côté, sur décision explicite
        ki.deposit("atelier", "notes.txt", (dc.NOTES + "\n5. Ajout : la prochaine réunion se tiendra en décembre, salle du fond.\n").encode(), by)
        e = {x["fichier"]: x for x in ki.scan("atelier")["elements"]}["notes.txt"]
        self.assertEqual(e["verdict"], "nouvelle version")
        self.assertEqual(e["version"]["nom"], "notes.v2.txt")
        self.assertEqual({r["fichier"]: r["resultat"] for r in ki.apply("atelier")["resultats"]}["notes.txt"], "laissé dans la boîte")
        r = {x["fichier"]: x for x in ki.apply("atelier", accept=("nouvelle version",), only={"notes.txt"})["resultats"]}["notes.txt"]
        self.assertEqual((r["resultat"], r["nom_indexe"]), ("ajouté", "notes.v2.txt"))
        names = [d["name"] for d in self.kb.documents("atelier")]
        self.assertIn("notes.txt", names)                                                      # l'ancienne version reste
        self.assertIn("notes.v2.txt", names)
        v2 = self.sys.store.rows("SELECT id FROM kb_docs WHERE name='notes.v2.txt'")[0]["id"]
        self.assertGreaterEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM kb_chunks WHERE doc_id=?", (v2,))[0]["n"], 1)
        reg = ki.registry("atelier")
        idx = [x for x in reg if x["statut"] == "indexé"]
        self.assertEqual({x["nom_indexe"] for x in idx}, {"notes.txt", "guide.md", "inventaire.csv", "quantification.md", "notes.v2.txt"})
        self.assertTrue(all(x["controle"]["verdict"] in ("conforme", "à vérifier") for x in idx))
        self.assertEqual(next(x for x in idx if x["nom_indexe"] == "notes.v2.txt")["version"], 2)

    def test_redirect_moves_without_indexing_and_keeps_provenance(self):
        self.ki.deposit("atelier", "quantification.md", dc.QUANT.encode(), "ligne de commande (essai)", origine="ligne de commande : /x")
        r = self.ki.redirect("atelier", "quantification.md", "technique", "web (proprietaire, session 2)")
        self.assertEqual(r["vers"], "technique")
        self.assertFalse((self.ki.inbox_root / "atelier" / "quantification.md").exists())
        e = self.ki.scan("technique")["elements"][0]
        self.assertEqual(e["provenance"]["depose_par"], "ligne de commande (essai)")
        self.assertIn("orienté depuis atelier", e["provenance"]["origine"])
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM kb_docs WHERE name='quantification.md'")[0]["n"], 0)
        for bad in (("atelier", "../x.md", "technique"), ("atelier", "absent.md", "technique"), ("atelier", "x.md", "atelier")):
            with self.assertRaises(Exception):
                self.ki.redirect(*bad, "x")


@skipUnless(VENV.exists(), "convertisseurs (venv-tools) absents")
class TestBinaryFormats(Base):
    """PDF, DOCX, XLSX réels (convertisseurs de fygo.ingest) et PDF scanné."""

    def setUp(self):
        self.tmp = tmpdir()
        self.fake = FakeLLM(self.responder)
        self.sys = System(make_cfg(self.tmp.name, self.fake.url, ingest={"converter_python": str(VENV)}))
        self.sys.knowledge.create("atelier", "atelier")
        self.ki = KbImport(self.sys)

    def test_formats_scanned_pdf_and_quality(self):
        files = {"reglement.pdf": dc.pdf(dc.REGLEMENT), "maintenance.docx": dc.docx(dc.MAINTENANCE_V1), "budget.xlsx": dc.budget_xlsx(),
                 "plan-scanne.pdf": dc.scanned_pdf(2), "actif.pdf": dc.pdf([["x"]], javascript="app.alert(1)"),
                 "macro.docx": dc.docx([("p", "x")], macro=True), "trompeur.xlsx": dc.docx([("p", "x")])}
        for k, d in files.items():
            self.ki.deposit("atelier", k, d, "essai")
        v = {e["fichier"]: e for e in self.ki.scan("atelier")["elements"]}
        self.assertEqual({k: e["verdict"] for k, e in v.items()},
                         {"reglement.pdf": "prêt", "maintenance.docx": "prêt", "budget.xlsx": "prêt", "plan-scanne.pdf": "sans texte",
                          "actif.pdf": "refusé", "macro.docx": "refusé", "trompeur.xlsx": "refusé"})
        self.assertEqual(v["plan-scanne.pdf"]["pdf"]["couche_texte"], "absente")
        self.assertFalse(v["plan-scanne.pdf"]["ocr"]["disponible"])                           # proposé, jamais installé
        self.assertEqual(v["reglement.pdf"]["pdf"]["pages"], 2)
        self.assertEqual(v["budget.xlsx"]["extraction"]["feuilles"], ["Dépenses", "Recettes"])
        self.assertEqual(v["maintenance.docx"]["extraction"]["tableaux"]["nombre"], 1)
        out = {r["fichier"]: r for r in self.ki.apply("atelier")["resultats"]}
        for f in ("reglement.pdf", "maintenance.docx", "budget.xlsx"):
            self.assertEqual(out[f]["resultat"], "ajouté", f)
            self.assertTrue(any(s["rang"] for s in out[f]["controle"]["recherches"]), f)
        self.assertEqual(out["plan-scanne.pdf"]["resultat"], "laissé dans la boîte")
