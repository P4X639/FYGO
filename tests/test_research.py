"""Recherche en plusieurs étapes (V0.11, fygo/research.py) : budget, statuts explicites, droits, dates des sources."""
import unittest

from fygo.research import render, research, split_question


class FakeKnowledge:
    def __init__(self, table, fail=False):
        self.table, self.fail, self.calls = table, fail, []
        self.store = None

    def auto_names(self, allowed):
        return list(allowed)

    def search(self, query, kbs, k=5, bilingual=False):
        self.calls.append((query, tuple(kbs), bilingual))
        if self.fail:
            raise ConnectionError("serveur d'embeddings arrêté")
        hits = [dict(h) for key, hs in self.table.items() if key in query.lower() for h in hs if h["kb"] in kbs]
        return {"hits": hits[:k], "timings": {"embed_ms": 1, "reranked": True}}


def hit(i, kb, name, s, text="texte"):
    return {"id": i, "kb": kb, "name": name, "rerank": s, "cite": f"[{kb} · {name} #1/2]", "section": "", "text": text, "doc_id": None}


class TestResearch(unittest.TestCase):
    def test_split_two_parts(self):
        q = "D'après la documentation Python, quel module convient, et d'après llama.cpp, quelle option coupe le GPU ?"
        self.assertEqual(len(split_question(q)), 2)
        self.assertEqual(split_question("Quelle est la capitale ?"), ["Quelle est la capitale ?"])

    def test_found_each_part_across_bases(self):
        k = FakeKnowledge({"decimal": [hit(1, "python-docs", "stdlib2.txt", 0.9)], "gpu": [hit(2, "inference-locale", "build.md", 0.8)]})
        r = research(k, "", ["python-docs", "inference-locale"], subs=["module decimal", "couper le gpu"])
        self.assertEqual(r["status"], "preuve trouvée")
        self.assertEqual(r["used"], 2)                                  # une recherche par volet suffit
        self.assertTrue(all(c[1] == ("python-docs", "inference-locale") for c in k.calls))

    def test_insufficient_is_explicit_and_budget_bounded(self):
        k = FakeKnowledge({"x": [hit(1, "a", "d", 0.1)]})
        r = research(k, "x inconnu", ["a"], budget=2)
        self.assertEqual(r["used"], 2)
        self.assertEqual(r["status"], "preuve insuffisante")
        self.assertIn("ne contiennent pas cette information", render(r))

    def test_technical_failure_is_not_absence(self):
        r = research(FakeKnowledge({}, fail=True), "valeur de x", ["a"])
        self.assertEqual(r["status"], "recherche en échec")
        self.assertIn("raison technique", render(r))
        self.assertNotIn("ne contiennent pas", render(r))

    def test_never_searches_outside_allowed(self):
        k = FakeKnowledge({"x": [hit(1, "secret", "d", 0.9)]})
        r = research(k, "x", ["public"])
        self.assertNotEqual(r["status"], "preuve trouvée")
        self.assertTrue(all("secret" not in c[1] for c in k.calls))
        self.assertEqual(research(k, "x", [])["status"], "aucune base")

    def test_divergent_sources_get_dates(self):
        k = FakeKnowledge({"bloc": [hit(1, "ia", "vllm.pdf", 0.8), hit(2, "veille", "2026-11-17-vllm-0-34.md", 0.7)]})
        txt = render(research(k, "taille de bloc", ["ia", "veille"]))
        self.assertIn("2026-11-17", txt)
        self.assertIn("la plus récente", txt)


class TestToolGate(unittest.TestCase):
    def test_tool_off_by_default(self):
        import os
        from chat.tools import BY_NAME
        os.environ.pop("FYGO_CHAT_RESEARCH", None)

        class A:
            class a:
                @staticmethod
                def allowed():
                    return ["x"]
        self.assertFalse(BY_NAME["kb_research"].available(A))


if __name__ == "__main__":
    unittest.main()


class TestRepeatGuard(unittest.TestCase):
    def test_degenerate_loop_detected(self):
        from chat.assistant import degenerate
        bad = "Pour désactiver le GPU, lancez avec `--use-mlock` ? " + "Non, c’est `--use-mlock` ? " * 6
        self.assertTrue(degenerate(bad))
        self.assertFalse(degenerate("Le module decimal convient. Le module decimal est exact. 1, 3, 6, 10, 15 sont des sommes."))
        self.assertFalse(degenerate("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n| 5 | 6 |"))


class TestSecondLook(unittest.TestCase):
    def test_off_by_default_and_prompt(self):
        import os
        from chat import experimental as X
        os.environ.pop("FYGO_CHAT_SECOND_LOOK", None)
        self.assertFalse(X.second_look())
        self.assertIn("{extraits}", X.SECOND)
        self.assertTrue(hasattr(X.AssistantExp, "_second_look"))
