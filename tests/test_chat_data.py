"""V0.9 (expérimental) : outils du chat `data_profile` / `data_query` — critères CB-12 et CB-13 de docs/DONNEES.md.

Risques visés : outil proposé sans le réglage (comportement par défaut modifié), outil proposé à un autre compte que le
propriétaire, lecture hors de l'espace documentaire, exécution de code, sortie non bornée ou tronquée en silence."""
import csv
import json
import os
from pathlib import Path

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import tools as T
from tests.fake import tool_call
from tests.test_chat_assistant import AssistantCase

DATA = {"data_profile", "data_query"}
ROOT = Path(__file__).resolve().parent.parent
VENTES = ROOT / "evals" / "docspace_demo" / "ventes.csv"


class ChatDataCase(AssistantCase):
    def tools_seen(self) -> set:
        last = [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]
        return {t["function"]["name"] for t in last.get("tools") or []}

    def sysmsg(self) -> str:
        return [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]["messages"][0]["content"]

    def enable(self, on=True):
        self.sys.cfg.raw.setdefault("chat", {})["outils_donnees"] = on


class TestDefaultUnchanged(ChatDataCase):
    def test_disabled_by_default_and_flags(self):
        self.talk(("user", "Bonjour"))
        self.assertFalse(DATA & self.tools_seen())
        self.assertNotIn("data_profile", self.sysmsg())                     # consigne inchangée
        for name in DATA:
            t = T.BY_NAME[name]
            self.assertTrue(t.read_only)
            self.assertFalse(t.proposes)
        self.enable("true")                                                  # seul le booléen true active
        self.talk(("user", "Bonjour"))
        self.assertFalse(DATA & self.tools_seen())

    def test_not_executed_when_disabled(self):
        self.script = [tool_call("data_profile", {"fichier": str(VENTES)}), {"content": "Refusé."}]
        text = self.talk(("user", "Profil de ventes.csv"))
        self.assertIn("`data_profile` — refusé", text)


class TestEnabled(ChatDataCase):
    def setUp(self):
        super().setUp()
        self.enable()

    def test_offered_to_owner_only(self):
        self.talk(("user", "Bonjour"))
        self.assertTrue(DATA <= self.tools_seen())
        self.assertIn("data_profile et data_query", self.sysmsg())
        a = self.adapter.assistant
        a.owner = lambda: False                                              # un autre compte : jamais proposé
        try:
            self.assertFalse(any(T.BY_NAME[n].available(a) for n in DATA))
        finally:
            del a.owner

    def test_profile_and_query_real_numbers(self):
        a = self.adapter.assistant
        with open(VENTES, newline="", encoding="utf-8") as f:                # calcul indépendant (module csv)
            rows = list(csv.DictReader(f))
        want = {}
        for r in rows:
            want[r["region"]] = want.get(r["region"], 0) + int(r["unites"])
        out = json.loads(T._data_query(a, {"fichier": str(VENTES), "operation": "groupby", "by": ["region"],
                                           "agg": ["somme:unites"], "tri": ["somme(unites):desc"]}, ""))
        self.assertEqual({k: v for k, v in out["resultat"]["lignes"]}, want)
        import hashlib
        self.assertEqual(out["sha256"], hashlib.sha256(VENTES.read_bytes()).hexdigest())
        prof = json.loads(T._data_profile(a, {"fichier": str(VENTES)}, ""))
        unites = next(c for c in prof["colonnes"] if c["nom"] == "unites")
        self.assertEqual(unites["somme"], sum(want.values()))
        piv = json.loads(T._data_query(a, {"fichier": str(VENTES), "operation": "pivot", "lignes": "region",
                                           "colonnes_pivot": "produit", "agg": ["somme:unites"]}, ""))
        self.assertEqual(piv["resultat"]["total"][-1], sum(want.values()))
        # par la boucle du chat : résultat réel, action journalisée
        self.script = [tool_call("data_query", {"fichier": str(VENTES), "operation": "groupby", "agg": ["somme:unites"]}),
                       {"content": "Total."}]
        text = self.talk(("user", "Total des unités ?"))
        self.assertIn("`data_query` — ok", text)
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn(str(sum(want.values())), tool_msgs[-1]["content"])

    def test_outside_docspace_refused(self):
        for bad in ("/etc/hostname", str(ROOT / "fygo.toml"), str(ROOT / "evals" / "docspace_demo" / ".." / "ventes.csv")):
            self.script = [tool_call("data_profile", {"fichier": bad}), {"content": "Refusé."}]
            text = self.talk(("user", f"Profil de {bad}"))
            self.assertIn("`data_profile` — refusé", text)

    def test_declarative_only_and_bounded(self):
        a = self.adapter.assistant
        for args in ({"fichier": str(VENTES), "operation": "exec"},
                     {"fichier": str(VENTES), "operation": "groupby", "filtres": ["__import__('os').system('id')"], "agg": ["compte"]},
                     {"fichier": str(VENTES), "operation": "groupby", "by": {"x": 1}},
                     {"fichier": str(VENTES), "operation": "lignes", "top": 10**6}):
            with self.subTest(args=args), self.assertRaises(Exception):
                T._data_query(a, args, "")
        old = T.DATA_OUT_ROWS
        T.DATA_OUT_ROWS = 3
        try:
            out = json.loads(T._data_query(a, {"fichier": str(VENTES), "operation": "lignes"}, ""))
        finally:
            T.DATA_OUT_ROWS = old
        self.assertEqual(len(out["resultat"]["lignes"]), 3)
        self.assertEqual(out["troncature"]["lignes_rendues"], 3)
        self.assertGreater(out["troncature"]["lignes_totales"], 3)
        out = T._data_query(a, {"fichier": str(VENTES), "operation": "lignes"}, "")
        self.assertLessEqual(len(out), T.DATA_OUT_CHARS)


class TestArgumentsDuModeleJ3(ChatDataCase):
    """J3 (25/11, essai réel) : gpt-oss-20b envoie « top » en texte et trie sur la forme de l'agrégat (« somme:X:desc »)."""
    def setUp(self):
        super().setUp()
        self.enable()

    def test_tri_forme_agregat_et_top_texte(self):
        self.assertEqual(T._sort_spec("somme:unites:desc"), "somme(unites):desc")
        self.assertEqual(T._sort_spec("moyenne:prix"), "moyenne(prix)")
        self.assertEqual(T._sort_spec("region desc"), "region:desc")
        self.assertEqual(T._sort_spec("-region"), "region:desc")
        a = self.adapter.assistant
        out = json.loads(T._data_query(a, {"fichier": str(VENTES), "operation": "groupby", "by": ["region"], "agg": ["somme:unites"],
                                           "tri": ["somme:unites:desc"], "top": "1"}, ""))
        self.assertEqual(len(out["resultat"]["lignes"]), 1)
        with self.assertRaises(ValueError):
            T._data_query(a, {"fichier": str(VENTES), "operation": "lignes", "top": "beaucoup"}, "")
