"""V0.18 — Observatoire IA, fiabilisation : correspondance exacte du comparateur, diagnostic des pannes de collecte
(nouvelle / persistante / jamais réussie), échéances quotidiennes sans jour sauté (horloge simulée), tendances GitHub
disponibles à J+7 malgré l'aléa du minuteur, rang unique par système, registre des services à jour. Aucun accès réseau."""
import random
import sqlite3
import tempfile
import tomllib
import unittest
from datetime import datetime
from pathlib import Path

from fygo.intel import observatoire as ob
from fygo.intel.db import IntelDB
from tests.test_v013_observatoire import DAY, T0, Base, Net, repo, router

ROOT = Path(ob.__file__).resolve().parents[2]


def oll(o, systeme, score, precision="bfloat16", metric="MMLU-PRO"):
    d = {"benchmark": "open-llm-leaderboard", "tableau": metric, "systeme": systeme, "modele": systeme, "score": score,
         "unite": "score normalisé 0–100", "date": "2025-01-10", "precision": precision, "poids_ouverts": True}
    o.put("benchmarks", f"oll:{metric}:{systeme}:{precision}", d, source="Open LLM Leaderboard (archivé)",
          url=f"https://huggingface.co/{systeme}", confidence="élevée", published=d["date"])


class Comparateur(Base):
    def setUp(self):
        super().setUp()
        for n, sc in (("Qwen/Qwen2.5-72B", 50), ("Qwen/Qwen2.5-72B-Instruct", 49), ("meta-llama/Llama-3.3-70B", 40)):
            oll(self.o, n, sc)

    def test_correspondance_exacte_prioritaire(self):
        c = self.o.compare("qwen2.5-72b")
        self.assertEqual(c["correspondance"], "exacte")
        self.assertEqual({p["systeme"] for p in c["positions"]}, {"Qwen/Qwen2.5-72B"})        # avant : 2 modèles
        c = self.o.compare("QWEN2.5 72B instruct")                                           # casse, séparateurs, sans « org/ »
        self.assertEqual(({p["systeme"] for p in c["positions"]}, c["correspondance"]), ({"Qwen/Qwen2.5-72B-Instruct"}, "exacte"))

    def test_repli_par_sous_chaine_signale(self):
        c = self.o.compare("qwen")
        self.assertEqual(c["correspondance"], "partielle")
        self.assertEqual(len(c["positions"]), 2)
        self.assertIn("sous-chaîne", c["note"])
        self.assertEqual(self.o.compare("introuvable")["correspondance"], "aucune")

    def test_un_systeme_un_rang(self):
        oll(self.o, "Qwen/Qwen2.5-72B", 48, precision="float16")                              # variante de précision
        r = self.o.ranking("connaissances")["resultats"]
        self.assertEqual([x["systeme"] for x in r], ["Qwen/Qwen2.5-72B", "Qwen/Qwen2.5-72B-Instruct", "meta-llama/Llama-3.3-70B"])
        self.assertEqual((r[0]["score"], r[0]["variantes_masquees"]), (50, 1))
        self.assertEqual(self.o.compare("Qwen/Qwen2.5-72B-Instruct")["positions"][0]["rang"], 2)   # avant : rang 3


class DiagnosticCollecte(Base):
    def test_nouvelle_panne_puis_persistante(self):
        self.assertEqual(self.o.collect(["tarifs", "benchmarks"])["etat"], "terminé")
        self.net.routes["https://openrouter.ai/api/v1/models"] = (500, {}, b"")
        self.clock.t += DAY
        r = self.o.collect(["tarifs", "benchmarks"])
        self.assertEqual(r["etat"], "partiel")                                                 # état V0.17 inchangé
        self.assertEqual(r["diagnostic"]["nouvelles_pannes"], ["obs:tarifs:openrouter"])
        self.assertEqual(r["diagnostic"]["par_rubrique"]["tarifs"], {"interrogees": 1, "en_echec": 1})
        self.assertEqual(r["diagnostic"]["par_rubrique"]["benchmarks"]["en_echec"], 0)
        self.assertIn("1 nouvelle(s) panne(s)", r["etat_detail"])
        self.clock.t += DAY
        r = self.o.collect(["tarifs", "benchmarks"])
        self.assertEqual((r["diagnostic"]["nouvelles_pannes"], r["diagnostic"]["pannes_persistantes"]), ([], ["obs:tarifs:openrouter"]))
        self.assertIn("persistante", self.o.summary()["derniere_collecte"]["diagnostic"]["detail"])

    def test_echec_total_et_source_jamais_reussie(self):
        self.net.routes["https://openrouter.ai/api/v1/models"] = (500, {}, b"")
        r = self.o.collect(["tarifs"])
        self.assertEqual(r["etat"], "échec")                                                   # code d'échec conservé
        self.assertEqual(r["diagnostic"]["jamais_reussies"], ["obs:tarifs:openrouter"])

    def test_migration_colonne_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "intel.db"
            con = sqlite3.connect(p)
            con.execute("CREATE TABLE obs_collects(id INTEGER PRIMARY KEY, started REAL NOT NULL, ended REAL, sections TEXT NOT NULL, "
                        "status TEXT NOT NULL, requests INTEGER NOT NULL DEFAULT 0, cached INTEGER NOT NULL DEFAULT 0, "
                        "bytes INTEGER NOT NULL DEFAULT 0, records TEXT NOT NULL DEFAULT '{}', errors TEXT NOT NULL DEFAULT '[]')")
            con.execute("INSERT INTO obs_collects(started, sections, status) VALUES(1, '[]', 'partiel')")
            con.commit(); con.close()
            db = IntelDB(p)
            o = ob.Observatoire(db, transport=Net(router()), clock=lambda: T0, sleep=lambda s: None, pause={})
            self.assertEqual(o.summary()["derniere_collecte"]["diagnostic"], {})
            self.assertEqual(o.collect(["tarifs"])["etat"], "terminé")
            db.db.close()


class Echeances(Base):
    """Horloge simulée : minuteur à 7 h 40 + aléa 0–10 min, durée de collecte 1–7 min, 60 jours."""
    BASE = datetime(2026, 12, 1).timestamp()                      # minuit local (pas de changement d'heure en décembre)

    def passage(self, t, duree):
        self.clock.t = t
        dues = self.o.due_sections()
        self.clock.t = t + duree                                  # l'âge part de la fin de la collecte (dernière réussite)
        for s in dues:
            self.o._source(f"obs:{s}:simulee", True, 1)
        return dues

    def test_regime_etabli_aucun_jour_saute(self):
        rnd, jours = random.Random(18), {s: [] for s in ob.SECTIONS}
        for d in range(60):
            for s in self.passage(self.BASE + d * DAY + 7 * 3600 + 40 * 60 + rnd.uniform(0, 600), rnd.uniform(60, 420)):
                jours[s].append(d)
        for s in ("github", "modeles", "tarifs"):
            self.assertEqual(jours[s], list(range(60)), s)
        self.assertEqual(jours["benchmarks"], list(range(0, 60, 7)))
        # pire cas : aléa maximal la veille, nul le lendemain, collecte longue
        for d in range(60, 70):
            dues = self.passage(self.BASE + d * DAY + 7 * 3600 + 40 * 60 + (600 if d % 2 else 0), 420)
            self.assertIn("tarifs", dues, d)

    def test_collecte_tardive_ne_fait_plus_sauter_le_lendemain(self):
        # cas réel du 22-23/11 : collecte manuelle à 11 h 38, minuteur le lendemain à 7 h 44 (20 h plus tard)
        self.passage(self.BASE + 11 * 3600 + 38 * 60, 270)
        self.assertEqual(set(self.passage(self.BASE + DAY + 7 * 3600 + 44 * 60, 300)), {"github", "modeles", "tarifs"})
        # rattrapage Persistent=true à 9 h après un démarrage tardif, puis passage normal le lendemain à 7 h 40
        self.passage(self.BASE + 2 * DAY + 9 * 3600, 300)
        self.assertIn("tarifs", self.passage(self.BASE + 3 * DAY + 7 * 3600 + 40 * 60, 300))

    def test_pas_de_double_collecte_le_meme_jour_ni_apres_minuit(self):
        self.passage(self.BASE + 7 * 3600 + 45 * 60, 300)
        self.assertEqual(self.passage(self.BASE + 9 * 3600, 300), [])                 # même jour
        self.passage(self.BASE + DAY + 23 * 3600, 300)                               # collecte manuelle à 23 h
        self.assertNotIn("tarifs", self.passage(self.BASE + 2 * DAY + 7 * 3600 + 40 * 60, 300))   # 8,6 h : trop récent


class TendancesGitHub(Base):
    def test_tendance_disponible_a_j7_malgre_l_alea(self):
        jour = {"n": 0}
        self.net.routes["https://api.github.com/search/"] = lambda url, h: (
            200, {"x-ratelimit-remaining": "9", "x-ratelimit-resource": "search"},
            {"items": [repo("a/fast", 3000 + 100 * jour["n"])] + ([repo("b/once", 5000)] if jour["n"] == 0 else [])})
        for d in range(8):
            jour["n"] = d
            self.clock.t = T0 + d * DAY + (480 if d == 0 else 120)            # J0 à +8 min, les jours suivants à +2 min
            self.o.collect(["github"])
            t = self.o.github_trends()
            if d < 7:
                self.assertEqual(t["etat"], "tendance non disponible", d)
        self.assertEqual(t["etat"], "disponible")                            # avant la correction : seulement à J+8
        g = {v["nom"]: v for v in self.o.github()}["a/fast"]
        self.assertEqual(g["croissance_7j"]["absolue"], 700)
        self.assertAlmostEqual(g["croissance_7j_intervalle_jours"], 7 - 360 / DAY, places=3)
        self.assertEqual(len(self.o.history("github", "a/fast")), 8)        # un instantané daté par collecte
        self.assertIn("b/once", {r["key"] for r in self.o.latest("github") if r["validity"] == "valide"})   # jamais perdu


class Registre(unittest.TestCase):
    def test_observatoire_collecte_quotidienne_activee(self):
        reg = tomllib.loads((ROOT / "fygo" / "services.toml").read_text())
        e = next(s for s in reg["service"] if s["id"] == "observatoire")
        self.assertNotIn("NON activée", e["limites"])
        self.assertIn("7 h 40", e["limites"])
        self.assertIn("--dues", e["limites"])
        timer = (ROOT / "deploy" / "fygo-observatoire.timer").read_text()
        self.assertIn("OnCalendar=*-*-* 07:40:00", timer)
        self.assertIn("RandomizedDelaySec=10min", timer)                     # hypothèse des tests d'échéance


if __name__ == "__main__":
    unittest.main()
