import unittest
from mediane import mediane

class TestMediane(unittest.TestCase):
    def test_odd_list(self):
        self.assertEqual(mediane([3,1,2]), 2)

    def test_even_list(self):
        self.assertEqual(mediane([4,1,3,2]), 2.5)

    def test_empty_list(self):
        with self.assertRaises(ValueError):
            mediane([])

if __name__ == "__main__":
    unittest.main()
