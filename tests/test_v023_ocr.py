"""V0.23 (chantier B) — OCR expérimental : désactivé par défaut, types acceptés sur option, messages, ordre de lecture
(lignes, deux colonnes de texte, tableau), isolation et plafonds transmis au bac à sable."""
import json
import unittest
from pathlib import Path
from unittest import mock

from chat import documents as D

OCR_CODE = (Path(D.__file__).with_name("ocr_rapid.py")).read_text()


class Cfg:
    def __init__(self, **kv):
        self.kv = kv

    def get(self, k, dflt=None):
        return self.kv.get(k, dflt)


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


class FakeResult:
    def __init__(self, items):
        self.boxes = [b for b, _, _ in items]
        self.txts = [t for _, t, _ in items]
        self.scores = [s for _, _, s in items]


def lire(items, size=(1654, 2339)):
    ns = {}
    exec(compile(OCR_CODE.replace('if __name__ == "__main__":', "if False:"), "ocr_rapid", "exec"), ns)
    with mock.patch.dict("sys.modules"):
        import PIL.Image
        img = mock.Mock(size=size)
        with mock.patch.object(PIL.Image, "open", return_value=img):
            return ns["lire"](lambda _: FakeResult(items), "x.png")


class TestOption(unittest.TestCase):
    def test_desactive_par_defaut(self):
        self.assertFalse(D.ocr_on(Cfg()))
        self.assertNotIn(".png", D.allowed_types(Cfg()))
        self.assertIn("png", D.refusal(".png", Cfg()))

    def test_images_acceptees_sur_option(self):
        t = D.allowed_types(Cfg(**{"chat.documents_ocr": True}))
        self.assertTrue({".png", ".jpg", ".jpeg", ".tif", ".tiff"} <= t)
        self.assertNotIn(".xlsx", t)              # options indépendantes

    def test_isolation_et_plafonds(self):
        sortie = json.dumps({"pages": [{"page": 1, "texte": "Bonjour le monde, texte lu.", "confiance": 0.95}],
                             "pages_document": 30, "tronque": True, "duree_s": 1.2})
        with mock.patch("fygo.ingest.isolated", return_value=sortie) as iso:
            text, info = D.ocr(Path("/tmp/x.pdf"), Cfg(**{"chat.ocr_max_pages": 5}), guardian=None)
        kw = iso.call_args.kwargs
        self.assertEqual(kw["memory_mb"], D.OCR_MEMORY_MB)
        self.assertTrue(kw["python"].endswith("venv-docling/bin/python"))
        self.assertLessEqual(kw["timeout"], 30 + 8 * 5)
        self.assertTrue(iso.call_args.args[0].startswith("MAXP = 5\n"))
        self.assertIn("[Page 1]", text)
        self.assertIn("OCR expérimental", text)
        self.assertIn("5 premières pages sur 30", text)
        self.assertTrue(info["ocr"] and info["tronque"])

    def test_confiance_faible_signalee(self):
        sortie = json.dumps({"pages": [{"page": 1, "texte": "Texte douteux reconnu.", "confiance": 0.55}], "duree_s": 1})
        with mock.patch("fygo.ingest.isolated", return_value=sortie):
            text, _ = D.ocr(Path("/tmp/x.png"), Cfg(), guardian=None)
        self.assertIn("FAIBLE", text)


class TestOrdreDeLecture(unittest.TestCase):
    def test_lignes_proches_petite_police(self):
        # lignes de 7 px espacées de 12 px : ne pas fusionner deux lignes voisines (défaut corrigé le 26/11)
        items = [(box(70, 90 + i * 12, 600, 97 + i * 12), f"ligne {i}", 0.99) for i in range(4)]
        r = lire(items, size=(827, 1170))
        self.assertEqual(r["texte"].splitlines(), ["ligne 0", "ligne 1", "ligne 2", "ligne 3"])

    def test_deux_colonnes_de_texte(self):
        items = []
        for i in range(3):
            items.append((box(120, 200 + i * 62, 640, 236 + i * 62), f"gauche {i}", 0.99))
            items.append((box(900, 200 + i * 62, 1450, 236 + i * 62), f"droite {i}", 0.99))
        r = lire(items)
        self.assertEqual(r["colonnes"], 2)
        self.assertEqual(r["texte"].splitlines(), [f"gauche {i}" for i in range(3)] + [f"droite {i}" for i in range(3)])

    def test_tableau_reste_ligne_par_ligne(self):
        items = []
        for i, row in enumerate([("Site", "Mesures", "Taux"), ("Brest", "412", "91 %")]):
            for j, v in enumerate(row):
                items.append((box(175 + j * 420, 222 + i * 90, 260 + j * 420, 260 + i * 90), v, 0.99))
        r = lire(items)
        self.assertEqual(r["colonnes"], 1)
        self.assertEqual(r["texte"].splitlines(), ["Site | Mesures | Taux", "Brest | 412 | 91 %"])


class TestMessages(unittest.TestCase):
    def test_pdf_numerise_sans_ocr_explique_l_option(self):
        adapter = mock.Mock()
        adapter.system.cfg = Cfg()
        with mock.patch("fygo.ingest.isolated", return_value="[Page 1]\n\n[Page 2]\n"):
            with self.assertRaises(ValueError) as e:
                D.extract(adapter, "scan.pdf", b"%PDF-1.4 fake")
        self.assertIn("documents_ocr", str(e.exception))

    def test_pdf_numerise_avec_ocr(self):
        adapter = mock.Mock()
        adapter.system.cfg = Cfg(**{"chat.documents_ocr": True})
        calls = []

        def iso(script, path, cfg, guardian=None, **kw):
            calls.append(kw.get("what"))
            if kw.get("python"):
                return json.dumps({"pages": [{"page": 1, "texte": "Le budget est de 48 270 euros.", "confiance": 0.99}],
                                   "pages_document": 1, "duree_s": 1})
            return "[Page 1]\n"
        with mock.patch("fygo.ingest.isolated", side_effect=iso):
            r = D.extract(adapter, "scan.pdf", b"%PDF-1.4 fake")
        self.assertIn("48 270", r["page_content"])
        self.assertEqual(r["metadata"]["extracteur"], "rapidocr (OCR expérimental)")
        self.assertEqual(len(calls), 2)               # lecture du PDF, puis OCR

    def test_ocr_en_echec_message_lisible(self):
        from fygo.ingest import IngestError
        adapter = mock.Mock()
        adapter.system.cfg = Cfg(**{"chat.documents_ocr": True})
        with mock.patch("fygo.ingest.isolated", side_effect=IngestError("reconnaissance de caractères (OCR) trop longue")):
            with self.assertRaises(ValueError) as e:
                D.extract(adapter, "photo.png", b"\x89PNG fake")
        self.assertIn("OCR impossible", str(e.exception))


if __name__ == "__main__":
    unittest.main()
