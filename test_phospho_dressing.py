"""Le dressing de Phospho : garde-robe, couture de nuit, choix du matin, choix de Hedi.
Lancer : python3 -m unittest test_phospho_dressing"""
import json
import re
import tempfile
import time
import unittest
from pathlib import Path

import phospho_dressing as dressing


def at(year, month, day, hour=12, minute=0):
    return time.mktime((year, month, day, hour, minute, 0, 0, 0, -1))


def ctx(now, **extra):
    d = time.localtime(now)
    base = {"mois": d.tm_mon, "jour_du_mois": d.tm_mday, "semaine": d.tm_wday, "heure": d.tm_hour,
            "niveau": "normal", "victoires": 0, "montee": False, "artiste": ""}
    base.update(extra)
    return base


class DressingCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.old = dressing.FILE
        dressing.FILE = Path(self.dir.name) / "phospho_dressing.json"
        dressing._cache["key"] = None

    def tearDown(self):
        dressing.FILE = self.old
        dressing._cache["key"] = None
        self.dir.cleanup()

    def coudre(self, nights, start=None):
        """Fait passer des nuits de couture, une par jour."""
        start = at(2026, 3, 1, 8) if start is None else start
        return [dressing.nuit(start + i * 86400) for i in range(nights)]


class Catalogue(DressingCase):
    def test_identifiants_uniques_et_textes_complets(self):
        ids = [row["id"] for row in dressing.CATALOGUE]
        self.assertEqual(len(ids), len(set(ids)))
        for row in dressing.CATALOGUE:
            self.assertIn(row["origine"], ("base", "evenement", "couture"))
            self.assertTrue(row["nom"] and row["histoire"] and row["raisons"], row["id"])
            if row["origine"] != "base":
                self.assertTrue(row.get("annonce"), row["id"] + " : une tenue qui arrive s'annonce")

    def test_les_tenues_demandees_par_hedi_sont_dans_la_base(self):
        for wanted in ("panthere", "costume", "salopette"):
            self.assertIn(wanted, dressing.BASE)

    def test_le_programme_de_couture_suit_le_catalogue(self):
        for project in dressing.COUTURE:
            self.assertEqual(dressing._BY_ID[project["id"]]["origine"], "couture")
            self.assertEqual(len(project["carnet"]), project["nuits"], project["id"])
        sewn = [row["id"] for row in dressing.CATALOGUE if row["origine"] == "couture"]
        self.assertEqual(sorted(sewn), sorted(p["id"] for p in dressing.COUTURE))

    def test_pas_de_tiret_long_dans_les_phrases(self):
        text = json.dumps([dressing.CATALOGUE, dressing.COUTURE], ensure_ascii=False)
        self.assertNotIn("—", text)

    def test_la_page_dessine_les_memes_tenues(self):
        source = Path(__file__).with_name("ui") / "phospho" / "tenues.js"
        if not source.exists():
            self.skipTest("ui/phospho/tenues.js absent")
        text = source.read_text(encoding="utf-8")
        block = text[text.index("const TENUES = {"):text.index("// ── Fin des tenues")]
        drawn = set(re.findall(r"^\s{4}(\w+): \{", block, re.M))
        self.assertEqual(drawn, {row["id"] for row in dressing.CATALOGUE})


class Couture(DressingCase):
    def test_une_nuit_par_seize_heures(self):
        start = at(2026, 3, 1, 8)
        self.assertEqual(dressing.nuit(start)["etape"], 1)
        self.assertIsNone(dressing.nuit(start + 3600))
        self.assertEqual(dressing.nuit(start + dressing.ECART)["etape"], 2)

    def test_le_projet_fini_arrive_dans_la_garde_robe(self):
        rows = self.coudre(3)
        self.assertEqual([row["id"] for row in rows], ["echarpe"] * 3)
        self.assertTrue(rows[-1].get("fini"))
        state = dressing._state()
        self.assertEqual(dressing.cousues(state["nuits"]), ["echarpe"])
        self.assertEqual(state["nouveau"], ["echarpe"])
        self.assertIn("echarpe", dressing.garde_robe(state, ctx(at(2026, 3, 4))))

    def test_le_programme_avance_puis_s_arrete(self):
        total = sum(p["nuits"] for p in dressing.COUTURE)
        rows = self.coudre(total)
        self.assertTrue(all(rows))
        self.assertEqual(dressing.cousues(dressing._state()["nuits"]), [p["id"] for p in dressing.COUTURE])
        self.assertIsNone(dressing.prochain(dressing._state()["nuits"]))
        self.assertIsNone(dressing.nuit(at(2026, 6, 1)))

    def test_un_essai_ne_bloque_pas_la_vraie_nuit(self):
        start = at(2026, 3, 1, 8)
        self.assertTrue(dressing.nuit(start, force=True)["essai"])
        self.assertEqual(dressing.nuit(start + 60)["etape"], 2)

    def test_fichier_abime(self):
        dressing.FILE.write_text("{pas du json", encoding="utf-8")
        dressing._cache["key"] = None
        self.assertEqual(dressing.view(at(2026, 3, 1), ctx(at(2026, 3, 1)))["tenue"]["par"], "phospho")


class Arrivees(DressingCase):
    def test_au_debut_seulement_la_base(self):
        now = at(2026, 3, 10)
        self.assertEqual(dressing.garde_robe(dressing._state(), ctx(now)), dressing.BASE)

    def test_pull_de_noel_seulement_en_decembre(self):
        december, january = at(2026, 12, 9), at(2027, 1, 9)
        self.assertEqual(dressing.observe(december, ctx(december)), ["noel"])
        self.assertEqual(dressing.observe(december + 60, ctx(december + 60)), [])
        self.assertIn("noel", dressing.garde_robe(dressing._state(), ctx(december)))
        self.assertNotIn("noel", dressing.garde_robe(dressing._state(), ctx(january)))

    def test_maillot_couronne_et_sweat_du_mois(self):
        now = at(2026, 3, 10)
        self.assertEqual(dressing.observe(now, ctx(now, victoires=2)), [])
        self.assertEqual(dressing.observe(now, ctx(now, victoires=3)), ["maillot"])
        self.assertEqual(dressing.observe(now, ctx(now, montee=True)), ["couronne"])
        self.assertEqual(dressing.observe(now, ctx(now, artiste="Kendrick Lamar")), ["merch"])
        owned = dressing.garde_robe(dressing._state(), ctx(now))
        self.assertIn("maillot", owned)
        self.assertIn("couronne", owned)
        self.assertNotIn("merch", owned)                       # pas d'artiste du mois dans ce contexte
        self.assertIn("merch", dressing.garde_robe(dressing._state(), ctx(now, artiste="Kendrick Lamar")))


class ChoixDuMatin(DressingCase):
    def test_le_choix_ne_change_pas_dans_la_journee(self):
        morning = at(2026, 3, 10, 9)
        first = dressing.du_jour(morning, ctx(morning))
        self.assertEqual(first["par"], "phospho")
        self.assertIn(first["id"], dressing.BASE)
        self.assertNotEqual(first["id"], "pyjama")
        later = at(2026, 3, 10, 18)
        self.assertEqual(dressing.du_jour(later, ctx(later, niveau="ronchon")), first)

    def test_pyjama_la_nuit_et_la_journee_commence_a_six_heures(self):
        evening = at(2026, 3, 10, 23, 30)
        self.assertEqual(dressing.du_jour(evening, ctx(evening))["id"], "pyjama")
        small = at(2026, 3, 11, 2)
        self.assertEqual(dressing.du_jour(small, ctx(small))["id"], "pyjama")
        self.assertEqual(dressing.jour(small), "2026-03-10")
        self.assertEqual(dressing.jour(at(2026, 3, 11, 6, 30)), "2026-03-11")

    def test_hedi_impose_jusqu_au_lendemain_matin(self):
        now = at(2026, 3, 10, 15)
        self.assertTrue(dressing.imposer("costume", now, ctx(now)))
        self.assertEqual(dressing.du_jour(now, ctx(now)), {"id": "costume", "raison": dressing.PAR_HEDI, "par": "hedi"})
        night = at(2026, 3, 11, 1)
        self.assertEqual(dressing.du_jour(night, ctx(night))["id"], "costume")    # pas de pyjama : Hedi a choisi
        tomorrow = at(2026, 3, 11, 9)
        self.assertEqual(dressing.du_jour(tomorrow, ctx(tomorrow))["par"], "phospho")

    def test_hedi_rend_le_choix(self):
        now = at(2026, 3, 10, 15)
        before = dressing.du_jour(now, ctx(now))
        dressing.imposer("panthere", now, ctx(now))
        self.assertTrue(dressing.imposer(None, now, ctx(now)))
        self.assertEqual(dressing.du_jour(now, ctx(now)), before)

    def test_tenue_inconnue_ou_pas_encore_arrivee(self):
        now = at(2026, 3, 10, 15)
        self.assertFalse(dressing.imposer("smoking", now, ctx(now)))
        self.assertFalse(dressing.imposer("cape", now, ctx(now)))
        self.assertFalse(dressing.imposer(3, now, ctx(now)))

    def test_il_met_la_tenue_neuve_tout_de_suite(self):
        now = at(2026, 3, 10, 15)
        dressing.du_jour(now, ctx(now))
        dressing.observe(now, ctx(now, victoires=3))
        worn = dressing.du_jour(now, ctx(now, victoires=3))
        self.assertEqual((worn["id"], worn["raison"]), ("maillot", dressing.ETRENNE))

    def test_le_contexte_pousse_certaines_tenues(self):
        owned = dressing.BASE
        picks = lambda **extra: [dressing.choisir(f"2026-03-{d:02d}", owned, {"niveau": "normal", **extra})[0]
                                 for d in range(1, 29)]
        self.assertGreater(picks(niveau="ronchon").count("noir"), picks().count("noir"))
        self.assertGreater(picks(semaine=0).count("costume"), picks().count("costume"))
        self.assertGreater(picks(semaine=5).count("salopette"), picks().count("salopette"))
        self.assertEqual(picks().count("pyjama"), 0)           # le pyjama de jour, c'est le dimanche seulement
        self.assertEqual(dressing.choisir("2026-03-01", owned, {}), dressing.choisir("2026-03-01", owned, {}))

    def test_rarement_la_meme_deux_jours_de_suite(self):
        owned = dressing.BASE
        same = sum(dressing.choisir(f"2026-04-{d:02d}", owned, {"niveau": "normal"}, hier="sweat")[0] == "sweat"
                   for d in range(1, 31))
        self.assertLess(same, 4)


class Bas(DressingCase):
    def test_un_kilt_certains_matins_et_toujours_le_meme_ce_jour_la(self):
        days = [at(2026, 3, d, 10) for d in range(1, 31)]
        picks = [dressing.bas_du_jour(n, "sweat")["id"] for n in days]
        kilts = [p for p in picks if p != "pantalon"]
        self.assertTrue(3 <= len(kilts) <= 20, picks)
        self.assertEqual(picks, [dressing.bas_du_jour(n, "sweat")["id"] for n in days])
        self.assertTrue(set(kilts) <= set(dressing.BAS))

    def test_hedi_choisit_le_bas(self):
        now = at(2026, 3, 10, 15)
        self.assertTrue(dressing.imposer_bas("kilt-mixte", now))
        self.assertEqual(dressing.bas_du_jour(now, "costume")["id"], "kilt-mixte")
        self.assertEqual(dressing.bas_du_jour(now, "costume")["par"], "hedi")
        self.assertEqual(dressing.bas_du_jour(now, "pyjama")["id"], "pantalon")   # jamais de kilt avec le pyjama
        self.assertEqual(dressing.bas_du_jour(at(2026, 3, 11, 9), "costume")["par"], "phospho")
        self.assertFalse(dressing.imposer_bas("jupe", now))
        self.assertTrue(dressing.imposer_bas(None, now))
        self.assertEqual(dressing.bas_du_jour(now, "costume")["par"], "phospho")

    def test_la_vue_donne_le_bas(self):
        now = at(2026, 3, 10, 15)
        dressing.imposer_bas("kilt-rouge", now)
        seen = dressing.view(now, ctx(now))
        self.assertEqual(seen["bas"]["id"], "kilt-rouge")
        self.assertEqual([b["id"] for b in seen["bas_choix"]], list(dressing.BAS))


class Vue(DressingCase):
    def test_la_surprise_reste_entiere(self):
        now = at(2026, 3, 10, 15)
        dressing.nuit(now - 3600)
        seen = dressing.view(now, ctx(now))
        self.assertEqual([row["id"] for row in seen["garde_robe"]], dressing.BASE)
        self.assertEqual(seen["a_venir"], len(dressing.CATALOGUE) - len(dressing.BASE))
        self.assertEqual(seen["couture"], {"etape": 1, "nuits": 3})
        self.assertEqual(seen["carnet"], [])
        text = json.dumps(seen, ensure_ascii=False).lower()
        for secret in ("écharpe", "bonnet", "cape", "couronne", "maillot"):
            self.assertNotIn(secret, text)

    def test_annonce_puis_carnet(self):
        self.coudre(3)
        now = at(2026, 3, 4, 10)
        seen = dressing.view(now, ctx(now))
        self.assertEqual(seen["annonce"]["id"], "echarpe")
        self.assertEqual(seen["tenue"]["id"], "echarpe")
        self.assertEqual([row["texte"] for row in seen["carnet"]], dressing._COUTURE["echarpe"]["carnet"])
        self.assertEqual(seen["cousues"], 1)
        self.assertTrue(dressing.dit("echarpe"))
        self.assertFalse(dressing.dit("echarpe"))
        again = dressing.view(now, ctx(now))
        self.assertIsNone(again["annonce"])
        self.assertEqual(again["tenue"]["id"], "echarpe")      # il la garde pour la journée

    def test_nom_de_l_artiste_sur_le_sweat(self):
        now = at(2026, 3, 10, 15)
        seen = dressing.view(now, ctx(now, artiste="Godspeed You! Black Emperor"))
        self.assertLessEqual(len(seen["artiste"]), dressing.ARTISTE_MAX)
        self.assertTrue(seen["artiste"].startswith("GODSPEED"))
        self.assertIn("merch", [row["id"] for row in seen["garde_robe"]])

    def test_ligne_pour_son_cerveau(self):
        now = at(2026, 3, 10, 15)
        dressing.imposer("salopette", now, ctx(now))
        real = dressing.contexte
        dressing.contexte = lambda moment: ctx(now)
        try:
            real_time = time.time
            time.time = lambda: now
            try:
                line = dressing.for_prompt()
            finally:
                time.time = real_time
        finally:
            dressing.contexte = real
        self.assertIn("la salopette", line)
        self.assertIn("Hedi l'a choisie", line)


if __name__ == "__main__":
    unittest.main()
