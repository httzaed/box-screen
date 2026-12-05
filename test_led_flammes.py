"""Flammes des ventilateurs après 3 victoires de suite (led_fans.py). Aucun matériel nécessaire."""
import datetime as dt
import sys
import types
import unittest

try:
    import led_fans
except ImportError:                      # machine sans OpenRGB : on remplace ce que led_fans importe au chargement
    for name, attrs in (("openrgb", {}), ("openrgb.utils", {"RGBColor": lambda r, g, b: (r, g, b)}),
                        ("led_colors", {"COLORS": {}, "resolve_color": lambda n: (255, 0, 0)}),
                        ("rhythm_dsp", {"beat_mix": lambda *a: (1.0, 0.0)})):
        if name not in sys.modules:
            module = types.ModuleType(name)
            module.__dict__.update(attrs)
            sys.modules[name] = module
    import led_fans

NOW = 1_796_500_000.0


def match(result, hours_ago=0.5, mode="Compétition"):
    at = dt.datetime.fromtimestamp(NOW - hours_ago * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"result": result, "started_at": at, "mode": mode}


class Serie(unittest.TestCase):
    def test_victoires_de_suite_du_plus_recent_au_plus_ancien(self):
        self.assertEqual(led_fans._win_streak([match("win"), match("win", 1), match("win", 2), match("loss", 3)], NOW), 3)
        self.assertEqual(led_fans._win_streak([match("loss"), match("win", 1), match("win", 2)], NOW), 0)
        self.assertEqual(led_fans._win_streak([match("win"), match("draw", 1), match("win", 2)], NOW), 1)
        self.assertEqual(led_fans._win_streak([], NOW), 0)
        self.assertEqual(led_fans._win_streak(None, NOW), 0)

    def test_les_deathmatchs_ne_comptent_pas(self):
        rows = [match("loss", 0.2, "Deathmatch"), match("win", 1), match("win", 2), match("win", 3)]
        self.assertEqual(led_fans._win_streak(rows, NOW), 3)

    def test_la_serie_s_eteint_trois_heures_apres_le_dernier_match(self):
        rows = [match("win", 3.5), match("win", 4), match("win", 5)]
        self.assertEqual(led_fans._win_streak(rows, NOW), 0)
        self.assertEqual(led_fans._win_streak([{"result": "win", "started_at": "pas une date"}], NOW), 0)


class Flammes(unittest.TestCase):
    def test_chaque_led_des_ventilateurs_vacille_entre_rouge_et_orange(self):
        colors = [None] * (led_fans.ZONE_OFFSET + 40)
        fans = list(range(0, 16)) + list(range(20, 36))               # deux anneaux
        seen = []
        mk = lambda r, g, b, intensity=1.0: (seen.append((r, g, b, intensity)), (r, g, b, intensity))[1]
        led_fans._flame_fans(colors, fans, 12.3, mk)
        self.assertEqual(len(seen), 32)
        self.assertTrue(all(r == 255 and 30 <= g <= 170 and b == 0 and 0.3 <= i <= 1.0 for r, g, b, i in seen))
        self.assertGreater(len({round(i, 2) for *_, i in seen}), 8)   # pas toutes au même niveau
        self.assertTrue(all(colors[led_fans.ZONE_OFFSET + idx] is not None for idx in fans))
        self.assertIsNone(colors[led_fans.ZONE_OFFSET + 17])          # le reste n'est pas touché
        later = []
        led_fans._flame_fans(colors, fans, 12.4, lambda r, g, b, i=1.0: later.append(i))
        self.assertNotEqual([round(i, 3) for *_, i in seen], [round(i, 3) for i in later])   # ça bouge

    def test_reglage_present_et_allume_par_defaut(self):
        self.assertIs(led_fans._CFG_DEFAULTS["win_flames"], True)
        self.assertEqual(led_fans.STREAK_WINS, 3)


if __name__ == "__main__":
    unittest.main()
