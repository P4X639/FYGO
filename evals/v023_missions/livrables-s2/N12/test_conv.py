import unittest
from conv import celsius_vers_fahrenheit

class TestCelsiusToFahrenheit(unittest.TestCase):
    def test_zero(self):
        self.assertAlmostEqual(celsius_vers_fahrenheit(0), 32.0)

    def test_hundred(self):
        self.assertAlmostEqual(celsius_vers_fahrenheit(100), 212.0)

    def test_negative_forty(self):
        self.assertAlmostEqual(celsius_vers_fahrenheit(-40), -40.0)

if __name__ == "__main__":
    unittest.main()
