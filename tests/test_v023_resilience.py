"""V0.23 (chantier D) — résilience des missions : quota épuisé (HTTP 429), coupure de connexion, échec d'un modèle,
réaffectation à un autre modèle LOCAL, étape rejouée sans répétition, reprise bornée des orphelines après redémarrage du
coordinateur.

SIMULÉ : le fournisseur est le faux serveur local (tests/fake.py) qui renvoie 429 / 503 ou coupe la connexion selon un
script ; les arrêts brutaux sont une exception non rattrapable. Ces tests prouvent la logique, pas un modèle réel (les
mesures réelles sont dans docs/V023-MISSIONS.md).
"""
import json

from fygo.config import Model
from fygo.llm import LLMError
from fygo.resilience import backoff, retry_after, transient
from tests.fake import tool_call
from tests.test_v019_missions_fiabilite import Killed, Scenario


class TestClassement(Scenario):
    def test_erreurs_passageres_et_definitives(self):
        for e in ("HTTP 429 (retry-after=3): quota", "HTTP 503: occupé", "URLError: <urlopen error [Errno 111] Connection refused>",
                  "RemoteDisconnected: Remote end closed connection without response", "TimeoutError: timed out"):
            self.assertTrue(transient(e), e)
        for e in ("HTTP 400: bad request", "HTTP 500: Failed to parse tool call", "Context size has been exceeded", "HTTP 401: clé"):
            self.assertFalse(transient(e), e)
        self.assertEqual(retry_after("HTTP 429 (retry-after=7): x"), 7.0)
        self.assertEqual(backoff(1, 2, 30, "HTTP 429 (retry-after=7): x"), 7.0)
        self.assertEqual(backoff(3, 2, 30), 8.0)
        self.assertEqual(backoff(1, 2, 30, "HTTP 429 (retry-after=900): x"), 30.0)   # toujours plafonnée


class Faults(Scenario):
    """Le faux fournisseur échoue selon `self.fault(p)` (None = réponse normale du scénario)."""
    plan = [{"role": "developer", "task": "écrire a.txt"}]
    writes = {"a.txt": ("a.txt", "x")}

    def setUp(self):
        super().setUp()
        self.waits = []
        self.sys.brain._sleep = self.waits.append            # aucune attente réelle dans les tests
        self.n = 0
        self.fault = lambda p: None
        base = self.script
        self.fake.responder = lambda p: self.fault(p) or base(p)

    def ev(self, mid, kind):
        return [json.loads(r["data"]) for r in self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind=? ORDER BY id", (mid, kind))]

    def content(self, mid):
        return (self.sys.cfg.workspace / f"mission-{mid}" / "a.txt").read_text()


class TestQuota(Faults):
    def test_429_avec_retry_after_puis_succes_sans_rien_rejouer(self):
        state = {"n": 0}

        def fault(p):
            # le 1ᵉʳ appel APRÈS l'écriture (message « tool » en dernier) reçoit deux 429 : la conversation doit être reprise
            if p["messages"][-1]["role"] == "tool" and state["n"] < 2:
                state["n"] += 1
                return {"_http": 429, "_headers": {"Retry-After": "4"}, "content": "quota épuisé"}
        self.fault = fault
        r = self.sys.orchestrator.run("Produire a.txt")
        mid = self.last_mid()
        self.assertEqual(r["status"], "done")
        self.assertEqual(self.waits, [4.0, 4.0])                       # Retry-After respecté
        self.assertEqual(self.content(mid), "x")                       # append exécuté une seule fois
        self.assertEqual(len([t for t in self.tools(mid) if t["tool"] == "fs_write"]), 1)
        self.assertEqual(len(self.ev(mid, "llm_retry")), 2)
        self.assertTrue(all(e["quota"] for e in self.ev(mid, "llm_retry")))

    def test_429_persistant_reaffecte_a_un_autre_modele_local(self):
        def fault(p):
            if p["model"] == "big":
                return {"_http": 429, "content": "quota épuisé"}
        self.fault = fault
        r = self.sys.orchestrator.run("Produire a.txt")
        mid = self.last_mid()
        self.assertEqual(r["status"], "done")
        moves = self.ev(mid, "model_reassigned")
        self.assertTrue(moves and moves[0]["from"] == "big" and moves[0]["to"] == "small", moves)
        self.assertEqual(self.content(mid), "x")
        self.assertLessEqual(len(self.waits), 2 * 3)                   # attentes bornées
        # disjoncteur : les appels suivants ne repassent pas par « big » tant qu'il est en panne
        after = [p["model"] for p in self.fake.requests[-3:]]
        self.assertNotIn("big", after)

    def test_jamais_de_repli_vers_un_modele_distant(self):
        b = self.sys.brain
        remote = Model("cloud", endpoint="distant", capabilities=["chat", "tools"], prior=0.99, cost=0.1)
        real = b.cfg.models
        b.cfg.models = lambda: {**real(), "cloud": remote}
        b.remote = lambda m: m.name == "cloud"
        b._mark_down("small")
        self.assertIsNone(b._alternate(real()["big"], [{}], [], {}, ("big",)))   # « small » en panne, « cloud » exclu
        self.assertIsNone(b._alternate(real()["big"], [{}], [], {}, ("big", "small")))


class TestCoupure(Faults):
    def test_coupure_de_connexion_puis_reprise(self):
        state = {"n": 0}

        def fault(p):
            if state["n"] < 1:
                state["n"] += 1
                return {"_drop": True}
        self.fault = fault
        r = self.sys.orchestrator.run("Produire a.txt")
        self.assertEqual(r["status"], "done")
        self.assertEqual(len(self.waits), 1)

    def test_tous_les_modeles_en_panne_echec_honnete_borne(self):
        self.fault = lambda p: {"_http": 503, "content": "routeur indisponible"} if "planificateur" not in p["messages"][0]["content"] else None
        r = self.sys.orchestrator.run("Produire a.txt")
        mid = self.last_mid()
        self.assertNotEqual(r["status"], "done")                       # jamais « done » sans livrable
        self.assertFalse((self.sys.cfg.workspace / f"mission-{mid}" / "a.txt").exists())
        self.assertLessEqual(len(self.fake.requests), 30)               # bornée : pas de boucle infinie

    def test_erreur_definitive_sans_nouvel_essai(self):
        self.fault = lambda p: {"_http": 400, "content": "requête invalide"} if p["messages"][-1]["role"] == "tool" else None
        self.sys.orchestrator.run("Produire a.txt")
        self.assertEqual(self.waits, [])


class TestEtapeRejouee(Faults):
    def test_etape_rejouee_ne_repete_pas_les_ecritures(self):
        """Le modèle choisi échoue définitivement APRÈS avoir écrit ; l'étape est rejouée depuis le début par le plus fort :
        l'écriture identique n'est pas réexécutée (registre « déjà fait »)."""
        self.sys.cfg.get = (lambda real: lambda k, d=None: {"developer": "small"} if k == "agents.models" else real(k, d))(self.sys.cfg.get)

        def fault(p):
            if p["model"] == "small" and p["messages"][-1]["role"] == "tool":
                return {"_http": 400, "content": "modèle en échec"}
        self.fault = fault
        r = self.sys.orchestrator.run("Produire a.txt")
        mid = self.last_mid()
        self.assertEqual(self.content(mid), "x")                        # et non « xx »
        verdicts = [t["verdict"] for t in self.tools(mid) if t["tool"] == "fs_write"]
        self.assertEqual(verdicts, ["ok", "deja_fait"])
        self.assertEqual(self.ev(mid, "step_retry")[0]["deja_faites"], 1)
        self.assertEqual(r["status"], "done")


class TestCoordinateur(Faults):
    plan = [{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}]
    writes = {"a.txt": ("a.txt", "x"), "b.txt": ("b.txt", "y")}

    def test_redemarrage_reprise_bornee_des_orphelines(self):
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)    # arrêt brutal du coordinateur entre deux étapes
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.last_mid()
        o = self.sys.orchestrator
        self.assertEqual(o.recover(dry=True), [{"id": mid, "decision": "reprise", "raison": "orpheline, reprise 1/2"}])
        d = o.recover()
        self.assertEqual(d[0]["statut"], "done")
        self.assertEqual([t["args"]["path"] for t in self.tools(mid)], ["a.txt", "b.txt"])   # étape 1 non rejouée
        self.assertEqual(o.recover(), [])                               # plus rien à reprendre

    def test_plafond_et_verification_humaine(self):
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.last_mid()
        self.assertEqual(self.sys.orchestrator.recover(dry=True, limit=0)[0]["decision"], "plafond atteint")
        # orpheline dont l'étape interrompue avait déjà écrit : jamais reprise automatiquement
        self.kill_when(lambda k, d: k == "tool" and (d.get("args") or {}).get("path") == "b.txt")
        with self.assertRaises(Killed):
            self.sys.orchestrator.resume(mid)
        self.assertEqual(self.sys.orchestrator.recover(dry=True)[0]["decision"], "vérification humaine")
        self.assertEqual(len(self.tools(mid)), 2)
