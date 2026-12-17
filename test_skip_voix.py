"""python3 -m unittest test_skip_voix"""
import json
from pathlib import Path
import random
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

import phospho_voice as voice
import skip_voix as s

LOCAL_CHARGE = s._local_charge


def entree(textes, **cale):
    lignes = [[10.0 * k, t] for k, t in enumerate(textes, 1)]
    mots = {str(i): [[0, 2, 10.0 * (i + 1), 10.0 * (i + 1) + 1], [3, 6, 10.0 * (i + 1) + 1, 10.0 * (i + 1) + 2]]
            for i in range(len(textes))}
    return {"artist": "A", "title": "T", "synced": lignes,
            "karaoke_aligned": {"source": "abcdefghijk", "duration": 200.0, "score": 0.95,
                                "recalage": {"a": 1.0, "b": 0.5}, "lines": mots, **cale}}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.envoye = []
        for p in (patch.object(s, "DIR", d), patch.object(s, "INDEX", d / "index.json"),
                  patch.dict(s._relais, {"envoyer": lambda t, x: self.envoye.append((t, x)), "pages": lambda: True}),
                  patch.dict(s._parle, {"n": 0, "jusqua": 0.0}), patch.dict(voice.skip_parle, {"jusqua": 0.0}),
                  patch.dict(s._presse, {"oui": False}), patch.dict(s._reagi, {"t": float("-inf")}),
                  patch.dict(s._dernier, {"t": float("-inf"), "texte": ""}), patch("phospho_conversation.recent", return_value=[]),
                  patch.dict(s._carte, {"libre": True, "fil": None, "attendre": 0.0}), patch.dict(s._status, {"etat": "en attente"}),
                  patch.object(s, "_local_charge", lambda: False), patch.object(s, "_active", None), patch.object(s, "_en_partie", lambda: False),
                  patch.object(s, "_repos", lambda: 9999)):
            p.start()
            self.addCleanup(p.stop)

    def remplir(self, n=40):
        s.ecrire_index({"morceaux": {"abcdefghijk": {"sig": "x", "artist": "A", "title": "T", "phrases": {
            str(i): {"texte": f"phrase numéro {i}", "duree": 2.0} for i in range(n)}}},
            "echecs": {}, "notes": {}, "recentes": []})


class Vocabulaire(Base):
    def test_heures_ramenees_dans_l_audio(self):
        m = s.phrases_du_morceau(entree(["on recommence tout"]))
        self.assertEqual((m["phrases"][0]["t0"], m["phrases"][0]["t1"]), (9.5, 11.5))

    def test_lignes_ecartees(self):
        m = s.phrases_du_morceau(entree(["on y va", "on y va", "(oh oh)", "la la la", "my suicide note", "reste encore là"]))
        self.assertEqual([p["texte"] for p in m["phrases"]], ["on y va", "reste encore là"])

    def test_morceau_mal_cale(self):
        self.assertIsNone(s.phrases_du_morceau(entree(["on y va"], recalage=None)))
        self.assertIsNone(s.phrases_du_morceau(entree(["on y va"], score=0.5)))
        self.assertIsNone(s.phrases_du_morceau(entree(["on y va"], source="../../secret")))

    def travail(self):
        m = {**s.phrases_du_morceau(entree(["on y va", "reste encore là"])), "artist": "A", "title": "T"}
        with patch.object(s, "_voulus", lambda: [m]):
            return m, s.job()

    def test_travail_puis_resultat(self):
        m, j = self.travail()
        self.assertEqual((j["kind"], j["video_id"], len(j["phrases"])), ("skip", "abcdefghijk", 2))
        self.assertTrue(s.heartbeat(j["id"]))
        (s.DIR / "abcdefghijk").mkdir()
        (s.DIR / "abcdefghijk" / "0.ogg").write_bytes(b"OggS")
        self.assertTrue(s.finish({"id": j["id"], "phrases": {"0": 2.2, "1": 2.1}}))   # 1.ogg manque
        self.assertEqual(list(s.vocabulaire(s.lire_index())), ["abcdefghijk-0"])
        self.assertEqual(s.a_faire([m], s.lire_index()), [])
        self.assertTrue(s.chemin("abcdefghijk-0"))
        self.assertIsNone(s.chemin("../../../etc-1"))

    def test_echec_attend_une_semaine(self):
        m, j = self.travail()
        s.finish({"id": j["id"], "error": "vidéo retirée"})
        self.assertEqual(s.a_faire([m], s.lire_index()), [])
        self.assertEqual(len(s.a_faire([m], s.lire_index(), time.time() + 8 * 86400)), 1)

    def test_attend_que_le_pc_soit_au_repos(self):
        with patch.object(s, "_repos", lambda: 10):
            self.assertIsNone(self.travail()[1])
            s._presse["oui"] = True
            self.assertIsNotNone(self.travail()[1])

    def test_le_cerveau_local_sort_de_la_carte_avant(self):
        s._carte["libre"] = False
        with patch("phospho_llm.liberer_local") as sortir:
            self.assertIsNone(self.travail()[1])
            s._carte["fil"].join(5)
            self.assertIsNotNone(self.travail()[1])
            sortir.assert_called_once()
            self.assertFalse(s._carte["libre"])             # à refaire pour le morceau suivant

    def test_phospho_passe_avant(self):
        j = self.travail()[1]
        with patch.object(s, "_local_charge", lambda: True):
            self.assertFalse(s.heartbeat(j["id"]))
        self.assertIsNone(self.travail()[1])                # il attend un peu avant de reprendre

    def test_des_que_hedi_parle_l_atelier_lache(self):
        with patch.dict("phospho_llm._state", {"local_loaded": False}), patch.object(voice, "ticket", "x"):
            self.assertTrue(LOCAL_CHARGE())

    def test_un_morceau_qui_traine_est_lache(self):
        m, j = self.travail()
        s._active["debut"] -= s.DUREE_MAX + 1
        self.assertFalse(s.heartbeat(j["id"]))
        self.assertEqual(s.a_faire([m], s.lire_index()), [])
        self.assertEqual(len(s.a_faire([m], s.lire_index(), time.time() + 3700)), 1)

    def test_le_tri_attend_que_tout_soit_coupe(self):
        self.assertFalse(s._coupe_en_cours())
        self.travail()
        self.assertTrue(s._coupe_en_cours())
        s._active = None
        s._presse["oui"] = True
        self.assertTrue(s._coupe_en_cours())
        s._status["etat"] = "tout est prêt"
        self.assertFalse(s._coupe_en_cours())


class Tri(Base):
    def test_notes_par_lots(self):
        self.remplir(20)
        appels = []
        def ecrire(system, user, schema, **plus):
            n = len(user.splitlines())
            appels.append(n)
            return json.dumps({"notes": [7] * n})
        with patch.object(s, "_ecrire", ecrire):
            while s.trier_un_lot():
                pass
        self.assertEqual(appels, [15, 5])
        self.assertEqual(len(s.lire_index()["notes"]), 20)

    def test_local_absent_ou_illisible(self):
        self.assertIsNone(s.noter(["a"], lambda *a, **k: None))
        self.assertEqual(s.noter(["a", "b"], lambda *a, **k: '{"notes": [1]}'), [5, 5])


class Choix(Base):
    def test_jamais_les_recentes_ni_les_mauvaises(self):
        self.remplir(40)
        index = s.lire_index()
        index["recentes"] = ["abcdefghijk-0"]
        index["notes"] = {"abcdefghijk-1": 1}
        cles = [k for k, _ in s.proposees(index, random.Random(1))]
        self.assertEqual(len(cles), 38)
        index['notes'] = {f'abcdefghijk-{i}': 9 if i < 20 else 5 for i in range(40)}
        with patch.object(s, 'PROPOSEES', 10):
            tirees = [k for g in range(60) for k, _ in s.proposees(index, random.Random(g))]
        self.assertGreater(sum(index['notes'][k] == 9 for k in tirees), len(tirees) * .6)     # les mieux notées plus souvent

    def test_choix_du_local(self):
        c = [("a-1", {"texte": "oui"}), ("a-2", {"texte": "jamais de la vie"})]
        cle, t = s.choisir("x", c, lambda *a, **k: '{"n": 2, "sujet": "skip", "traduction": "Il dit que c\'est mort."}')
        self.assertEqual((cle, t), ("a-2", "Il dit que c'est mort."))
        for brut in (None, "nul", '{"n": 9, "sujet": "skip", "traduction": "x"}'):
            cle, t = s.choisir("x", c, lambda *a, _b=brut, **k: _b)
            self.assertIn(cle, ("a-1", "a-2"))
            self.assertIsNone(t)

    def test_deux_tours(self):
        c = [(f"a-{i}", {"texte": f"phrase {'abcdefghijklmnopqrst'[i]}"}) for i in range(20)]
        vus = []
        def ecrire(system, user, schema, **plus):
            vus.append(user)
            return '{"numeros": [12, 3, 3, 99, 5, 7]}' if "numeros" in schema["properties"] else \
                '{"n": 1, "sujet": "phospho", "traduction": "Il dit que je suis rare."}'
        self.assertEqual(s.choisir("la question", c, ecrire), ("a-11", "Il dit que je suis rare."))
        self.assertEqual(len(vus), 2)
        self.assertIn("1. phrase l\n2. phrase c\n3. phrase e\n4. phrase g\n\nla question", vus[1])     # ni double, ni numéro inventé

    def test_traduction_refusee_un_second_essai_sur_la_meme_phrase(self):
        c = [("a-1", {"texte": "jamais de la vie"}), ("a-2", {"texte": "oui"})]
        reponses = iter(['{"n": 1, "sujet": "skip", "traduction": "Jamais de la vie"}', '{"n": 1, "sujet": "skip", "traduction": "Il dit non."}'])
        vus = []
        with patch("builtins.print"):
            r = s.choisir("x", c, lambda a, user, *r, **k: vus.append(user) or next(reponses))
        self.assertEqual(r, ("a-1", "Il dit non."))
        self.assertIn("recopie les paroles", vus[1])
        self.assertNotIn("oui", vus[1].splitlines()[0] + vus[1].splitlines()[1])

    def test_apres_un_match_il_relit_tout(self):
        c = [(f"a-{i}", {"texte": f"phrase {i}"}) for i in range(500)]
        tours = []
        def ecrire(system, user, schema, **plus):
            if "numeros" in schema["properties"]:
                tours.append(user)
                return '{"numeros": [1]}'
            return '{"n": 3, "sujet": "hedi", "traduction": "Il dit bravo."}'
        self.assertEqual(s.choisir("x", c, ecrire)[0], "a-480")
        self.assertEqual(len(tours), 3)

    def test_ni_recopie_ni_exemple_ni_phrase_coupee(self):
        paroles = "Je les range vite, mais bravo pour la fête"
        self.assertEqual(s._relire("Il dit qu'il me range vite, mais bravo pour la fête", paroles)[1], "elle recopie les paroles")
        self.assertEqual(s._relire("Il dit que t'es un peu collant.", paroles)[1], "")
        self.assertIn("exemple", s._relire("Il dit que je suis unique.")[1])
        for t in ("when he tries to get with my friend, and", "je le fais pour", "si tu viens,"):
            self.assertTrue(s.PAS_FINIE.search(t), t)
        for t in ("you never know", "on recommence tout", "c'est moi le patron"):
            self.assertFalse(s.PAS_FINIE.search(t), t)

    def test_le_fil_de_la_conversation(self):
        avant = [{"at": 1000.0, "hedi": "C'est bien la pluie ?", "phospho": "J'adore.", "voie": "local"}]
        with patch("phospho_conversation.recent", return_value=avant), patch.dict(s._dernier, {"t": float("-inf")}):
            self.assertIn("C'est bien la pluie ?", s._avant(1060))
            self.assertEqual(s._avant(1000 + s.FIL + 1), "")

    def test_traduction_relue(self):
        self.assertIsNone(s.propre("Il dit : jamais de la vie !", "Jamais de la vie"))
        self.assertIsNone(s.propre("Il dit que t'as fait 12 kills"))
        self.assertIsNone(s.propre("Il te traite de connard"))
        self.assertIsNone(s.propre("x" * 200))
        self.assertEqual(s.propre("« Il dit que ça ira. »"), "Il dit que ça ira.")


class Parole(Base):
    def test_a_qui_on_parle(self):
        for t in ("Skip, j'ai encore perdu.", "Phospho, Skype, t'en penses quoi ?", "Demande à Skip s'il aime ça",
                  "Bonne nuit Skip", "Skip !", "Skip ça va ?", "Skippy il en pense quoi ?"):
            self.assertIsNotNone(s.pour_skip(t), t)
        self.assertEqual(s.pour_skip("Skip Tapper de quoi ?"), "Skip t'as peur de quoi ?")
        for t in ("Skip cette chanson", "Skip ça", "C'est qui Skip ?", "Tu penses quoi de Skip ?", "Mets du Drake"):
            self.assertIsNone(s.pour_skip(t), t)

    def test_il_repond_puis_phospho_traduit(self):
        self.remplir()
        with patch.object(s, "_ecrire", lambda sy, u, sc, **k: '{"numeros": [1, 2, 3]}' if "numeros" in sc["properties"]
                          else '{"n": 1, "sujet": "hedi", "traduction": "Il dit que ça ira."}'), \
             patch.object(s.threading, "Timer") as timer, patch("phospho_memory.speak") as bulle, \
             patch.object(voice, "announce") as voix:
            self.assertEqual(s.entendu("Skip, j'ai perdu"), "")
            self.assertEqual(self.envoye[0][0], "skip_dit")
            self.assertTrue(voice.occupe())                  # la musique baisse
            delai, suite, args = timer.call_args[0]
            self.assertAlmostEqual(delai, 2.7)
            suite(*args)
            voix.assert_called_once_with("Il dit que ça ira.")
            self.assertEqual(bulle.call_args[1]["label"], "Skip")

    def test_un_clic_le_coupe_et_phospho_ne_traduit_pas(self):
        self.remplir()
        with patch.object(s, "_ecrire", lambda *a, **k: None), patch.object(s.threading, "Timer") as timer, \
             patch.object(voice, "announce") as voix:
            s.entendu("Skip, j'ai perdu")
            self.assertEqual(voice.couper(), "annonce")
            self.assertEqual(self.envoye[-1][0], "skip_tais")
            self.assertFalse(voice.occupe())
            suite, args = timer.call_args[0][1:]
            suite(*args)
            voix.assert_not_called()

    def test_arrete_pendant_qu_il_choisit(self):
        self.remplir()
        def ecrire(*a, **k):
            voice.ticket = "autre"
        with patch.object(voice, "ticket", "demande"), patch.object(s, "_ecrire", ecrire):
            self.assertEqual(s.entendu("Skip, j'ai perdu"), "")
        self.assertEqual(self.envoye, [])

    def test_pas_encore_de_voix_ou_dashboard_ferme(self):
        self.assertIn(s.entendu("Skip, ça va ?"), s._config()["pas_de_voix"])
        s._relais["pages"] = lambda: False
        self.assertIn(s.entendu("Skip, ça va ?"), s._config()["ferme"])

    def test_answer_se_tait(self):
        with patch.object(s, "entendu", return_value=""), patch.object(voice, "_in_game", return_value=False):
            self.assertIsNone(voice.answer("Skip, j'ai perdu", lambda: {}))
            self.assertEqual(voice.route["last"], "skip")


class Reaction(Base):
    def test_une_fois_sur_deux_et_pas_trop_souvent(self):
        with patch.object(s.threading, "Thread") as fil:
            self.assertFalse(s.reagir("x", types.SimpleNamespace(random=lambda: 0.9)))
            self.assertTrue(s.reagir("x", types.SimpleNamespace(random=lambda: 0.1)))
            self.assertFalse(s.reagir("x", types.SimpleNamespace(random=lambda: 0.1)))
        self.assertEqual(fil.call_count, 1)

    def test_attend_que_phospho_ait_fini(self):
        libre = iter([False, False, True])
        with patch.object(s, "_libre", lambda: next(libre)), patch.object(s, "repondre") as r:
            s._reagir("x", pas=0)
        r.assert_called_once_with("x", combien=3 * s.PROPOSEES)


if __name__ == "__main__":
    unittest.main()
