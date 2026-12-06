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

    def test_formes_ecorchees_par_whisper(self):
        import phospho_reponses as rep
        for text in ("Mais du théodorat.", "Mais du théodora ?", "Met du Peggy Gou", "Mes de la Theodora",
                     "Mais moi du Doja Cat", "Mais le dernier Theodora"):
            with self.subTest(text=text):
                self.assertEqual(rep.match(text)["nom"], "dj")
        self.assertEqual(dj.find("Mais du théodorat.", PLAYS, random.Random(0))["artiste"], "THEODORA")
        for text in ("Mais du coup c'est quoi ce son ?", "Mais du calme", "Mais non"):
            with self.subTest(text=text):
                found = rep.match(text)
                self.assertTrue(found is None or found["nom"] != "dj" or text == "Mais du calme")

    def test_les_autres_commandes_ne_sont_pas_prises(self):
        import phospho_reponses as rep
        for text, name in (("mets un timer de cinq minutes", "minuteur"), ("mets la musique sur pause", "pause"),
                           ("mets le morceau d'après", "suivant"), ("mets les paroles", "paroles_on")):
            with self.subTest(text=text):
                self.assertEqual(rep.match(text)["nom"], name)
        self.assertIsNone(rep.match("mets de la musique"))


class Propose(unittest.TestCase):
    """Un morceau proposé par Phospho : lancé tout de suite si la vidéo est connue, sinon cherché sur YouTube."""

    def done(self, stdout):
        return type("Done", (), {"stdout": stdout})()

    def test_recherche_lit_l_identifiant_donne_par_yt_dlp(self):
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            return self.done("un avertissement\nVID=dQw4w9WgXcQ\n")
        self.assertEqual(dj.search("  Mahalia   Sober ", run=run), "dQw4w9WgXcQ")
        cmd, kw = calls[0]
        self.assertEqual((cmd[1], cmd[3], kw["timeout"]), ("-c", "Mahalia Sober", dj.SEARCH_S))
        self.assertIn("ytsearch1:", cmd[2])
        compile(cmd[2], "recherche", "exec")                      # le petit programme envoyé à l'atelier est valide

    def test_recherche_sans_resultat_ou_en_panne(self):
        self.assertIsNone(dj.search("Mahalia Sober", run=lambda *a, **k: self.done("VID=\n")))
        self.assertIsNone(dj.search("Mahalia Sober", run=lambda *a, **k: self.done("VID=pas un identifiant\n")))
        self.assertIsNone(dj.search("Mahalia Sober", run=lambda *a, **k: self.done("")))
        self.assertIsNone(dj.search("   ", run=lambda *a, **k: self.fail("rien à chercher")))

        def broken(*a, **k):
            raise TimeoutError
        with patch("builtins.print"):
            self.assertIsNone(dj.search("Mahalia Sober", run=broken))

    def test_video_connue_lancee_tout_de_suite(self):
        with patch.object(dj, "play") as play_, patch.object(dj, "search") as search:
            self.assertEqual(dj.launch({"vid": "AAAAAAAAAAA", "artiste": "Peggy Gou", "titre": "Wo, man"}), "lancé")
        play_.assert_called_once_with("AAAAAAAAAAA")
        search.assert_not_called()

    def test_video_inconnue_cherchee_puis_lancee(self):
        import threading
        with patch.object(dj, "play") as play_, patch.object(dj, "search", return_value="BBBBBBBBBBB") as search, \
                patch("builtins.print"):
            self.assertEqual(dj.launch({"vid": None, "artiste": "Mahalia", "titre": "Sober"}), "recherche")
            for thread in threading.enumerate():
                if thread.name == "phospho-dj-recherche":
                    thread.join(5)
        search.assert_called_once_with("Mahalia Sober")
        play_.assert_called_once_with("BBBBBBBBBBB")

    def test_video_introuvable_il_le_dit(self):
        import threading
        failed = []
        with patch.object(dj, "play") as play_, patch.object(dj, "search", return_value=None):
            dj.launch({"vid": None, "artiste": "Mahalia", "titre": "Sober"}, on_fail=lambda: failed.append(1))
            for thread in threading.enumerate():
                if thread.name == "phospho-dj-recherche":
                    thread.join(5)
        play_.assert_not_called()
        self.assertEqual(failed, [1])


if __name__ == "__main__":
    unittest.main()
