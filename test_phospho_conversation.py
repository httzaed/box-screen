import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_conversation as conv


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(conv, "FILE", self.folder / "conversation.jsonl"))


class Garder(Base):
    def test_un_echange_par_ligne_dans_l_ordre(self):
        self.assertTrue(conv.add("Ça va ?", "Ça va, je compte mes pixels.", "claude", now=1000.0))
        self.assertTrue(conv.add("Et hier ?", "Hier, pareil.", "ollama", now=1060.0))
        lines = conv.FILE.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        first = json.loads(lines[0])
        self.assertEqual((first["hedi"], first["phospho"], first["voie"], first["at"]),
                         ("Ça va ?", "Ça va, je compte mes pixels.", "claude", 1000.0))
        self.assertEqual([e["hedi"] for e in conv.recent()], ["Ça va ?", "Et hier ?"])
        self.assertNotIn(b"\r", conv.FILE.read_bytes())

    def test_question_ou_reponse_vide_pas_gardee(self):
        self.assertFalse(conv.add("", "Bonjour"))
        self.assertFalse(conv.add("Salut", "  "))
        self.assertFalse(conv.FILE.exists())

    def test_dossier_absent_ne_casse_rien(self):
        with patch.object(conv, "FILE", self.folder / "absent" / "conversation.jsonl"):
            self.assertFalse(conv.add("Salut", "Salut !"))
            self.assertEqual(conv.recent(), [])

    def test_lignes_abimees_ignorees(self):
        conv.add("Un", "Deux", now=10.0)
        with open(conv.FILE, "ab") as f:
            f.write(b'{"hedi": "coup\n\x00\x00\x00\n[1, 2]\n{"hedi": "sans heure", "phospho": "x"}\n')
        conv.add("Trois", "Quatre", now=20.0)
        self.assertEqual([e["hedi"] for e in conv.recent()], ["Un", "Trois"])

    def test_seulement_les_derniers(self):
        for i in range(40):
            conv.add(f"question {i}", f"réponse {i}", now=float(i))
        self.assertEqual([e["hedi"] for e in conv.recent()], [f"question {i}" for i in range(25, 40)])
        self.assertEqual([e["hedi"] for e in conv.recent(2)], ["question 38", "question 39"])
        self.assertEqual(conv.recent(0), [])

    def test_gros_fichier_seule_la_fin_est_relue(self):
        with patch.object(conv, "TAIL", 2000):
            for i in range(200):
                conv.add(f"question {i}", "réponse " + "x" * 50, now=float(i))
            self.assertEqual([e["hedi"] for e in conv.recent(5)], [f"question {i}" for i in range(195, 200)])


class Ranger(Base):
    def test_rien_n_est_efface_les_numeros_montent(self):
        with patch.object(conv, "MAX_SIZE", 300):
            for i in range(30):
                conv.add(f"question {i}", "réponse " + "x" * 40, now=float(i))
        numbers = [n for n, _ in conv.versions()]
        self.assertGreaterEqual(len(numbers), 3)
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))       # .1, .2, .3... sans trou ni remplacement
        kept = []
        for _, path in conv.versions():
            kept += [json.loads(line)["hedi"] for line in path.read_text(encoding="utf-8").splitlines()]
        kept += [json.loads(line)["hedi"] for line in conv.FILE.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(kept, [f"question {i}" for i in range(30)])      # tout est là, dans l'ordre

    def test_un_ancien_numero_n_est_jamais_remplace(self):
        old = conv.FILE.with_name(conv.FILE.name + ".7")
        old.write_text("ancien\n", encoding="utf-8")
        (conv.FILE.with_name(conv.FILE.name + ".bak")).write_text("autre\n", encoding="utf-8")
        with patch.object(conv, "MAX_SIZE", 10):
            conv.add("Un", "Deux", now=1.0)
            conv.add("Trois", "Quatre", now=2.0)
        self.assertEqual(old.read_text(encoding="utf-8"), "ancien\n")
        self.assertEqual([n for n, _ in conv.versions()], [7, 8])

    def test_le_fil_continue_juste_apres_un_rangement(self):
        with patch.object(conv, "MAX_SIZE", 400):
            for i in range(8):
                conv.add(f"question {i}", "réponse " + "x" * 40, now=float(i))
            self.assertTrue(conv.versions())
            current = len(conv.FILE.read_text(encoding="utf-8").splitlines())
            self.assertLess(current, 5)
            self.assertEqual([e["hedi"] for e in conv.recent(5)], [f"question {i}" for i in range(3, 8)])


class Quand(unittest.TestCase):
    def test_mots_simples(self):
        now = time.mktime((2026, 12, 5, 15, 0, 0, 0, 0, -1))
        self.assertEqual(conv.quand(now - 20, now), "à l'instant")
        self.assertEqual(conv.quand(now - 12 * 60, now), "il y a 12 min")
        self.assertEqual(conv.quand(now - 3 * 3600, now), "il y a 3 h")
        self.assertEqual(conv.quand(now - 10 * 3600, now), "il y a 10 h")            # ce matin, même jour
        self.assertEqual(conv.quand(now - 20 * 3600, now), "hier")
        self.assertEqual(conv.quand(now - 4 * 86400, now), "il y a 4 jours")
        late = time.mktime((2026, 12, 5, 1, 0, 0, 0, 0, -1))
        self.assertEqual(conv.quand(late - 2 * 3600, late), "il y a 2 h")            # 23 h la veille : pas « hier »


if __name__ == "__main__":
    unittest.main()
