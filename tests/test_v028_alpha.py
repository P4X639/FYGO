"""V0.28 — alpha « une seule plateforme » : sélecteur simplifié, messages, signalement, aide, tableau de bord."""
import os
import unittest
from unittest import mock

from chat.adapter import Adapter


def _adapter(local=("gpt-oss-20b", "qwen3.6-35b-a3b", "gpt-oss-120b")):
    a = Adapter.__new__(Adapter)
    a.local_models = lambda: list(local)
    return a


class SelecteurSimple(unittest.TestCase):
    def test_par_defaut_liste_complete_inchangee(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_MODELES", None)
            a = _adapter()
            a.allowed = lambda: ["python-docs"]
            ids = [m["id"] for m in a.models()]
        self.assertIn("fygo-rag:python-docs", ids)
        self.assertIn("gpt-oss-120b", ids)

    def test_simple_trois_entrees_comprehensibles(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_MODELES": "simple"}):
            ms = _adapter().models()
        self.assertEqual([m["name"] for m in ms], ["FYGO", "FYGO approfondi", "FYGO sans documents"])
        self.assertEqual(ms[1]["id"], "fygo-assistant/qwen3.6-35b-a3b")      # A4 : approfondi = qwen3.6 sur le parcours de l'assistant
        self.assertEqual(ms[0]["id"], "fygo-assistant")                       # D2 : modèle rapide inchangé (choisi par Brain)
        for m in ms:
            self.assertTrue(m["info"]["meta"]["description"])
            self.assertNotIn("sources", m["info"]["meta"]["description"])     # A3 : descriptions sans jargon

    def test_simple_sans_modele_approfondi_disponible(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_MODELES": "simple"}):
            names = [m["name"] for m in _adapter(local=("gpt-oss-20b",)).models()]
        self.assertEqual(names, ["FYGO", "FYGO sans documents"])           # jamais d'entrée vers un modèle absent


if __name__ == "__main__":
    unittest.main()


class MessagesClairs(unittest.TestCase):
    MOTIFS = ["le nombre 1234,5 ne figure ni dans la demande ni dans les sources", "nombres absents des sources (tableau) : 12, 40", "valeurs absentes du fichier relu : 7",
              "JSON du modèle invalide : Expecting value", "élément interdit (BinOp)", "échec de fabrication : TimeoutExpired",
              "format non activé", ""]

    def _propre(self, txt):
        import re
        for t in __import__("chat.messages", fromlist=["x"]).TERMES_INTERDITS:
            self.assertIsNone(re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", txt), f"terme technique « {t} » dans : {txt}")

    def test_refus_de_fichier_sans_jargon(self):
        from chat.messages import livrable_refus
        for m in self.MOTIFS:
            self._propre(livrable_refus("Excel", m))
        self.assertIn("1234,5", livrable_refus("Excel", self.MOTIFS[0]))       # la valeur manquante est citée

    def test_refus_image_en_essai_sans_jargon(self):
        from chat.messages import image_refus
        for r in (["mesure en cours sur le GPU (verrou)"], ["Guardian : rôle chat refusé"], ["REFUSÉ : HTTP 500"], []):
            txt = image_refus(r)
            self._propre(txt)
            self.assertIn("en essai", txt)

    def test_code_sans_ancien_message_technique(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        a = (root / "chat" / "assistant.py").read_text()
        self.assertNotIn("voir le journal du service", a)
        self.assertNotIn("refusée (proposition {pid}) : {str(e)", a)
        self.assertNotIn("des sources (demande, pièce jointe, base)", (root / "chat" / "livrables_chat.py").read_text())


from tests.test_core import Base  # noqa: E402


class Signalement(Base):
    def test_commande_chat_enregistre_sans_conversation(self):
        from types import SimpleNamespace
        from fygo import signalement
        a = SimpleNamespace(system=self.sys, who=lambda: SimpleNamespace(tag="compte:u1@user"))
        self.assertTrue(signalement.wanted("/signaler le fichier Excel ne s'ouvre pas"))
        self.assertFalse(signalement.wanted("comment signaler un problème ?"))
        vide = signalement.reponse_chat(a, "/signaler")
        self.assertIn("suivi d'une courte description", vide)
        self.assertEqual(signalement.liste(self.sys.store)["total"], 0)        # rien d'enregistré sans description
        out = signalement.reponse_chat(a, "/signaler le fichier Excel ne s'ouvre pas\x07" + "x" * 900)
        self.assertIn("est enregistré", out)
        d = signalement.liste(self.sys.store)
        self.assertEqual(d["total"], 1)
        s = d["signalements"][0]
        self.assertEqual((s["origine"], s["par"]), ("chat", "compte:u1@user"))
        self.assertTrue(s["date"])
        self.assertEqual(len(s["description"]), 500)
        self.assertNotIn("\x07", s["description"])
        self.assertEqual(set(s), {"id", "date", "origine", "par", "version", "description", "page"})   # aucun contenu de conversation

    def test_routes_du_portail(self):
        import json
        import threading
        import urllib.error
        import urllib.request
        from fygo.web import make_server
        from fygo import signalement
        signalement.enregistrer(self.sys.store, "graphique vide", "chat", "x")
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            for page in ("/aide", "/signaler", "/signalements"):
                self.assertEqual(urllib.request.urlopen(base + page, timeout=30).status, 200)
            self.assertIn("texte", json.loads(urllib.request.urlopen(base + "/api/aide", timeout=30).read()))
            liste = json.loads(urllib.request.urlopen(base + "/api/signalements", timeout=30).read())
            self.assertEqual(liste["signalements"][0]["description"], "graphique vide")
            req = urllib.request.Request(base + "/api/signalement", data=b'{"description":"x"}', method="POST",
                                         headers={"Content-Type": "application/json", "Origin": base})
            with self.assertRaises(urllib.error.HTTPError) as e:             # sans session : refusé (la commande du chat reste)
                urllib.request.urlopen(req, timeout=30)
            self.assertEqual(e.exception.code, 403)
        finally:
            srv.shutdown()
            srv.server_close()


class TableauDeBord(unittest.TestCase):
    def test_instantane_partage_puis_recalcule(self):
        from fygo import dashboard
        n = []
        with mock.patch.object(dashboard, "snapshot", lambda s: n.append(1) or {"n": len(n)}):
            dashboard._cache.update(t=0.0, data=None)
            a, b = dashboard.cached_snapshot(None), dashboard.cached_snapshot(None)
            self.assertIs(a, b)
            self.assertEqual(len(n), 1)
            dashboard._cache["t"] -= dashboard.CACHE_S + 1
            self.assertEqual(dashboard.cached_snapshot(None)["n"], 2)
            dashboard._cache.update(t=0.0, data=None)

    def test_page_en_pause_quand_masquee(self):
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "fygo" / "dashboard.html").read_text()
        self.assertIn("if(!document.hidden)tick()", html)
        self.assertIn("visibilitychange", html)
        self.assertNotIn("setInterval(tick,15000)", html)


class DelaiApprofondi(unittest.TestCase):
    def test_facteur_seulement_pour_le_modele_approfondi(self):
        from chat.experimental import facteur_delai
        with mock.patch.dict(os.environ, {"FYGO_CHAT_APPROFONDI_FACTEUR": "2.5"}):
            self.assertEqual(facteur_delai("qwen3.6-35b-a3b"), 2.5)
            self.assertEqual(facteur_delai("gpt-oss-20b"), 1.0)          # mode rapide strictement inchangé
            self.assertEqual(facteur_delai(None), 1.0)
        with mock.patch.dict(os.environ, {"FYGO_CHAT_APPROFONDI_FACTEUR": "99"}):
            self.assertEqual(facteur_delai("qwen3.6-35b-a3b"), 4.0)      # borné : la latence reste plafonnée
        os.environ.pop("FYGO_CHAT_APPROFONDI_FACTEUR", None)
        self.assertEqual(facteur_delai("qwen3.6-35b-a3b"), 1.0)          # par défaut : aucun changement
