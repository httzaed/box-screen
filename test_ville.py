"""La ville de Phospho (ville.py) : le quartier des artistes, ses parcelles, ses noms en pixels ; l'arène (statue, drapeaux).
Lancer : python3 -m unittest test_ville"""
import json
import tempfile
import unittest
from pathlib import Path

import ville

JOUR = 86400
NOW = 1_800_000_000


def ecoutes(artiste, n, premier_jour, dernier_jour=0):
    """n écoutes de l'artiste, réparties de premier_jour à dernier_jour (en jours avant NOW)."""
    pas = (premier_jour - dernier_jour) / max(1, n - 1)
    return [{"a": artiste, "ak": artiste.lower().replace(" ", ""), "t": NOW - (premier_jour - i * pas) * JOUR} for i in range(n)]


class VilleCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.fichier = Path(self.dir.name) / "ville.json"

    def tearDown(self):
        self.dir.cleanup()

    def quartier(self, rows, mois=""):
        return ville.artistes(NOW, rows=rows, mois=mois, fichier=self.fichier)

    def test_noms_en_pixels(self):
        self.assertEqual(ville.nom_pixel("Beyoncé"), "BEYONCE")
        self.assertEqual(ville.nom_pixel("A$AP Rocky"), "ASAP ROCKY")
        self.assertEqual(ville.nom_pixel("Simon & Garfunkel"), "SIMON GARFUNKEL")
        self.assertEqual(ville.nom_pixel("  ADÉLA  "), "ADELA")
        self.assertEqual(ville.nom_pixel("Earth, Wind & Fire Orchestra"), "EARTH WIND FIRE")   # coupé à la fin d'un mot
        self.assertEqual(ville.nom_pixel("Aaaaaaaaaaaaaaaaaaaa"), "A" * ville.NOM_MAX)
        for nom in ("Ünïcödé", "ÆØÅ", "東京", ""):
            self.assertTrue(set(ville.nom_pixel(nom)) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .-"))

    def test_tes_plus_ecoutes_et_un_chantier(self):
        rows = []
        for i in range(14):
            rows += ecoutes(f"Artiste {i:02}", 100 - i * 5, 40)
        rows += ecoutes("Nouvelle", 6, 5)                     # première écoute il y a 5 jours : son chantier
        rows += ecoutes("Rare", 4, 40)                        # moins de 10 écoutes : pas de tour
        q = self.quartier(rows)
        noms = [t["artiste"] for t in q["tours"]]
        self.assertEqual(len(q["tours"]), ville.TOURS)
        self.assertEqual(noms[:ville.TOURS - 1], [f"Artiste {i:02}" for i in range(ville.TOURS - 1)])
        chantier = [t for t in q["tours"] if t["etat"] == "chantier"]
        self.assertEqual([t["artiste"] for t in chantier], ["Nouvelle"])
        self.assertNotIn("Rare", noms)
        hauteurs = [t["hauteur"] for t in q["tours"]]
        self.assertEqual(max(hauteurs), 1.0)
        self.assertEqual(min(hauteurs), 0.0)
        self.assertEqual(hauteurs[:ville.TOURS - 1], sorted(hauteurs[:ville.TOURS - 1], reverse=True))

    def test_sans_nouvel_artiste_la_parcelle_va_au_suivant(self):
        rows = []
        for i in range(14):
            rows += ecoutes(f"Artiste {i:02}", 100 - i * 5, 40)
        q = self.quartier(rows)
        self.assertEqual(q["tours"][-1]["artiste"], f"Artiste {ville.TOURS - 1:02}")
        self.assertFalse(any(t["etat"] == "chantier" for t in q["tours"]))

    def test_chaque_tour_garde_sa_parcelle(self):
        rows = []
        for i in range(ville.TOURS):
            rows += ecoutes(f"Artiste {i:02}", 100 - i * 5, 40)
        avant = {t["ak"]: t["parcelle"] for t in self.quartier(rows)["tours"]}
        # Le dernier dépasse tout le monde, un nouveau venu entre : les autres ne bougent pas
        rows += ecoutes(f"Artiste {ville.TOURS - 1:02}", 300, 3)
        rows += ecoutes("Revenante", 120, 30)
        apres = {t["ak"]: t["parcelle"] for t in self.quartier(rows)["tours"]}
        for ak, p in apres.items():
            if ak in avant:
                self.assertEqual(p, avant[ak], ak)
        sorti = (set(avant) - set(apres)).pop()
        self.assertEqual(apres["revenante"], avant[sorti], "le nouveau venu prend la parcelle libérée")
        self.assertEqual(json.loads(self.fichier.read_text(encoding="utf-8"))["parcelles"][avant[sorti]], "revenante")

    def test_lumiere_artiste_du_mois_et_oubli(self):
        rows = ecoutes("Aujourdhui", 30, 50, 0) + ecoutes("Semaine", 30, 50, 7) + ecoutes("Oubliee", 30, 100, 70) + ecoutes("Du Mois", 20, 50, 2)
        q = {t["artiste"]: t for t in self.quartier(rows, mois="dumois")["tours"]}
        self.assertEqual(q["Aujourdhui"]["lumiere"], 1.0)
        self.assertAlmostEqual(q["Semaine"]["lumiere"], 0.5, places=2)
        self.assertEqual(q["Oubliee"]["etat"], "oublie")
        self.assertEqual(q["Oubliee"]["lumiere"], 0)
        self.assertEqual(q["Du Mois"]["etat"], "mois")

    def test_la_version_ne_change_que_si_ce_qui_se_voit_change(self):
        rows = ecoutes("Un", 30, 40, 1) + ecoutes("Deux", 20, 40, 1)
        a = ville.artistes(NOW, rows=rows, mois="", fichier=self.fichier)
        b = ville.artistes(NOW + 60, rows=rows, mois="", fichier=self.fichier)
        self.assertEqual(a["version"], b["version"])
        c = ville.artistes(NOW, rows=rows + ecoutes("Deux", 30, 3), mois="", fichier=self.fichier)
        self.assertNotEqual(a["version"], c["version"])

    def test_sans_historique(self):
        q = self.quartier([])
        self.assertEqual(q["tours"], [])
        self.assertEqual(len(q["version"]), 10)

    def test_ville_json_abime(self):
        self.fichier.write_text("{pas du json", encoding="utf-8")
        q = self.quartier(ecoutes("Un", 30, 40))
        self.assertEqual([t["parcelle"] for t in q["tours"]], [0])


def match(i, jour, tier, acte="a1", mode="competitive", agent="Hush"):
    """Un match de valorant_history.json, il y a « jour » jours (avant NOW)."""
    from datetime import datetime, timezone
    at = datetime.fromtimestamp(NOW - jour * JOUR, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    return {"id": f"m{i}", "at": at, "tier": tier, "season_id": acte, "mode": mode, "agent": agent}


class AreneCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.fichier = Path(self.dir.name) / "ville.json"

    def tearDown(self):
        self.dir.cleanup()

    def arene(self, matchs):
        return ville.arene(NOW, {"rows": {m["id"]: m for m in matchs}}, self.fichier)

    def test_une_montee_c_est_un_nouveau_meilleur_rang_de_l_acte(self):
        ms = [match(0, 30, 12), match(1, 29, 13), match(2, 28, 12), match(3, 27, 13),   # Or 1 → Or 2, puis un aller-retour
              match(4, 26, 14), match(5, 25, 15, mode="unrated"),                        # Or 3 ; une non classée ne compte pas
              match(6, 10, 9, acte="a2"), match(7, 9, 10, acte="a2")]                     # nouvel acte : le placement ne compte pas
        self.assertEqual([(m["id"], m["tier"]) for m in ville.montees({m["id"]: m for m in ms})], [("m1", 13), ("m4", 14), ("m7", 10)])

    def test_statue_et_drapeaux(self):
        a = self.arene([match(0, 3, 12), match(1, 2, 13, agent="Clove"), match(2, 1, 13, agent="Clove")])
        self.assertEqual(a["statue"], {"agent": "Clove", "nom": "CLOVE", "slug": "clove"})   # ton agent du mois
        self.assertEqual([d["tier"] for d in a["drapeaux"]], [13])
        self.assertEqual(a["montees"], 1)

    def test_les_drapeaux_restent_meme_si_l_historique_raccourcit(self):
        self.arene([match(0, 3, 12), match(1, 2, 13), match(2, 1, 14)])
        a = self.arene([match(3, .5, 14)])                                               # l'historique a perdu ses vieux matchs
        self.assertEqual([d["tier"] for d in a["drapeaux"]], [13, 14])
        self.assertIn("drapeaux", json.loads(self.fichier.read_text(encoding="utf-8")))

    def test_pas_plus_de_drapeaux_que_le_toit_n_en_tient(self):
        ms = [match(i, 100 - i, 3 + i, acte=f"a{i // 20}") for i in range(80)]
        a = self.arene(ms)
        self.assertEqual(len(a["drapeaux"]), ville.DRAPEAUX_MAX)
        self.assertGreater(a["montees"], ville.DRAPEAUX_MAX)
        self.assertEqual(a["drapeaux"][-1]["tier"], 82, "les plus récents")

    def test_sans_match_ce_mois_ci(self):
        a = self.arene([match(0, 60, 12)])
        self.assertIsNone(a["statue"])
        b = self.arene([])
        self.assertEqual(b["drapeaux"], [])

    def test_la_version_ne_change_que_si_ce_qui_se_voit_change(self):
        a = self.arene([match(0, 3, 12), match(1, 2, 13)])
        b = self.arene([match(0, 3, 12), match(1, 2, 13), match(2, 1, 12)])          # un match de plus, rien de neuf à voir
        c = self.arene([match(0, 3, 12), match(1, 2, 13), match(2, 1, 14)])          # une montée de plus
        self.assertEqual(a["version"], b["version"])
        self.assertNotEqual(b["version"], c["version"])

    def test_historique_abime(self):
        self.fichier.write_text("{pas du json", encoding="utf-8")
        for h in ({}, {"rows": "non"}, {"rows": {"x": {"at": "jamais", "tier": "or", "mode": "competitive"}}}, [], "x"):
            a = ville.arene(NOW, h, self.fichier)
            self.assertEqual(a["drapeaux"], [])


class MairieCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.fichier = Path(self.dir.name) / "ville.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_un_arrete_par_jour_dans_l_ordre(self):
        liste = ["UN", "DEUX", "TROIS"]
        jour = lambda j, h=12: NOW - NOW % JOUR + j * JOUR + h * 3600 - 3600          # (heure locale à peu près, peu importe)
        vus = [ville.mairie(jour(j), self.fichier, liste) for j in range(5)]
        self.assertEqual([m["numero"] for m in vus], [1, 2, 3, 4, 5])
        self.assertEqual([m["texte"] for m in vus], ["UN", "DEUX", "TROIS", "UN", "DEUX"])
        self.assertEqual(ville.mairie(jour(4, 18), self.fichier, liste)["numero"], 5, "le même jour : le même arrêté")
        self.assertEqual(ville.mairie(jour(4, 18), self.fichier, liste)["version"], vus[4]["version"])

    def test_la_journee_commence_a_6_h(self):
        from datetime import datetime
        minuit = datetime(2026, 12, 12, 0, 30).timestamp()
        a = ville.mairie(minuit - 2 * 3600, self.fichier, ["A", "B"])              # 22 h 30
        b = ville.mairie(minuit + 3600, self.fichier, ["A", "B"])                  # 1 h 30 : toujours la veille
        c = ville.mairie(minuit + 6 * 3600, self.fichier, ["A", "B"])              # 6 h 30 : le jour suivant
        self.assertEqual((a["numero"], b["numero"], c["numero"]), (1, 1, 2))

    def test_le_fichier_des_arretes(self):
        liste = ville.arretes()
        self.assertGreaterEqual(len(liste), 30)
        for t in liste:
            self.assertLessEqual(len(t), ville.ARRETE_MAX)
            self.assertTrue(set(t) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .-',:!?"), t)
        self.assertEqual(ville.texte_pixel("Les loyers sont gelés jusqu’au printemps !"), "LES LOYERS SONT GELES JUSQU'AU PRINTEMPS !")

    def test_la_phrase_d_origine_pour_la_page_phospho(self):
        m = ville.mairie(NOW, self.fichier)
        self.assertTrue(m["phrase"])
        self.assertEqual(ville.texte_pixel(m["phrase"]), m["texte"])
        self.assertNotEqual(m["phrase"], m["texte"], "avec ses minuscules et ses accents")

    def test_sans_arretes_et_ville_json_abime(self):
        self.fichier.write_text("{pas du json", encoding="utf-8")
        m = ville.mairie(NOW, self.fichier, [])
        self.assertEqual((m["numero"], m["texte"]), (1, ""))


class BoulevardCase(unittest.TestCase):
    def matin(self, h):
        from datetime import datetime
        return datetime(2026, 12, 12, h, 0).timestamp()

    def test_le_kiosque_le_matin_qui_suit_une_lecon(self):
        nuit = self.matin(3)
        th = {"lecons": 7, "spectacle": {"n": 7, "at": nuit}}
        self.assertTrue(ville.boulevard(self.matin(9), th, {})["kiosque"])
        self.assertFalse(ville.boulevard(self.matin(15), th, {})["kiosque"], "l'après-midi : il n'y est plus")
        vieux = {"lecons": 7, "spectacle": {"n": 7, "at": nuit - 2 * JOUR}}
        self.assertFalse(ville.boulevard(self.matin(9), vieux, {})["kiosque"], "pas de leçon cette nuit")
        self.assertEqual(ville.boulevard(self.matin(9), th, {})["lecons"], 7)

    def test_la_couture_et_la_version(self):
        a = ville.boulevard(self.matin(15), {"lecons": 3}, {"couture": None})
        b = ville.boulevard(self.matin(15), {"lecons": 3}, {"couture": {"etape": 2, "nuits": 3}})
        self.assertEqual((a["couture"], b["couture"]), (False, True))
        self.assertNotEqual(a["version"], b["version"])
        self.assertEqual(a["version"], ville.boulevard(self.matin(16), {"lecons": 3}, {"couture": None})["version"])

    def test_donnees_absentes_ou_abimees(self):
        for th, dr in (({}, {}), ("x", None or "y"), ({"lecons": "7", "spectacle": "non"}, {"couture": 0})):
            b = ville.boulevard(self.matin(9), th, dr)
            self.assertEqual((b["lecons"], b["kiosque"], b["couture"]), (0, False, False))


class JardinsCase(unittest.TestCase):
    def ecoutes(self, jours):
        """Une écoute à midi, chacun de ces jours (en jours avant NOW)."""
        base = NOW - NOW % JOUR + 12 * 3600
        return [{"t": base - j * JOUR, "tk": "x", "ak": "a"} for j in jours]

    def test_ils_poussent_avec_les_jours_d_affilee_et_ne_meurent_pas(self):
        a = ville.jardins(NOW, self.ecoutes([10, 9, 8, 7]), [])                       # 4 jours d'affilée : 3 crans
        self.assertEqual(a["pousse"], 3)
        b = ville.jardins(NOW, self.ecoutes([10, 9, 8, 7, 5]), [])                    # un jour seul après une pause : rien de plus
        self.assertEqual(b["pousse"], 3)
        self.assertEqual(ville.jardins(NOW, self.ecoutes([10, 9, 8, 7, 5, 4]), [])["pousse"], 4)
        self.assertEqual(ville.jardins(NOW, self.ecoutes([1, 0]), [])["serie"], 2)
        self.assertEqual(ville.jardins(NOW, self.ecoutes([2, 1]), [])["serie"], 2, "pas encore écouté aujourd'hui : la série tient")
        self.assertEqual(ville.jardins(NOW, self.ecoutes([3, 2]), [])["serie"], 0)

    def test_l_allee_des_disques_d_or(self):
        d = ville.jardins(NOW, [], [{"semaine": "2026-11-30", "artiste": "Théodora", "titre": "Ko Tou"}, {"artist": "Beyoncé", "title": "Halo"}, "x"])
        self.assertEqual(d["disques"], [{"artiste": "THEODORA", "titre": "KO TOU"}, {"artiste": "BEYONCE", "titre": "HALO"}])
        beaucoup = ville.jardins(NOW, [], [{"artiste": f"A{i}"} for i in range(30)])
        self.assertEqual(len(beaucoup["disques"]), ville.DISQUES_MAX)
        self.assertEqual(beaucoup["disques"][-1]["artiste"], "A29", "les plus récents")

    def test_la_version_suit_ce_qui_se_voit(self):
        a = ville.jardins(NOW, self.ecoutes([2, 1]), [])
        self.assertEqual(a["version"], ville.jardins(NOW, self.ecoutes([2, 1]), [])["version"])
        self.assertNotEqual(a["version"], ville.jardins(NOW, self.ecoutes([3, 2, 1]), [])["version"])


if __name__ == "__main__":
    unittest.main()
