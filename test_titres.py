import unittest

import titres
import wrapped

# (ce que l'ancienne extension envoyait, le bon nom)
CAS = [
    ("Old Town Road  Ray Cyrus ft.  billy", "Old Town Road ft. Billy Ray Cyrus"),
    ("Video (Visualizer)  Lenae ft.  ravyn", "Video (Visualizer) ft. Ravyn Lenae"),
    ("Cuenta (Clip officiel) , Shay ft.  meryl", "Cuenta (Clip officiel) ft. Meryl, Shay"),
    ("KONGOLESE SOUS BBL ( SUAVE) ft.  jeez", "KONGOLESE SOUS BBL (ft. JEEZ SUAVE)"),
    ("D GA ( ft.  theodora)", "D GA (ft. Theodora)"),
    ("Telephone  Shake ft.  070", "Telephone ft. 070 Shake"),
    ("Game On ft.  jt", "Game On ft. JT"),
]


class Titres(unittest.TestCase):
    def test_aller_et_retour(self):
        for melange, bon in CAS:
            self.assertEqual(titres.reparer(melange), bon)
            self.assertEqual(titres.abimer(bon).lower(), melange.lower())

    def test_un_titre_juste_ne_bouge_pas(self):
        for t in ("Game On ft. JT", "Woman feat. Cleo Sol", "Agora Hills", "", None, "Un  double espace"):
            self.assertEqual(titres.reparer(t), t)

    def test_ranger(self):
        cles = titres.changements([{"artist": "KAYTRANADA", "title": CAS[1][0]}, {"artist": "Doja Cat", "title": "Agora Hills"}])
        self.assertEqual(cles, {"kaytranada|videolenae": ("kaytranada|video", "Video")})
        data = {"partition": {"kaytranada|videolenae": {"title": "Video Lenae", "meilleur": 50}},
                "parties": [{"cle": "kaytranada|videolenae"}]}
        self.assertEqual(len(titres.ranger(data, ("partition",), cles)), 1)
        self.assertEqual(data, {"partition": {"kaytranada|video": {"title": "Video", "meilleur": 50}},
                                "parties": [{"cle": "kaytranada|video"}]})
        self.assertEqual(titres.ranger(data, ("partition",), cles), [])          # deuxième fois : plus rien
        deux = {"partition": {"kaytranada|videolenae": 1, "kaytranada|video": 2}}
        titres.ranger(deux, ("partition",), cles)
        self.assertEqual(deux["partition"]["kaytranada|video"], 2)               # rien n'est écrasé

    def test_les_ecoutes_se_rejoignent(self):
        rows = wrapped._prepare([{"t": i, "artist": "KAYTRANADA", "title": t, "duration": 200, "lyrics": "LRCLIB"}
                                 for i, t in enumerate(CAS[1])])
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["tk"] for r in rows}, {"kaytranada|video"})


if __name__ == "__main__":
    unittest.main()
