"""Questions de base de Phospho (phospho_reponses.toml + phospho_reponses.py)."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_reponses as rep


def ask(text, music=None):
    """La réponse texte (balises comprises) à une question, comme Phospho la dirait."""
    found = rep.match(text)
    assert found, f"pas reconnu : {text}"
    return rep.respond(found, text, lambda: music or {})


class Fichier(unittest.TestCase):
    def test_le_vrai_fichier_n_a_aucun_probleme(self):
        self.assertEqual(rep.check(), [])

    def test_reconnaissance(self):
        cases = {
            "C’est quoi ce son ?": "morceau", "Qui chante ?": "morceau", "C'est quoi cette musique ?": "morceau",
            "Quel son j'ai le plus écouté ?": "son_semaine", "Mon son le plus écouté ce mois-ci": "son_mois",
            "Quel artiste j'ai le plus écouté ce mois-ci ?": "artiste_mois",
            "Combien de fois j'ai écouté ce son ?": "morceau_ecoutes", "Il a dit quoi ?": "paroles_ligne",
            "Traduis les paroles": "traduction_on", "Enlève la traduction des paroles": "traduction_off",
            "Mets les paroles": "paroles_on", "Enlève les paroles": "paroles_off",
            "Suivant": "suivant", "Passe": "suivant", "Pause": "pause", "Remets la musique": "lecture",
            "Monte le son": "volume_plus", "Plus fort": "volume_plus",
            "Minuteur cinq minutes": "minuteur", "Il reste combien ?": "minuteur_reste",
            "Stop le minuteur": "minuteur_annuler",
            "Combien de RR ?": "rr", "son rang": "rang", "Il me manque combien pour monter ?": "rr_manquants",
            "Ma note du jour en compét": "note_jour_comp", "Mon dernier match classé": "dernier_match_comp",
            "Mon bilan du jour": "bilan_jour", "Quelle est ma meilleure map ?": "meilleure_map",
            "Mon meilleur agent": "meilleur_agent", "Qu'est-ce qui rame ?": "qui_rame", "La RAM ?": "ram",
            "Cache-toi !": "cache_toi", "Garche-toi.": "cache_toi", "Phospho, reviens !": "reviens",
            "Reviens en arrière": "precedent", "Ça va ?": "ca_va", "Tu sais faire quoi ?": "aide",
            "Que l’heure est-il ?": "heure", "On est quel jour ?": "date",
        }
        for text, name in cases.items():
            with self.subTest(text=text):
                self.assertEqual((rep.match(text) or {}).get("nom"), name)

    def test_phrases_qui_partent_chez_ollama(self):
        for text in ("Qu'est-ce qui se passe ?", "Parle plus fort", "C'est orange", "Je suis heureux",
                     "Faut souvent qu'elle arrive-t-il.", "Ne te cache pas", "Qu'est-ce que tu écoutes ?"):
            with self.subTest(text=text):
                self.assertIsNone(rep.match(text))


class Rechargement(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.folder / "reponses.toml"
        self.enterContext(patch.object(rep, "FILE", self.file))
        self.enterContext(patch.object(rep, "_state", {"config": None, "mtime": None, "error": ""}))

    def write(self, text, bump):
        self.file.write_text(text, encoding="utf-8")
        t = time.time() + bump
        import os
        os.utime(self.file, (t, t))

    def test_modification_prise_sans_relancer_et_erreur_sans_casse(self):
        self.write('[[question]]\nnom = "salut"\ndit = ["salut"]\nreponse = ["Yo."]\n', 0)
        self.assertEqual(ask("Salut !"), "Yo.")
        self.write('[[question]]\nnom = "salut"\ndit = ["salut"]\nreponse = ["Bien le bonjour."]\n', 5)
        self.assertEqual(ask("Salut !"), "Bien le bonjour.")
        self.write('[[question]]\nnom = "salut"\ndit = ["salut"\n', 10)                   # fichier cassé
        self.assertEqual(ask("Salut !"), "Bien le bonjour.")                               # l'ancien reste
        self.assertIn("reponses.toml", rep._state["error"])
        self.write('[[question]]\nnom = "x"\ndit = ["x"]\nreponse = ["{inconnu}"]\ndonnees = "pc"\n', 15)
        self.assertEqual(ask("Salut !"), "Bien le bonjour.")                               # valeur inconnue : refusé
        self.assertIn("inconnu", rep._state["error"])

    def test_problemes_signales(self):
        self.write('[[question]]\nnom = "a"\ndit = ["meme phrase"]\nreponse = ["A."]\n'
                   '[[question]]\nnom = "b"\ndit = ["meme phrase"]\nreponse = ["B."]\naction = "voler"\n', 0)
        problems = rep.load(self.file)[1]
        self.assertTrue(any("déjà" in p for p in problems))
        self.assertTrue(any("voler" in p for p in problems))


class Sources(unittest.TestCase):
    def setUp(self):
        self.valo = Mock(_lock=threading.Lock(), _state={"live": {"state": "MENUS"}})
        self.enterContext(patch.dict(sys.modules, valorant_source=self.valo))

    def test_rr_manquants_et_rang(self):
        self.valo.snapshot.return_value = {"rank": {"tier": "Or 2", "rr": 40, "tier_id": 13}}
        self.valo.tier_info.return_value = ("Or 3", "#fff")
        self.assertEqual(ask("Il me manque combien pour monter ?"), "Il te manque 60 RR pour passer <en>Or 3</en>.")
        self.assertEqual(ask("Mon rang ?"), "Ton rang est <en>Or 2</en>.")
        self.valo.snapshot.return_value = {"rank": None}
        self.assertEqual(ask("Il me manque combien pour monter ?"), "Je ne sais pas combien il te manque.")

    def test_bilan_du_jour(self):
        self.valo.snapshot.return_value = {"today": {"all": {"games": 3, "wins": 2, "losses": 1, "draws": 0},
                                                     "rr": {"delta": 18}}}
        self.assertEqual(ask("Mon bilan du jour"), "Aujourd’hui : 2 victoires et 1 défaite, 18 RR gagnés.")
        self.valo.snapshot.return_value = {"today": {"all": {"games": 1, "wins": 0, "losses": 1}, "rr": None}}
        self.assertEqual(ask("Mon bilan du jour"), "Aujourd’hui : 0 victoire et 1 défaite.")
        self.valo.snapshot.return_value = {"today": {"all": {"games": 0}}}
        self.assertEqual(ask("Mon bilan du jour"), "Pas encore de partie aujourd’hui.")

    def test_meilleure_map_et_agent(self):
        self.valo._state["stats"] = {"season_all": {
            "best_maps": [{"name": "Ascent", "winrate": 64, "games": 11}],
            "worst_maps": [{"name": "Abyss", "winrate": 30, "games": 10}],
            "best_agents": [{"name": "Reyna", "winrate": 58, "games": 24}]}}
        self.assertEqual(ask("Ma meilleure map ?"),
                         "Ta meilleure map cette saison, c’est <en>Ascent</en> : 64 % de victoires sur 11 parties.")
        self.assertEqual(ask("Quelle map je devrais éviter ?"),
                         "Ta pire map cette saison, c’est <en>Abyss</en> : 30 % de victoires sur 10 parties.")
        self.assertEqual(ask("Mon meilleur agent"),
                         "Ton meilleur agent cette saison, c’est <en>Reyna</en> : 58 % de victoires sur 24 parties.")
        self.valo._state["stats"] = None
        self.assertEqual(ask("Ma meilleure map ?"), "Pas encore assez de parties pour le dire.")

    def test_pc(self):
        pc = Mock()
        pc.snapshot.return_value = {"ok": True, "cpu": {"pct": 37.5}, "ram": {"pct": 64.2, "used_gb": 20.4},
                                    "gpu": {"temp": 55.0}, "procs": [{"name": "chrome", "cpu": 13.6}]}
        with patch.dict(sys.modules, pc_health=pc):
            self.assertEqual(ask("Qu'est-ce qui rame ?"), "C’est chrome qui consomme le plus : 14 % du processeur. "
                                                          "Le processeur est à 38 %, la RAM à 64 %.")
            self.assertEqual(ask("La RAM ?"), "La RAM est à 64 %, soit 20,4 Go.")
            self.assertEqual(ask("Température"), "La carte graphique est à 55 degrés.")

    def test_ecoutes_et_semaine(self):
        wrapped = Mock()
        wrapped.load_history.return_value = [{"artist": "Shay", "title": "Jolie Go", "t": 1_793_750_400 + i}
                                             for i in range(5)]
        wrapped.stats.return_value = {"empty": False, "totals": {"minutes": 200, "tracks": 41},
                                      "top_artists": [{"artist": "Shay", "minutes": 95}],
                                      "top_tracks": [{"title": "Commando", "artist": "Shay", "plays": 22}]}
        with patch.dict(sys.modules, wrapped=wrapped):
            music = {"artist": "Shay", "title": "Jolie Go"}
            self.assertRegex(ask("Combien de fois j'ai écouté ce son ?", music),
                             r"^Tu as écouté <titre>Jolie Go</titre> 5 fois, depuis le \d+ \w+\.$")
            self.assertEqual(ask("Mon son le plus écouté", music),
                             "Cette semaine, c’est <titre>Commando</titre> de <titre>Shay</titre>, 22 fois.")
            self.assertEqual(ask("Mon artiste de la semaine"),
                             "Cette semaine, c’est <titre>Shay</titre> : 1 h 35 d’écoute.")
            self.assertEqual(ask("Combien de temps j'ai écouté ?"),
                             "3 h 20 de musique cette semaine, sur 41 sons différents.")

    def test_paroles_en_cours(self):
        self.assertEqual(ask("Il a dit quoi ?", {"current_line": "I'm his, he's mine"}), "<titre>I'm his, he's mine</titre>")
        self.assertEqual(ask("Il a dit quoi ?", {"current_line": ""}), "Je n’ai pas de paroles pour ce son.")


class Actions(unittest.TestCase):
    def test_touches_multimedia(self):
        with patch.object(rep, "press") as press:
            self.assertEqual(ask("Suivant"), "Suivant.")
            press.assert_called_with("suivant", 1)
            ask("Pause", {"playing": True})
            press.assert_called_with("pause")
            press.reset_mock()
            ask("Pause", {"playing": False})                        # déjà en pause : on ne rappuie pas
            press.assert_not_called()
            ask("Monte le son")
            press.assert_called_with("plus", 5)

    def test_touche_impossible(self):
        with patch.object(rep, "press", side_effect=OSError("pas Windows")):
            self.assertEqual(ask("Suivant"), "Ça n’a pas marché, désolé.")

    def test_minuteur(self):
        self.addCleanup(lambda: rep._minuteur_annuler(None))
        said = []
        with patch.multiple(rep, _say_bubble=said.append, _say_box=said.append, _say_voice=said.append):
            self.assertEqual(ask("Minuteur cinq minutes"), "Minuteur de 5 minutes lancé.")
            self.assertRegex(ask("Il reste combien ?"), r"^Il reste (5 minutes|4 minutes \d\d)\.$")
            self.assertEqual(ask("Annule le minuteur"), "Minuteur annulé.")
            self.assertEqual(ask("Annule le minuteur"), "Pas de minuteur en cours.")
            self.assertEqual(ask("Il reste combien ?"), "Pas de minuteur en cours.")
            self.assertEqual(ask("Minuteur"), "Je n’ai pas compris la durée. Dis par exemple « minuteur cinq minutes ».")
            rep._minuteur_fini("5 minutes")
        self.assertEqual(said, ["Ding ! Les 5 minutes sont passées."] * 3)          # bulle, boîtier, voix

    def test_durees(self):
        for text, seconds in (("minuteur cinq minutes", 300), ("minuteur 10", 600), ("rappelle-moi dans 1 h 30", 5400),
                              ("minuteur 2 minutes 30", 150), ("une demi-heure", 1800), ("un quart d'heure", 900),
                              ("une heure et demie", 5400), ("vingt-cinq minutes", 1500), ("minuteur", None),
                              ("minuteur 4 heures", None)):
            with self.subTest(text=text):
                self.assertEqual(rep.parse_duree(text), seconds)


if __name__ == "__main__":
    unittest.main()
