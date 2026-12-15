"""Jeu de rythme (rythme.py) : notes allégées, niveaux, notation, calibrage, déroulé d'une partie, clavier.
Lancer : python3 -m unittest test_rythme"""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import rythme
from rythme import Juge, notes, niveau

T0 = 1000.0             # l'horloge monotonic quand le morceau commence


def analyse():
    # 120 BPM, 120 s, mesures de 4 temps. Grosse caisse sur les temps 1 et 3, plus une entre le 3e et le 4e temps
    # une mesure sur deux. Caisse claire sur les temps 2 et 4 ; l'analyse en « entend » aussi sur le temps 1
    # (la grosse caisse qui déborde), et quelques coups au hasard hors de la grille.
    temps = [i * 0.5 for i in range(240)]
    kicks = sorted([t for i, t in enumerate(temps) if i % 4 in (0, 2)]
                   + [t + 0.25 for i, t in enumerate(temps) if i % 8 == 2])
    caisses = sorted([t for i, t in enumerate(temps) if i % 4 in (1, 3)] + [t for i, t in enumerate(temps) if i % 4 == 0]
                     + [0.37 + 7.3 * k for k in range(15)])
    return {"tempo": 120.0, "tempo_stable": 0.02, "duree": 120.0, "temps": temps, "mesures": temps[::4],
            "kicks": kicks, "caisses": caisses,
            "parties": [{"debut": 0.0, "fin": 16.0, "lettre": "A", "nom": "intro", "energie": 0.3},
                        {"debut": 16.0, "fin": 48.0, "lettre": "B", "nom": "refrain", "energie": 0.8},
                        {"debut": 48.0, "fin": 120.0, "lettre": "C", "nom": "couplet", "energie": 0.5}],
            "drops": [{"t": 64.0}], "montees": [[56.0, 64.0]], "coupures": [[40.0, 42.0]]}


class Calage:
    """Fausse horloge du lecteur : le morceau a commencé à T0."""
    base = -T0

    def __init__(self, a):
        self.kicks = a["kicks"]
        self.temps = a.get("temps")


class Monde:
    def __init__(self, cle="artiste|titre", a=None):
        self.a = a or analyse()
        self.cle_lue = cle
        self.cale = True
        self.kick_ev = None
        self.lances = []
        self.partie = False

    def cle(self):
        return self.cle_lue

    def calage(self):
        return Calage(self.a) if self.cale else None

    def kick(self):
        return self.kick_ev

    def lancer(self, vid):
        self.lances.append(vid)

    def morceau_en_cours(self):
        return {"cle": self.cle_lue, "artist": "Artiste", "title": "Titre", "vid": "abcdefghijk"} if self.cle_lue else None

    def analyse(self, cle):
        return self.a if cle == "artiste|titre" else None

    def index(self):
        return {"artiste|titre": {"artist": "Artiste", "title": "Titre", "source": "abcdefghijk", "date": 1.0, "tempo": 120.0}}

    def extrait(self, cle):
        return "123456"

    def en_partie(self):
        return self.partie

    def moment(self):
        return {"partie": "refrain"}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        fichier = Path(self.dir.name) / "rythme.json"
        # SANS_PAGE : dans les tests, la page ne lit pas l'état ; sauf dans test_page_partie_abandonnee
        self.p = [patch.object(rythme, "FILE", fichier), patch.object(rythme, "_jeu", None),
                  patch.object(rythme, "JOURNAL", Path(self.dir.name) / "rythme_journal.jsonl"),
                  patch.object(rythme, "SANS_PAGE", 1e9)]
        self.voice = Mock()                       # jamais la vraie voix dans les tests (bilan à voix haute)
        self.p.append(patch.dict(sys.modules, phospho_voice=self.voice))
        for p in self.p:
            p.start()
        rythme._niveaux.clear()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.dir.cleanup()


class TestNotes(Base):
    def test_parties_calmes_seulement_le_coeur_du_groove(self):
        ns = notes(analyse())
        entre = lambda n: abs((n["t"] % 0.5) - 0.25) < 1e-6
        self.assertFalse([n for n in ns if n["t"] < 16 and entre(n)], "intro : pas la grosse caisse d'une mesure sur deux")
        self.assertTrue([n for n in ns if 16 <= n["t"] < 40 and entre(n) and n["p"] == "W"], "refrain : elle y est")
        self.assertTrue(all(abs(n["t"] * 4 - round(n["t"] * 4)) < 1e-6 for n in ns), "toutes les notes sur la grille")

    def test_caisse_claire_seulement_sans_grosse_caisse(self):
        a = analyse()
        ns = notes(a)
        d = [n["t"] for n in ns if n["p"] == "D" and not n["drop"] and not 56 <= n["t"] < 64]
        self.assertTrue(d)
        self.assertTrue(all(round(t / 0.5) % 4 in (1, 3) for t in d), "D seulement sur les temps 2 et 4")
        self.assertFalse(set(d) & set(a["kicks"]), "jamais de D là où il y a une grosse caisse")
        self.assertFalse([t for t in d if abs(t * 4 - round(t * 4)) > 1e-6], "les coups au hasard ne deviennent pas des notes")

    def test_grosse_caisse_sur_chaque_temps_caisse_claire_sur_2_et_4(self):
        # « Four on the floor » : grosse caisse sur chaque temps, et l'analyse entend une caisse claire partout
        # (la grosse caisse qui déborde). D sur les temps 2 et 4, W sur 1 et 3, jamais ensemble.
        temps = [i * 0.5 for i in range(240)]
        a = {"tempo_stable": 0.02, "duree": 120.0, "temps": temps, "mesures": temps[::4], "kicks": temps, "caisses": temps,
             "parties": [{"debut": 0.0, "fin": 120.0, "lettre": "A", "nom": "refrain", "energie": 0.8}]}
        ns = notes(a)
        w = {n["t"] for n in ns if n["p"] == "W"}
        d = {n["t"] for n in ns if n["p"] == "D"}
        self.assertTrue(w and d)
        self.assertFalse(w & d, "pas d'accords")
        self.assertTrue(all(round(t / 0.5) % 4 in (1, 3) for t in d))
        self.assertTrue(all(round(t / 0.5) % 4 in (0, 2) for t in w))

    def test_clap_une_fois_par_mesure(self):
        # Comme Witchy : grosse caisse sur chaque temps, clap sur le 4e temps seulement
        temps = [i * 0.5 for i in range(240)]
        a = {"tempo_stable": 0.02, "duree": 120.0, "temps": temps, "mesures": temps[::4], "kicks": temps,
             "caisses": [t for i, t in enumerate(temps) if i % 4 == 3],
             "parties": [{"debut": 0.0, "fin": 120.0, "lettre": "A", "nom": "refrain", "energie": 0.8}]}
        ns = notes(a)
        d = [n["t"] for n in ns if n["p"] == "D"]
        self.assertTrue(d)
        self.assertTrue(all(round(t / 0.5) % 4 == 3 for t in d))
        self.assertTrue([n for n in ns if n["p"] == "W"])

    def test_ecart_minimum_par_piste(self):
        for p in ("W", "D"):
            ts = [n["t"] for n in notes(analyse()) if n["p"] == p and not n["drop"]]
            self.assertTrue(all(b - a >= rythme.ECART - 1e-9 for a, b in zip(ts, ts[1:])))

    def test_coupure_vide_montee_et_drop(self):
        ns = notes(analyse())
        self.assertFalse([n for n in ns if 40 <= n["t"] < 42], "rien sur la coupure")
        montee = [n for n in ns if 56 <= n["t"] < 64]
        self.assertTrue(montee and all(n["p"] == "D" for n in montee), "montée : caisse claire seule")
        premiere = [n for n in montee if n["t"] < 60]
        seconde = [n for n in montee if n["t"] >= 60]
        self.assertGreater(len(seconde), len(premiere), "elle accélère dans la seconde moitié")
        drop = [n for n in ns if n["drop"]]
        self.assertEqual(sorted(n["p"] for n in drop), ["D", "W"])
        self.assertTrue(all(n["t"] == 64.0 for n in drop))

    def test_niveau(self):
        peu = [{"t": i * 1.0, "p": "W"} for i in range(100)]
        beaucoup = [{"t": i * 0.2, "p": "W"} for i in range(500)]
        self.assertEqual(niveau(peu, 100)[0], "facile")
        self.assertEqual(niveau(beaucoup, 100)[0], "dur")
        self.assertEqual(niveau([], 100)[0], "facile")

    def test_analyse_fiable(self):
        self.assertTrue(rythme.fiable(analyse())[0])
        self.assertFalse(rythme.fiable({**analyse(), "tempo_stable": 0.2})[0], "tempo instable")
        r = random.Random(4)
        bruit = sorted(r.uniform(0, 120) for _ in range(300))
        self.assertFalse(rythme.fiable({**analyse(), "kicks": bruit, "caisses": bruit})[0], "coups hors de la grille")

    def test_catalogue_sans_les_analyses_pas_sures(self):
        m = Monde()
        bancal = {**analyse(), "tempo_stable": 0.3}
        m.index = lambda: {"artiste|titre": {"artist": "A", "title": "T", "source": "abcdefghijk", "date": 1.0},
                           "b|bancal": {"artist": "B", "title": "Bancal", "source": "bcdefghijkl", "date": 1.0}}
        m.analyse = lambda cle: analyse() if cle == "artiste|titre" else bancal if cle == "b|bancal" else None
        cat = rythme.catalogue(monde=m)
        self.assertEqual([x["cle"] for x in cat["morceaux"]], ["artiste|titre"])
        self.assertEqual(cat["de_cote"], 1)


class TestJuge(Base):
    def setUp(self):
        super().setUp()
        self.j = Juge([{"t": float(i), "p": "W", "drop": False} for i in range(1, 11)])

    def test_parfait_bien_faux(self):
        self.assertEqual(self.j.frappe(1.02, "W")["res"], "parfait")
        self.assertEqual(self.j.frappe(2.07, "W")["res"], "bien")
        self.assertEqual(self.j.frappe(3.2, "W")["res"], "faux")
        self.assertEqual(self.j.frappe(4.0, "D")["res"], "faux", "mauvaise touche")

    def test_une_note_ne_sert_qu_une_fois(self):
        self.assertEqual(self.j.frappe(1.0, "W")["res"], "parfait")
        self.assertEqual(self.j.frappe(1.01, "W")["res"], "faux")

    def test_notes_ratees_et_combo(self):
        for t in (1, 2, 3):
            self.j.frappe(t, "W")
        self.assertEqual(self.j.combo, 3)
        self.assertEqual(self.j.avancer(6.0), [3, 4])        # notes 4 et 5 passées sans frappe
        self.assertEqual(self.j.combo, 0)
        self.assertEqual(self.j.combo_max, 3)
        self.assertEqual(self.j.avancer(6.0), [], "une note n'est ratée qu'une fois")

    def test_taper_sans_arret_ne_gagne_pas(self):
        spam = Juge([{"t": float(i), "p": "W", "drop": False} for i in range(1, 11)])
        t = 0.9
        while t < 10.5:
            spam.frappe(round(t, 3), "W")
            t += 0.05
        spam.avancer(12)
        bon = Juge([{"t": float(i), "p": "W", "drop": False} for i in range(1, 11)])
        for i in range(1, 11):
            bon.frappe(i + 0.06, "W")                          # que des « bien »
        bon.avancer(12)
        self.assertGreater(bon.bilan()["precision"], spam.bilan()["precision"] + 30)

    def test_precision(self):
        for i in range(1, 11):
            self.j.frappe(float(i), "W")
        self.j.avancer(20)
        self.assertEqual(self.j.bilan()["precision"], 100.0)
        j = Juge([{"t": float(i), "p": "W", "drop": False} for i in range(1, 11)])
        for i in range(1, 6):
            j.frappe(float(i), "W")
        j.avancer(20)
        self.assertEqual(j.bilan()["precision"], 50.0)

    def test_exclure(self):
        self.j.exclure(0, 5.5)
        self.j.avancer(20)
        b = self.j.bilan()
        self.assertEqual(b["notes"], 5, "les notes exclues ne comptent pas")
        self.assertEqual(b["rates"], 5)


class TestRetard(Base):
    def test_mediane(self):
        r = random.Random(1)
        self.assertAlmostEqual(rythme.retard_de([0.06 + r.uniform(-0.015, 0.015) for _ in range(16)]), 0.06, delta=0.01)

    def test_trop_disperse_ou_trop_peu(self):
        r = random.Random(2)
        self.assertIsNone(rythme.retard_de([r.uniform(-0.2, 0.2) for _ in range(16)]))
        self.assertIsNone(rythme.retard_de([0.05] * 10))


class TestPartie(Base):
    def calibre(self, ms=50):
        rythme.ecrire({**rythme.lire(), "retard_partition": ms / 1000, "retard_oreille": ms / 1000})

    def test_refuse_en_partie_de_valorant(self):
        m = Monde()
        m.partie = True
        self.assertFalse(rythme.nouvelle(cle="artiste|titre", monde=m, now=T0)["ok"])

    def test_catalogue_lance_puis_decompte_puis_joue(self):
        self.calibre()
        m = Monde(cle=None)
        d = rythme.nouvelle(cle="artiste|titre", monde=m, now=T0)
        self.assertTrue(d["ok"])
        self.assertEqual(m.lances, ["abcdefghijk"], "la version YouTube analysée est lancée")
        self.assertFalse(d["calibrer"])
        self.assertTrue(d["notes"])
        rythme.tour(m, now=T0 + 1)
        self.assertEqual(rythme._jeu["etat"], "lancement")
        m.cle_lue = "artiste|titre"
        rythme.tour(m, now=T0 + 2)
        rythme.tour(m, now=T0 + 2.1)
        self.assertEqual(rythme._jeu["etat"], "decompte")
        self.assertAlmostEqual(rythme._jeu["depart"], 2.1 - 0.05 + rythme.DECOMPTE, msg="départ en heure entendue")
        rythme.tour(m, now=T0 + 5.2)
        self.assertEqual(rythme._jeu["etat"], "joue")
        # Une frappe juste sur une note, le retard retiré
        n = next(n for n in rythme._jeu["notes"] if n["t"] > 6 and n["p"] == "W")
        r = rythme.frappe(d["id"], "W", age_ms=10, monde=m, now=T0 + n["t"] + 0.05 + 0.01)
        self.assertEqual(r["res"], "parfait")
        e = rythme.etat(d["id"], 0, monde=m, now=T0 + n["t"] + 0.1)
        self.assertTrue(any(ev["type"] == "frappe" and ev["res"] == "parfait" for ev in e["evenements"]))
        self.assertAlmostEqual(e["s"], n["t"] + 0.1 - 0.05, places=3, msg="la page reçoit l'heure entendue (retard retiré)")

    def test_video_reconnue_meme_si_le_nom_differe(self):
        self.calibre()
        m = Monde(cle=None)
        rythme.nouvelle(cle="artiste|titre", monde=m, now=T0)
        m.cle_lue = "artiste|titre official video"            # YouTube nomme le morceau autrement
        rythme.tour(m, now=T0 + 1)
        rythme.tour(m, now=T0 + 1.1)
        self.assertEqual(rythme._jeu["etat"], "decompte")
        self.assertEqual(rythme._jeu["cle"], "artiste|titre", "le score reste rangé sous la clé du catalogue")

    def test_les_notes_avant_le_depart_ne_comptent_pas(self):
        self.calibre()
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 30)
        rythme.tour(m, now=T0 + 30)
        rythme.tour(m, now=T0 + 40)
        self.assertEqual(rythme._jeu["juge"].bilan()["notes"], len([n for n in d["notes"] if 33 <= n["t"] < 40 - rythme.BIEN]))

    def test_partie_complete_gardee_avec_record(self):
        self.calibre(0)
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        rythme.tour(m, now=T0)
        t = T0
        notes_ = d["notes"]
        joue = set()
        while rythme._jeu["etat"] != "fini" and t < T0 + 130:
            t = round(t + 0.02, 3)
            for i, n in enumerate(notes_):
                if i not in joue and n["t"] >= rythme._jeu["depart"] and abs(T0 + n["t"] - t) < 0.011:
                    rythme.frappe(d["id"], n["p"], monde=m, now=t)
                    joue.add(i)
            rythme.tour(m, now=t)
        b = rythme._jeu["bilan"]
        self.assertTrue(b["garde"])
        self.assertGreater(b["precision"], 95)
        self.assertTrue(b["premier"])
        self.voice.announce.assert_called_once_with(b["reaction"], humeur="excite")   # le bilan à voix haute
        self.assertEqual(b["rang"], 1)
        data = rythme.lire()
        self.assertEqual(data["partition"]["artiste|titre"]["meilleur"], b["precision"])
        self.assertEqual(rythme.classements()["partition"][0]["cle"], "artiste|titre")
        cat = rythme.catalogue(monde=m)
        self.assertEqual(cat["morceaux"][0]["meilleur"], b["precision"])
        self.assertEqual(cat["en_cours"]["cle"], "artiste|titre")

    def test_calage_perdu_puis_repris(self):
        self.calibre()
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        rythme.tour(m, now=T0)
        rythme.tour(m, now=T0 + 10)
        m.cale = False
        rythme.tour(m, now=T0 + 10.1)
        self.assertEqual(rythme._jeu["etat"], "perdu")
        m.cale = True
        rythme.tour(m, now=T0 + 20)
        self.assertEqual(rythme._jeu["etat"], "joue")
        rythme.tour(m, now=T0 + 21)
        rates = rythme._jeu["juge"].bilan()["rates"]
        attendues = len([n for n in d["notes"] if 3 <= n["t"] < 10 - rythme.BIEN or 20.5 < n["t"] < 21 - rythme.BIEN])
        self.assertLessEqual(abs(rates - attendues), 1, "pas de ratés pendant le calage perdu")

    def test_sans_calage_on_joue_a_l_oreille(self):
        self.calibre()
        m = Monde()
        m.cale = False
        rythme.nouvelle(cle="artiste|titre", monde=m, now=T0)
        rythme.tour(m, now=T0 + 1)
        rythme.tour(m, now=T0 + 1 + rythme.CALAGE_MAX + 1)
        self.assertEqual(rythme._jeu["mode"], "oreille")
        self.assertEqual(rythme._jeu["etat"], "decompte")

    def test_oreille_kicks_entendus(self):
        self.calibre(0)
        m = Monde()
        m.a = {"duree": 10}                                     # pas d'analyse utilisable
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        self.assertEqual(d["mode"], "oreille")
        t, seq = T0, 0
        m.kick_ev = (T0, 0)
        rythme.tour(m, now=T0)
        lat = rythme._latence()
        # Un kick toutes les 0,5 s ; Hedi frappe juste sur un sur deux
        k = T0 + 4.0
        while k < T0 + 14:
            seq += 1
            m.kick_ev = (k + lat, seq)
            rythme.tour(m, now=k + lat)
            if seq % 2:
                rythme.frappe(d["id"], "W", monde=m, now=k + 0.01)
            k += 0.5
            rythme.tour(m, now=k)
        b = rythme._jeu["juge"].bilan()
        self.assertEqual(b["faux"], 0)
        self.assertGreater(b["parfaits"], 5)
        self.assertGreater(b["rates"], 5)
        m.cle_lue = "autre|morceau"
        rythme.tour(m, now=k + 1)
        self.assertEqual(rythme._jeu["etat"], "fini", "morceau suivant : fin de la partie")

    def test_saut_dans_la_lecture_pas_de_rates(self):
        self.calibre()
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        rythme.tour(m, now=T0)
        rythme.tour(m, now=T0 + 10)
        avant = rythme._jeu["juge"].bilan()["rates"]
        Calage.base = -T0 + 30                                    # Hedi avance la vidéo de 30 s
        try:
            rythme.tour(m, now=T0 + 10.05)
        finally:
            Calage.base = -T0
        self.assertEqual(rythme._jeu["juge"].bilan()["rates"], avant)

    def test_oreille_coups_faibles_jamais_rates(self):
        self.calibre(0)
        m = Monde()
        m.a = {"duree": 10}
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        m.kick_ev = (T0, 0, 1.0)
        rythme.tour(m, now=T0)
        lat = rythme._latence()
        seq, k = 0, T0 + 4.0
        while k < T0 + 10:                                      # un kick fort toutes les 0,5 s, une basse faible entre deux
            for dt, force in ((0.0, 1.0), (0.25, 0.3)):
                seq += 1
                m.kick_ev = (k + dt + lat, seq, force)
                rythme.tour(m, now=k + dt + lat)
            rythme.frappe(d["id"], "W", monde=m, now=k + 0.26)   # une frappe sur la basse faible : pas fausse
            k += 0.5
            rythme.tour(m, now=k)
        b = rythme._jeu["juge"].bilan()
        self.assertEqual(b["faux"], 0)
        self.assertGreater(b["rates"], 8, "les kicks forts sans frappe sont ratés")
        self.assertLessEqual(b["rates"], b["notes"])
        self.assertTrue(all(not n["faible"] for n in rythme._jeu["juge"].notes if n["etat"] == "rate"))

    def jouer_partie(self, m, d, decalage, debut=40.0, jusqu_a=60.0, r=None):
        """Hedi frappe chaque note de debut à jusqu_a s, décalage s après le moment où le lecteur la joue."""
        r = r or random.Random(5)
        rythme.tour(m, now=T0 + debut)
        t = T0 + debut
        faites = set()
        while t < T0 + jusqu_a:
            t = round(t + 0.01, 3)
            for i, n in enumerate(d["notes"]):
                if i not in faites and debut + 0.5 < n["t"] < jusqu_a and abs(T0 + n["t"] + decalage - t) < 0.0051:
                    rythme.frappe(d["id"], n["p"], monde=m, now=t + r.uniform(-0.012, 0.012))
                    faites.add(i)
            rythme.tour(m, now=t)
        return rythme._jeu["juge"].bilan()

    def test_grand_retard_les_notes_ne_sont_pas_ratees_avant_de_sonner(self):
        # Le bug du 11 décembre : avec 214 ms de retard (plus que la marge de 90 ms), chaque note était comptée
        # ratée avant même que Hedi l'entende, puis sa frappe tombait « hors temps ».
        self.calibre(214)
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 37)
        b = self.jouer_partie(m, d, 0.214)
        self.assertEqual(b["faux"], 0)
        self.assertEqual(b["rates"], 0)
        self.assertGreater(b["precision"], 95)

    def test_le_retard_ne_bouge_jamais_pendant_la_partie(self):
        # Le recalage automatique s'emballait (214 ms -> 600 ms) : il n'y en a plus. Hedi tape 150 ms en retard :
        # ses frappes sont jugées telles quelles, le retard réglé ne bouge pas.
        self.calibre(0)
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 67)
        self.jouer_partie(m, d, 0.15, debut=70.0, jusqu_a=110.0)
        self.assertEqual(rythme._jeu["retard"], 0.0)
        rythme.abandon(d["id"])
        self.assertEqual(rythme.lire()["retard_partition"], 0.0)
        ligne = json.loads(rythme.JOURNAL.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(ligne["fin"], "abandon")
        ecarts = sorted(f[2] for f in ligne["frappes"] if f[2] is not None)
        self.assertAlmostEqual(ecarts[len(ecarts) // 2], 150, delta=15, msg="le journal montre l'écart de Hedi")

    def test_decalage_appris_pour_le_morceau(self):
        # Comme Witchy : Hedi tape toujours 56 ms avant la note. À la fin, le morceau garde un décalage,
        # et ses notes arrivent plus tôt la fois suivante.
        self.calibre(0)
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 67)
        self.jouer_partie(m, d, -0.056, debut=70.0, jusqu_a=118.0)
        rythme.tour(m, now=T0 + 125)
        self.assertEqual(rythme._jeu["etat"], "fini")
        self.assertEqual(rythme._jeu["retard"], 0.0, "rien ne bouge pendant la partie")
        appris = rythme.lire()["decalages"]["artiste|titre"]
        self.assertAlmostEqual(appris, -39, delta=6)
        self.assertEqual(rythme._jeu["bilan"]["appris_ms"], appris)
        d2 = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 130)
        self.assertAlmostEqual(d2["notes"][0]["t"] - d["notes"][0]["t"], appris / 1000, places=3)

    def test_rien_appris_si_les_frappes_sont_dispersees(self):
        self.calibre(0)
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 67)
        r = random.Random(11)
        rythme.tour(m, now=T0 + 70)
        for n in d["notes"]:
            if 70.5 < n["t"] < 118:
                rythme.frappe(d["id"], n["p"], monde=m, now=T0 + n["t"] + r.uniform(-0.1, 0.1))
                rythme.tour(m, now=T0 + n["t"] + 0.12)
        rythme.abandon(d["id"])
        self.assertEqual(rythme.lire()["decalages"], {})

    def test_position_du_lecteur_lissee(self):
        # La position brute du lecteur tremble de ±60 ms à chaque lecture : lissée, les frappes justes restent parfaites
        self.calibre(0)
        r = random.Random(12)

        class Tremble(Calage):
            @property
            def base(self):
                return -T0 + r.uniform(-0.06, 0.06)

        m = Monde()
        m.calage = lambda: Tremble(m.a) if m.cale else None
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0 + 67)
        t = T0 + 67
        while t < T0 + 72:
            t += 0.02
            rythme.tour(m, now=t)
        b = self.jouer_partie(m, d, 0.0, debut=72.0, jusqu_a=110.0)
        self.assertGreater(b["parfaits"], 0.9 * b["notes"])

    def test_calibrage_partition(self):
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        self.assertTrue(d["calibrer"], "jamais calibré : on calibre d'abord")
        rythme.tour(m, now=T0)
        self.assertEqual(rythme._jeu["etat"], "calibrage")
        r = random.Random(3)
        temps = [k for k in m.a["temps"] if 1 < k < 20]           # Hedi tape sur les temps
        for k in temps[:rythme.CALIB_FRAPPES]:
            rythme.frappe(d["id"], "W", monde=m, now=T0 + k + 0.07 + r.uniform(-0.01, 0.01))
        self.assertAlmostEqual(rythme.lire()["retard_partition"], 0.07, delta=0.012)
        self.assertIsNone(rythme.lire()["retard_oreille"], "le réglage de l'oreille est à part")
        self.assertEqual(rythme._jeu["etat"], "decompte")

    def test_page_partie_abandonnee(self):
        self.calibre()
        m = Monde()
        rythme.nouvelle(en_cours=True, monde=m, now=T0)
        with patch.object(rythme, "SANS_PAGE", 4.0):
            rythme.tour(m, now=T0 + 5)
        self.assertEqual(rythme._jeu["etat"], "fini")
        self.assertIsNone(rythme.clavier(monde=m, now=T0 + 6))

    def test_partie_trop_courte_pas_gardee(self):
        self.calibre()
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        rythme.tour(m, now=T0)
        rythme.tour(m, now=T0 + 4)
        m.cle_lue = "autre|morceau"
        m.cale = False
        rythme.tour(m, now=T0 + 4.1)
        rythme.tour(m, now=T0 + 4.2)
        self.assertEqual(rythme._jeu["etat"], "fini")
        self.assertFalse(rythme._jeu["bilan"]["garde"])
        self.assertEqual(rythme.lire()["partition"], {})


class TestClavier(Base):
    def test_touches(self):
        rythme.ecrire({**rythme.lire(), "retard_partition": 0.0})
        m = Monde()
        d = rythme.nouvelle(en_cours=True, monde=m, now=T0)
        rythme.tour(m, now=T0)
        rythme.tour(m, now=T0 + 4)
        n = next(n for n in rythme._jeu["notes"] if n["t"] > 5 and n["p"] == "W")
        avant = rythme.clavier(monde=m, now=T0 + n["t"] - 0.25)["touches"]["W"]
        presque = rythme.clavier(monde=m, now=T0 + n["t"] - 0.02)["touches"]["W"]
        self.assertGreater(sum(presque), sum(avant), "la touche s'allume en approchant de la note")
        rythme.frappe(d["id"], "W", monde=m, now=T0 + n["t"])
        self.assertEqual(rythme.clavier(monde=m, now=T0 + n["t"])["touches"]["W"], rythme.COULEURS["vert"][0])
        rythme.frappe(d["id"], "W", monde=m, now=T0 + n["t"] + 0.12)
        self.assertEqual(rythme.clavier(monde=m, now=T0 + n["t"] + 0.12)["touches"]["W"], rythme.COULEURS["rouge"][0])
        self.assertIsNone(rythme.clavier(monde=m, now=T0 + 500) if rythme.abandon(d["id"]) else 0)


class TestPhrases(unittest.TestCase):
    def test_toutes_les_phrases(self):
        p = rythme.phrases()
        for cas in ("annonce", "calibrage", "calibrage_oreille", "calibrage_fini", "calibrage_rate", "oreille", "en_partie", "rien_ne_joue",
                    "introuvable", "pas_lance", "trop_court", "fin_record", "fin_bien", "fin_moyen", "fin_bof"):
            self.assertTrue(p.get(cas), cas)
            for t in p[cas]:
                self.assertNotIn("—", t)
                t.format(titre="x", precision="1", ancien="1", rang=1, ms=1)


if __name__ == "__main__":
    unittest.main()
