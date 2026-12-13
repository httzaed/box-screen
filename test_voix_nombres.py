import unittest

from voix_nombres import cardinal, en_mots, ordinal


class Nombres(unittest.TestCase):
    def test_cardinaux(self):
        attendus = {0: "zéro", 1: "un", 16: "seize", 17: "dix-sept", 21: "vingt et un", 42: "quarante-deux",
                    70: "soixante-dix", 71: "soixante et onze", 77: "soixante-dix-sept", 80: "quatre-vingts",
                    81: "quatre-vingt-un", 91: "quatre-vingt-onze", 99: "quatre-vingt-dix-neuf", 100: "cent",
                    101: "cent un", 200: "deux cents", 250: "deux cent cinquante", 1000: "mille",
                    2026: "deux mille vingt-six", 200000: "deux cent mille", 80000: "quatre-vingt mille",
                    1000000: "un million", 3200000: "trois millions deux cent mille"}
        for n, mots in attendus.items():
            self.assertEqual(cardinal(n), mots, n)

    def test_ordinaux(self):
        self.assertEqual(ordinal(1), "premier")
        self.assertEqual(ordinal(1, True), "première")
        self.assertEqual(ordinal(2), "deuxième")
        self.assertEqual(ordinal(4), "quatrième")
        self.assertEqual(ordinal(5), "cinquième")
        self.assertEqual(ordinal(9), "neuvième")
        self.assertEqual(ordinal(100), "centième")
        self.assertEqual(ordinal(80), "quatre-vingtième")
        self.assertEqual(ordinal(21), "vingt et unième")

    def test_heures(self):
        self.assertEqual(en_mots("Il est 15 h 42."), "Il est quinze heures quarante-deux.")
        self.assertEqual(en_mots("Il est 15h05"), "Il est quinze heures cinq")
        self.assertEqual(en_mots("à 1 h"), "à une heure")
        self.assertEqual(en_mots("21:30"), "vingt et une heures trente")
        self.assertEqual(en_mots("0 h 10"), "minuit dix")
        self.assertEqual(en_mots("12 h 15"), "midi quinze")
        self.assertEqual(en_mots("3 heures"), "trois heures")

    def test_texte(self):
        self.assertEqual(en_mots("ta 100e écoute"), "ta centième écoute")
        self.assertEqual(en_mots("le 1er de la semaine"), "le premier de la semaine")
        self.assertEqual(en_mots("K/D de 1.25, 45 % de headshots"),
                         "K/D de un virgule vingt-cinq, quarante-cinq pour cent de headshots")
        self.assertEqual(en_mots("3,05"), "trois virgule zéro cinq")
        self.assertEqual(en_mots("Clutch 1v2 !"), "Clutch un contre deux !")
        self.assertEqual(en_mots("3 000 écoutes"), "trois mille écoutes")
        self.assertEqual(en_mots("il fait -3"), "il fait moins trois")
        self.assertEqual(en_mots("Pas de chiffre."), "Pas de chiffre.")


if __name__ == "__main__":
    unittest.main()
