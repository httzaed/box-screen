import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_conversation
import phospho_vie as vie

H = 3600
A = vie.ABSENCE                  # l'absence qui finit la journée de Phospho (les tests suivent ce réglage)
T0 = 1_796_000_000.0             # un instant de départ quelconque


def page(activity="livre", **over):
    raw = {"journal": "Hedi a écouté Peggy Gou toute la soirée. Moi je trouve le refrain un peu facile, mais "
                      "je n'ai rien dit.",
           "envie": "Lui demander de mettre un album en entier, pour une fois.",
           "resume": "J'ai lu près de la cheminée jusqu'à ce que le feu baisse.",
           "mot": "Regarde sur la table basse.", "retour": "T'es là ? J'ai pas dormi, va voir ma chambre.",
           "livre_titre": "Les Damnés de la terre", "livre_auteur": "Frantz Fanon",
           "livre_avis": "Ça secoue, et ça n'a pas pris une ride.",
           "affiche": "MOINS DE PATRONS, PLUS DE BASSES.",
           "fanzine_titre": "Contre la map Summit", "fanzine_texte": "Summit est une map de droite. " * 12}
    raw.update(over)
    return {k: v for k, v in raw.items() if k in vie.COMMON + vie.FIELDS[activity]}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(vie, JOURNAL=tmp / "journal.jsonl", STATE=tmp / "vie.json"))
        self.enterContext(patch.object(phospho_conversation, "FILE", tmp / "conversation.jsonl"))
        self.enterContext(patch("phospho_journee.music", return_value={
            "ecoutes": 12, "morceaux": 7, "minutes": 41, "artistes": [{"artiste": "Peggy Gou", "minutes": 30}],
            "top": {"titre": "Lobster Telephone", "artiste": "Peggy Gou", "fois": 4}}))
        self.enterContext(patch("phospho_journee.valorant", return_value={
            "parties": 2, "victoires": 1, "defaites": 1, "nuls": 0, "agent": {"nom": "Hush", "parties": 2},
            "map": {"nom": "Summit", "parties": 1}, "rr": -6}))
        self.enterContext(patch("phospho_humeur.snapshot", return_value={"niveau": "content", "raisons": ["une victoire"]}))
        self.asked = []

    def write(self, activity_page=None):
        def run(messages, schema):
            self.asked.append((messages, schema))
            if activity_page is not None:
                return activity_page
            activity = next(a for a in vie.ACTIVITES if vie.FIELDS[a][0] in schema["properties"])
            return page(activity, livre_titre=f"Livre numéro {len(self.asked)}")     # jamais deux fois le même livre
        return run

    def state(self):
        return json.loads(vie.STATE.read_text(encoding="utf-8"))


class DepartEtRetour(Base):
    def test_une_page_quand_hedi_part_et_visible_a_son_retour(self):
        self.assertFalse(vie.observe(T0, 5))                              # il est là
        self.assertIsNone(vie.pending(T0))
        self.assertFalse(vie.observe(T0 + A - H, A - H))                  # une heure avant le seuil : pas encore
        self.assertIsNone(vie.pending(T0 + A - H))
        self.assertFalse(vie.observe(T0 + A + 30, A + 30))                # seuil passé : la journée est finie
        todo = vie.pending(T0 + A + 30)
        self.assertEqual(round(todo["fin"]), round(T0))
        self.assertTrue(vie.write_page(T0 + A + 40, self.write(), end=todo["fin"], rng=random.Random(1)))
        self.assertIsNone(vie.pending(T0 + A + 60))
        self.assertFalse(vie.observe(T0 + A + H, A + H))                  # toujours parti : pas de deuxième page
        self.assertIsNone(vie.pending(T0 + A + H))
        self.assertEqual(len(vie.entries()), 1)
        self.assertIsNone(vie.view()["nuit"])                             # rien dans la chambre avant son retour
        self.assertFalse(vie.is_new())
        self.assertIsNone(vie.retour(T0 + A + H))
        self.assertTrue(vie.observe(T0 + A + 6 * H, 3))                   # il revient
        self.assertTrue(vie.is_new())
        shown = vie.view()
        self.assertTrue(shown["nouveau"])
        self.assertEqual(shown["nuit"]["mot"], "Regarde sur la table basse.")
        entry_id, text = vie.retour(T0 + A + 6 * H + 10)
        self.assertEqual(text, "T'es là ? J'ai pas dormi, va voir ma chambre.")
        vie.said(entry_id)
        self.assertIsNone(vie.retour(T0 + A + 6 * H + 20))                    # dite une seule fois
        self.assertTrue(vie.seen(T0 + A + 6 * H + 30))
        self.assertFalse(vie.is_new())
        self.assertFalse(vie.view()["nouveau"])

    def test_pc_eteint_la_page_est_rattrapee_au_retour(self):
        vie.observe(T0, 2)
        back = T0 + A + 3 * H
        self.assertTrue(vie.observe(back, 4))                             # aucun coup d'œil entre-temps
        todo = vie.pending(back)
        self.assertEqual(round(todo["fin"]), round(T0))
        self.assertTrue(vie.write_page(back + 5, self.write(), end=todo["fin"], present=True))
        self.assertTrue(vie.view()["nouveau"])                            # Hedi est là : visible tout de suite
        self.assertIsNotNone(vie.retour(back + 20))

    def test_une_absence_trop_courte_ne_revele_rien(self):
        vie.observe(T0, 2)
        self.assertFalse(vie.observe(T0 + A - 60, 3))                     # revenu juste avant le seuil : rien
        self.assertIsNone(vie.pending(T0 + A - 60))
        self.assertNotIn("revele", self.state())

    def test_une_pause_ne_fait_pas_une_deuxieme_page(self):
        vie.observe(T0, 2)
        wrote = T0 + A + 60
        vie.observe(wrote, A + 60)
        vie.write_page(wrote, self.write(), end=T0)
        back = wrote + H
        vie.observe(back, 1)                                              # il revient, puis repart tout de suite
        early = wrote + vie.ECART - H                                     # longue sortie, mais moins de 16 h après la page
        vie.observe(early, early - back)
        self.assertIsNone(vie.pending(early))
        late = wrote + vie.ECART + H                                      # plus de 16 h après la page : nouvelle journée finie
        vie.observe(late, late - back)
        self.assertEqual(round(vie.pending(late)["fin"]), round(back))

    def test_inactivite_inconnue_ou_jeu_en_cours(self):
        self.assertFalse(vie.observe(T0, None))
        self.assertFalse(vie.STATE.exists())
        vie.observe(T0, 1)
        for minute in range(1, 200):                                      # il joue 3 h : jamais « revenu »
            self.assertFalse(vie.observe(T0 + minute * 60, 1))
        self.assertNotIn("revele", self.state())

    def test_page_ratee_retentee_puis_abandonnee(self):
        vie.observe(T0, 2)
        vie.observe(T0 + A + H, A + H)
        now = T0 + A + H
        self.assertFalse(vie.write_page(now, self.write({"journal": "trop court"}), end=T0))
        self.assertIsNone(vie.pending(now + 60))                          # pas avant 20 min
        self.assertIsNotNone(vie.pending(now + vie.RETRY + 1))
        for i in range(vie.TRIES):
            vie.write_page(now + i, lambda messages, schema: None, end=T0)
        self.assertIsNone(vie.pending(now + 10 * H))                      # on laisse tomber cette journée
        self.assertEqual(vie.entries(), [])

    def test_le_cerveau_qui_plante_ne_casse_rien(self):
        vie.observe(T0, 2)
        vie.observe(T0 + A + H, A + H)
        def boom(messages, schema):
            raise OSError("réseau")
        with patch("builtins.print"):
            self.assertFalse(vie.write_page(T0 + A + H, boom, end=T0))
        self.assertIsNotNone(vie.pending(T0 + A + H + vie.RETRY + 1))     # la page sera retentée
        self.assertEqual(vie.entries(), [])


class Page(Base):
    def test_les_faits_et_les_anciennes_pages_partent_au_cerveau(self):
        phospho_conversation.add("Tu penses quoi de Peggy Gou ?", "Le refrain est facile, mais ça marche.", "claude",
                                 now=T0 - H)
        phospho_conversation.add("Trop vieux", "ancien", "claude", now=T0 - 40 * H)
        vie.write_page(T0, self.write(), end=T0, rng=random.Random(1))
        vie.write_page(T0 + 20 * H, self.write(), end=T0 + 20 * H, rng=random.Random(1))
        (system, user), schema = self.asked[-1][0], self.asked[-1][1]
        known = json.loads(user["content"].split(" : ", 1)[1])
        self.assertEqual(known["musique écoutée par Hedi"]["morceau le plus écouté"], "Lobster Telephone de Peggy Gou, 4 fois")
        self.assertEqual(known["Valorant"]["agent le plus joué"], "Hush")
        self.assertEqual(known["ton humeur"], "content")
        self.assertEqual(len(known["tes anciennes pages"]), 1)
        first = json.loads(self.asked[0][0][1]["content"].split(" : ", 1)[1])
        self.assertEqual(first["tes échanges avec Hedi"], [{"Hedi": "Tu penses quoi de Peggy Gou ?",
                                                             "Phospho": "Le refrain est facile, mais ça marche."}])
        self.assertIn("première personne", system["content"].lower())
        self.assertEqual(set(schema["required"]), set(schema["properties"]))

    def test_jamais_deux_fois_la_meme_activite_de_suite(self):
        seen = []
        for i in range(12):
            vie.write_page(T0 + i * 20 * H, self.write(), end=T0 + i * 20 * H, rng=random.Random(i))
            seen.append(vie.entries()[-1]["activite"])
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))
        self.assertEqual(set(seen), set(vie.ACTIVITES))

    def test_pas_de_livre_avec_le_petit_modele(self):
        for i in range(8):
            self.assertNotEqual(vie.choose_activity([], books=False, rng=random.Random(i)), "livre")

    def test_un_livre_deja_lu_est_refuse(self):
        rows = [{"livre": {"titre": "Les Damnés de la terre", "auteur": "Frantz Fanon"}}]
        self.assertIsNone(vie.clean(page("livre", livre_titre="les damnés de la terre"), "livre", rows))
        self.assertEqual(vie.clean(page("livre"), "livre", [])["livre"]["auteur"], "Frantz Fanon")

    def test_textes_nettoyes_et_coupes(self):
        got = vie.clean(page("affiche", affiche="<en>NO</en> BOSS 🔥   ici.", mot="x" * 300,
                             journal="Une phrase. " * 80), "affiche")
        self.assertEqual(got["affiche"], "NO BOSS ici")
        self.assertLessEqual(len(got["mot"]), vie.MAX["mot"])
        self.assertLessEqual(len(got["journal"]), vie.MAX["journal"])
        self.assertTrue(got["journal"].endswith("."))
        self.assertIsNone(vie.clean("pas un objet", "affiche"))
        self.assertIsNone(vie.clean(page("fanzine", fanzine_texte="trop court"), "fanzine"))

    def test_la_periode_reprend_a_la_fin_de_la_page_d_avant(self):
        self.assertEqual(vie.period(T0, []), T0 - 24 * H)
        self.assertEqual(vie.period(T0, [{"au": T0 - 10 * H}]), T0 - 10 * H)
        self.assertEqual(vie.period(T0, [{"au": T0 - 90 * H}]), T0 - vie.PERIOD_MAX)


class Chambre(Base):
    def test_ce_que_la_chambre_recoit(self):
        for i, activity in enumerate(("livre", "affiche", "fanzine", "livre")):
            title = {"livre_titre": f"Livre {i}"} if activity == "livre" else {}
            with patch.object(vie, "choose_activity", return_value=activity):
                vie.write_page(T0 + i * 20 * H, self.write(page(activity, **title)), end=T0 + i * 20 * H, present=True)
        shown = vie.view()
        self.assertEqual((shown["pages"], shown["livres_lus"]), (4, 2))
        self.assertEqual([b["titre"] for b in shown["livres"]], ["Livre 0", "Livre 3"])
        self.assertEqual(shown["affiches"][0]["texte"], "MOINS DE PATRONS, PLUS DE BASSES")
        self.assertEqual(shown["fanzines"][0]["numero"], 1)
        self.assertEqual(shown["nuit"]["activite"], "livre")
        self.assertEqual(len(shown["journal"]), 4)
        self.assertIn("envie", shown["journal"][0])

    def test_ses_pages_pour_ses_reponses(self):
        with patch("phospho_dressing.for_prompt", return_value=""):      # sa tenue du jour a son propre test (Couture)
            self.assertEqual(vie.for_prompt(), "")
        with patch.object(vie, "choose_activity", return_value="livre"):
            vie.write_page(T0, self.write(), end=T0)
        text = vie.for_prompt()
        self.assertIn("Peggy Gou", text)
        self.assertIn("Livre numéro 1", text)
        self.assertIn("Ton envie du moment : Lui demander de mettre un album en entier", text)
        self.assertLessEqual(len(vie.for_prompt(limit=300)), 300)

    def test_ligne_abimee_ignoree(self):
        with patch.object(vie, "choose_activity", return_value="affiche"):
            vie.write_page(T0, self.write(), end=T0, present=True)
        with open(vie.JOURNAL, "a", encoding="utf-8") as f:
            f.write("{pas du json\n")
        self.assertEqual(len(vie.entries()), 1)
        self.assertEqual(len(vie.view()["affiches"]), 1)


class Couture(Base):
    """Au retour d'une longue absence, Phospho a aussi cousu une étape (phospho_dressing, rangé à côté de vie.json)."""
    def test_une_etape_de_couture_au_retour(self):
        import phospho_dressing
        vie.observe(T0, 2)
        self.assertTrue(vie.observe(T0 + A + H, 3))
        rows = json.loads(vie.STATE.with_name(phospho_dressing.NAME).read_text(encoding="utf-8"))["nuits"]
        self.assertEqual([(r["id"], r["etape"]) for r in rows], [(phospho_dressing.COUTURE[0]["id"], 1)])

    def test_sa_tenue_dans_ses_reponses(self):
        with patch("phospho_dressing.for_prompt", return_value="Aujourd'hui tu portes : la salopette."):
            self.assertIn("la salopette", vie.for_prompt())



class Chantier(Base):
    """Au retour d'une longue absence, Phospho a aussi avancé son invention dans le labo (phospho_inventions)."""
    def test_une_etape_du_chantier_au_retour(self):
        import phospho_inventions
        vie.observe(T0, 2)
        self.assertTrue(vie.observe(T0 + A + H, 3))
        rows = json.loads(vie.STATE.with_name(phospho_inventions.NAME).read_text(encoding="utf-8"))["nuits"]
        self.assertEqual([r["etape"] for r in rows], [1])

    def test_son_chantier_dans_ses_reponses_sans_le_nommer(self):
        with patch("phospho_inventions.for_prompt", return_value="Tu construis en secret une invention."):
            self.assertIn("en secret une invention", vie.for_prompt())


if __name__ == "__main__":
    unittest.main()
