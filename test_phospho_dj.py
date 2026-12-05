import random
import unittest
from unittest.mock import patch

import phospho_dj as dj


def play(artist, title, vid, t=0):
    import wrapped
    ak = wrapped._key(artist)
    return {"a": artist, "ti": title, "ak": ak, "tk": ak + "|" + wrapped._key(title), "vid": vid, "t": t}


PLAYS = [play("Peggy Gou", "Wo, man", "AAAAAAAAAAA", 1), play("Peggy Gou", "Wo, man", "AAAAAAAAAAA", 2),
         play("Peggy Gou", "Dance", "BBBBBBBBBBB", 3), play("THEODORA", "DES MYTHOS", "CCCCCCCCCCC", 4),
         play("THEODORA", "GO!", "DDDDDDDDDDD", 5), play("Little Simz", "Woman", None, 6),
         play("Little Simz", "Game On", "EEEEEEEEEEE", 7)]


class Recherche(unittest.TestCase):
    def find(self, text):
        return dj.find(text, PLAYS, random.Random(0))

    def test_mots_de_commande_retires(self):
        self.assertEqual(dj.query("Phospho, mets-moi du Peggy Gou s'il te plaît"), "peggy gou")
        self.assertEqual(dj.query("Je veux écouter le dernier Theodora"), "theodora")
        self.assertEqual(dj.query("mets de la musique"), "")

    def test_artiste_un_morceau_parmi_ses_plus_ecoutes(self):
        found = self.find("mets du Peggy Gou")
        self.assertEqual(found["artiste"], "Peggy Gou")
        self.assertIn(found["vid"], ("AAAAAAAAAAA", "BBBBBBBBBBB"))

    def test_artiste_ecorche_par_la_voix_ou_abrege(self):
        self.assertEqual(self.find("mets du teodora")["artiste"], "THEODORA")
        self.assertEqual(self.find("joue du peggy")["artiste"], "Peggy Gou")

    def test_le_dernier_prend_l_ecoute_la_plus_recente(self):
        self.assertEqual(self.find("mets le dernier Theodora"),
                         {"vid": "DDDDDDDDDDD", "artiste": "THEODORA", "titre": "GO!"})

    def test_titre_seul_ou_avec_l_artiste(self):
        self.assertEqual(self.find("lance des mythos")["vid"], "CCCCCCCCCCC")
        self.assertEqual(self.find("mets du peggy gou dance")["vid"], "BBBBBBBBBBB")

    def test_morceau_sans_video_gardee_un_autre_du_meme_artiste(self):
        self.assertEqual(self.find("mets Woman de Little Simz"),
                         {"vid": "EEEEEEEEEEE", "artiste": "Little Simz", "titre": "Game On"})

    def test_rien_trouve(self):
        for text in ("mets du Basquiat", "mets de la musique", "mets", ""):
            with self.subTest(text=text):
                self.assertIsNone(self.find(text))
        self.assertIsNone(dj.find("mets du Peggy Gou", [], random.Random(0)))


class Lecture(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(dj._state, seen=0.0, pending=None, timer=None))
        self.opened = []
        self.enterContext(patch.object(dj.webbrowser, "open", self.opened.append))
        self.timers = []
        fake = lambda delay, fn, args=(): self.timers.append((delay, fn, args)) or FakeTimer()
        self.enterContext(patch.object(dj.threading, "Timer", fake))

    def test_sans_onglet_en_lecture_nouvel_onglet(self):
        self.assertEqual(dj.play("AAAAAAAAAAA", now=100.0), "nouveau")
        self.assertEqual(self.opened, ["https://www.youtube.com/watch?v=AAAAAAAAAAA"])
        self.assertIsNone(dj.seen(now=101.0))

    def test_onglet_en_lecture_la_video_part_dans_sa_reponse(self):
        dj.seen(now=100.0)
        self.assertEqual(dj.play("AAAAAAAAAAA", now=101.0), "onglet")
        self.assertEqual(self.opened, [])
        self.assertEqual(dj.seen(now=101.5), "https://www.youtube.com/watch?v=AAAAAAAAAAA")
        self.assertIsNone(dj.seen(now=102.0))                      # donnée une seule fois
        delay, fallback, args = self.timers[0]
        fallback(*args)                                             # le délai de secours arrive trop tard : rien
        self.assertEqual(self.opened, [])

    def test_extension_pas_a_jour_nouvel_onglet_apres_le_delai(self):
        dj.seen(now=100.0)
        dj.play("AAAAAAAAAAA", now=101.0)
        delay, fallback, args = self.timers[0]
        self.assertEqual(delay, dj.FALLBACK_S)
        fallback(*args)
        self.assertEqual(self.opened, ["https://www.youtube.com/watch?v=AAAAAAAAAAA"])
        self.assertIsNone(dj.seen(now=105.0))

    def test_une_nouvelle_demande_remplace_la_precedente(self):
        dj.seen(now=100.0)
        dj.play("AAAAAAAAAAA", now=101.0)
        dj.play("BBBBBBBBBBB", now=101.5)
        first = self.timers[0]
        first[1](*first[2])                                         # l'ancien délai ne lance plus rien
        self.assertEqual(self.opened, [])
        self.assertEqual(dj.seen(now=102.0), "https://www.youtube.com/watch?v=BBBBBBBBBBB")

    def test_identifiant_de_video_seulement(self):
        for bad in ("https://exemple.fr", "", None, "AAAAAAAAAAA&x=1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                dj.play(bad)
        self.assertEqual(self.opened, [])


class FakeTimer:
    daemon = False

    def start(self):
        pass

    def cancel(self):
        pass


class Commande(unittest.TestCase):
    def test_mets_du_lance_le_morceau_et_le_dit(self):
        import phospho_reponses as rep
        found = rep.match("Mets du Peggy Gou")
        self.assertEqual(found["nom"], "dj")
        track = {"vid": "AAAAAAAAAAA", "artiste": "Peggy Gou", "titre": "Wo, man"}
        with patch.object(dj, "find", return_value=track), patch.object(dj, "play") as play_:
            text = rep.respond(found, "Mets du Peggy Gou", lambda: {})
        play_.assert_called_once_with("AAAAAAAAAAA")
        self.assertIn("Wo, man", text)
        with patch.object(dj, "find", return_value=None), patch.object(dj, "play") as play_:
            self.assertEqual(rep.respond(found, "Mets du Basquiat", lambda: {}),
                             "Je ne trouve pas ça dans ce que tu as déjà écouté.")
        play_.assert_not_called()

    def test_les_autres_commandes_ne_sont_pas_prises(self):
        import phospho_reponses as rep
        for text, name in (("mets un timer de cinq minutes", "minuteur"), ("mets la musique sur pause", "pause"),
                           ("mets le morceau d'après", "suivant"), ("mets les paroles", "paroles_on")):
            with self.subTest(text=text):
                self.assertEqual(rep.match(text)["nom"], name)
        self.assertIsNone(rep.match("mets de la musique"))


if __name__ == "__main__":
    unittest.main()
