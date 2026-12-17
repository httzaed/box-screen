"""Questions de base de Phospho (phospho_reponses.toml + phospho_reponses.py)."""
import re
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_reponses as rep


def ask(text, music=None):
    """La réponse texte (balises comprises) à une question, comme Phospho la dirait."""
    found = rep.match(text)
    assert found, f"pas reconnu : {text}"
    # Les tests de données vérifient la réponse simple, placée en premier.
    with patch.object(rep.random, "choice", side_effect=lambda options: options[0]):
        return rep.respond(found, text, lambda: music or {})


class Fichier(unittest.TestCase):
    def test_questions_sur_les_gouts_et_sur_le_morceau(self):
        state = {"artiste_du_mois": {"artist": "Little Simz"}}
        current = {"playing": True, "artist": "Little Simz", "title": "Gorilla"}
        with patch("phospho_gouts.update", return_value=state), \
                patch("phospho_gouts.relation", return_value="artiste_du_mois") as opinion, \
                patch("wrapped.tracker.current", return_value=None), \
                patch("phospho_humeur.in_game", return_value=False):
            self.assertEqual(ask("C'est quoi ton artiste préféré ?"),
                             "Mon artiste du mois ? <titre>Little Simz</titre>.")
            self.assertEqual(ask("C'est quoi ton son préféré ?"), "Ça, je le dirai jamais.")
            self.assertEqual(ask("Tu aimes ce son ?", current), "Carrément. C'est mon artiste du mois !")
            opinion.return_value = "pas_son_truc"
            self.assertEqual(ask("Tu aimes ce son ?", current), "Bof, mais je danse quand même.")
            opinion.return_value = None
            self.assertEqual(ask("Tu aimes ce son ?", current), "Ça s'écoute, je me laisse porter.")
            self.assertEqual(ask("Tu aimes ce son ?"), "Mets un morceau, je te dirai.")
            self.assertEqual(ask("Tu aimes ce son ?", {**current, "playing": False}), "Mets un morceau, je te dirai.")

    def test_souvenir_vocal_sans_souvenir_disponible(self):
        with patch("phospho_llm.find_souvenir", return_value=None):
            self.assertEqual(ask("Raconte-moi un souvenir"), "J'ai rien de beau en stock aujourd'hui.")

    def test_ca_va_dit_l_humeur_et_une_raison(self):
        with patch("phospho_humeur.snapshot", return_value={"niveau": "rayonnant",
                                                           "raisons": ["une victoire sur Ascent"]}):
            self.assertEqual(ask("Comment tu vas ?"), "Je me sens rayonnant. Ce qui m'a marqué ? Une victoire sur Ascent.")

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
            "Je peux te poser quoi comme questions ?": "aide",
            "Vas-y, dis-moi ce que tu sais faire": "aide",
            "Rappelle-moi tes commandes": "aide",
            "Est-ce que tu peux te cacher ?": "cache_toi",
            "Tu peux te cacher s'il te plaît ?": "cache_toi",
            "Cache-toi s'il te plaît": "cache_toi",
            "Est-ce que tu peux revenir ?": "reviens",
            "Reviens s'il te plaît": "reviens",
            "Tu peux te remontrer ?": "reviens",
            "Est-ce que ça va ?": "ca_va",
            "Comment ça va aujourd'hui ?": "ca_va",
            "T'as la forme ?": "ca_va",
            "Ça va aujourd hui ?": "ca_va",
            "Faut se voir comment tu vas ?": "ca_va",
            "Faut se voir comment tu vas aujourd'hui.": "ca_va",
            "Faut soit... Comment tu vas aujourd'hui ?": "ca_va",
            "Et il faut se foutre comment tu vas aujourd'hui.": "ca_va",
            "Combien de paris t'as gagnés ?": "paris",
            "T'en es où dans tes paris ?": "paris",
            "T'as gagné combien de fois tes paris ?": "paris",
            "Il est quelle heure déjà ?": "heure",
            "Tu peux me donner l'heure ?": "heure",
            "On est le combien déjà ?": "date",
            "C'est quoi la date aujourd'hui ?": "date",
            "C'est quel jour aujourd'hui ?": "date",
            "Dis-moi la date du jour": "date",
            "C'est quoi déjà ce morceau ?": "morceau",
            "Dis-moi ce qui tourne là": "morceau",
            "Tu peux me dire ce qui joue ?": "morceau",
            "Combien de fois j'ai passé ce son ?": "morceau_ecoutes",
            "Ça fait combien de fois que j'écoute ce morceau ?": "morceau_ecoutes",
            "C'est quoi les paroles à cet instant ?": "paroles_ligne",
            "Répète la dernière ligne de la chanson": "paroles_ligne",
            "Elle vient de dire quoi ?": "paroles_ligne",
            "Qu'est-ce qu'il vient de chanter ?": "paroles_ligne",
            "Traduction": "traduction_on",
            "Traduis": "traduction_on",
            "Traduit": "traduction_on",
            "Traduire": "traduction_on",
            "Traduis moi les paroles": "traduction_on",
            "Active la traduction": "traduction_on",
            "Affiche la traduction": "traduction_on",
            "Mets la traduction": "traduction_on",
            "Tu peux traduire cette chanson ?": "traduction_on",
            "Coupe la traduction": "traduction_off",
            "Désactive la traduction": "traduction_off",
            "Enlève la traduction": "traduction_off",
            "Arrête la traduction": "traduction_off",
            "Retire la traduction": "traduction_off",
            "Sans la traduction s'il te plaît": "traduction_off",
            "Désactive traduction": "traduction_off",
            "Arrête de traduire": "traduction_off",
            "Arrête de traduire les paroles": "traduction_off",
            "Enlève-moi la traduction": "traduction_off",
            "Paroles": "paroles_on",
            "Affiche les paroles": "paroles_on",
            "Montre les paroles": "paroles_on",
            "Active le mode paroles": "paroles_on",
            "On met les paroles sur le boîtier ?": "paroles_on",
            "Cache les paroles": "paroles_off",
            "Ferme les paroles": "paroles_off",
            "Quitte les paroles": "paroles_off",
            "Coupe les paroles": "paroles_off",
            "Désactive les paroles": "paroles_off",
            "Range les paroles": "paroles_off",
            "Enlève-moi les paroles": "paroles_off",
            "Passe au son d'après": "suivant",
            "Mets le morceau d'après": "suivant",
            "Vas-y, passe": "suivant",
            "Est-ce que tu peux passer ce morceau ?": "suivant",
            "Son d'après": "suivant",
            "Remets le morceau d'avant": "precedent",
            "Repasse le son précédent": "precedent",
            "Le son d'avant s'il te plaît": "precedent",
            "Est-ce que tu peux remettre le titre d'avant ?": "precedent",
            "Mets la musique sur pause": "pause",
            "Tu peux faire pause ?": "pause",
            "Pause la musique": "pause",
            "Mets sur pause": "pause",
            "Reprends la lecture": "lecture",
            "Remets le son en route": "lecture",
            "Tu peux reprendre la lecture ?": "lecture",
            "Un peu plus fort": "volume_plus",
            "Mets le son un peu plus fort": "volume_plus",
            "Tu peux monter le volume de la musique ?": "volume_plus",
            "Un peu moins fort": "volume_moins",
            "Mets le son un peu moins fort": "volume_moins",
            "Tu peux baisser le volume de la musique ?": "volume_moins",
            "Cette semaine j'ai le plus écouté qui ?": "artiste_semaine",
            "C'est qui mon top artiste de la semaine ?": "artiste_semaine",
            "Qui j'ai le plus mis cette semaine ?": "artiste_semaine",
            "Mon top artiste cette semaine": "artiste_semaine",
            "Ce mois-ci j'ai le plus écouté qui ?": "artiste_mois",
            "C'est qui mon top artiste ce mois-ci ?": "artiste_mois",
            "Qui j'ai le plus mis ce mois-ci ?": "artiste_mois",
            "Mon top artiste ce mois ci": "artiste_mois",
            "Cette semaine j'ai mis quel titre en boucle ?": "son_semaine",
            "J'ai saigné quel morceau cette semaine ?": "son_semaine",
            "C'est quoi mon top son cette semaine ?": "son_semaine",
            "Le morceau que j'ai le plus passé cette semaine": "son_semaine",
            "Ce mois-ci j'ai mis quel titre en boucle ?": "son_mois",
            "J'ai saigné quel morceau ce mois-ci ?": "son_mois",
            "C'est quoi mon top son ce mois-ci ?": "son_mois",
            "Quel morceau j'ai le plus écouté ce mois-ci ?": "son_mois",
            "Quel son j'ai le plus écouté ce mois-ci ?": "son_mois",
            "En tout j'ai écouté combien de musique cette semaine ?": "temps_ecoute",
            "Ça fait combien d'heures de musique cette semaine ?": "temps_ecoute",
            "J'en suis à combien d'heures de musique cette semaine ?": "temps_ecoute",
            "J'en suis où en RR ?": "rr",
            "J'ai combien de points de ranked ?": "rr",
            "J'ai combien de RR ?": "rr",
            "Je suis quel rank ?": "rang",
            "C'est quoi mon rank déjà ?": "rang",
            "J'en suis où en rank sur Valo ?": "rang",
            "Je suis classé où sur Valorant ?": "rang",
            "J'suis à combien du rank up ?": "rr_manquants",
            "Il me reste combien de RR avant de changer de rang ?": "rr_manquants",
            "Ça me prend combien de RR pour monter ?": "rr_manquants",
            "Tu m'as mis combien aujourd'hui ?": "note_jour",
            "C'est quoi ma perf sur Valo aujourd'hui ?": "note_jour",
            "Je suis à combien en note sur Valo ?": "note_jour",
            "Tu m'as mis combien aujourd'hui en comp ?": "note_jour_comp",
            "C'est quoi ma perf en ranked aujourd'hui ?": "note_jour_comp",
            "Je suis à combien en note en classée ?": "note_jour_comp",
            "Ma note en compétition": "note_jour_comp",
            "J'ai gagné la dernière ?": "dernier_match",
            "Comment s'est passée ma dernière sur Valo ?": "dernier_match",
            "La dernière game, ça a donné quoi ?": "dernier_match",
            "C'était quoi mon dernier résultat sur Valorant ?": "dernier_match",
            "J'ai gagné la dernière en comp ?": "dernier_match_comp",
            "Ça a donné quoi ma dernière ranked ?": "dernier_match_comp",
            "La dernière game en comp, ça a donné quoi ?": "dernier_match_comp",
            "C'était quoi mon dernier résultat en classée ?": "dernier_match_comp",
            "J'en suis où sur Valo aujourd'hui ?": "bilan_jour",
            "Vas-y, dis-moi où j'en suis aujourd'hui sur Valorant": "bilan_jour",
            "Ça donne quoi mes games aujourd'hui ?": "bilan_jour",
            "Je win le plus sur quelle map ?": "meilleure_map",
            "J'ai le meilleur winrate sur quelle map ?": "meilleure_map",
            "Sur quelle map je m'en sors le mieux ?": "meilleure_map",
            "Sur quelle map je perds le plus ?": "pire_map",
            "C'est quoi ma map maudite ?": "pire_map",
            "Sur quelle map je galère le plus ?": "pire_map",
            "Avec qui je win le plus sur Valo ?": "meilleur_agent",
            "J'ai le meilleur winrate avec quel agent ?": "meilleur_agent",
            "Avec quel perso je m'en sors le mieux sur Valo ?": "meilleur_agent",
            "Elle est à combien la carte graphique ?": "temperature",
            "Combien de degrés pour le GPU ?": "temperature",
            "Il est à combien de degrés le GPU ?": "temperature",
            "Tempé GPU": "temperature",
            "Le proco est à combien ?": "processeur",
            "Il bosse à combien le processeur ?": "processeur",
            "Combien de pour cent de CPU ?": "processeur",
            "Utilisation CPU": "processeur",
            "Je suis à combien de RAM ?": "ram",
            "Combien de RAM j'utilise ?": "ram",
            "J'utilise combien de mémoire vive ?": "ram",
            "Ma RAM en est où ?": "ram",
            "Qu'est-ce qui fait ramer mon PC ?": "qui_rame",
            "Qui bouffe le plus de CPU ?": "qui_rame",
            "Qu'est-ce qui plombe les perfs du PC ?": "qui_rame",
            "Ça rame à cause de quoi sur le PC ?": "qui_rame",
            "Il va comment mon PC ?": "etat_pc",
            "Tout va bien sur le PC ?": "etat_pc",
            "Fais-moi le point sur le PC": "etat_pc",
            "Vas-y, fais le bilan du PC": "etat_pc",
            "Mets un timer": "minuteur",
            "Lance un timer": "minuteur",
            "Mets un chrono de": "minuteur",
            "Tu peux mettre un timer": "minuteur",
            "Combien de temps sur le minuteur": "minuteur_reste",
            "Combien de temps sur le timer": "minuteur_reste",
            "Il reste quoi sur le chrono": "minuteur_reste",
            "Il reste du temps au minuteur ?": "minuteur_reste",
            "Arrête le timer": "minuteur_annuler",
            "Annule le chrono": "minuteur_annuler",
            "Stoppe le minuteur": "minuteur_annuler",
            "Zappe le timer": "minuteur_annuler",
            "C'est quelle heure ?": "heure",
            "Faut se foutre quelle heure est-il ?": "heure",
            "Fausse foi ? J'écoute quoi ?": "morceau",
            "Fausse faux C'est quoi ce son ?": "morceau",
            "Minuteur, une minute.": "minuteur",
            "Est-ce que tu peux mettre un timer de cinq minutes ?": "minuteur",
            "Lance un timer de trente secondes": "minuteur",
            "Combien de temps sur le minuteur de la cuisine ?": "minuteur_reste",
            "Active la traduction des paroles": "traduction_on",
            "Coupe les paroles et la traduction": "paroles_off",
            "Coupe la traduction des paroles": "traduction_off",
            "Les paroles": "paroles_on",
            "Cash-toi !": "cache_toi",
            "Phospho, kache-toi s’il te plaît.": "cache_toi",
            "Planquetoi": "cache_toi",
            "Température": "temperature",
            "Température du PC": "temperature",
            "Température de la carte graphique": "temperature",
            "La carte graphique chauffe": "temperature",
            "Processeur": "processeur",
            "Le processeur": "processeur",
            "Charge du processeur": "processeur",
            "Mon processeur": "processeur",
        }
        for text, name in cases.items():
            with self.subTest(text=text):
                self.assertEqual((rep.match(text) or {}).get("nom"), name)

    def test_phrases_qui_partent_chez_ollama(self):
        for text in ("Qu'est-ce qui se passe ?", "Parle plus fort", "C'est orange", "Je suis heureux",
                     "Faut souvent qu'elle arrive-t-il.", "Ne te cache pas", "Qu'est-ce que tu écoutes ?",
                     "Dépêche-toi !",
                     "Lâche-toi",
                     "Fiche-toi de moi",
                     "La température dehors",
                     "C’est quoi un processeur ?",
                     "Couche-toi !",
                     "Les paroles de ce discours me touchent.",
                     "Je lis une traduction du roman.",
                     "Il a traduit un roman.",
                     "Arrête de me parler de cette traduction.",
                     "Cette chanson est sans paroles.",
                     "Un peu plus fort serait mieux pour ta voix.",
                     "Le son d'après me rappelle un film.",
                     "Fausse foi, qu'est-ce que tu écoutes ?",):
            with self.subTest(text=text):
                self.assertIsNone(rep.match(text))


    def test_exemples_de_l_aide(self):
        help_question = rep.match("Tu sais faire quoi ?")
        for answer in help_question["reponses"]:
            examples = re.findall(r"«\s*([^»]+?)\s*»", answer)
            self.assertTrue(examples)
            for example in examples:
                with self.subTest(example=example):
                    question = rep.match(example)
                    self.assertIsNotNone(question)
                    self.assertNotEqual(question["nom"], "aide")

    def test_variantes_de_reponse_disponibles(self):
        for question in rep.config()["questions"]:
            with self.subTest(question=question["nom"]):
                variants = question["reponses"]
                if question["nom"] == "bilan_phospho":
                    self.assertEqual(variants, ["{bilan}"])
                else:
                    self.assertIn(len(variants), (2, 3, 4))
                self.assertEqual(len(set(variants)), len(variants))
                with ExitStack() as stack:
                    for kind, table in (("donnees", rep.SOURCES), ("action", rep.ACTIONS)):
                        key = question.get(kind)
                        if key:
                            _, fields = table[key]
                            sample = dict.fromkeys(fields, "exemple")
                            stack.enter_context(patch.dict(table, {key: (Mock(return_value=sample), fields)}))
                    for index, variant in enumerate(variants):
                        with self.subTest(variant=variant):
                            def choose(options):
                                self.assertEqual(options, variants)
                                return options[index]

                            with patch.object(rep.random, "choice", side_effect=choose) as choice:
                                rendered = rep.respond(question, "", lambda: {})
                            choice.assert_called_once()
                            self.assertTrue(rendered.strip())
                            self.assertNotRegex(rendered, r"\{[^}]+\}")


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

    def test_humeur_de_la_question(self):
        self.write('[[question]]\nnom = "salut"\ndit = ["salut"]\nreponse = ["Yo."]\nhumeur = "excite"\n', 0)
        meta = {}
        rep.respond(rep.match("Salut !"), "Salut !", lambda: {}, metadata=meta)
        self.assertEqual(meta["humeur"], "excite")
        self.write('[[question]]\nnom = "salut"\ndit = ["salut"]\nreponse = ["Yo."]\nhumeur = "joyeux"\n', 5)
        self.assertTrue(any("humeur" in p for p in rep.load(self.file)[1]))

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
        self.assertEqual(ask("Il me manque combien pour monter ?"), "Il te manque 60 RR pour passer Or 3.")
        self.assertEqual(ask("Mon rang ?"), "Ton rang est Or 2.")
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

    def test_resultats_de_match_dans_toutes_les_variantes(self):
        for phrase, source in (("Dernière game", "matches"), ("Ça a donné quoi ma dernière ranked ?", "matches_comp")):
            question = rep.match(phrase)
            for outcome, label in (("win", "Victoire"), ("loss", "Défaite"), ("draw", "Égalité")):
                self.valo.snapshot.return_value = {source: [{"result": outcome, "map": "Ascent",
                                                            "rounds_won": 13, "rounds_lost": 11}]}
                for index in range(len(question["reponses"])):
                    with self.subTest(phrase=phrase, outcome=outcome, variante=index):
                        with patch.object(rep.random, "choice", side_effect=lambda variants: variants[index]):
                            text = rep.respond(question, phrase, lambda: {})
                        self.assertIn(f"{label} sur <en>Ascent</en>, 13 à 11", text)

    def test_ton_de_la_voix_selon_le_resultat(self):
        question = rep.match("Dernière game")
        for outcome, ton in (("win", "excite"), ("loss", "calme"), ("draw", "calme")):
            with self.subTest(outcome=outcome):
                self.valo.snapshot.return_value = {"matches": [{"result": outcome, "map": "Ascent",
                                                               "rounds_won": 13, "rounds_lost": 11}]}
                meta = {}
                rep.respond(question, "Dernière game", lambda: {}, metadata=meta)
                self.assertEqual(meta.get("humeur"), ton)
        question = rep.match("Mon bilan du jour")
        for delta, ton in ((18, "excite"), (-12, None)):
            with self.subTest(delta=delta):
                self.valo.snapshot.return_value = {"today": {"all": {"games": 2, "wins": 1, "losses": 1},
                                                             "rr": {"delta": delta}}}
                meta = {}
                rep.respond(question, "Mon bilan du jour", lambda: {}, metadata=meta)
                self.assertEqual(meta.get("humeur"), ton)
        self.valo.snapshot.return_value = {"matches": []}
        meta = {}
        rep.respond(rep.match("Dernière game"), "Dernière game", lambda: {}, metadata=meta)   # « sinon » : calme
        self.assertNotIn("humeur", meta)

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


class RetouchesDuSoir(unittest.TestCase):
    def test_parole_au_singulier(self):                                    # Whisper, 2/12 19:53
        for text in ("Parole", "La parole"):
            with self.subTest(text=text):
                self.assertEqual(rep.match(text)["nom"], "paroles_on")

    def test_minuteur_d_une_minute(self):
        self.addCleanup(lambda: rep._minuteur_annuler(None))
        with patch.object(rep.random, "choice", side_effect=lambda options: options[0]):
            self.assertEqual(ask("Minuteur, une minute."), "Minuteur de 1 minute lancé.")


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

    def test_oui_a_ce_que_phospho_propose(self):
        track = {"titre": "Sober", "artiste": "Mahalia", "vid": None, "recherche": True}
        with patch("phospho_memory.accept", return_value=track) as accept:
            for text in ("Vas-y", "Oui.", "Ouais, vas-y !", "Vas-y, mets-le.", "D'accord", "Allez vas-y Phospho"):
                with self.subTest(text=text):
                    self.assertEqual(ask(text), "C'est parti : <titre>Sober</titre>.")
            self.assertEqual(accept.call_count, 6)
        with patch("phospho_memory.accept", return_value=None):
            self.assertEqual(ask("Vas-y"), "Je ne t'ai rien proposé pour l'instant.")
        # Une vraie question qui commence par « oui » ou une vraie demande de morceau ne sont pas un oui
        self.assertEqual(rep.match("oui c'est quoi ce morceau")["nom"], "morceau")
        self.assertEqual(rep.match("vas-y mets du Theodora")["nom"], "dj")
        self.assertTrue(rep.match("vas-y")["hors_partie"])

    def test_bonne_nuit_lance_le_generique(self):
        with patch("phospho_memory.show") as show:
            for text in ("Bonne nuit.", "Bonne nuit Phospho", "Allez, bonne nuit !", "Lance le générique", "À demain"):
                with self.subTest(text=text):
                    self.assertEqual(ask(text), "Bonne nuit, Hedi.")
            self.assertEqual(show.call_count, 5)
            show.assert_called_with("generique")
        self.assertIsNone(rep.match("c'est quoi le générique de cette série"))
        self.assertTrue(rep.match("bonne nuit")["hors_partie"])

    def test_blind_test_ouvre_le_jeu(self):
        with patch("phospho_memory.show") as show:
            for text in ("Blind test", "On fait un blind test ?", "Lance le blind test", "blaine test"):
                with self.subTest(text=text):
                    self.assertEqual(ask(text), "Blind test ! J'ouvre le jeu, Hedi.")
            show.assert_called_with("blindtest")
        self.assertTrue(rep.match("blind test")["hors_partie"])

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


class Rappel(unittest.TestCase):
    def test_phrases_reconnues(self):
        for texte in ("Phospho, rappelle-moi dans 20 minutes de sortir le linge",
                      "rappelle-moi de sortir le linge dans une heure",
                      "fais-moi penser à appeler ma mère dans un quart d'heure",
                      "Tu peux me rappeler d'arroser mes plantes dans 2 heures ?",
                      "rappelle-moi dans 10 minutes que la lessive est finie"):
            with self.subTest(texte=texte):
                self.assertEqual(rep.match(texte)["nom"], "rappel")
        for texte, nom in (("rappelle-moi dans 5 minutes", "minuteur"), ("rappelle moi dans un quart d'heure", "minuteur")):
            with self.subTest(texte=texte):
                self.assertEqual(rep.match(texte)["nom"], nom)
        found = rep.match("Tu te rappelles de ce son ?")
        self.assertTrue(found is None or found["nom"] != "rappel")

    def test_duree_texte_et_forme(self):
        self.assertEqual(rep.parse_rappel("rappelle-moi dans 20 minutes de sortir le linge"),
                         (1200, "sortir le linge", "de"))
        self.assertEqual(rep.parse_rappel("fais-moi penser à appeler ma mère dans un quart d'heure"),
                         (900, "appeler ta mère", "de"))
        self.assertEqual(rep.parse_rappel("rappelle-moi de mettre le linge dans la machine dans 20 minutes, stp"),
                         (1200, "mettre le linge dans la machine", "de"))
        self.assertEqual(rep.parse_rappel("rappelle-moi dans 10 minutes que la lessive est finie"),
                         (600, "la lessive est finie", "que"))
        self.assertEqual(rep.parse_rappel("rappelle-moi de sortir le linge")[0], None)
        self.assertEqual(rep.rappel_dit("arroser tes plantes", "de"), "d'arroser tes plantes")
        self.assertEqual(rep.rappel_dit("il pleut", "que"), "qu'il pleut")

    def test_le_rappel_sonne_avec_son_texte(self):
        timers = []

        class FauxTimer:
            def __init__(self, s, f, args=()):
                self.s, self.f, self.args, self.daemon = s, f, args, False
                timers.append(self)

            def start(self):
                pass

            def cancel(self):
                pass

        texte = "Phospho, rappelle-moi dans 20 minutes de sortir le linge"
        with patch.object(rep.threading, "Timer", FauxTimer), patch.object(rep, "_rappels", []), \
                patch("builtins.print"):
            reponse = ask(texte)
            self.assertEqual(reponse, "C'est noté, Hedi. Dans 20 minutes, je te rappelle de sortir le linge.")
            self.assertEqual(timers[0].s, 1200)
            memory, alerts, voice = Mock(), Mock(), Mock()
            with patch.dict(sys.modules, phospho_memory=memory, panel_alerts=alerts, phospho_voice=voice):
                timers[0].f(*timers[0].args)
            voice.announce.assert_called_once_with("Hedi, c'est l'heure de sortir le linge !", humeur="excite")
            memory.speak.assert_called_once_with("Hedi, c'est l'heure de sortir le linge !", label="Rappel")
            self.assertEqual(rep._rappels, [])
        self.assertIn("Dans combien de temps", ask("rappelle-moi de sortir le linge"))


class PrendrePhoto(unittest.TestCase):
    def test_phrases_reconnues(self):
        for phrase in ("Phospho, prends une photo", "Prends-moi en photo", "Prend une petite photo de moi.",
                       "Tu peux me prendre en photo ?", "Fais une photo", "Prends-nous en photo",
                       "Tu peux prendre une photo ?"):
            self.assertEqual((rep.match(phrase) or {}).get("nom"), "prendre_photo", phrase)

    def test_phrases_qui_n_en_sont_pas(self):
        for phrase in ("Ne prends pas de photo", "Prends pas une photo", "Arrête, prends plus une photo",
                       "Pourquoi tu m'as pris en photo ?", "Prends une photo de mon écran", "Regarde la photo",
                       "Prends une photo du salon", "C'est quoi cette photo ?"):
            self.assertNotEqual((rep.match(phrase) or {}).get("nom"), "prendre_photo", phrase)

    def test_il_la_prend_ou_dit_pourquoi(self):
        vue = Mock()
        with patch.dict(sys.modules, phospho_vue=vue):
            vue.demander.return_value = None
            self.assertIn("bouge pas", ask("Prends une photo").lower())
            vue.demander.return_value = "J'ai les yeux fermés."
            self.assertEqual(ask("Prends une photo"), "J'ai les yeux fermés.")


class MenageRegarder(unittest.TestCase):
    def test_il_lance_le_releve_ou_dit_pourquoi(self):
        self.assertEqual(rep.match("Phospho, c'est rangé ?")["nom"], "menage_regarder")
        self.assertEqual(rep.match("J'ai fini de ranger")["nom"], "menage_regarder")
        menage = Mock()
        with patch.dict(sys.modules, menage=menage):
            menage.demande.return_value = "lance"
            self.assertIn("regarde l'appart", ask("C'est rangé ?"))
            menage.demande.return_value = "coupe"
            self.assertIn("coupé dans les réglages", ask("C'est rangé ?"))


class Ouvrir(unittest.TestCase):
    """« Phospho, lance Valo » : une appli de la liste fermée (phospho_ouvrir.toml)."""

    def test_phrases_reconnues(self):
        for text in ("Phospho, lance Valo", "Ouvre Discord", "Ouvre-moi le gestionnaire des tâches",
                     "Tu peux me lancer DaVinci ?", "Lance Chat GPT", "Ouvre l'explorateur de fichiers",
                     "Mets YouTube", "Démarre Valorant", "Ouvre Chrome s'il te plaît", "Lance Claude"):
            with self.subTest(text=text):
                self.assertEqual((rep.match(text) or {}).get("nom"), "ouvrir")
        self.assertTrue(rep.match("lance valo")["hors_partie"])

    def test_tous_les_noms_de_la_liste_sont_dans_le_motif(self):
        import phospho_ouvrir
        for key, app in phospho_ouvrir.applis().items():
            for name in app["noms"]:
                with self.subTest(appli=key, nom=name):
                    self.assertEqual((rep.match("ouvre " + name) or {}).get("nom"), "ouvrir")
                    self.assertEqual(phospho_ouvrir.trouver("ouvre " + name), key)

    def test_phrases_qui_ne_sont_pas_des_ordres(self):
        for text in ("J'aime bien Discord", "Valo c'est dur", "Lance un minuteur de cinq minutes",
                     "Lance le blind test", "Mets du Theodora", "C'est quoi Chrome ?"):
            with self.subTest(text=text):
                self.assertNotEqual((rep.match(text) or {}).get("nom"), "ouvrir")

    def test_ouvre_et_le_dit(self):
        with patch("phospho_ouvrir.ouvrir", return_value={"ouvert": "Discord", "appli": "discord"}) as ouvrir, \
                patch.object(rep.random, "choice", side_effect=lambda o: o[0]):
            self.assertEqual(ask("Phospho, ouvre Discord"), "J'ouvre Discord, Hedi.")
        ouvrir.assert_called_once_with("Phospho, ouvre Discord", source="voix")

    def test_appli_introuvable(self):
        with patch("phospho_ouvrir.ouvrir", return_value={"erreur": "x", "appli": "davinci", "nom": "DaVinci Resolve"}):
            self.assertEqual(ask("Ouvre DaVinci"), "J'ai pas trouvé DaVinci Resolve sur ton PC, Hedi.")


class VolumeAppli(unittest.TestCase):
    """« Baisse Discord » : le son d'une seule appli (phospho_volume.py)."""

    def test_phrases_reconnues(self):
        for text in ("Phospho, baisse Discord", "Monte un peu Valo", "Coupe Discord", "Mute Discord",
                     "Remets le son de Discord", "Mets Chrome à 30 %", "Discord à trente pour cent",
                     "Baisse le son de YouTube", "Monte le volume de Discord de 10", "Le son de Discord à 50"):
            with self.subTest(text=text):
                self.assertEqual((rep.match(text) or {}).get("nom"), "volume_appli")
        for text, name in (("Ouvre Discord", "ouvrir"), ("Mets YouTube", "ouvrir"), ("Baisse le son", "volume_moins"),
                           ("Monte le son", "volume_plus")):
            with self.subTest(text=text):
                self.assertEqual((rep.match(text) or {}).get("nom"), name)

    def test_toutes_les_applis_qui_font_du_son_sont_dans_le_motif(self):
        import phospho_ouvrir
        for key, app in phospho_ouvrir.applis().items():
            for name in app["noms"]:
                with self.subTest(appli=key, nom=name):
                    found = (rep.match("baisse " + name) or {}).get("nom")
                    self.assertEqual(found, "volume_appli" if app["processus"] else None)

    def test_regle_et_le_dit(self):
        with patch("phospho_volume.regler", return_value={"appli": "Discord", "fait": "est à 60 %"}) as regler:
            self.assertEqual(ask("Baisse Discord"), "Discord est à 60 %.")
        regler.assert_called_once_with("Baisse Discord", texte="Baisse Discord", source="voix")

    def test_pas_de_son(self):
        with patch("phospho_volume.regler", return_value={"erreur": "x", "pourquoi": "Valorant ne fait pas de son en ce moment, Hedi."}):
            self.assertEqual(ask("Baisse Valo"), "Valorant ne fait pas de son en ce moment, Hedi.")


if __name__ == "__main__":
    unittest.main()
