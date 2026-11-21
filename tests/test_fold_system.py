import unittest

from fygo.brain import fold_system


class TestFoldSystem(unittest.TestCase):
    def test_second_system_folded_in_order(self):
        m = [{"role": "system", "content": "A"}, {"role": "system", "content": "B"}, {"role": "user", "content": "q"},
             {"role": "system", "content": "C"}]
        out = fold_system(m)
        self.assertEqual(out, [{"role": "system", "content": "A\n\nB\n\nC"}, {"role": "user", "content": "q"}])
        self.assertEqual(m[0]["content"], "A")                       # l'original n'est pas modifié

    def test_unchanged_cases(self):
        one = [{"role": "system", "content": "A"}, {"role": "user", "content": "q"}]
        self.assertIs(fold_system(one), one)
        nosys = [{"role": "user", "content": "q"}, {"role": "system", "content": "B"}]
        self.assertIs(fold_system(nosys), nosys)
        self.assertEqual(fold_system([]), [])

    def test_brain_chat_folds(self):
        import inspect
        from fygo import brain
        self.assertIn("fold_system(messages)", inspect.getsource(brain.Brain.chat))


if __name__ == "__main__":
    unittest.main()


class TestDocsBlockPalier5(unittest.TestCase):
    def test_docs_block_gated_in_palier5(self):
        import inspect
        from chat import experimental
        src = inspect.getsource(experimental)
        i = src.index('FYGO_CHAT_DOCS_BLOCK')
        self.assertLess(i, src.index('Documentation FYGO pertinente', i - 2000 if i > 2000 else 0) + 2000)
        self.assertIn('if os.environ.get("FYGO_CHAT_DOCS_BLOCK") == "1":', src)
