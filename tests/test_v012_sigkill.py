"""V0.12 — arrêts brutaux RÉELS (SIGKILL) aux moments précis (tests/sigkill_v012.py, tests/sigkill_launch.py), puis reprise
par le code réel. Dossier temporaire, modèle simulé. Campagne répétée : scripts/sigkill_v012.py."""
import os
import unittest
from pathlib import Path

from tests import sigkill_v012 as V
from tests.fake import FakeLLM, tmpdir


@unittest.skipUnless(hasattr(os, "killpg"), "POSIX requis")
class TestSigkillV012(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_before_action(self):
        r = V.before_action(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertEqual((r["intentions"], r["fichier_apres_arret"]), (0, False))
        self.assertFalse(r["confirmation_exigee"])                    # rien n'a eu lieu : rien à confirmer
        self.assertEqual(r["statut_final"], "done")
        self.assertTrue(r["tailles_ok"], r)                            # action faite une seule fois

    def test_after_write_before_record_stays_blocked_then_constat(self):
        r = V.after_action_write(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertEqual((r["intentions"], r["outils"], r["contenu_apres_arret"]), (1, 0, "ligne\n"))   # effet produit, non enregistré
        self.assertTrue(r["bloquee_sans_confirmation"])
        self.assertEqual(r["constat"], ["effet présent"])
        self.assertEqual(r["statut_final"], "done")
        self.assertTrue(r["non_double"], r)

    def test_after_code_before_record_needs_explicit_decision(self):
        r = V.after_action_code(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertEqual(r["contenu_apres_arret"], "x\n")
        self.assertTrue(r["bloquee_sans_confirmation"])
        self.assertTrue(r["constat_refuse"])                           # py_run : aucun constat automatique possible
        self.assertTrue(r["non_double"], r)

    def test_during_kb_search(self):
        r = V.during_kb_search(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertFalse(r["confirmation_exigee"])
        self.assertEqual((r["statut_final"], r["kb_search_apres"], r["integrite"]), ("done", 1, "ok"))

    def test_during_kb_add_never_leaves_an_orphan_document(self):
        r = V.during_kb_add(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertNotEqual(r["apres_arret"], {"documents": 1, "extraits": 0})    # V0.11 : document sans extrait
        self.assertEqual(r["nouvel_ajout"], "ajouté")                             # V0.11 : « inchangé », jamais réindexé
        self.assertTrue(r["indexe"])

    def test_during_kb_replace_keeps_the_previous_version(self):
        r = V.during_kb_replace(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertTrue(r["ancienne_version_conservee"], r)                      # V0.11 : document disparu

    def test_during_plan_confirmation(self):
        r = V.during_plan_confirmation(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertEqual((r["intentions"], r["sans_approbation"], r["actions_sans_approbation"]), (0, "suspended", 0))
        self.assertTrue(r["tue_pendant_approbation"])
        self.assertEqual(r["actions_apres_arret_approbation"], 0)
        self.assertEqual(r["statut_final"], "done")
        self.assertTrue(r["une_seule_fois"], r)


class TestOrphanRepair(unittest.TestCase):
    """Document sans extrait laissé par un ancien arrêt (base existante) : réindexé, pas « inchangé »."""

    def test_orphan_document_is_reindexed(self):
        from fygo.system import System
        from tests.fake import make_cfg
        with tmpdir() as d:
            fake = FakeLLM()
            try:
                s = System(make_cfg(d, fake.url))
                s.knowledge.create("demo")
                f = Path(d) / "doc.md"
                f.write_text(V.DOC)
                s.knowledge.add("demo", f)
                s.store.execute("DELETE FROM kb_chunks")                      # état laissé par l'ancien code après un arrêt
                self.assertEqual(s.knowledge.add("demo", f)["status"], "remplacé")
                self.assertEqual(s.store.rows("SELECT COUNT(*) AS n FROM kb_chunks")[0]["n"], 1)
                self.assertEqual(s.knowledge.add("demo", f)["status"], "inchangé")
                s.store.db.close()
            finally:
                fake.close()
