"""V0.22 (chantier B) — emplacement des renvois (page, diapositive, section), suppression explicite, messages d'erreur,
formats bureautiques sur option."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chat import documents as D


class Cfg:
    def __init__(self, **kv):
        self.kv = kv

    def get(self, k, dflt=None):
        return self.kv.get(k, dflt)


class TestEmplacement(unittest.TestCase):
    def test_pages_pdf(self):
        text = "\n\n".join(f"[Page {i}]\n" + f"Texte de la page {i}. " * 40 for i in range(1, 5))
        parts = D.passages(text)
        where = D.locate(parts)
        self.assertEqual(len(where), len(parts))
        self.assertTrue(where[0].startswith("p. 1"))
        self.assertTrue(any(w.startswith("p. 3") for w in where))
        self.assertTrue(where[-1].endswith("4"))

    def test_page_continue_sans_marqueur(self):
        long = "[Page 2]\n" + "\n\n".join("Paragraphe long. " * 60 for _ in range(3))
        where = D.locate(D.passages(long))
        self.assertTrue(all(w.startswith("p. 2") for w in where), where)

    def test_sections_docx_markdown(self):
        text = "# 1. Objet\nLa charte encadre.\n\n# 2. Horaires\n" + "Accès de 7 h 30 à 20 h. " * 80 + "\n\n# 3. Sanctions\nSuspension."
        parts = D.passages(text)
        where = D.locate(parts)
        self.assertIn("« 2. Horaires »", " ".join(where))
        self.assertIn("« 3. Sanctions »", where[-1])

    def test_diapositives(self):
        where = D.locate(D.passages("[Diapositive 1]\n# Titre\nA\n\n" + "x " * 900 + "\n\n[Diapositive 2]\n# Risques\nB"))
        self.assertTrue(where[0].startswith("diapo 1"))
        self.assertTrue(where[-1].startswith("diapo 2") or "diapo 1-2" in where[-1])

    def test_label(self):
        d = {"name": "r.pdf", "where": ["p. 3", ""]}
        self.assertEqual(D.label(d, 1), "r.pdf, p. 3, passage 1")
        self.assertEqual(D.label(d, 2), "r.pdf, passage 2")
        self.assertEqual(D.label({"name": "x.txt"}, 1), "x.txt, passage 1")

    def test_render_porte_la_page(self):
        doc = {"name": "r.pdf", "passages": ["a", "b"], "where": ["p. 1", "p. 3"]}
        chosen = [{"doc": doc, "n": 1, "text": "a"}, {"doc": doc, "n": 2, "text": "b"}]
        out, good, bad = D.render("Budget [D1§2].", [doc], chosen, lambda d, n: f"http://x/{n}")
        self.assertIn("[r.pdf, p. 3, passage 2](http://x/2)", out)
        self.assertEqual((good, bad), (1, 0))


class TestSuppressionEtErreurs(unittest.TestCase):
    def test_commande_de_suppression(self):
        for q in ("Supprime mes documents temporaires.", "efface les fichiers joints", "Oublie ce document", "retire les pièces jointes"):
            self.assertTrue(D.FORGET.search(q), q)
        for q in ("Quel est le budget ?", "Supprime le paragraphe 3 de ta réponse", "Résume ce document."):
            self.assertFalse(D.FORGET.search(q), q)

    def test_store_forget(self):
        with tempfile.TemporaryDirectory() as d:
            st = D.Store(Path(d), "k")
            st.save("alice", {"sha": "a" * 24, "name": "x.txt", "passages": ["p"]})
            st.save("bob", {"sha": "b" * 24, "name": "y.txt", "passages": ["p"]})
            self.assertEqual(st.forget("alice"), 1)
            self.assertEqual(len(list(Path(d).rglob("*.json"))), 1)        # celui de bob reste

    def test_messages_comprehensibles(self):
        self.assertIn("exportez la feuille en CSV", D.refusal(".xlsx"))
        self.assertIn("acceptés : csv, docx, markdown, md, pdf, txt", D.refusal(".exe"))
        self.assertIn("non pris en charge", D.check({"name": "a.pptx", "text": "x" * 40}))

    def test_bureautique_sur_option(self):
        self.assertNotIn(".xlsx", D.allowed_types(Cfg()))
        self.assertEqual(D.allowed_types(Cfg(**{"chat.documents_office": True})) - D.ALLOWED, {".xlsx", ".pptx"})
        self.assertIsNone(D.check({"name": "a.xlsx", "text": "x" * 40}, Cfg(**{"chat.documents_office": True})))


class TestExtraction(unittest.TestCase):
    def adapter(self, out=None, raise_=None):
        a = mock.Mock()
        a.system.cfg = Cfg()
        a.system.guardian = None
        return a

    def test_pdf_sans_texte_message_ocr(self):
        a = self.adapter()
        with mock.patch("fygo.ingest.isolated", return_value="[Page 1]\n\n[Page 2]\n"):
            with self.assertRaises(ValueError) as e:
                D.extract(a, "scan.pdf", b"%PDF-1.4 x")
        self.assertIn("numérisé", str(e.exception))
        self.assertIn("OCR", str(e.exception))

    def test_pdf_marqueurs_conserves(self):
        a = self.adapter()
        with mock.patch("fygo.ingest.isolated", return_value="[Page 1]\nBonjour tout le monde, voici le texte.\n\n[Page 2]\nSuite."):
            r = D.extract(a, "r.pdf", b"%PDF-1.4 x")
        self.assertIn("[Page 2]", r["page_content"])

    def test_docx_corrompu_message(self):
        a = self.adapter()
        with mock.patch("fygo.ingest.convert", side_effect=RuntimeError("BadZipFile: File is not a zip file")):
            with self.assertRaises(ValueError) as e:
                D.extract(a, "casse.docx", b"PK\x03\x04zz")
        self.assertIn("illisible", str(e.exception))
        self.assertNotIn("BadZipFile", str(e.exception))

    def test_nom_hostile_et_taille(self):
        a = self.adapter()
        with mock.patch("fygo.ingest.convert", return_value="Texte suffisamment long pour passer."):
            r = D.extract(a, "../../etc/passwd.txt", b"abc")
        self.assertEqual(r["metadata"]["name"], "passwd.txt")
        with self.assertRaises(ValueError) as e:
            D.extract(a, "gros.txt", b"x" * (D.EXTRACT_MAX + 1))
        self.assertIn("Mio", str(e.exception))
        with self.assertRaises(ValueError) as e:
            D.extract(a, "outil.exe", b"MZ")
        self.assertIn("acceptés", str(e.exception))

    @unittest.skipUnless(os.path.exists(os.path.expanduser("~/upstream/venv-tools/bin/python")), "convertisseur absent")
    def test_pdf_reel_pages(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("v022", Path(__file__).resolve().parents[1] / "evals" / "v022_documents.py")
        # le module d'évaluation lit des fichiers d'essai à l'import : on ne prend que le générateur de PDF
        src = (Path(__file__).resolve().parents[1] / "evals" / "v022_documents.py").read_text()
        ns = {}
        start = src.index("def pdf_pages")
        exec("import io\n" + src[start:src.index("def pdf_image_only")], ns)
        pdf = ns["pdf_pages"](["Première page du rapport.", "Deuxième page : budget 1 240 000 euros."])
        a = self.adapter()
        a.system.cfg = Cfg(**{"ingest.converter_python": "~/upstream/venv-tools/bin/python"})
        r = D.extract(a, "r.pdf", pdf)
        self.assertIn("[Page 2]", r["page_content"])
        self.assertIn("1 240 000", r["page_content"])


if __name__ == "__main__":
    unittest.main()


class TestSuite(unittest.TestCase):
    def test_recall_par_compte(self):
        with tempfile.TemporaryDirectory() as d:
            st = D.Store(Path(d), "k")
            st.save("alice", {"sha": "a" * 24, "name": "r.pdf", "passages": ["p1", "p2"], "where": ["p. 1", "p. 2"]})
            got = st.recall("alice", "a" * 24)
            self.assertEqual((got["name"], got["passages"], got["where"]), ("r.pdf", ["p1", "p2"], ["p. 1", "p. 2"]))
            self.assertIsNone(st.recall("bob", "a" * 24))                 # autre compte : rien
            self.assertIsNone(st.recall("alice", "../../x"))

    def test_suite_sans_piece_jointe(self):
        with tempfile.TemporaryDirectory() as d:
            st = D.Store(Path(d), "k")
            st.save("owner", {"sha": "c" * 24, "name": "r.pdf", "passages": ["Le budget est de 1 240 000 euros."], "where": ["p. 3"]})
            oid = st.owner_id("owner")
            prev = f"Réponse [r.pdf, p. 3, passage 1](http://x/document/{oid}/{'c' * 24}/1?s=abc)\n\n---\n_Document temporaire : rien…_"
            a = mock.Mock()
            a.who.return_value = mock.Mock(user="owner", role="owner", tag="t")
            a.system.cfg = Cfg()
            a.system.cfg.path = lambda *x: Path(d).parent
            a.key, a.public = "k", "http://x"
            with mock.patch.object(D, "Store", lambda root, key, ttl: st), mock.patch.dict(os.environ, {"FYGO_CHAT_DOCS": "1"}):
                seen = {}

                def call(msgs):
                    seen["m"] = msgs
                    return "Le budget est de 1 240 000 euros [D1§1]."
                out = D.answer(a, {"messages": [{"role": "user", "content": "Budget ?"}, {"role": "assistant", "content": prev},
                                                {"role": "user", "content": "Et le budget ?"}]}, call)
            self.assertIn("1 240 000", out)
            self.assertIn("p. 3", out)
            self.assertIn("relus", out)
            # sans pied « Document temporaire » au tour précédent : chemin habituel
            with mock.patch.dict(os.environ, {"FYGO_CHAT_DOCS": "1"}):
                self.assertIsNone(D.answer(a, {"messages": [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "Et le budget ?"}]}, call))


class TestDecoupage(unittest.TestCase):
    def test_un_passage_par_section(self):
        t = "\n\n".join(f"# {i}. Titre {i}\n\n" + f"Texte de la section {i}. " * 15 for i in range(1, 4))
        ps = D.passages(t)
        self.assertEqual(len(ps), 3)
        self.assertEqual(D.locate(ps), ["« 1. Titre 1 »", "« 2. Titre 2 »", "« 3. Titre 3 »"])

    def test_un_passage_par_page(self):
        t = "\n\n".join(f"[Page {i}]\nContenu de la page {i}. " + "x " * 120 for i in range(1, 4))
        self.assertEqual(D.locate(D.passages(t)), ["p. 1", "p. 2", "p. 3"])


class TestWebEtDocuments(unittest.TestCase):
    def test_crochets_pleine_chasse(self):
        doc = {"name": "r.pdf", "passages": ["a"], "where": ["p. 1"]}
        out, good, _ = D.render("Poids 3,2 kg. 【D1§1】【Page 1】", [doc], [{"doc": doc, "n": 1, "text": "a"}], lambda d, n: "http://x/1")
        self.assertIn("[r.pdf, p. 1, passage 1](http://x/1)", out)
        self.assertNotIn("【", out)
        self.assertEqual(good, 1)

    def test_web_demande_avec_document_passe_au_chemin_web(self):
        a = mock.Mock()
        body = {"messages": [{"role": "user", "content": "<context><source name=\"m.txt\">Prix plancher 77 310 euros Kerlann.</source></context>\n/web actualité du port de Lorient"}]}
        with mock.patch.dict(os.environ, {"FYGO_CHAT_DOCS": "1", "FYGO_CHAT_WEB": "1"}):
            self.assertIsNone(D.answer(a, body, lambda m: "x"))

    def test_requete_web_sans_le_document(self):
        from chat import websearch as W
        sent = {}
        a = mock.Mock()
        a.who.return_value = mock.Mock(tag="t")
        a.allowed.return_value = []
        a.system.knowledge.auto_names.return_value = []
        body = {"messages": [{"role": "user", "content": "<context><source name=\"m.txt\">Mémo : le prix plancher négocié avec Kerlann est 77 310 euros.</source></context>\n/web actualité du port de Lorient"}]}

        def fake_search(cfg, g, q, opener=None):
            sent["q"] = q
            return []
        with mock.patch.dict(os.environ, {"FYGO_CHAT_WEB": "1"}), mock.patch.object(W, "search", fake_search):
            W.answer(a, body, lambda m: "")
        self.assertEqual(sent["q"], "actualité du port de Lorient")
        body["messages"][0]["content"] = body["messages"][0]["content"].replace("actualité du port de Lorient", "le prix plancher négocié avec Kerlann est 77 310 euros")
        sent.clear()
        with mock.patch.dict(os.environ, {"FYGO_CHAT_WEB": "1"}), mock.patch.object(W, "search", fake_search):
            out = W.answer(a, body, lambda m: "")
        self.assertNotIn("q", sent)                     # recopie du document : rien ne part
        self.assertIn("recopie", out)


class TestCorrectifsPassage3(unittest.TestCase):
    def test_renvoi_avec_espaces(self):
        doc = {"name": "c.docx", "passages": ["a", "b"], "where": ["", "« 2. Horaires »"]}
        out, good, _ = D.render("De 7 h 30 à 20 h [ D1§2 ].", [doc], [{"doc": doc, "n": 2, "text": "b"}], lambda d, n: "http://x/2")
        self.assertIn("[c.docx, « 2. Horaires », passage 2](http://x/2)", out)
        self.assertEqual(good, 1)

    def test_depots_simultanes_meme_nom(self):
        from fygo.kbimport import KbImport
        with tempfile.TemporaryDirectory() as d:
            imp = KbImport.__new__(KbImport)
            imp.s = mock.Mock()
            imp.inbox = lambda base: Path(d)
            imp._record = lambda *a: 1
            with mock.patch("fygo.kbimport.di.identify", return_value={"famille": "texte", "detail": ""}), \
                    mock.patch("fygo.kbimport.time.strftime", return_value="20261126120529"):
                names = {imp.deposit("python-docs", "charte.txt", b"bonjour", by="t")["fichier"] for _ in range(4)}
            self.assertEqual(len(names), 4)
