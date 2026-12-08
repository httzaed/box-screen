import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_theremine as th
import phospho_vie as vie

H = 3600
T0 = 1_796_000_000.0             # un instant de départ quelconque


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(th, "FILE", self.tmp / "theremine.json"))

    def nights(self, count, start=T0):
        """count leçons, une toutes les 24 h."""
        return [th.nuit(start + i * 24 * H) for i in range(count)]


class Programme(unittest.TestCase):
    def test_toutes_les_lecons_sont_jouables(self):
        ids = [lesson["id"] for lesson in th.PROGRAMME]
        self.assertEqual(len(ids), len(set(ids)))
        for lesson in th.PROGRAMME:
            with self.subTest(lesson["id"]):
                notes = th.parse(lesson["notes"], lesson.get("haut", 0))
                played = [midi for midi, _ in notes if midi is not None]
                self.assertGreaterEqual(min(played), 43)                 # sol grave : en dessous, le son bave
                self.assertLessEqual(max(played), 96)
                self.assertIsNotNone(notes[-1][0])                       # il finit sur une note, pas sur un silence
                self.assertTrue(5 <= th.seconds(lesson) <= 32, th.seconds(lesson))
                for key, limit in (("annonce", 110), ("apres", 100), ("prof", 140)):
                    self.assertTrue(10 < len(lesson[key]) <= limit, key)
                self.assertNotIn("—", lesson["annonce"] + lesson["apres"] + lesson["prof"])

    def test_les_notes_se_lisent_en_francais(self):
        self.assertEqual(th.parse("do4:1 -:0.5 fa#4:2 sib3:1"), [[60, 1.0], [None, 0.5], [66, 2.0], [58, 1.0]])
        self.assertEqual(th.parse("la4:1", 12), [[81, 1.0]])
        for bad in ("ut4:1", "do4:0", "do:1"):
            with self.assertRaises(ValueError):
                th.parse(bad)

    def test_le_niveau_monte_a_chaque_lecon(self):
        levels = [th.niveau(n) for n in range(0, 60)]
        self.assertEqual(levels[0], 0)
        self.assertEqual(levels, sorted(levels))
        self.assertLess(levels[3], 0.35)                                 # les premières nuits, c'est faux
        self.assertGreater(levels[21], 0.85)                             # à la fin du programme, c'est beau
        self.assertLessEqual(levels[-1], 1)

    def test_les_revisions_parlent_d_un_morceau(self):
        for words in th.REVISIONS:
            for key in ("annonce", "apres", "prof"):
                self.assertIsInstance(words[key].format(m="Bella ciao"), str)
        self.assertGreaterEqual(sum(1 for lesson in th.PROGRAMME if lesson.get("morceau")), th.RECENT + 2)


class Nuits(Base):
    def test_rien_avant_la_premiere_nuit(self):
        self.assertIsNone(th.spectacle())
        self.assertFalse(th.attend(T0))
        self.assertEqual(th.for_prompt(), "")
        view = th.view(T0)
        self.assertEqual((view["lecons"], view["cahier"], view["spectacle"], view["nouveau"]), (0, [], None, False))

    def test_une_lecon_par_nuit_dans_l_ordre_du_programme(self):
        first = th.nuit(T0)
        self.assertEqual((first["n"], first["id"]), (1, "note"))
        self.assertIsNone(th.nuit(T0 + th.ECART - 60))                   # une sieste de l'après-midi ne compte pas
        second = th.nuit(T0 + th.ECART)
        self.assertEqual((second["n"], second["id"]), (2, "sirene"))
        rows = self.nights(len(th.PROGRAMME) - 2, T0 + 48 * H)
        self.assertEqual([r["id"] for r in rows], [lesson["id"] for lesson in th.PROGRAMME[2:]])

    def test_apres_le_programme_il_revise_un_morceau_pas_un_exercice(self):
        self.nights(len(th.PROGRAMME))
        pieces = {lesson["id"] for lesson in th.PROGRAMME if lesson.get("morceau")}
        seen = [row["id"] for row in self.nights(30, T0 + 100 * 24 * H)]
        self.assertTrue(set(seen) <= pieces)
        for i in range(th.RECENT, len(seen)):
            self.assertNotIn(seen[i], seen[i - th.RECENT + 1:i])         # pas deux fois le même en une semaine
        show = th.spectacle()
        self.assertTrue(show["revision"])
        self.assertTrue(show["titre"].startswith("Révision : "))
        self.assertNotIn("{m}", show["annonce"] + show["apres"])
        self.assertEqual(th.view()["lecons"], len(th.PROGRAMME) + 30)

    def test_une_lecon_forcee_ne_regarde_pas_l_heure(self):
        th.nuit(T0)
        self.assertEqual(th.nuit(T0 + 60, force=True)["n"], 2)

    def test_un_essai_le_soir_n_empeche_pas_la_lecon_de_la_nuit(self):
        self.assertEqual(th.nuit(T0, force=True)["id"], "note")          # essai à 18 h 40
        night = th.nuit(T0 + 14 * H)                                     # retour de Hedi le lendemain matin
        self.assertEqual((night["n"], night["id"]), (2, "sirene"))
        self.assertIsNone(th.nuit(T0 + 20 * H))                          # mais une seule vraie leçon par nuit

    def test_le_fichier_abime_ne_casse_rien(self):
        th.FILE.write_text("{pas du json", encoding="utf-8")
        self.assertIsNone(th.spectacle())
        self.assertEqual(th.nuit(T0)["n"], 1)
        th.FILE.write_text(json.dumps({"lecons": [{"n": 1, "id": "inconnue", "at": T0}, "x"]}), encoding="utf-8")
        self.assertEqual(th.view(T0)["lecons"], 0)                       # une leçon retirée du programme est ignorée


class Spectacle(Base):
    def test_il_attend_d_etre_montre_puis_plus(self):
        th.nuit(T0)
        self.assertTrue(th.attend(T0 + 5))
        self.assertTrue(th.nouveau(T0 + 5))
        th.demande(T0 + 10)                                              # demandé à la page : pas de relance tout de suite
        self.assertFalse(th.attend(T0 + 60))
        self.assertTrue(th.nouveau(T0 + 60))                             # mais toujours pas joué
        self.assertTrue(th.attend(T0 + 10 + th.RELANCE))                 # la page ne l'a pas joué : on redemande
        self.assertTrue(th.joue(1))
        self.assertFalse(th.attend(T0 + 2 * H))
        self.assertFalse(th.nouveau(T0 + 2 * H))
        self.assertTrue(th.spectacle()["vu"])                            # il peut toujours le rejouer dans la chambre

    def test_trop_tard_le_soir_il_ne_derange_plus(self):
        th.nuit(T0)
        self.assertTrue(th.attend(T0 + th.FENETRE - 60))
        self.assertFalse(th.attend(T0 + th.FENETRE + 60))

    def test_une_nouvelle_nuit_remplace_le_spectacle_pas_joue(self):
        th.nuit(T0)
        th.demande(T0 + 10)
        th.nuit(T0 + 24 * H)
        self.assertTrue(th.attend(T0 + 24 * H + 5))                      # la relance repart de zéro
        self.assertEqual(th.spectacle()["n"], 2)
        self.assertTrue(th.joue(2))
        self.assertFalse(th.joue(3))                                     # une leçon qui n'existe pas
        self.assertFalse(th.joue(True))

    def test_ce_que_la_page_recoit(self):
        th.nuit(T0)
        show = th.spectacle()
        self.assertEqual((show["n"], show["id"], show["titre"], show["vu"]), (1, "note", "Trouver une note", False))
        self.assertEqual(show["niveau"], th.niveau(1))
        self.assertEqual(show["notes"][-1], [69, 5.0])                   # il finit sur le la
        self.assertNotIn("prof", show)
        json.dumps(th.view(T0))                                          # tout part en JSON
        view = th.view(T0)
        self.assertEqual(view["cahier"][0]["titre"], "Trouver une note")
        self.assertIn("quarante minutes", view["cahier"][0]["prof"])
        self.assertTrue(view["nouveau"])

    def test_haut_decale_les_notes(self):
        self.nights(7)                                                   # jusqu'à « Au clair de la lune », jouée une quinte plus haut
        self.assertEqual(th.spectacle()["notes"][0], [67, 1.0])

    def test_son_cerveau_sait_ou_il_en_est(self):
        self.nights(3)
        line = th.for_prompt()
        self.assertIn("Leçons prises : 3", line)
        self.assertIn("Deux notes", line)
        self.assertIn(th.PROF, line)
        self.assertEqual(th.prochain_titre(), "La gamme de do")


class AvecLaVieDePhospho(unittest.TestCase):
    """Le fichier suit phospho_vie.json, et la leçon se prend quand Hedi revient d'une longue absence."""

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(vie, JOURNAL=self.tmp / "journal.jsonl", STATE=self.tmp / "vie.json"))

    def test_le_fichier_est_range_a_cote_de_la_vie(self):
        self.assertEqual(th._file(), self.tmp / th.NAME)

    def test_une_lecon_a_chaque_retour_d_une_longue_absence(self):
        self.assertFalse(vie.observe(T0, 5))                             # Hedi est là : pas de leçon
        self.assertIsNone(th.spectacle())
        self.assertFalse(vie.observe(T0 + 2 * H, 5))                     # une pause de 2 h non plus
        self.assertIsNone(th.spectacle())
        back = T0 + 2 * H + vie.ABSENCE + H
        self.assertTrue(vie.observe(back, 5))                            # il revient après la nuit
        self.assertEqual(th.spectacle()["id"], "note")
        self.assertTrue(th.attend(back + 30))
        self.assertTrue((self.tmp / th.NAME).is_file())
        self.assertFalse(vie.observe(back + 60, 5))
        self.assertEqual(th.view(back + 60)["lecons"], 1)

    def test_la_lecon_de_la_nuit_est_dans_les_faits_du_journal(self):
        facts = vie.facts(T0 - 10 * H, T0, rows=[])
        key = next(k for k in facts if k.startswith("ta leçon de thérémine"))
        self.assertEqual(facts[key], "Trouver une note")
        self.assertEqual(vie.for_prompt(), "")
        th.nuit(T0)
        self.assertIn("Tu apprends le thérémine", vie.for_prompt())      # même sans page de journal
        self.assertEqual(vie.view()["theremine"]["lecons"], 1)           # et la chambre le reçoit avec sa vie


if __name__ == "__main__":
    unittest.main()
