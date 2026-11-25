"""V0.20 — documentation : réindexation parallèle et bascule atomique de « fygo-docs » (fygo/kbswap.py), contrôle
statique de cohérence doc ↔ code (scripts/check-admin-guide.py --statique)."""
import importlib.util
import sqlite3
import tempfile
import unittest
from array import array
from pathlib import Path

from fygo import kbswap
from fygo.knowledge import Knowledge
from fygo.store import Store

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("checkguide", ROOT / "scripts" / "check-admin-guide.py")
checkguide = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checkguide)
VEC = array("f", [0.5, 0.5]).tobytes()


def peupler(db: Path, base: str, docs: dict[str, tuple[Path, list[str]]], modele: str = "embed") -> None:
    """Base « en service » minimale : un document par entrée, ses extraits avec un vecteur."""
    kbswap._schema(db)
    c = sqlite3.connect(db)
    c.execute("INSERT INTO kb(name, description, created, embed_model) VALUES(?,?,?,?)", (base, "d", 1.0, modele))
    for rel, (path, textes) in docs.items():
        did = c.execute("INSERT INTO kb_docs(kb, source, name, sha256, ts, chars, url) VALUES(?,?,?,?,?,?,?)",
                        (base, str(path), path.name, kbswap.sha256(path), 1.0, 10, rel)).lastrowid
        for i, tx in enumerate(textes, 1):
            c.execute("INSERT INTO kb_chunks(doc_id, kb, n, of, text, thash, embedding) VALUES(?,?,?,?,?,?,?)",
                      (did, base, i, len(textes), tx, f"h{did}-{i}", VEC))
    c.commit()
    c.close()


def lexical(db: Path, mot: str) -> int:
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT COUNT(*) FROM kb_fts WHERE kb_fts MATCH ?", (mot,)).fetchone()[0]
    finally:
        c.close()


class TestBasculeFygoDocs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.a, self.b, self.c = d / "a.md", d / "b.md", d / "c.md"
        self.a.write_text("alpha stable")
        self.b.write_text("beta ancien")
        self.c.write_text("gamma retire")
        self.main, self.prep, self.arch = d / "fygo.db", d / "staging" / "next.db", d / "archives"
        peupler(self.main, "fygo-docs", {"docs/a.md": (self.a, ["alphastable texte"]), "docs/b.md": (self.b, ["betaancien texte"]),
                                         "docs/c.md": (self.c, ["gammaretire texte"])})
        peupler(self.main, "autre", {"x.md": (self.a, ["autrebase texte"])})
        self.b.write_text("beta nouveau")                                   # b modifié, c retiré de la liste

    def tearDown(self):
        self.tmp.cleanup()

    def test_amorce_copie_seulement_les_inchanges_avec_vecteurs(self):
        r = kbswap.amorcer(self.main, self.prep, "fygo-docs", {"docs/a.md": self.a, "docs/b.md": self.b}, "embed")
        self.assertEqual((r["reutilises"], r["extraits_copies"]), (1, 1))
        e = kbswap.etat(self.prep, "fygo-docs")
        self.assertEqual((e["documents"], e["vecteurs"]), (1, 1))
        kb = Knowledge(None, Store(self.prep), None)                        # document copié : « inchangé », rien à réembarquer
        self.assertEqual(kb.add("fygo-docs", self.a)["status"], "inchangé")
        self.assertEqual(kbswap.etat(self.main, "fygo-docs")["documents"], 3)   # base en service intacte

    def test_modele_change_impose_une_reindexation_complete(self):
        r = kbswap.amorcer(self.main, self.prep, "fygo-docs", {"docs/a.md": self.a}, "autre-modele")
        self.assertEqual(r["reutilises"], 0)
        self.assertIn("modèle", r["motif"])

    def test_bascule_puis_retour_arriere(self):
        kbswap.amorcer(self.main, self.prep, "fygo-docs", {"docs/a.md": self.a}, "embed")
        peupler_doc = sqlite3.connect(self.prep)                             # « réindexation » de b dans la préparation
        did = peupler_doc.execute("INSERT INTO kb_docs(kb, source, name, sha256, ts, chars, url) VALUES('fygo-docs',?,?,?,2,10,'docs/b.md')",
                                  (str(self.b), "b.md", kbswap.sha256(self.b))).lastrowid
        peupler_doc.execute("INSERT INTO kb_chunks(doc_id, kb, n, of, text, thash, embedding) VALUES(?, 'fygo-docs', 1, 1, 'betanouveau texte', 'hb', ?)", (did, VEC))
        peupler_doc.commit()
        peupler_doc.close()
        avant = kbswap.etat(self.main, "fygo-docs")
        r = kbswap.basculer(self.main, self.prep, "fygo-docs", self.arch)
        self.assertTrue(r["fts_integre"] and r["identique_a_la_source"])
        self.assertEqual(r["apres"]["documents"], 2)
        self.assertEqual((lexical(self.main, "betanouveau"), lexical(self.main, "betaancien"), lexical(self.main, "gammaretire")), (1, 0, 0))
        self.assertEqual(kbswap.etat(self.main, "autre")["documents"], 1)    # autres bases non touchées
        self.assertTrue(Path(r["archive"]).exists() and Path(r["archive"] + ".json").exists())
        self.assertEqual(Path(r["archive"]).stat().st_mode & 0o777, 0o600)
        retour = kbswap.basculer(self.main, Path(r["archive"]), "fygo-docs", self.arch / "retour")
        self.assertEqual(retour["apres"]["empreinte_contenus"], avant["empreinte_contenus"])
        self.assertEqual((lexical(self.main, "betaancien"), lexical(self.main, "betanouveau")), (1, 0))
        self.assertTrue(retour["fts_integre"])

    def test_source_vide_refusee_sans_rien_changer(self):
        kbswap._schema(self.prep)
        avant = kbswap.etat(self.main, "fygo-docs")
        with self.assertRaises(ValueError):
            kbswap.basculer(self.main, self.prep, "fygo-docs", self.arch)
        self.assertEqual(kbswap.etat(self.main, "fygo-docs"), avant)
        self.assertFalse(self.arch.exists())


class TestCoherenceDoc(unittest.TestCase):
    def test_ecarts_detectes(self):
        e = checkguide.statique("`python3 -m fygo inexistante` ; `python3 -m fygo kb lister` ; `python3 -m fygo version --zzz` ; "
                                "http://127.0.0.1:8090/nulle-part ; scripts/absent.py ; `[chat] cle_inexistante_xyz`")
        self.assertEqual(len(e), 6, e)

    def test_commande_suivie_d_un_enchainement(self):
        self.assertEqual(checkguide.statique("`python3 -m fygo autotune && systemctl --user restart fygo-llm`"), [])

    def test_documentation_utilisateur_coherente(self):
        for d in ("docs/GUIDE.md", "docs/FAQ.md", "docs/ADMINISTRATION.md"):
            self.assertEqual(checkguide.statique((ROOT / d).read_text()), [], d)

    def test_reference_cli_complete(self):
        import re
        cmds = re.search(r"\{([a-z,-]+)\}", checkguide.aide()).group(1).split(",")
        ref = (ROOT / "docs" / "REFERENCE-CLI.md").read_text()
        self.assertEqual([c for c in cmds if f"## `fygo {c}`" not in ref], [])


if __name__ == "__main__":
    unittest.main()
