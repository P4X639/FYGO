"""V0.20 — résilience : une absence de données de surveillance ne doit jamais s'afficher comme un état sain.

Cas : base vide, dernier passage ancien (arrêt machine de 30 h), passage récent mais contrôles non mesurés, et, si la base de
production est lisible, une COPIE de var/surveillance.db (API de sauvegarde SQLite ; la base de production n'est pas modifiée).
"""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from fygo.surveillance.api import View
from fygo.surveillance.store import SurvDB

PROD = Path.home() / "workspace" / "fygo-os" / "var" / "surveillance.db"
NOW = 1_780_000_000.0


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "surveillance.db"
        SurvDB(self.path)                                   # crée le schéma

    def tearDown(self):
        self.tmp.cleanup()

    def sql(self, q, a=()):
        with sqlite3.connect(self.path) as c:
            c.execute(q, a)

    def run_at(self, ts):
        self.sql("INSERT INTO runs(ts, duree_s, controles, anomalies) VALUES(?, 1.0, 0, 0)", (ts,))

    def control(self, name, etat="ok", valeur="1", ts=NOW, cat="services"):
        self.sql("INSERT OR REPLACE INTO controles(controle, categorie, cible, etat, valeur, ts) VALUES(?,?,?,?,?,?)",
                 (name, cat, name, etat, valeur, ts))

    def overview(self, now=NOW):
        return View(SurvDB(self.path, readonly=True), 300, clock=lambda: now).overview()


class AbsenceNestPasSain(Base):
    def test_base_vide(self):
        o = self.overview()
        self.assertEqual(o["etat_global"], "inconnu")
        self.assertTrue(o["fraicheur"]["perimee"])

    def test_arret_machine_30h(self):
        self.run_at(NOW - 30 * 3600)
        for i in range(10):
            self.control(f"service:{i}", ts=NOW - 30 * 3600)
        o = self.overview()
        self.assertEqual(o["etat_global"], "inconnu")
        self.assertIn("périmées", o["motif_etat"])

    def test_passage_recent_sans_controle(self):
        self.run_at(NOW - 60)
        o = self.overview()
        self.assertEqual(o["etat_global"], "inconnu")
        self.assertEqual(o["motif_etat"], "aucun contrôle enregistré")

    def test_passage_recent_controles_non_mesures(self):
        self.run_at(NOW - 60)
        for i in range(6):                                  # sections en échec : valeur absente, état inconnu
            self.control(f"service:{i}", etat="inconnu", valeur=None)
        for i in range(4):                                  # contrôles « ok » mais non rafraîchis depuis 2 h
            self.control(f"minuteur:{i}", ts=NOW - 7200, cat="minuteurs")
        o = self.overview()
        self.assertEqual(o["etat_global"], "inconnu")
        self.assertIn("couverture insuffisante", o["motif_etat"])

    def test_incident_critique_reste_visible(self):
        self.run_at(NOW - 60)
        self.control("service:a", etat="inconnu", valeur=None)
        self.sql("INSERT INTO incidents(controle, niveau, titre, ouvert, derniere, occurrences, etat) "
                 "VALUES('service:a', 'critique', 't', ?, ?, 1, 'ouvert')", (NOW - 600, NOW - 60))
        self.assertEqual(self.overview()["etat_global"], "critique")

    def test_nominal_reste_ok(self):
        self.run_at(NOW - 60)
        for i in range(9):
            self.control(f"service:{i}")
        self.control("rag:x", etat="inconnu", valeur=None, cat="rag")   # un contrôle indisponible isolé ne masque rien
        o = self.overview()
        self.assertEqual(o["etat_global"], "ok")
        self.assertEqual(o["motif_etat"], "")


@unittest.skipUnless(PROD.is_file(), "base de surveillance de production absente")
class CopieProduction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "copie.db"
        with sqlite3.connect(f"file:{PROD}?mode=ro", uri=True) as s, sqlite3.connect(self.path) as t:
            s.backup(t)
        db = SurvDB(self.path, readonly=True)
        self.last = db.one("SELECT MAX(ts) AS t FROM runs")["t"] or time.time()
        self.db = db

    def tearDown(self):
        self.tmp.cleanup()

    def test_trou_de_30h_inconnu(self):
        self.assertEqual(View(self.db, 300, clock=lambda: self.last + 30 * 3600).overview()["etat_global"], "inconnu")

    def test_juste_apres_passage_mesure(self):
        o = View(self.db, 300, clock=lambda: self.last + 60).overview()
        self.assertFalse(o["fraicheur"]["perimee"])
        self.assertIn(o["etat_global"], ("ok", "avertissement", "critique", "inconnu"))
        self.assertGreater(o["natures"]["réelle"] + o["natures"]["déduite"], o["controles"]["total"] // 2)


if __name__ == "__main__":
    unittest.main()
