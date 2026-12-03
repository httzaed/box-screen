import unittest

import phospho_bulle as bubble


class Bulle(unittest.TestCase):
    def test_souvenir_ajoute_une_ligne_sans_changer_le_texte(self):
        image, size = bubble.render("Il y a un an, un ace sur Ascent.")
        memory, labeled = bubble.render("Il y a un an, un ace sur Ascent.", label="Souvenir")
        self.assertEqual(labeled[0], size[0])
        self.assertEqual(labeled[1], size[1] + 16)
        self.assertEqual(memory.height, image.height + 16)


if __name__ == "__main__":
    unittest.main()
