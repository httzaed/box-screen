import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_outils as outils
import wrapped

NOW = time.mktime((2026, 12, 5, 18, 0, 0, 0, 0, -1))
DAY = 86400


def play(artist, title, days_ago, seconds=180):
    t = NOW - days_ago * DAY - 3600
    return {"t": t, "end": t + seconds, "artist": artist, "title": title, "listened": seconds,
            "duration": seconds, "lyrics": "LRCLIB"}


def match(days_ago, map_, agent, rw, rl, mode="competitive", k=15, d=15, a=5):
    at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - days_ago * DAY - 7200))
    return {"id": f"{map_}-{days_ago}-{rw}", "at": at, "mode": mode, "map": map_, "agent": agent, "k": k, "d": d,
            "a": a, "head": 10, "body": 38, "leg": 2, "dmg": 3000, "rw": rw, "rl": rl,
            "detail": {"sides": {"atk": [6, 12], "def": [rw - 6, rw + rl - 12]}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.history = self.tmp / "listening.jsonl"
        self.enterContext(patch.object(wrapped, "HISTORY_FILE", self.history))
        self.enterContext(patch.object(wrapped, "EXCLUDE_FILE", self.tmp / "exclude.json"))
        self.enterContext(patch.dict(wrapped._cache, mtime=None, size=None, plays=[]))
        self.enterContext(patch.object(outils, "MATCHES", self.tmp / "matches.json"))
        self.enterContext(patch.object(outils, "PC_LOG", self.tmp / "pc.jsonl"))

    def plays(self, *rows):
        self.history.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def matches(self, *rows):
        outils.MATCHES.write_text(json.dumps({"rows": {r["id"]: r for r in rows}}), encoding="utf-8")


class Musique(Base):
    def setUp(self):
        super().setUp()
        self.plays(play("THEODORA", "DES MYTHOS", 20), play("THEODORA", "GO!", 3), play("THEODORA", "GO!", 2),
                   play("Peggy Gou", "Wo, man", 2), play("Peggy Gou", "Wo, man", 0), play("Little Simz", "Woman", 0))

    def test_bilan_de_la_periode(self):
        out = outils.musique(jours=7, now=NOW)
        self.assertEqual((out["période"], out["écoutes"], out["minutes"]), ("les 7 derniers jours", 5, 15))
        self.assertEqual(out["artistes les plus écoutés"][0], ["THEODORA", 2])
        self.assertEqual(out["morceaux les plus écoutés"][0][1], 2)
        self.assertEqual(out["artistes différents"], 3)

    def test_aujourd_hui_seulement(self):
        out = outils.musique(jours=1, now=NOW)
        self.assertEqual((out["période"], out["écoutes"]), ("aujourd'hui", 2))

    def test_artiste_meme_ecorche_par_la_voix(self):
        for name in ("theodora", "Teodora", "THÉODORA"):
            with self.subTest(name=name):
                out = outils.musique(jours=30, artiste=name, now=NOW)
                self.assertEqual((out["artiste"], out["écoutes"]), ("THEODORA", 3))
                self.assertEqual(out["morceaux les plus écoutés"][0], ["GO!", 2])
                self.assertEqual(out["dernière écoute"], "le 3 décembre")

    def test_artiste_inconnu(self):
        out = outils.musique(jours=365, artiste="Basquiat", now=NOW)
        self.assertEqual(out["écoutes"], 0)
        self.assertNotIn("artiste", out)
        self.assertIn("historique depuis", out)

    def test_titre(self):
        out = outils.musique(jours=30, titre="woman", now=NOW)
        self.assertEqual(out["écoutes"], 3)                       # « Wo, man » et « Woman »

    def test_sans_historique(self):
        self.history.unlink()
        self.assertEqual(outils.musique(now=NOW)["écoutes"], 0)


class Matchs(Base):
    def setUp(self):
        super().setUp()
        self.matches(match(0, "Haven", "Hush", 10, 13, k=16, d=19, a=4), match(1, "Haven", "Hush", 13, 8),
                     match(1, "Lotus", "Miks", 13, 11), match(0, "Skirmish A", "Vyse", 9, 10, mode="skirmish_2v2"),
                     match(40, "Bind", "Hush", 13, 5))

    def test_bilan_classe_de_la_semaine(self):
        out = outils.matchs(jours=7, now=NOW)
        self.assertEqual((out["matchs"], out["victoires"], out["défaites"]), (3, 2, 1))
        self.assertEqual((out["kills"], out["morts"], out["kills par mort"]), (46, 49, 0.94))
        self.assertEqual(out["tirs à la tête en %"], 20)
        self.assertEqual(out["par map"], {"Haven": "1 V, 1 D", "Lotus": "1 V, 0 D"})
        self.assertEqual(out["derniers matchs"][0], {
            "quand": "aujourd'hui", "map": "Haven", "agent": "Hush", "mode": "classé", "résultat": "défaite",
            "score": "10 à 13", "kills/morts/assists": "16/19/4"})

    def test_filtres_map_et_agent_meme_ecorches(self):
        out = outils.matchs(jours=30, map="Havn", agent="hush", now=NOW)
        self.assertEqual((out["map"], out["agent"], out["matchs"]), ("Haven", "Hush", 2))
        self.assertNotIn("par map", out)

    def test_tous_les_modes(self):
        out = outils.matchs(jours=1, mode="tous", now=NOW)
        self.assertEqual((out["mode"], out["matchs"]), ("tous les modes", 2))

    def test_rien_sur_la_periode(self):
        out = outils.matchs(jours=7, agent="Jett", now=NOW)
        self.assertEqual(out["matchs"], 0)
        out = outils.matchs(jours=7, map="Bind", now=NOW)
        self.assertEqual((out["matchs"], out["maps proches"]), (0, ["Bind"]))

    def test_fichier_absent_ou_abime(self):
        outils.MATCHES.write_text("{", encoding="utf-8")
        self.assertEqual(outils.matchs(now=NOW)["matchs"], 0)


class Pc(Base):
    def test_etat_en_direct(self):
        snap = {"cpu": {"pct": 35.9, "temp": 61}, "gpu": {"util": 26, "temp": 41, "vram_used_mb": 3228},
                "ram": {"pct": 53.9}, "procs": [{"name": "chrome"}, {"name": "claude"}]}
        with patch.dict("sys.modules", pc_health=type("M", (), {"snapshot": staticmethod(lambda: snap)})):
            out = outils.pc()
        self.assertEqual(out["température de la carte graphique"], 41)
        self.assertEqual(out["programmes les plus gourmands"], ["chrome", "claude"])

    def test_dernier_releve_du_journal_sinon(self):
        outils.PC_LOG.write_text(json.dumps({"t": "2026-12-05T17:29:47", "cpu": 35.9, "cpu_temp": None, "gpu": 26.0,
                                             "gpu_temp": 41.0, "vram_mo": 3228.0, "ram": 53.9,
                                             "top": [["chrome", 17.5, 6303]]}) + "\n", encoding="utf-8")
        with patch.dict("sys.modules", pc_health=type("M", (), {"snapshot": staticmethod(lambda: {"ok": False})})):
            out = outils.pc()
        self.assertEqual((out["relevé de"], out["processeur en %"]), ("17 h 29", 35.9))
        self.assertNotIn("température du processeur", out)

    def test_rien_de_disponible(self):
        with patch.dict("sys.modules", pc_health=None):
            self.assertEqual(outils.pc(), {"erreur": "état du PC indisponible"})


class Jouer(Base):
    def test_lance_le_morceau_trouve(self):
        track = {"vid": "AAAAAAAAAAA", "artiste": "Peggy Gou", "titre": "Wo, man"}
        with patch("phospho_dj.find", return_value=track) as find, patch("phospho_dj.play") as play:
            self.assertEqual(json.loads(outils.run("jouer", {"quoi": "Peggy Gou"})), {"lancé": "Wo, man de Peggy Gou"})
        find.assert_called_once_with("Peggy Gou")
        play.assert_called_once_with("AAAAAAAAAAA")

    def test_rien_trouve_rien_lance(self):
        with patch("phospho_dj.find", return_value=None), patch("phospho_dj.play") as play:
            self.assertIn("aucun morceau lancé", json.loads(outils.run("jouer", {"quoi": "Basquiat"}))["erreur"])
            self.assertIn("erreur", json.loads(outils.run("jouer", {})))
        play.assert_not_called()


class Ouvrir(Base):
    def test_ouvre_une_appli_de_la_liste(self):
        with patch("phospho_ouvrir.ouvrir", return_value={"ouvert": "Valorant", "appli": "valo"}) as ouvrir:
            self.assertEqual(json.loads(outils.run("ouvrir", {"appli": "valo"})), {"ouvert": "Valorant"})
        ouvrir.assert_called_once_with("valo", source="claude")

    def test_la_liste_est_fermee(self):
        tool = next(t for t in outils.TOOLS if t["name"] == "ouvrir")
        self.assertIn("valo", tool["input_schema"]["properties"]["appli"]["enum"])
        with patch("phospho_ouvrir._start") as start, patch("phospho_ouvrir.LOG", self.tmp / "ouvrir.jsonl"):
            self.assertIn("erreur", json.loads(outils.run("ouvrir", {"appli": "cmd.exe /c del"})))
            self.assertIn("erreur", json.loads(outils.run("ouvrir", {})))
        start.assert_not_called()


class Volume(Base):
    def test_regle_une_appli(self):
        with patch("phospho_volume.regler", return_value={"appli": "Discord", "fait": "est à 30 %", "volume": 30,
                                                          "muet": False}) as regler:
            self.assertEqual(json.loads(outils.run("volume", {"appli": "discord", "action": "regler", "niveau": 30})),
                             {"appli": "Discord", "volume": 30, "muet": False})
        regler.assert_called_once_with("discord", action="regler", niveau=30, source="claude")

    def test_seulement_les_applis_qui_font_du_son(self):
        tool = next(t for t in outils.TOOLS if t["name"] == "volume")
        enum = tool["input_schema"]["properties"]["appli"]["enum"]
        self.assertIn("discord", enum)
        self.assertNotIn("explorateur", enum)


class Appel(Base):
    def test_outil_inconnu_ou_entree_bizarre(self):
        self.assertIn("outil inconnu", outils.run("meteo", {}))
        self.assertEqual(json.loads(outils.run("matchs", "pas un objet"))["matchs"], 0)
        self.assertEqual(json.loads(outils.run("matchs", {"jours": "beaucoup", "inconnu": 1}))["période"],
                         "les 7 derniers jours")

    def test_une_panne_ne_remonte_jamais(self):
        with patch.dict(outils._RUN, matchs=(lambda **kw: 1 / 0, ())):
            self.assertIn("ZeroDivisionError", outils.run("matchs", {}))

    def test_sortie_plafonnee(self):
        with patch.dict(outils._RUN, pc=(lambda: {"x": "a" * 5000}, ())):
            self.assertLessEqual(len(outils.run("pc", {})), outils.MAX_OUT + 1)

    def test_outils_declares_pour_claude(self):
        self.assertEqual([t["name"] for t in outils.TOOLS], list(outils._RUN))
        for tool in outils.TOOLS:
            self.assertEqual(tool["input_schema"]["type"], "object")
            self.assertEqual(set(tool["input_schema"]["properties"]), set(outils._RUN[tool["name"]][1]))


if __name__ == "__main__":
    unittest.main()
