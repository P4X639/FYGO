"""V0.11 — arrêt brutal RÉEL (SIGKILL) d'un processus `fygo mission`, à plusieurs moments, puis reprise (tests/sigkill_harness.py).
Dossier temporaire, modèle simulé : jamais le var de production. Campagne plus longue : scripts/sigkill_missions.py."""
import os
import shutil
import unittest
from pathlib import Path

from tests import sigkill_harness as H
from tests.fake import FakeLLM, tmpdir


@unittest.skipUnless(hasattr(os, "killpg"), "POSIX requis")
class TestRealSigkill(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_kill_during_file_write_never_leaves_a_partial_deliverable(self):
        for i in range(3):
            base = self.base / f"w{i}"
            r = H.scenario_write(base, FakeLLM, size=16 * 2**20)
            with self.subTest(essai=i, constat=r):
                self.assertTrue(r["tue"], r)
                self.assertIn(r["fichier"], ("absent", "complet"))            # jamais PARTIEL sous le nom du livrable
                # Écriture commencée et non enregistrée : effet inconnu → confirmation exigée. Si l'arrêt tombe APRÈS
                # l'écriture ET son enregistrement (fichier complet, tailles justes), il n'y a rien à confirmer : course de
                # minutage observée sous charge dans la suite complète du 21/11.
                if not (r["fichier"] == "complet" and r["tailles_ok"]):
                    self.assertTrue(r["confirmation_exigee"])
                self.assertEqual(r["statut_final"], "done")
                self.assertTrue(r["tailles_ok"])
                self.assertEqual(r["temporaires_apres"], 0)
                self.assertEqual(r["partiels_supprimes"], r["temporaires"])
                self.assertTrue(r["rapport"])

    def test_kill_while_waiting_for_the_model(self):
        r = H.scenario_llm_wait(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertTrue(r["confirmation_exigee"])
        self.assertEqual(r["statut_final"], "done")
        self.assertTrue(r["tailles_ok"], r)                                    # l'ajout n'est pas doublé

    def test_kill_during_py_run_kills_the_code_too(self):
        r = H.scenario_py_run(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertFalse(r["groupe_vivant_apres"], r)
        self.assertFalse(r["fini_ecrit"])
        self.assertTrue(r["confirmation_exigee"])
        self.assertIn(r["statut_final"], ("done", "needs_review"))

    def test_kill_between_steps(self):
        r = H.scenario_between_steps(self.base, FakeLLM)
        self.assertTrue(r["tue"], r)
        self.assertFalse(r["confirmation_exigee"])
        self.assertEqual(r["statut_final"], "done")
        self.assertTrue(r["tailles_ok"], r)
