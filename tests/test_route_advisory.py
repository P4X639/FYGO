"""Routage en mode conseil (fygo/advisory.py) : le modèle réellement utilisé ne change jamais ; journal et rapport."""
import json
import unittest
from unittest import mock

from fygo import advisory
from fygo.route import inflight, queue_of, route
from tests.fake import make_cfg
from tests.test_core import Base

L = {"etat": "loaded", "occupe": False}
RES = {"gpu": {"vram_total_gib": 96.0, "vram_used_gib": 16.0}}


def advice_events(sys):
    return [json.loads(r["data"]) for r in sys.store.rows("SELECT data FROM events WHERE kind='route_advice' ORDER BY id")]


class TestAdvisory(Base):
    def enable(self, on=True):
        self.sys.cfg.raw.setdefault("routing", {})["advisory"] = on

    def test_disabled_by_default_no_event(self):
        self.assertFalse(advisory.enabled(self.sys.cfg))
        self.sys.brain.chat("reasoning", [{"role": "user", "content": "Bonjour"}])
        self.assertEqual(advice_events(self.sys), [])

    def test_real_model_unchanged(self):
        msgs = [{"role": "user", "content": "Écris une fonction Python qui trie une liste"}]
        for c in ("code", "reasoning"):
            self.sys.brain.chat(c, msgs)
            self.sys.brain.chat(c, msgs)
        picks_off = [self.fake.requests[i]["model"] for i in range(len(self.fake.requests))]
        self.enable()
        self.fake.requests.clear()
        for c in ("code", "reasoning"):
            self.sys.brain.chat(c, msgs)
            self.sys.brain.chat(c, msgs)
        picks_on = [r["model"] for r in self.fake.requests]
        self.assertEqual(picks_off, picks_on)                     # même modèle, appel pour appel
        ev = advice_events(self.sys)
        self.assertEqual(len(ev), 4)                              # un conseil par appel, aucune génération supplémentaire
        self.assertEqual(len(self.fake.requests), 4)
        for e in ev:
            self.assertIn(e["reel"], ("small", "big"))
            self.assertIn("explication", e)
            self.assertNotIn("demande", e)                        # aucun texte de la demande dans le journal
            self.assertNotIn("trie une liste", json.dumps(e, ensure_ascii=False))
        self.assertEqual(ev[0]["profil"], "programmation")
        self.assertIn("catégorie", ev[0]["profil_raison"])

    def test_imposed_model_reason(self):
        self.enable()
        self.sys.brain.chat("reasoning", [{"role": "user", "content": "Bonjour"}], model="small")
        e = advice_events(self.sys)[-1]
        self.assertEqual(e["reel"], "small")
        self.assertEqual(e["reel_raison"], "imposé par l'appelant")
        self.assertEqual(self.fake.requests[-1]["model"], "small")

    def test_advice_error_never_breaks_call(self):
        self.enable()
        with mock.patch("fygo.advisory.route", side_effect=RuntimeError("panne simulée")):
            r = self.sys.brain.chat("reasoning", [{"role": "user", "content": "Bonjour"}])
        self.assertEqual(r["content"], "ok")
        e = advice_events(self.sys)[-1]
        self.assertIsNone(e["conseil"])
        self.assertIn("panne simulée", e["erreur"])

    def test_queue_penalty_is_inflight_times_measured_median(self):
        for s in (2.0, 4.0, 6.0):
            self.sys.store.event("llm", {"model": "big", "seconds": s})
        st = {"small": L, "big": {"etat": "loaded", "occupe": True}}
        q = queue_of(self.sys, st, ["small", "big"])
        self.assertEqual(q["big"]["en_cours"], 1)
        self.assertEqual(q["big"]["duree_s"], 4.0)
        self.assertIn("journal llm", q["big"]["source"])
        inflight("big", +1); inflight("big", +1)
        try:
            q = queue_of(self.sys, st, ["big"])
            self.assertEqual(q["big"]["en_cours"], 2)               # le plus grand de (compteur local, emplacement occupé)
        finally:
            inflight("big", -1); inflight("big", -1)
        r = route(self.sys, "Pourquoi le ciel est bleu ?", state=st, resources=RES,
                  queue={"small": {"en_cours": 0, "duree_s": 3.0, "source": "t"}, "big": {"en_cours": 3, "duree_s": 4.0, "source": "t"}})
        big = next(c for c in r["candidats"] if c["modele"] == "big")
        self.assertEqual(big["attente_estimee_s"], 12.0)
        w = 0.01  # profil raisonnement : préférence qualité
        self.assertAlmostEqual(big["penalites"]["file"], round(w * 12.0, 3))

    def test_queue_can_flip_choice(self):
        st = {"small": L, "big": L}
        calm = route(self.sys, "Bonjour", state=st, resources=RES, queue={})
        busy = route(self.sys, "Bonjour", state=st, resources=RES,
                     queue={calm["modele"]: {"en_cours": 5, "duree_s": 30.0, "source": "t"}})
        self.assertNotEqual(calm["modele"], busy["modele"])

    def test_tools_require_tools_capability(self):
        r = route(self.sys, "Bonjour", state={"small": L, "big": L}, resources=RES, need_tools=True)
        self.assertTrue(r["candidats"])
        self.assertTrue(all(c["modele"] in ("small", "big") for c in r["candidats"]))

    def test_report(self):
        st = {"small": L, "big": L}
        for real in ("small", "big", "big"):
            advisory.advise(self.sys.brain, "reasoning", [{"role": "user", "content": "Bonjour"}], None, real, "test",
                            state=st, resources=RES)
        rep = advisory.report(self.sys.store, 1)
        self.assertEqual(rep["evenements"], 3)
        self.assertEqual(rep["accords"] + rep["desaccords"], 3)
        self.assertIsNotNone(rep["taux_accord"])
        self.assertTrue(rep["cout_ms"]["n"] == 3)
        if rep["desaccords"]:
            self.assertTrue(rep["desaccords_par_paire"])

    def test_explain_text(self):
        with mock.patch("fygo.route.router_state", return_value={"small": L, "big": L}), \
             mock.patch("fygo.dashboard.resources", return_value=RES):
            txt = advisory.explain(self.sys, "Écris une fonction Python")
        self.assertIn("programmation", txt)
        self.assertIn("Candidats", txt)
        self.assertIn("file", txt)


class TestConfigDefault(unittest.TestCase):
    def test_repo_config_disabled(self):
        from fygo.config import Config
        self.assertFalse(advisory.enabled(Config()))


if __name__ == "__main__":
    unittest.main()


class TestGatewayStreamAdvisory(Base):
    def test_stream_gateway_logs_advice_and_keeps_model(self):
        from fygo.web import gateway_stream
        body = {"model": "fygo-auto", "messages": [{"role": "user", "content": "Bonjour"}], "stream": True}
        name_off, it = gateway_stream(self.sys, body)
        list(it)
        self.sys.cfg.raw.setdefault("routing", {})["advisory"] = True
        name_on, it = gateway_stream(self.sys, body)
        list(it)
        self.assertEqual(name_off, name_on)
        ev = advice_events(self.sys)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["reel"], name_on)
        self.assertIn("passerelle en flux", ev[0]["reel_raison"])
