import json
import unittest
from unittest.mock import patch

import essai_cerveau as ec


class TestChoisir(unittest.TestCase):
    def test_garde_les_questions_libres_sans_doublon(self):
        liste = [{"hedi": "mets du Stromae", "phospho": "ok", "voie": "commande"},
                 {"hedi": "tu fais quoi ce soir", "phospho": "rien", "voie": "claude"},
                 {"hedi": "Tu fais quoi ce soir ?", "phospho": "dodo", "voie": "claude"},
                 {"hedi": "salut", "phospho": "yo", "voie": "claude"},
                 {"hedi": "il fait chaud dans mon PC", "phospho": "un peu", "voie": "ollama"}]
        out = ec.choisir(liste, nombre=10)
        self.assertEqual([e["hedi"] for e in out], ["il fait chaud dans mon PC", "Tu fais quoi ce soir ?"])

    def test_nombre_respecte(self):
        liste = [{"hedi": f"question numero {i} ici", "phospho": "r", "voie": "claude"} for i in range(50)]
        self.assertEqual(len(ec.choisir(liste, nombre=20)), 20)
        self.assertEqual(ec.choisir(liste, 20, 1), ec.choisir(liste, 20, 1))


class TestOutils(unittest.TestCase):
    def test_format_ollama(self):
        outils = ec.outils_ollama()
        noms = {o["function"]["name"] for o in outils}
        self.assertTrue({"musique", "matchs", "pc", "jouer", "ouvrir", "volume"} <= noms)
        self.assertTrue(all(o["type"] == "function" and "parameters" in o["function"] for o in outils))

    def test_outils_qui_agissent_simules(self):
        with patch("phospho_outils.run") as run:
            for nom in ("jouer", "ouvrir", "volume"):
                out = json.loads(ec.lancer_outil(nom, {"appli": "Discord"}))
                self.assertIn("essai", out)
            run.assert_not_called()


class TestManche2(unittest.TestCase):
    def test_annonce_sans_outil_redemandee(self):
        self.assertTrue(ec.a_redemander("Mais du Theodora", "Du Theodora, c'est parti !", [], False))
        self.assertTrue(ec.a_redemander("t'en penses quoi", "J'ai lancé Theodora.", [], False))
        self.assertFalse(ec.a_redemander("mets du Theodora", "J'ai lancé Theodora.", ["jouer {}"], False))
        self.assertFalse(ec.a_redemander("c'est qui Marx", "", [], True))
        self.assertFalse(ec.a_redemander("coucou ca va", "Super, et toi ?", [], False))

    def test_meme_outil_une_seule_fois(self):
        appel = {"function": {"name": "jouer", "arguments": {"quoi": "Theodora"}}}
        suite = [{"message": {"content": "", "tool_calls": [appel, appel]}},
                 {"message": {"content": '{"reponse": "Theodora est lancée !", "humeur": "excite", "claude": false}'}}]
        with patch.object(ec, "_chat", side_effect=lambda *a, **k: suite.pop(0)), \
             patch.object(ec, "consigne", return_value="sys"):
            r = ec.repondre("m", "mets du Theodora", local=True)
        self.assertEqual(len(r["outils"]), 1)
        self.assertFalse(r["claude"])

    def test_pour_claude(self):
        suite = [{"message": {"content": '{"reponse": "", "claude": true}'}}]
        with patch.object(ec, "_chat", side_effect=lambda *a, **k: suite.pop(0)), \
             patch.object(ec, "consigne", return_value="sys"):
            r = ec.repondre("m", "c'est qui Marx", local=True)
        self.assertTrue(r["claude"])
        self.assertEqual(r["rejet"], "")


if __name__ == "__main__":
    unittest.main()
