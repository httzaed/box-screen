"""Tests de zapping.py : python3 -m unittest test_zapping"""

import datetime as dt
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path

import zapping


def mp4(path, secondes, echelle=1000, version=0, moov_a_la_fin=True):
    """Un faux mp4 : ftyp, mdat, moov/mvhd (assez pour lire la durée)."""
    if version == 1:
        corps = bytes([1, 0, 0, 0]) + b"\0" * 16 + struct.pack(">IQ", echelle, int(secondes * echelle)) + b"\0" * 80
    else:
        corps = bytes([0, 0, 0, 0]) + b"\0" * 8 + struct.pack(">II", echelle, int(secondes * echelle)) + b"\0" * 80
    mvhd = struct.pack(">I4s", 8 + len(corps), b"mvhd") + corps
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    ftyp = struct.pack(">I4s", 16, b"ftyp") + b"isom\0\0\0\0"
    mdat = struct.pack(">I4s", 8 + 1000, b"mdat") + b"\x11" * 1000
    Path(path).write_bytes(ftyp + (mdat + moov if moov_a_la_fin else moov + mdat))


def recap(rounds, clutches=(), carte="Abyss"):
    return {"map": carte, "agent": "Hush", "mode": "Compétition", "result": "win",
            "me": {"clutches": [{"round": r, "vs": v} for r, v in clutches]},
            "rounds": [{"n": i + 1, "my_kills": k, "win": w, "weapon": "Vandal"} for i, (k, w) in enumerate(rounds)]}


class DureeMp4(unittest.TestCase):
    def test_moov_au_debut_ou_a_la_fin(self):
        with tempfile.TemporaryDirectory() as d:
            for fin in (True, False):
                p = Path(d) / f"a{fin}.mp4"
                mp4(p, 61.5, moov_a_la_fin=fin)
                self.assertAlmostEqual(zapping.duree_mp4(p), 61.5)

    def test_version_1(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.mp4"
            mp4(p, 120, echelle=90000, version=1)
            self.assertAlmostEqual(zapping.duree_mp4(p), 120)

    def test_fichier_casse(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.mp4"
            p.write_bytes(b"pas une video")
            self.assertIsNone(zapping.duree_mp4(p))
            self.assertIsNone(zapping.duree_mp4(Path(d) / "absent.mp4"))


class HeureFin(unittest.TestCase):
    def test_heure_du_nom(self):
        t = zapping.heure_fin("VALORANT 2026.12.09 - 18.52.33.02.DVR.mp4", 0)
        self.assertEqual(dt.datetime.fromtimestamp(t), dt.datetime(2026, 12, 9, 18, 52, 33))

    def test_sinon_date_du_fichier(self):
        self.assertEqual(zapping.heure_fin("clip.mp4", 1234.5), 1234.5)


class Liaison(unittest.TestCase):
    def setUp(self):
        self.t0 = 1_800_000_000.0
        # Manche 3 de t0 à t0+100, manche 4 de t0+100 à t0+200, puis un autre match bien plus tard
        self.lignes = [(self.t0 + s, "m1", 3) for s in range(0, 100, 5)] + \
                      [(self.t0 + s, "m1", 4) for s in range(100, 200, 5)] + \
                      [(self.t0 + 5000, "m2", 1)]
        self.recs = {"m1": recap([(0, True), (1, False), (2, True), (3, True)], clutches=[(4, 2)])}

    def clip(self, fin, duree=60):
        return {"n": 1, "fin": fin, "duree": duree}

    def test_hors_jeu(self):
        c = zapping.relier(self.clip(self.t0 - 1000), self.lignes, self.recs, now=self.t0)
        self.assertEqual(c["etat"], "hors_jeu")

    def test_manche_et_titre(self):
        c = zapping.relier(self.clip(self.t0 + 190), self.lignes, self.recs, now=self.t0 + 200)
        self.assertEqual(c["etat"], "pret")
        self.assertEqual((c["match"], c["manche"], c["map"]), ("m1", 4, "Abyss"))
        self.assertEqual(c["titre"], "Clutch 1v2 · 3 kills")

    def test_clip_sur_deux_manches_prend_la_plus_forte(self):
        recs = {"m1": recap([(0, True), (0, True), (4, True), (1, False)])}
        c = zapping.relier(self.clip(self.t0 + 130), self.lignes, recs, now=self.t0 + 200)
        self.assertEqual(c["manches"], [3, 4])
        self.assertEqual((c["manche"], c["titre"]), (3, "4 kills"))

    def test_egalite_la_plus_recente(self):
        recs = {"m1": recap([(0, True), (0, True), (2, True), (2, True)])}
        c = zapping.relier(self.clip(self.t0 + 130), self.lignes, recs, now=self.t0 + 200)
        self.assertEqual(c["manche"], 4)

    def test_en_attente_du_recap(self):
        c = zapping.relier(self.clip(self.t0 + 190), self.lignes, {}, now=self.t0 + 200)
        self.assertEqual((c["etat"], c["titre"]), ("attente", "Manche 4"))
        c = zapping.relier(self.clip(self.t0 + 190), self.lignes, {}, now=self.t0 + 10 * 86400)
        self.assertEqual(c["etat"], "sans_recap")

    def test_titres(self):
        base = {"manche": 1, "clutch": None, "arme": "", "gagnee": True}
        self.assertEqual(zapping.titre({**base, "kills": 5}), "Ace")
        self.assertEqual(zapping.titre({**base, "kills": 1}), "1 kill")
        self.assertEqual(zapping.titre({**base, "kills": 0}), "Manche gagnée")
        self.assertEqual(zapping.titre({**base, "kills": 0, "gagnee": False}), "Manche perdue")
        self.assertEqual(zapping.titre({**base, "kills": 5, "clutch": 3}), "Ace · Clutch 1v3")

    def test_recap_demande_seulement_match_fini(self):
        zapping._demandes.clear()
        self.assertEqual(zapping.a_demander({"m1"}, self.lignes, self.t0 + 250), [])
        self.assertEqual(zapping.a_demander({"m1"}, self.lignes, self.t0 + 600), ["m1"])
        zapping._demandes["m1"] = self.t0 + 600
        self.assertEqual(zapping.a_demander({"m1"}, self.lignes, self.t0 + 900), [])


class Journal(unittest.TestCase):
    def test_lecture(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "log.jsonl"
            p.write_text("\n".join([
                json.dumps({"t": "2026-12-09T14:00:00.000", "match": "m1", "round": 2, "type": "hud"}),
                "ligne cassée \"match\"",
                json.dumps({"t": "2026-12-09T13:59:00.000", "match": "m1", "type": "match"}),
                json.dumps({"t": "2026-12-09T14:01:00.000", "match": None, "type": "erreur"}),
            ]), encoding="utf-8")
            lignes = zapping._lire_journal(p)
            self.assertEqual([(m, r) for _, m, r in lignes], [("m1", None), ("m1", 2)])
            self.assertEqual(lignes[1][0], dt.datetime(2026, 12, 9, 14).timestamp())


class Dossier(unittest.TestCase):
    """Le passage sur le dossier : nouveaux clips numérotés, rien d'effacé, fichier disparu caché."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.videos = base / "NVIDIA"
        (self.videos / "VALORANT").mkdir(parents=True)
        (self.videos / "Desktop").mkdir()
        self.old = (zapping.DATA_PATH, zapping.SCREEN_LOG, zapping.RECAPS, dict(zapping._etat))
        zapping.DATA_PATH = base / "zapping.json"
        zapping.SCREEN_LOG = base / "log.jsonl"
        zapping.RECAPS = base / "recaps.json"
        zapping._etat.update({"scan": 0.0, "data": {"v": 1, "clips": {}, "suivant": 1, "dossier": str(self.videos)}})
        zapping._cache.clear()
        zapping._demandes.clear()
        t = dt.datetime(2026, 12, 9, 14, 0, 0)
        lignes = [{"t": (t + dt.timedelta(seconds=s)).isoformat(timespec="milliseconds"), "match": "m1", "round": 4}
                  for s in range(0, 120, 5)]
        zapping.SCREEN_LOG.write_text("\n".join(json.dumps(x) for x in lignes), encoding="utf-8")
        zapping.RECAPS.write_text(json.dumps({"items": {"m1": {"recap": recap([(0, 1), (0, 1), (0, 1), (5, 1)])}}}),
                                  encoding="utf-8")
        self.jeu = self.videos / "VALORANT" / "VALORANT 2026.12.09 - 14.01.30.01.DVR.mp4"
        self.bureau = self.videos / "Desktop" / "Desktop 2026.12.09 - 18.50.00.01.DVR.mp4"
        mp4(self.jeu, 60)
        mp4(self.bureau, 60)
        vieux = dt.datetime.now().timestamp() - 3600
        for f in (self.jeu, self.bureau):
            os.utime(f, (vieux, vieux))
        self.avant = self.jeu.read_bytes()

    def tearDown(self):
        zapping.DATA_PATH, zapping.SCREEN_LOG, zapping.RECAPS, et = self.old
        zapping._etat.clear()
        zapping._etat.update(et)
        self.tmp.cleanup()

    def test_scan(self):
        r = zapping.liste(force=True)
        self.assertEqual(len(r["clips"]), 1)                # le clip du bureau n'est pas montré
        c = r["clips"][0]
        self.assertEqual((c["titre"], c["manche"], c["etat"]), ("Ace", 4, "pret"))
        n = c["n"]
        self.assertEqual(self.jeu.read_bytes(), self.avant)  # le clip n'est pas touché
        d = json.loads(zapping.DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(d["clips"][str(self.bureau)]["etat"], "hors_jeu")
        self.assertEqual(zapping.chemin(n), self.jeu)
        self.assertIsNone(zapping.chemin(99))
        # Un deuxième passage ne renumérote rien
        self.assertEqual(zapping.liste(force=True)["clips"][0]["n"], n)
        # Le fichier disparaît (Hedi l'a supprimé) : on ne le montre plus, sans rien effacer de la mémoire
        os.remove(self.jeu)
        self.assertEqual(zapping.liste(force=True)["clips"], [])
        self.assertIsNone(zapping.chemin(n))
        self.assertIn(str(self.jeu), json.loads(zapping.DATA_PATH.read_text(encoding="utf-8"))["clips"])

    def test_fichier_en_cours_d_ecriture_attend(self):
        os.utime(self.jeu, None)                            # modifié à l'instant
        self.assertEqual(zapping.liste(force=True)["clips"], [])


if __name__ == "__main__":
    unittest.main()
