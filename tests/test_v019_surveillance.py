"""V0.19 — surveillance : nature des informations (réelle / déduite / ancienne / indisponible), lien contrôle → historique,
incidents récurrents, faux positifs probables, bilan d'efficacité. Machine simulée (FakeEnv de la V0.18)."""
import json
import tempfile
import unittest
from pathlib import Path

from fygo.surveillance import api as A
from tests.test_v018_surveillance import Base


class Nature(Base):
    def test_natures_et_liens_historique(self):
        self.run_n(2)
        ctl = {c["controle"]: c for c in self.view().controls()}
        self.assertEqual(ctl["ressources:ram"]["nature"], "réelle")
        self.assertEqual(ctl["ressources:ram"]["metrique"], "ressources.ram_disponible_gio")
        self.assertEqual(ctl["service:fygo-ui:api"]["metrique"], "service.fygo-ui.latence_s")
        self.assertEqual(ctl["service:fygo-ui:redemarrages"]["nature"], "déduite")
        self.assertEqual(ctl["horloge:recul"]["nature"], "déduite")
        for c in ctl.values():                                    # le lien ne pointe jamais vers une mesure absente
            self.assertIn(c["nature"], ("réelle", "déduite", "ancienne", "indisponible"))
            if c["metrique"]:
                self.assertIn(c["metrique"], self.view().metrics())

    def test_controle_non_rafraichi_ancien(self):
        self.run_n(1)
        self.env.t += 3600                                         # collecteur arrêté une heure
        v = self.view()
        c = {c["controle"]: c for c in v.controls()}["ressources:ram"]
        self.assertEqual(c["nature"], "ancienne")
        self.assertTrue(v.freshness()["perimee"])

    def test_inconnu_indisponible_jamais_zero(self):
        self.run_n(1)
        self.db.db.execute("UPDATE controles SET etat='inconnu', valeur=NULL WHERE controle='ressources:temp_gpu_c'")
        self.db.commit()
        c = {c["controle"]: c for c in self.view().controls()}["ressources:temp_gpu_c"]
        self.assertEqual(c["nature"], "indisponible")
        self.assertIsNone(c["valeur"])


class Recurrence(Base):
    def test_service_qui_oscille_recurrent_et_faux_positif(self):
        for _ in range(3):                                         # 3 épisodes « lent » de 2 passages, résolus après 2 passages
            self.env.latency = 3.5
            self.run_n(2)
            self.env.latency = 0.01
            self.run_n(2)
        v = self.view()
        inc = [i for i in v.incidents(None) if i["controle"] == "service:fygo-ui:api"]
        self.assertEqual(len(inc), 3)
        self.assertTrue(all(i["etat"] == "résolu" and i["recurrent"] for i in inc))
        c = {c["controle"]: c for c in v.controls()}["service:fygo-ui:api"]
        self.assertTrue(c["recurrent"])
        fp = {f["controle"]: f for f in v.false_positives()}
        self.assertEqual(fp["service:fygo-ui:api"]["motif"], "récurrent")
        o = v.overview()
        self.assertIn("service:fygo-ui:api", [x["controle"] for x in o["recurrents"]])
        self.assertEqual(sum(o["natures"].values()), o["controles"]["total"])

    def test_vrai_incident_durable_pas_faux_positif(self):
        self.env.latency = 3.5
        self.run_n(10)
        self.assertEqual(self.view().false_positives(), [])


class Efficacite(unittest.TestCase):
    def test_absent_puis_present_et_expurge(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(A.efficiency_report(d)["disponible"])
            (Path(d) / "docs").mkdir()
            (Path(d) / "docs/V019-EFFICACITE.json").write_text(json.dumps({"titre": "t", "chantiers": [
                {"id": "A", "nom": "x", "mesures": [{"nom": "jeton", "avant": {"valeur": "sk-abcdefghijklmnopqrstuvwxyz0123", "nature": "mesuré"}}]}]}))
            r = A.efficiency_report(d)
            self.assertTrue(r["disponible"])
            self.assertNotIn("sk-abcdefghijklmnop", json.dumps(r))

    def test_fichier_du_depot_valide(self):
        root = Path(__file__).resolve().parents[1]
        f = sorted(root.glob("docs/V0*-EFFICACITE.json"))
        if not f:
            self.skipTest("bilan non encore publié")
        d = json.loads(f[-1].read_text())
        for c in d["chantiers"]:
            self.assertIn(c["deploiement"], ("en production", "candidat", "rejeté", "non livré"))
            for m in c["mesures"]:
                for k in ("avant", "apres"):
                    x = m.get(k)
                    if isinstance(x, dict):
                        self.assertIn(x.get("nature"), ("mesuré", "estimé", "indisponible"), (c["id"], m["nom"]))
                        if x["nature"] == "indisponible":
                            self.assertIsNone(x.get("valeur"))


if __name__ == "__main__":
    unittest.main()


class RenvoisRag(Base):
    def _ev(self, cited, invalid, q="question privée de l'usager : mon adresse est 3 rue X"):
        self.store.db.execute("INSERT INTO events(ts, kind, data) VALUES(?, 'chat_rag', ?)",
                              (self.env.t - 60, json.dumps({"question": q, "cited": cited, "invalid": invalid, "first_token_s": 2.0})))
        self.store.db.commit()

    def test_compteurs_sans_texte_des_questions(self):
        for _ in range(4):
            self._ev([1, 2], [])
        self._ev([], [7, 8])
        self.run_n(1)
        c = self.ctl("rag:renvois_invalides")
        self.assertEqual(c["etat"], "information")              # 2 invalides sur 10 renvois > 5 %, 5 réponses
        self.assertEqual(c["valeur"], "2")
        self.assertIn("1 réponses sans renvoi", c["detail"])
        dump = json.dumps(self.db.rows("SELECT * FROM etat")) + json.dumps(self.db.rows("SELECT * FROM controles"))
        self.assertNotIn("adresse", dump)                         # le texte des questions n'est jamais stocké
        self.assertEqual(self.open_incidents("rag:renvois"), [])  # information : jamais d'incident

    def test_aucune_reponse_indisponible_pas_zero(self):
        self.run_n(1)
        c = {c["controle"]: c for c in self.view().controls()}["rag:renvois_invalides"]
        self.assertEqual(c["etat"], "ok")
        self.assertEqual(c["nature"], "indisponible")
        self.assertNotIn("rag.renvois_invalides_24h", self.view().metrics())


class Ubatch(unittest.TestCase):
    def test_option_absente_preset_inchange_puis_present(self):
        from unittest import mock
        from fygo import compute
        from fygo.config import Config
        c = Config()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(type(c), "data_dir", new=Path(d), create=True):
            orig = c.get
            # V0.20 : ubatch = 2048 est activé en production depuis le 25/11 ; le test ne dépend plus de fygo.toml
            with mock.patch.object(c, "get", lambda k, dflt=None: 0 if k == "llm_server.ubatch" else orig(k, dflt)):
                base = compute.write_preset(c, "gpu").read_text()
            self.assertNotIn("ubatch-size", base)                       # défaut : préréglage de production inchangé
            with mock.patch.object(c, "get", lambda k, dflt=None: 2048 if k == "llm_server.ubatch" else orig(k, dflt)):
                new = compute.write_preset(c, "gpu").read_text()
            self.assertIn("ubatch-size = 2048", new)
            self.assertEqual(new.replace("ubatch-size = 2048\nbatch-size = 2048\n", ""), base)


class MissionBloquee(Base):
    def test_vivante_mais_muette_signalee(self):
        import time as _t
        from fygo.agents import MissionLock
        ws = Path(self.tmp.name) / "ws" / "mission-7"
        ws.mkdir(parents=True)
        db = self.store.db
        db.execute("INSERT INTO missions(id, ts, goal, status) VALUES(7, ?, 'essai', 'running')", (_t.time() - 7200,))
        db.execute("INSERT INTO events(ts, kind, mission_id, data) VALUES(?, 'mission_start', 7, ?)",
                   (_t.time() - 7200, json.dumps({"workspace": str(ws)})))
        db.commit()
        lock = MissionLock(ws)
        self.assertTrue(lock.acquire())                            # le processus de la mission vit (ce test)
        try:
            self.run_n(1)
            c = self.ctl("mission:7:bloquee")
            self.assertIsNotNone(c)
            self.assertEqual(c["etat"], "avertissement")
            self.assertIsNone(self.ctl("mission:7:orpheline"))
        finally:
            lock.release()
        self.run_n(1)                                              # verrou libéré : orpheline, plus « bloquée »
        self.assertIsNotNone(self.ctl("mission:7:orpheline"))
