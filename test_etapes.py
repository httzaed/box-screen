"""Les étapes de ton écoute (etapes.py) : paliers, comptes, séries de jours, une seule fois, jamais en partie.
Lancer : python3 -m unittest test_etapes
Jamais ton vrai historique ni le vrai boîtier ici : écoutes fabriquées, fichiers temporaires."""
import json
import random
import sys
import tempfile
import threading
import tomllib
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import etapes as et
import wrapped

MIDI = datetime(2026, 12, 11, 13, 0).timestamp()        # vendredi 11 décembre, 13 h
JOUR = 86400


def ecoute(t, titre="Witchy", artiste="Kaytranada", duree=200):
    return {"t": round(t), "end": round(t) + 180, "artist": artiste, "title": titre, "src": "youtube",
            "app": "youtube", "listened": 180.0, "duration": duree, "max_pos": duree, "bpm": None, "lyrics": None}


def historique(n_witchy, debut=MIDI - 20 * JOUR, pas=600, autres=1):
    """n_witchy écoutes de Witchy (et quelques autres morceaux de Kaytranada : c'est bien un musicien)."""
    plays = [ecoute(debut + i * pas) for i in range(n_witchy)]
    plays += [ecoute(debut - (k + 1) * pas, titre=f"Autre {k}") for k in range(autres)]
    return sorted(plays, key=lambda r: r["t"])


def etapes_de(plays, rec):
    return et.trouver(wrapped._prepare(plays + [rec]), rec)


class Paliers(unittest.TestCase):
    def test_paliers(self):
        self.assertEqual([n for n in range(1, 701) if et.palier("morceau", n)], [50, 100, 200, 300, 400, 500, 600, 700])
        self.assertEqual([n for n in range(1, 2001) if et.palier("artiste", n)], [100, 250, 500, 1000, 1500, 2000])
        self.assertEqual([n for n in range(1, 3001) if et.palier("total", n)], [1000, 2000, 3000])
        self.assertEqual([n for n in range(1, 601) if et.palier("jours", n)],
                         [7, 14, 30, 50, 100, 150, 200, 250, 300, 365, 400, 500, 600])
        for mauvais in (0, -100, 100.0, None, "100"):
            self.assertFalse(et.palier("morceau", mauvais))
        self.assertFalse(et.palier("inconnu", 100))

    def test_prochain(self):
        self.assertEqual(et.prochain("morceau", 49), 50)
        self.assertEqual(et.prochain("morceau", 50), 100)
        self.assertEqual(et.prochain("jours", 18), 30)
        self.assertEqual(et.prochain("total", 2742), 3000)

    def test_la_journee_commence_a_6_h(self):
        nuit = datetime(2026, 12, 11, 2, 30).timestamp()
        self.assertEqual(et.jour(nuit), datetime(2026, 12, 10).date())
        self.assertEqual(et.jour(datetime(2026, 12, 11, 6, 0).timestamp()), datetime(2026, 12, 11).date())
        j = datetime(2026, 12, 11).date()
        self.assertEqual(et.serie({j, j - timedelta(days=1), j - timedelta(days=3)}, j), 2)
        self.assertEqual(et.serie(set(), j), 0)


class Trouver(unittest.TestCase):
    def test_la_100e_ecoute_d_un_morceau(self):
        plays = historique(99)
        e = etapes_de(plays, ecoute(MIDI))
        self.assertEqual([x["cle"] for x in e], ["morceau|kaytranada|witchy|100"])
        self.assertEqual(e[0]["texte"], "100e écoute de «\u00a0Witchy\u00a0»")
        self.assertEqual(et.boitier(e[0]["texte"]), "100e écoute de «Witchy»")      # le boîtier coupe sur toutes les espaces
        self.assertTrue(e[0]["sous_titre"].startswith("Kaytranada · première écoute le "))
        self.assertEqual(e[0]["valeurs"], {"n": 100, "titre": "Witchy", "artiste": "Kaytranada"})
        self.assertEqual([x for x in etapes_de(plays[:-1], ecoute(MIDI)) if x["sorte"] == "morceau"], [])  # 99e

    def test_artiste(self):
        plays = historique(98, autres=1)                                              # 99 de l'artiste
        e = {x["sorte"]: x for x in etapes_de(plays, ecoute(MIDI, titre="Nouveau"))}
        self.assertEqual(e["artiste"]["texte"], "Kaytranada : 100 écoutes")
        self.assertIn("3 morceaux différents", e["artiste"]["sous_titre"])
        self.assertNotIn("morceau", e)

    def test_total_pile_sur_mille(self):
        plays = [ecoute(MIDI - JOUR - i * 60, titre=f"M{i % 300}") for i in range(999)]
        e = {x["sorte"]: x for x in etapes_de(plays, ecoute(MIDI, titre="M5"))}
        self.assertEqual(e["total"]["texte"], "1000 morceaux écoutés")
        self.assertIn("le 1000e : «\u00a0M5\u00a0», Kaytranada", e["total"]["sous_titre"])

    def test_jours_d_affilee_a_la_premiere_ecoute_du_jour(self):
        plays = [ecoute(MIDI - k * JOUR, titre=f"M{k}") for k in range(1, 7)]     # 6 jours avant aujourd'hui
        e = etapes_de(plays, ecoute(MIDI, titre="M9"))
        self.assertEqual([x["texte"] for x in e if x["sorte"] == "jours"], ["7 jours de musique d'affilée"])
        plays.append(ecoute(MIDI, titre="M9"))
        self.assertEqual([x for x in etapes_de(plays, ecoute(MIDI + 600, titre="M8")) if x["sorte"] == "jours"], [])

    def test_une_ecoute_a_2_h_compte_pour_la_veille(self):
        veille = datetime(2026, 12, 10, 12, 0).timestamp()
        plays = [ecoute(veille - k * JOUR, titre=f"M{k}") for k in range(1, 7)] + [ecoute(veille, titre="M0")]
        nuit = datetime(2026, 12, 11, 2, 0).timestamp()
        self.assertEqual([x for x in etapes_de(plays, ecoute(nuit, titre="M7")) if x["sorte"] == "jours"], [])

    def test_pas_de_la_musique_rien(self):
        plays = [ecoute(MIDI - i * 600, titre=f"Débat {i}", artiste="franceinfo") for i in range(99)]
        self.assertEqual(etapes_de(plays, ecoute(MIDI, titre="Débat 0", artiste="franceinfo")), [])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(et, "FICHIER", self.tmp / "etapes.json"))
        self.partie = self.enterContext(mock.patch.object(et, "_en_partie", return_value=False))
        self.montre = self.enterContext(mock.patch.object(et, "montrer"))
        self.plays = historique(99)
        self.enterContext(mock.patch.object(wrapped, "load_history", side_effect=lambda: list(self.plays)))
        self.cur = {"artist": "Kaytranada", "title": "Witchy", "duration": 200, "src": "youtube", "app": "youtube"}


class EnDirect(Base):
    def test_montree_une_seule_fois(self):
        neuves = et.ecoute_qui_compte(self.cur, MIDI, now=MIDI + 30, rng=random.Random(1))
        self.assertEqual([e["cle"] for e in neuves], ["morceau|kaytranada|witchy|100"])
        self.assertIn("Witchy", neuves[0]["phrase"])
        self.montre.assert_called_once()
        self.assertEqual(et.ecoute_qui_compte(self.cur, MIDI, now=MIDI + 60), [])      # même étape : déjà vue
        self.montre.assert_called_once()
        data = et.lire()
        self.assertEqual(list(data["vues"]), ["morceau|kaytranada|witchy|100"])
        self.assertEqual((data["attente"], len(data["dernieres"])), ([], 1))

    def test_en_partie_elle_attend_la_fin_du_match(self):
        self.partie.return_value = True
        self.assertEqual(len(et.ecoute_qui_compte(self.cur, MIDI, now=MIDI + 30)), 1)
        self.montre.assert_not_called()
        self.assertEqual(len(et.lire()["attente"]), 1)                                 # gardée, même après un redémarrage
        self.assertEqual(et.livrer(), [])
        self.partie.return_value = False
        self.assertEqual(len(et.livrer()), 1)
        self.montre.assert_called_once()
        self.assertEqual(et.livrer(), [])

    def test_un_fichier_abime_ne_casse_rien(self):
        et.FICHIER.write_text("{pas du json", encoding="utf-8")
        self.assertEqual(len(et.ecoute_qui_compte(self.cur, MIDI, now=MIDI + 30)), 1)


class Montrer(unittest.TestCase):
    def test_boitier_dashboard_et_led(self):
        panel = types.SimpleNamespace(push=mock.Mock())
        led = types.SimpleNamespace(effet=mock.Mock())
        diffuser = mock.Mock()
        e = {"cle": "morceau|x|100", "sorte": "morceau", "n": 100, "texte": "100e écoute de «\u00a0X\u00a0»",
             "sous_titre": "Y", "phrase": "Bravo, Hedi ?", "valeurs": {}}
        with mock.patch.dict(sys.modules, {"panel_alerts": panel, "led_fans": led}), \
                mock.patch.object(et, "_diffuser", diffuser), mock.patch("builtins.print"):
            et.montrer(e)
        panel.push.assert_called_once_with("100e écoute de «X»", "Étape", "epic", et.VIE_MS,
                                           key="etape:morceau|x|100", cooldown_ms=3600000)
        diffuser.assert_called_once_with("etape", {"cle": "morceau|x|100", "sorte": "morceau", "n": 100,
                                                   "texte": "100e écoute de «\u00a0X\u00a0»", "sous_titre": "Y",
                                                   "phrase": "Bravo, Hedi ?", "essai": None})
        led.effet.assert_called_once_with("or")

    def test_essai_avec_tes_morceaux_les_plus_ecoutes_l_un_apres_l_autre(self):
        plays = historique(42) + [ecoute(MIDI - 40 * JOUR + i, titre="Second") for i in range(5)]
        with mock.patch.object(wrapped, "load_history", return_value=plays), \
                mock.patch.object(et, "_essais", [0]), mock.patch.object(et, "montrer") as montre:
            textes = [et.essai(rng=random.Random(0)) for _ in range(4)]
        self.assertEqual([d["texte"] for d in textes],
                         ["42e écoute de «\u00a0Witchy\u00a0»", "5e écoute de «\u00a0Second\u00a0»",
                          "1e écoute de «\u00a0Autre 0\u00a0»", "42e écoute de «\u00a0Witchy\u00a0»"])
        self.assertTrue(all(d["essai"] for d in textes))
        self.assertEqual(montre.call_count, 4)


class Phrases(unittest.TestCase):
    def test_chaque_sorte_a_ses_phrases_et_elles_se_remplissent(self):
        data = tomllib.loads(et.PHRASES.read_text(encoding="utf-8"))
        valeurs = {"n": 100, "titre": "Witchy", "artiste": "Kaytranada", "morceaux": 12}
        for sorte in ("morceau", "artiste", "total", "jours"):
            self.assertTrue(data[sorte], sorte)
            for p in data[sorte]:
                texte = p.format(**valeurs)
                self.assertNotIn("{", texte)
                self.assertNotIn("—", texte)
                self.assertTrue(texte.endswith("?") or "Hedi" in texte, texte)       # ses tics, voulus par Hedi


class SuiviDesEcoutes(unittest.TestCase):
    """wrapped.Tracker prévient on_compte une fois, quand l'écoute passe 30 s."""

    def test_on_compte_a_30_s(self):
        horloge = [1000.0]
        appels, fini = [], threading.Event()

        def on_compte(cur, debut):
            appels.append((cur["title"], cur.get("lyrics"), debut))
            fini.set()
        tr = wrapped.Tracker()
        tr.on_compte = on_compte
        morceau = {"src": "youtube", "app": "youtube", "artist": "Kaytranada", "title": "Witchy", "position": 0,
                   "duration": 200, "vid": None}
        with mock.patch.object(wrapped.time, "monotonic", side_effect=lambda: horloge[0]), \
                mock.patch.object(wrapped.Tracker, "_now_playing", staticmethod(lambda: dict(morceau))), \
                mock.patch.object(wrapped.Tracker, "_sample_extras"):
            tr.last_tick = horloge[0]
            for _ in range(20):                                 # 40 s, 2 s par tour
                horloge[0] += 2
                morceau["position"] += 2
                tr.tick()
        self.assertTrue(fini.wait(2))
        self.assertEqual(len(appels), 1)
        self.assertEqual(appels[0][:2], ("Witchy", None))
        self.assertTrue(tr.play["counted"])


if __name__ == "__main__":
    unittest.main()
