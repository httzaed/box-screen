"""Les missions (phospho_missions.py) et la météo (phospho_meteo.py), sans réseau."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_internet as net
import phospho_llm as llm
import phospho_meteo as meteo
import phospho_missions as m
import phospho_outils as outils
import phospho_reponses as rep

T = time.mktime((2026, 12, 17, 15, 0, 0, 0, 0, -1))      # un jeudi
PLAN = {"sujet": "Basquiat", "privee": False, "questions": ["a ?", "b ?", "c ?", "d ?"]}
ECRIT = {"titre": "Basquiat, le roi", "oral": "Il est mort à 27 ans. Sa cote a explosé.", "resume": "Un peintre.",
         "points": [{"texte": "Né à Brooklyn.", "sources": [1, 99]}, {"texte": " ", "sources": []}], "doutes": ""}


def trouve(q, mission=False, cout=0.02):
    return {"trouvé": f"notes {q}", "sources": ["x.fr"], "coût": cout,
            "liens": [{"site": "x.fr", "titre": q, "url": "https://x.fr/" + q[0]}, {"site": "y.fr", "titre": "", "url": "https://y.fr"}]}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "FILE", tmp / "m.json"))
        self.enterContext(patch.object(m, "DOSSIER", tmp / "missions"))
        self.enterContext(patch.object(meteo, "FILE", tmp / "meteo.json"))
        self.s = {**llm.DEFAULTS, "claude_key": "sk-ant-test", "claude": True, "internet": True}
        self.enterContext(patch.object(llm, "settings", side_effect=lambda: dict(self.s)))
        self.enterContext(patch.object(llm, "_claude_ready", return_value=True))
        meteo._cache.clear()

    def claude(self, *objets):
        return patch.object(llm, "_claude", side_effect=[
            {"content": [{"type": "text", "text": json.dumps(o)}], "usage": {"input_tokens": 1000, "output_tokens": 500}}
            for o in objets])


class Sujet(unittest.TestCase):
    def test_sujet(self):
        for texte, sujet in {
                "Renseigne-toi sur Basquiat pendant que je joue.": "Basquiat",
                "Tu peux te renseigner sur la Commune de Paris et tu me racontes ?": "la Commune de Paris",
                "Fais des recherches sur Vincent Bolloré, s'il te plaît": "Vincent Bolloré",
                "Pars en mission sur l'histoire du kilt": "l'histoire du kilt",
                "Fais-moi un dossier sur Palantir le temps que je joue": "Palantir",
                "Enquête sur les data centers en France.": "les data centers en France"}.items():
            with self.subTest(texte=texte):
                self.assertEqual(m.sujet_dit(texte), sujet)
                self.assertEqual(rep.match(texte)["nom"], "mission")
        self.assertIsNone(m.sujet_dit("Renseigne-toi sur"))


class Enquete(Base):
    def test_dossier_sources_et_prix(self):
        with self.claude(PLAN, ECRIT) as c, patch.object(net, "chercher", side_effect=trouve) as ch:
            d = m.enqueter("Basquiat", T)
        self.assertEqual([x.kwargs["mission"] for x in ch.call_args_list], [True] * 4)
        self.assertEqual(len(d["sources"]), 5)                           # y.fr une seule fois
        self.assertEqual(d["points"], [{"texte": "Né à Brooklyn.", "sources": [1]}])   # source inventée retirée
        self.assertGreater(d["cout"], 0.08)
        self.assertIn("notes a ?", c.call_args_list[1].args[0][1]["content"])

    def test_budget(self):
        with self.claude(PLAN, ECRIT), patch.object(net, "chercher", side_effect=lambda q, mission: trouve(q, cout=0.05)) as ch:
            m.enqueter("Basquiat", T)
        self.assertEqual(ch.call_count, 2)

    def test_personne_privee_et_rien_trouve(self):
        with self.claude({"sujet": "x", "privee": True, "questions": []}), self.assertRaisesRegex(m.Rate, "publics"):
            m.enqueter("mon voisin", T)
        with self.claude(PLAN), patch.object(net, "chercher", return_value={"erreur": "panne", "coût": 0}), \
                self.assertRaisesRegex(m.Rate, "panne"):
            m.enqueter("Basquiat", T)


class Deroule(Base):
    def test_trois_par_jour_et_une_a_la_fois(self):
        with patch.object(m.threading, "Thread"):
            self.assertEqual(m.lancer("renseigne-toi sur Basquiat", T)[0], True)
            self.assertIn("déjà en mission", m.lancer("renseigne-toi sur Haring", T)[1])
            for _ in range(2):
                m._etat(en_cours=None)
                self.assertTrue(m.lancer("renseigne-toi sur Haring", T)[0])
            m._etat(en_cours=None)
            self.assertIn("3 missions", m.lancer("renseigne-toi sur Haring", T)[1])
            self.assertTrue(m.lancer("renseigne-toi sur Haring", T + 86400)[0])

    def test_refus(self):
        self.s["internet"] = False
        self.assertFalse(m.lancer("renseigne-toi sur Basquiat", T)[0])
        self.s["internet"] = True
        with patch("phospho_potes.liste", return_value=[{"prenom": "Casse"}]), patch.object(m.threading, "Thread") as th:
            self.assertIn("potes", m.lancer("renseigne-toi sur Casse", T)[1])
        th.assert_not_called()

    def test_rapport_attend_le_calme_et_une_seule_fois(self):
        dossier = {**ECRIT, "id": "20261217-150000", "date": T, "sujet": "Basquiat", "sources": [], "cout": .1}
        with patch.object(m, "enqueter", return_value=dossier), patch.object(m, "_attendre_et_dire"):
            m._mission("Basquiat")
        with patch("phospho_memory._calm", side_effect=[False, True]), patch("phospho_ecran.dire") as dit, \
                patch("phospho_conversation.add") as garde:
            self.assertFalse(m.rapport())
            dit.assert_not_called()
            self.assertTrue(m.rapport())
            self.assertTrue(m.rapport())
        dit.assert_called_once()
        garde.assert_called_once()
        self.assertIn("27 ans", dit.call_args.args[0])
        self.assertEqual([d["titre"] for d in m.pour_la_chambre()], ["Basquiat, le roi"])
        self.assertNotIn("cout", m.pour_la_chambre()[0])
        with patch("phospho_memory.show") as s:
            self.assertTrue(m.montrer()[0])
        s.assert_called_once_with("dossier")

    def test_coupee_par_un_redemarrage(self):
        m._etat(en_cours={"sujet": "Basquiat", "t": T})
        with patch.object(m.threading, "Thread") as th:
            m.start()
        th.assert_called_once()
        self.assertIn("coupée", m._lire()["a_dire"]["texte"])
        self.assertIsNone(m._lire()["en_cours"])

    def test_pas_de_dossier_et_mauvais_numero(self):
        self.assertFalse(m.montrer()[0])
        self.assertIsNone(m.lire("../phospho_llm"))


class Recherche(Base):
    def test_hors_limite_du_jour_mais_prix_compte(self):
        r = {"stop_reason": "end_turn", "usage": {"input_tokens": 0, "output_tokens": 0, "server_tool_use": {"web_search_requests": 2}},
             "content": [{"type": "text", "text": "Voilà.", "citations": [{"url": "https://a.fr/1", "title": "A"}]}]}
        tmp = m.FILE.parent
        self.s["internet_max"] = 0
        with patch.object(net, "FILE", tmp / "n.json"), patch.object(net, "LOG", tmp / "n.jsonl"), \
                patch.object(net, "_appel", return_value=r) as appel:
            self.assertIn("limite", net.chercher("x", T)["erreur"])
            d = net.chercher("x", T, mission=True)
            c = net.compte(T)
        self.assertTrue(appel.call_args.args[-1])                        # la consigne des dossiers
        self.assertEqual((d["liens"][0]["url"], d["coût"]), ("https://a.fr/1", 0.02))
        self.assertEqual((c["recherches"], round(c["cout"], 3)), (0, 0.02))


class Meteo(Base):
    def api(self, adresse, **champs):
        self.appels.append(champs)
        if adresse == meteo.VILLES:
            return {} if champs["name"] == "Zzz" else {"results": [{"name": champs["name"], "latitude": 48.8, "longitude": 2.4}]}
        jours = [time.strftime("%Y-%m-%d", time.localtime(T + i * 86400)) for i in range(9)]
        return {"current": {"temperature_2m": 7.6, "apparent_temperature": 4.2, "weather_code": 61},
                "daily": {"time": jours, "weather_code": [61, 3] + [0] * 7, "temperature_2m_max": [9, 10] + [5] * 7,
                          "temperature_2m_min": [3, -2] + [1] * 7, "precipitation_probability_max": [80, None] + [10] * 7}}

    def setUp(self):
        super().setUp()
        self.appels = []
        self.enterContext(patch.object(meteo, "_json", side_effect=self.api))

    def test_ville_puis_memoire(self):
        self.assertIn("quelle ville", meteo.dire("Quel temps fait-il ?", T)[1])
        self.assertEqual(meteo.dire("Quel temps fait-il à Villejuif ?", T)[1],
                         "À Villejuif, il fait 8 degrés, ressenti 4, avec un peu de pluie. "
                         "Aujourd'hui : entre 3 et 9 degrés, 80 % de risque de pluie.")
        self.assertEqual(meteo.dire("Et il pleut demain ?", T)[1],
                         "Demain à Villejuif : un ciel couvert, entre moins 2 et 10 degrés.")
        self.assertEqual(len(self.appels), 2)                            # les prévisions ne sont lues qu'une fois
        self.assertFalse(meteo.dire("la météo à Zzz", T)[0])

    def test_jours(self):
        for w, attendu in {"demain": [1], "apres demain": [2], "ce week end": [2, 3], "samedi": [2], "jeudi": [0], "": [0]}.items():
            with self.subTest(w=w):
                self.assertEqual(meteo.jours_voulus(w, T)[0], attendu)
        self.assertIn("Samedi à Lyon", meteo.dire("la météo à Lyon ce week-end", T)[1])

    def test_villes(self):
        for texte, ville in {"quel temps à Vitry-sur-Seine demain": "Vitry-sur-Seine", "météo pour La Rochelle": "La Rochelle",
                             "la météo à Saint-Denis de la Réunion ?": "Saint-Denis de la Réunion", "il pleut à Lyon en ce moment ?": "Lyon",
                             "quel temps fait-il Phospho ?": None, "il fait combien à midi ?": None}.items():
            with self.subTest(texte=texte):
                self.assertEqual(meteo.ville_dite(texte), ville)

    def test_panne(self):
        with patch.object(meteo, "_json", side_effect=OSError("x")):
            self.assertIn("ne répond pas", meteo.dire("météo à Lyon", T)[1])

    def test_questions(self):
        for texte in ("Quel temps fait-il ?", "C'est quoi la météo demain ?", "Il pleut à Lyon ?", "Est-ce qu'il va pleuvoir ce week-end ?",
                      "Il fait combien dehors ?", "Il fait froid aujourd'hui ?"):
            with self.subTest(texte=texte):
                self.assertEqual((rep.match(texte) or {}).get("nom"), "meteo")
        for texte in ("Quel temps de jeu j'ai sur Valorant ?", "La carte graphique, il fait combien de degrés ?",
                      "Quelle température fait le processeur ?", "Ça fait combien de temps que j'écoute ça ?"):
            with self.subTest(texte=texte):
                self.assertNotEqual((rep.match(texte) or {}).get("nom"), "meteo")

    def test_claude_passe_aussi_par_la_meteo(self):
        with patch.object(net, "chercher") as ch:
            r = json.loads(outils.run("internet", {"question": "météo à Lyon demain"}))
        ch.assert_not_called()
        self.assertIn("Demain", json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
