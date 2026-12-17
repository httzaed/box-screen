"""Le carnet de Phospho (phospho_carnet.py) : ce qu'il retient, ce qu'il refuse de retenir, ce qu'il oublie."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_carnet as carnet
import phospho_conversation as conversation

T = 1_797_000_000.0
JOUR = 86400


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(carnet, "FILE", tmp / "carnet.json"))
        self.enterContext(patch.object(conversation, "FILE", tmp / "conversation.jsonl"))
        self.actif = self.enterContext(patch.object(carnet, "actif", return_value=True))
        self.invite = self.enterContext(patch.object(carnet, "_invite", return_value=False))
        carnet.remise_a_zero()

    def textes(self):
        return [x["texte"] for x in carnet.charger(T)["notes"]]

    def dire(self, phrase, at, voie="local", **plus):
        conversation.add(phrase, "D'accord, Hedi.", voie, now=at, **plus)

    def cerveau(self, *notes):
        return Mock(return_value=json.dumps({"notes": [dict(zip(("note", "mots", "genre"), n)) for n in notes]}))


class Voix(Base):
    def test_retiens(self):
        for phrase, garde in (("Retiens que je déteste le jazz.", "je déteste le jazz"),
                              ("Phospho, note que mon frère arrive samedi", "mon frère arrive samedi"),
                              ("Souviens-toi qu'on joue à Valorant le jeudi", "on joue à Valorant le jeudi"),
                              ("Retiens ça : le code couleur c'est vert", "le code couleur c'est vert")):
            self.assertIn("noté", carnet.entendu(phrase, T))
            self.assertIn(garde, self.textes())

    def test_le_reste_passe(self):
        for phrase in ("Mets du Theodora", "Note ma partie", "Rappelle-moi dans 20 minutes de sortir le linge",
                       "Retiens-moi", "Oublie Théo", "Tu sais quoi ?", "Oublie ça"):
            self.assertIsNone(carnet.entendu(phrase, T), phrase)

    def test_deja_su_pas_en_double(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        carnet.entendu("Retiens que je déteste vraiment le jazz", T + 5)
        carnet.entendu("Retiens que je déteste le jazz", T + 9)
        self.assertEqual(len(self.textes()), 2)

    def test_dis_moi_ce_que_tu_sais_puis_oublie_ca(self):
        self.assertIn("Pas grand-chose", carnet.entendu("Tu sais quoi sur moi ?", T))
        carnet.entendu("Retiens que je déteste le jazz", T)
        carnet.entendu("Retiens que je monte un film", T + 1)
        dit = carnet.entendu("Qu'est-ce que tu sais sur moi ?", T + 2)
        self.assertIn("2 notes", dit)
        self.assertIn("2 notes", carnet.entendu("C'est quoi sur moi ?", T + 3))       # entendu le 17 décembre à 1 h 12
        self.assertIn("je déteste le jazz", dit)
        self.assertIn("je monte un film", carnet.entendu("Phospho, oublie ça", T + 10))
        self.assertEqual(self.textes(), ["je déteste le jazz"])
        self.assertIsNone(carnet.entendu("Oublie ça", T + 11))              # une seule fois

    def test_oublie_sur_un_sujet(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        carnet.entendu("Retiens que je monte un film", T)
        self.assertIn("rien là-dessus", carnet.entendu("Oublie ce que je t'ai dit sur la piscine", T))
        self.assertIn("jazz", carnet.entendu("Oublie ce que je t'ai dit sur le jazz", T))
        self.assertEqual(self.textes(), ["je monte un film"])

    def test_oublie_tout_demande_de_confirmer(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        self.assertIn("Redis", carnet.entendu("Oublie tout ce que tu sais sur moi", T))
        self.assertEqual(len(self.textes()), 1)
        self.assertIn("Redis", carnet.entendu("Oublie tout", T + 90))       # trop tard : il redemande
        self.assertIn("vide", carnet.entendu("Oublie tout", T + 95))
        self.assertEqual(self.textes(), [])

    def test_devant_un_invite_le_carnet_reste_ferme(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        self.invite.return_value = True
        for phrase in ("Tu sais quoi sur moi ?", "Retiens que Hedi est nul", "Oublie tout"):
            self.assertIn("seul", carnet.entendu(phrase, T))
        self.assertEqual(self.textes(), ["je déteste le jazz"])

    def test_coupe_dans_les_reglages(self):
        self.actif.return_value = False
        self.assertIsNone(carnet.entendu("Retiens que je déteste le jazz", T))
        self.assertEqual(carnet.for_prompt("jazz", claude=False, now=T), "")


class Prompt(Base):
    def test_une_note_intime_ne_part_pas_chez_claude(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        carnet.entendu("Retiens que je vois mon médecin mardi", T)
        self.assertIn("médecin", carnet.for_prompt("Salut", claude=False, now=T + 60))
        claude = carnet.for_prompt("Salut", claude=True, now=T + 60)
        self.assertNotIn("médecin", claude)
        self.assertIn("jazz", claude)

    def test_les_notes_du_sujet_d_abord_et_pas_plus_de_douze(self):
        carnet.entendu("Retiens que je déteste le jazz", T)
        for i in range(20):
            carnet.entendu(f"Retiens que objet{i} est rangé placard{i}", T + i + 1)
        lignes = carnet.for_prompt("Tu connais le jazz ?", claude=True, now=T + 60).splitlines()
        self.assertEqual(len(lignes), carnet.PROMPT_MAX)
        self.assertIn("jazz", lignes[0])


class Apprendre(Base):
    BON = ("Hedi monte un film sur Bolloré.", "je monte un film sur Bolloré", "projet")

    def setUp(self):
        super().setUp()
        self.assertIsNone(carnet.apprendre(T, self.cerveau()))              # premier lancement : le point de départ

    def test_apprend_au_calme_une_seule_fois(self):
        self.dire("En ce moment je monte un film sur Bolloré", T + 10)
        cerveau = self.cerveau(self.BON)
        self.assertIsNone(carnet.apprendre(T + 60, cerveau))                # la conversation n'est pas finie
        cerveau.assert_not_called()
        self.assertEqual(carnet.apprendre(T + 700, cerveau), ["Hedi monte un film sur Bolloré."])
        self.assertIsNone(carnet.apprendre(T + 1400, cerveau))
        self.assertEqual(cerveau.call_count, 1)

    def test_les_vieilles_conversations_ne_sont_pas_relues(self):
        self.dire("Je monte un film sur Bolloré", T - 500)
        self.assertIsNone(carnet.apprendre(T + 700, self.cerveau(self.BON)))

    def test_notes_refusees(self):
        self.dire("En ce moment je monte un film sur Bolloré", T + 10)
        self.dire("Est-ce que tu aimes bien le jazz ?", T + 11)
        self.dire("Je dois prendre mes médicaments ce soir", T + 12)
        mauvaises = [("Hedi aime le cinéma.", "j'adore le cinéma italien", "gout"),                # mots inventés
                     ("Hedi monte un film sur Vincent Musk.", "je monte un film sur Bolloré", "projet"),  # nom ajouté
                     ("Hedi monte 3 films.", "je monte un film sur Bolloré", "projet"),            # chiffre ajouté
                     ("Hedi aime le jazz.", "tu aimes bien le jazz", "gout"),                      # une question
                     ("Hedi prend un traitement.", "je dois prendre mes médicaments", "vie")]      # intime
        for mauvaise in mauvaises:
            with self.subTest(mauvaise=mauvaise[0]):
                data = carnet.charger(T)
                data.update(lu=T, notes=[])
                carnet._ecrire(data)
                self.assertEqual(carnet.apprendre(T + 700, self.cerveau(mauvaise)), [])

    def test_rien_appris_d_un_invite_ni_apres_un_prenom(self):
        self.dire("En ce moment je monte un film sur Bolloré", T + 10, invite=True)
        cerveau = self.cerveau(self.BON)
        self.assertEqual(carnet.apprendre(T + 700, cerveau), [])
        self.dire("Je m'appelle Casse", T + 1000, "commande")
        self.dire("En ce moment je monte un film sur Bolloré", T + 1010)
        self.assertEqual(carnet.apprendre(T + 2000, cerveau), [])
        cerveau.assert_not_called()

    def test_cerveau_en_panne_il_reessaie_plus_tard(self):
        self.dire("En ce moment je monte un film sur Bolloré", T + 10)
        self.assertIsNone(carnet.apprendre(T + 700, Mock(return_value=None)))
        bon = self.cerveau(self.BON)
        self.assertIsNone(carnet.apprendre(T + 800, bon))
        self.assertEqual(len(carnet.apprendre(T + 700 + carnet.ESSAI, bon)), 1)

    def test_fichier_abime_mis_de_cote(self):
        carnet.FILE.write_text("{pas du json", encoding="utf-8")
        self.assertEqual(carnet.charger(T)["notes"], [])
        self.assertEqual(len(list(carnet.FILE.parent.glob("phospho_carnet.abime-*.json"))), 1)


class Projet(Base):
    def note(self, t, mots="je monte un film sur Bolloré"):
        data = carnet.charger(T)
        carnet._ajouter(data, "Hedi : " + mots, mots, "projet", "appris", t)
        carnet._ecrire(data)

    def test_demande_des_nouvelles_une_fois(self):
        self.note(T)
        self.assertFalse(carnet.a_demander(T + JOUR))
        self.assertTrue(carnet.a_demander(T + 3 * JOUR))
        self.assertIn("je monte un film sur Bolloré", carnet.demander(T + 3 * JOUR))
        self.assertIn("Tu viens de lui demander", carnet.for_prompt("Presque fini", claude=True, now=T + 3 * JOUR + 60))
        self.assertFalse(carnet.a_demander(T + 9 * JOUR))
        self.assertIn("Oublié", carnet.entendu("oublie ça", T + 3 * JOUR + 60))

    def test_deux_jours_entre_deux_questions(self):
        self.note(T)
        self.note(T, "je repeins la cuisine en bleu")
        self.assertIsNotNone(carnet.demander(T + 3 * JOUR))
        self.assertFalse(carnet.a_demander(T + 4 * JOUR))
        self.assertTrue(carnet.a_demander(T + 5 * JOUR + 1))


if __name__ == "__main__":
    unittest.main()
