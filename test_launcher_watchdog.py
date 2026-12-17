from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import io
import json
import subprocess
import os
import re
from threading import Event

from launcher_console import ConsoleOutput, _BANNER_HOLD_TICKS, _BOX_TAGS, _header, enable_style, format_line
from launcher_watchdog import WatchdogLog, stalled, stop_child, mirror_output, listening_pids, remove_stale_tmp_dirs


def visible_console_rows(output):
    frame = output.rsplit('\x1b[H', 1)[-1]
    rows = frame.split('\r\x1b[2K')[1:]
    return [re.sub(r'\x1b\[[?\d;]*[a-zA-Z]', '', row) for row in rows]


def visible_log_rows(output):
    rows = visible_console_rows(output)
    if not rows[0].startswith('+'):
        return rows[1:]
    bottom = next(i for i, row in enumerate(rows[1:], start=1) if row.startswith('+'))
    return rows[bottom + 1:]


def overflow_rows(rows):
    """Le contenu de la boîte OVERFLOW (les lignes qui n'ont pas de boîte à elles)."""
    top = max(i for i, row in enumerate(rows) if ' OVERFLOW ' in row)
    end = next(i for i, row in enumerate(rows[top:], start=top) if row.startswith('└'))
    return [row.strip('│ ') for row in rows[top + 1:end]]


class LauncherWatchdogTests(unittest.TestCase):
    def test_stale_launcher_dirs_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.launcher-abc').mkdir()
            (root / '.launcher-abc' / 'frame-heartbeat').touch()
            (root / '.phosphor-deps').mkdir()
            with patch('launcher_watchdog.ROOT', root):
                remove_stale_tmp_dirs()
            self.assertFalse((root / '.launcher-abc').exists())
            self.assertTrue((root / '.phosphor-deps').exists())

    def test_child_output_is_visible_and_logged(self):
        history = 'Panel connecte\n[PANEL 11:06:48] Erreur USB\n'
        stream = io.StringIO(history)
        log = io.StringIO()
        console = io.StringIO()
        with patch('sys.stdout', console):
            mirror_output(stream, log)
        self.assertEqual(console.getvalue(), 'Panel connecte\nErreur USB\n')
        self.assertEqual(log.getvalue(), history)

    def test_background_output_without_terminal(self):
        log = io.StringIO()
        with patch('sys.stdout', None):
            mirror_output(io.StringIO('Demarrage\n'), log)
        self.assertEqual(log.getvalue(), 'Demarrage\n')

    def test_terminal_formatting_keeps_full_raw_panel_report_in_log(self):
        line = '[PANEL 11:06:48] 30 s : 719 images, reponses 719 ok / 0 sans | 719x 512 o: 03 ff\n'
        log, console = io.StringIO(), io.StringIO()
        with patch('sys.stdout', console), patch('launcher_console.enable_style', return_value=True):
            mirror_output(io.StringIO(line), log)
        self.assertEqual(log.getvalue(), line)
        rendered = console.getvalue()
        self.assertNotIn('[PANEL]', rendered)
        self.assertNotIn('11:06:48', rendered)
        self.assertIn('719 images / 30 s · 0 sans réponse', rendered)
        self.assertNotIn('03 ff', rendered)

    def test_alerts_share_one_row_while_device_details_and_raw_history_remain(self):
        history = ('[WARN] Premiere alerte assez longue\n'
                   '[LED] 2 devices détectés\n'
                   '[LED]   • Carte mère\n'
                   '[LED]   • Clavier\n'
                   '[PANEL] Erreur USB\n')
        log, console = io.StringIO(), io.StringIO()
        with patch('sys.stdout', console), patch('launcher_console.enable_style', return_value=True):
            mirror_output(io.StringIO(history), log)

        self.assertEqual(log.getvalue(), history)
        visible = visible_log_rows(console.getvalue())
        self.assertIn(' LED ', visible[0])
        details = [row.strip(' │') for row in visible if '─' not in row]
        self.assertEqual(len(details), 5)       # l'erreur du panneau va dans ÉCRAN, l'alerte sans catégorie reste dans OVERFLOW
        for row, expected in zip(details, ('2 devices détectés', 'Carte mère', 'Clavier', 'Erreur USB',
                                           'Premiere alerte assez longue')):
            self.assertTrue(row.endswith(expected), row)

    def test_panel_summary_replaces_previous_report_and_routine_events_stay_in_log(self):
        history = ('[RENDER] lyrics: pos=118s\n'
                   '[PANEL 11:21:17] 30 s : 607 images\n'
                   '[RENDER] lyrics: pos=128s\n'
                   '[RENDER] lyrics: pos=138s\n'
                   '[PANEL 11:21:47] 30 s : 720 images\n'
                   '[RENDER] lyrics: pos=158s\n'
                   '[RENDER] lyrics: pos=168s\n'
                   '[YT] Artiste — Titre @ 123.4s\n'
                   '[SSE] Client connected (1 active)\n'
                   '[HTTP] Error sending response: [WinError 10054] Connexion fermée\n'
                   '[HTTP] Error sending response: délai dépassé\n')
        log, console = io.StringIO(), io.StringIO()
        with patch('sys.stdout', console), patch('launcher_console.enable_style', return_value=True):
            mirror_output(io.StringIO(history), log)

        self.assertEqual(log.getvalue(), history)
        rows = visible_log_rows(console.getvalue())
        self.assertIn(' ÉCRAN ', rows[0])
        self.assertIn('720 images / 30 s', rows[1])
        self.assertTrue(rows[-1].startswith('└'))
        self.assertIn(' SERVEUR + PC ', rows[-3])
        self.assertIn('Error sending response: délai dépassé', rows[-2])
        self.assertNotRegex('\n'.join(rows), r'pos=|123\.4s|Client connected|10054|607 images')
        self.assertNotIn('\n', console.getvalue())
        self.assertIn('\x1b[?1049h', console.getvalue())
        self.assertTrue(console.getvalue().endswith('\x1b[?1049l'))

    def test_interleaved_categories_stay_grouped_in_the_terminal(self):
        history = ('[VOIX] Première réponse\n'
                   '[LYRICS] Paroles prêtes\n'
                   '[BPM] Tempo 123\n'
                   '[MATCH] Round terminé\n'
                   '[HOTKEYS] Raccourcis actifs\n'
                   '[LAUNCHER] Mode audio\n'
                   '[CASCADE] Mode lyrics\n'
                   '[LED] 1 devices détectés\n'
                   '[LED]   • Clavier\n'
                   '[RENDER] Image prête\n'
                   '[PHOSPHO] Humeur positive\n'
                   '[YT] Vidéo synchronisée\n'
                   '[VALORANT] Score mis à jour\n'
                   '[PANEL] Écran connecté\n'
                   '[LED API] Profil chargé\n'
                   '[WARN] Alerte récente\n'
                   '[VOIX] Dernière réponse\n')
        log, console = io.StringIO(), io.StringIO()
        with (patch('sys.stdout', console),
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(200, 30))):
            mirror_output(io.StringIO(history), log)

        rows = visible_log_rows(console.getvalue())
        band = next(i for i, row in enumerate(rows) if ' PHOSPHO + VOIX ' in row)
        self.assertIn(' LAUNCHER ', rows[band])
        self.assertIn('Humeur positive', rows[band + 1].split('│')[3])
        self.assertIn('Dernière réponse', rows[band + 2].split('│')[3])
        bpm = next(i for i, row in enumerate(rows) if ' BPM + LYRICS ' in row)
        self.assertEqual(bpm, band + 5)
        self.assertEqual(rows[bpm - 1].count('└'), 2)
        self.assertIn(' LED ', rows[bpm])
        self.assertEqual(rows[bpm].index('┌', 1), rows[band].index('┌', 1))
        self.assertIn('Tempo 123', rows[bpm + 1].split('│')[3])
        self.assertIn('Paroles prêtes', rows[bpm + 2].split('│')[3])
        valorant = next(i for i, row in enumerate(rows) if ' VALORANT ' in row)
        self.assertIn(' ÉCRAN ', rows[valorant])
        self.assertIn('Écran connecté', rows[valorant + 1].split('│')[1])
        self.assertIn('Score mis à jour', rows[valorant + 1])
        self.assertIn('Round terminé', rows[valorant + 2])
        self.assertEqual(overflow_rows(rows), ['Alerte récente'])
        visible = '\n'.join(rows)
        self.assertNotRegex(visible, r'\[[A-Z ]+\]|\b\d{2}:\d{2}:\d{2}\b')
        self.assertIn('Dernière réponse', visible)
        self.assertNotIn('Première réponse', visible)
        self.assertIn('Image prête', rows[valorant + 2].split('│')[1])
        self.assertIn('Vidéo synchronisée', visible)
        self.assertEqual(log.getvalue(), history)

    def test_claude_debug_box_spans_the_width_under_the_phospho_band(self):
        history = ('[LAUNCHER] Mode audio\n'
                   '[PHOSPHO] Humeur positive\n'
                   '[BPM] Tempo 123\n'
                   '[Claude appel] question · 2,1 s · 1204 lus, 61 écrits\n'
                   '[Claude] prêt · claude-sonnet-5-5 · 8 appels sur 300 · 7100 lus, 790 écrits · environ 0,022 $\n'
                   '[Claude phrase] match : aucune gardée sur 12 en 2 séries · relecture 11, longueur 1\n'
                   '[Claude reponse] « Il est mort quand ? » → « En 1988, à 27 ans. »\n'
                   '[Claude appel] relecture · 3,4 s · 990 lus, 310 écrits\n')
        for columns, wide in ((200, True), (80, False)):
            with self.subTest(columns=columns):
                log, console = io.StringIO(), io.StringIO()
                with (patch('sys.stdout', console),
                      patch('launcher_console.enable_style', return_value=True),
                      patch('launcher_console.shutil.get_terminal_size', return_value=(columns, 40))):
                    mirror_output(io.StringIO(history), log)
                rows = visible_log_rows(console.getvalue())
                box = next(i for i, row in enumerate(rows) if ' CLAUDE ' in row)
                phospho = next(i for i, row in enumerate(rows) if ' PHOSPHO + VOIX ' in row)
                bpm = next(i for i, row in enumerate(rows) if ' BPM + LYRICS ' in row)
                self.assertLess(phospho, box)
                self.assertLess(box, bpm)
                self.assertEqual(rows[box].count('┌'), 1)                 # une seule boîte sur la bande
                self.assertEqual(len(rows[box]), len(rows[phospho]))      # aussi large que la bande du dessus
                self.assertEqual(rows[phospho].count('┌'), 2 if wide else 1)
                end = next(i for i in range(box + 1, len(rows)) if rows[i].startswith('└'))
                content = [row.split('│')[1].strip() for row in rows[box + 1:end]]
                expected = ['prêt · claude-sonnet-5-5 · 8 appels sur 300 · 7100 lus, 790 écrits · environ 0,022 $',
                            'relecture · 3,4 s · 990 lus, 310 écrits',        # le dernier appel remplace le précédent
                            'match : aucune gardée sur 12 en 2 séries · relecture 11, longueur 1',
                            '« Il est mort quand ? » → « En 1988, à 27 ans. »']
                if wide:
                    self.assertEqual(content, expected)
                else:                                                     # fenêtre étroite : les longues lignes passent sur 2 lignes
                    self.assertEqual(' '.join(content), ' '.join(expected))
                    self.assertGreater(len(content), len(expected))
                self.assertNotIn('question · 2,1 s', '\n'.join(rows))
                self.assertNotIn('[Claude', '\n'.join(rows))
                self.assertEqual(log.getvalue(), history)                 # le journal garde tout, y compris l'appel remplacé

    def test_iphone_box_shows_the_address_under_the_phospho_band(self):
        history = ('[LAUNCHER] Mode audio\n'
                   '[PHOSPHO] Humeur positive\n'
                   '[IPHONE] Ouvre : https://192.168.1.23:7443/phospho\n'
                   '[IPHONE CERT] Certificat, une seule fois : http://192.168.1.23:7420/phospho/certificat\n'
                   '[IPHONE VU] Phospho en direct sur 1 écran\n'
                   '[LED] Mode beat\n')
        for columns in (200, 80):
            with self.subTest(columns=columns):
                log, console = io.StringIO(), io.StringIO()
                with (patch('sys.stdout', console),
                      patch('launcher_console.enable_style', return_value=True),
                      patch('launcher_console.shutil.get_terminal_size', return_value=(columns, 40))):
                    mirror_output(io.StringIO(history), log)
                rows = visible_log_rows(console.getvalue())
                box = next(i for i, row in enumerate(rows) if ' IPHONE ' in row)
                phospho = next(i for i, row in enumerate(rows) if ' PHOSPHO + VOIX ' in row or ' LAUNCHER ' in row)
                self.assertLess(phospho, box)
                end = next(i for i in range(box + 1, len(rows)) if rows[i].startswith('└'))
                content = [row.split('│')[1].strip() for row in rows[box + 1:end]]
                expected = ['Ouvre : https://192.168.1.23:7443/phospho',
                            'Certificat, une seule fois : http://192.168.1.23:7420/phospho/certificat',
                            'Phospho en direct sur 1 écran']
                if columns == 200:
                    self.assertEqual(content, expected)
                else:                                                     # fenêtre étroite : le certificat passe sur 2 lignes
                    self.assertEqual(' '.join(content), ' '.join(expected))
                    self.assertIn('http://192.168.1.23:7420/phospho/certificat', content)   # l'adresse reste entière
                self.assertNotIn('[IPHONE', '\n'.join(rows))

    def test_menage_box_shows_the_last_check_and_what_phospho_said(self):
        detail = 'sol\u00a0: bouteille en verre · chaise\u00a0: boîte de conserve · canapé\u00a0: couverture grise'
        history = ('[LAUNCHER] Mode audio\n'
                   '[PHOSPHO] Humeur positive\n'
                   '[MENAGE] 21:13 · 3 objets en plus · niveau 2 (bazar)\n'
                   f'[MENAGE DETAIL] {detail}\n'
                   '[MENAGE PROCHAIN] prochain relevé vers 00:13\n'
                   "[MENAGE DIT] 21:20 « On s'y met ? »\n"
                   '[LED] Mode beat\n')
        for columns in (200, 80):
            with self.subTest(columns=columns):
                log, console = io.StringIO(), io.StringIO()
                with (patch('sys.stdout', console),
                      patch('launcher_console.enable_style', return_value=True),
                      patch('launcher_console.shutil.get_terminal_size', return_value=(columns, 40))):
                    mirror_output(io.StringIO(history), log)
                rows = visible_log_rows(console.getvalue())
                box = next(i for i, row in enumerate(rows) if ' MÉNAGE ' in row)
                end = next(i for i in range(box + 1, len(rows)) if rows[i].startswith('└'))
                content = [row.split('│')[1].strip() for row in rows[box + 1:end]]
                expected = ['21:13 · 3 objets en plus · niveau 2 (bazar)', detail,
                            'prochain relevé vers 00:13', "21:20 « On s'y met ? »"]
                if columns == 200:
                    self.assertEqual(content, expected)
                else:                                                     # fenêtre étroite : le détail passe sur 2 lignes
                    self.assertEqual(' '.join(content), ' '.join(expected))
                    self.assertGreater(len(content), len(expected))
                    self.assertFalse([line for line in content if line.startswith(':')])   # « canapé » et « : » restent ensemble
                self.assertNotIn('[MENAGE', '\n'.join(rows))

    def skip_rows(self, stream):
        """Les lignes du cadre SKIP de la dernière image, ou None s'il n'est pas là."""
        rows = visible_log_rows(stream.getvalue())
        box = next((i for i, row in enumerate(rows) if ' SKIP ' in row), None)
        if box is None:
            return None
        end = next(i for i in range(box + 1, len(rows)) if rows[i].startswith('└'))
        return [row.split('│')[1].strip() for row in rows[box + 1:end]]

    def test_skip_box_only_when_something_happens(self):
        stream = io.StringIO()
        with (patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(160, 40)),
              patch('launcher_console.threading.Thread'),                 # pas d'animation : le temps est à nous
              patch('launcher_console.time.monotonic') as clock):
            clock.return_value = 1000.0
            console = ConsoleOutput(stream)
            console.write('[PHOSPHO] prêt\n')
            self.assertIsNone(self.skip_rows(stream))
            console.write('[SKIP VOIX] Skip : « on y va » (A, B)\n')
            console.write('[SKIP DIT] Phospho traduit : Il dit oui.\n')
            self.assertEqual(self.skip_rows(stream), ['Skip : « on y va » (A, B)', 'Phospho traduit : Il dit oui.'])
            clock.return_value = 1119.0
            self.assertFalse(console._forget_expired())
            clock.return_value = 1121.0
            self.assertTrue(console._forget_expired())
            console._redraw()
            self.assertIsNone(self.skip_rows(stream))

    def test_skip_alert_stays_in_red_until_it_is_over(self):
        stream = io.StringIO()
        with (patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(160, 40)),
              patch('launcher_console.threading.Thread'),
              patch('launcher_console.time.monotonic') as clock):
            clock.return_value = 1000.0
            console = ConsoleOutput(stream)
            console.write('[PHOSPHO] prêt\n')
            console.write('[SKIP GARDE] MENACE trouvée par Windows Defender\n')
            self.assertIn('\x1b[91mMENACE', stream.getvalue())
            clock.return_value = 90000.0
            self.assertFalse(console._forget_expired())
            console.write("[SKIP GARDE] Calme : c'est réglé\n")
            clock.return_value += 61
            self.assertTrue(console._forget_expired())

    def test_launcher_and_led_boxes_follow_terminal_width(self):
        history = ('[HOTKEYS] Ctrl+Maj+←/→ mode · Ctrl+Maj+↑/↓ HUD · Ctrl+Alt+V simule Valorant\n'
                   '[LAUNCHER] Mode audio (manuel) · HUD lyrics · http://localhost:7420\n'
                   '[CASCADE] mode=lyrics force=False lines=0 loading=True level=0.000 musique=oui valorant=menu\n'
                   '[LED] Profil audio\n'
                   '[LED] 1 devices détectés\n'
                   '[LED]   • Clavier\n'
                   '[PHOSPHO] prêt\n'
                   '[BPM] Tempo 123\n'
                   '[WARN] Une alerte\n')
        for columns in (120, 80):
            with self.subTest(columns=columns):
                log, stream = io.StringIO(), io.StringIO()
                with (patch('sys.stdout', stream),
                      patch('launcher_console.enable_style', return_value=True),
                      patch('launcher_console.shutil.get_terminal_size', return_value=(columns, 24))):
                    mirror_output(io.StringIO(history), log)

                rows = visible_log_rows(stream.getvalue())
                banner = visible_console_rows(stream.getvalue())
                expected_width = columns - 1 if 'BOX SCREEN' in banner[1] else len(banner[0])
                launcher = next(i for i, row in enumerate(rows) if ' LAUNCHER ' in row)
                led = next(i for i, row in enumerate(rows) if ' LED ' in row)
                self.assertLess(launcher, led)
                self.assertEqual(rows[launcher].index('┌'), rows[led].index('┌'))
                self.assertEqual(len(rows[launcher]), expected_width)
                self.assertEqual(len(rows[led]), expected_width)
                self.assertIn('Ctrl+Maj+', rows[launcher + 1].split('│')[1])
                self.assertIn('Profil audio', rows[led + 1].split('│')[1])
                frame = '\n'.join(rows)
                for content in ('Ctrl+Alt+V', 'simule', 'Valorant', 'http://localhost:7420', 'mode=lyrics', 'Clavier'):
                    self.assertIn(content, frame)
                self.assertEqual(frame.count('simule'), 1)
                self.assertLess(max(map(len, rows)), columns)
                self.assertEqual(overflow_rows(rows)[-1], 'Une alerte')
                self.assertEqual(len(rows[-1]), expected_width)
                self.assertEqual(log.getvalue(), history)

    def test_display_respects_terminal_height_and_replaces_the_device_list(self):
        history = ('[LED] 2 devices détectés\n[LED]   • Ancien clavier\n'
                   '[LED] 1 devices détectés\n[LED]   • Nouveau clavier\n'
                   '[BPM] 120\n[INCONNU] paroles\n[NOUVEAU] vidéo\n[PHOSPHO] prêt\n')
        log, console = io.StringIO(), io.StringIO()
        with (patch('sys.stdout', console),
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(100, 10))):
            mirror_output(io.StringIO(history), log)

        rows = visible_console_rows(console.getvalue())
        self.assertEqual(len(rows), 10)
        self.assertTrue(rows[-1].startswith('└'))
        self.assertEqual(overflow_rows(rows), ['vidéo'])
        self.assertIn('1 devices détectés', '\n'.join(rows))
        self.assertNotIn('Ancien clavier', '\n'.join(rows))
        self.assertEqual(log.getvalue(), history)

    def test_vhs_moves_the_top_border_even_without_new_logs(self):
        animated = Event()
        frames = []

        class Terminal(io.StringIO):
            def write(self, text):
                if text.startswith('\x1b[1;1H\r\x1b[2K'):
                    frames.append(text)
                    animated.set()
                return super().write(text)

        stream = Terminal()
        with (patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(100, 10))):
            console = ConsoleOutput(stream)
            try:
                console.write('[RENDER] paroles\n')
                header = visible_console_rows(stream.getvalue())[:3]
                self.assertEqual([len(row) for row in header], [48, 48, 48])
                self.assertIn('BOX SCREEN', header[1])
                self.assertTrue(animated.wait(timeout=2))
                scanline = re.sub(r'\x1b\[[?\d;]*[a-zA-Z]', '', frames[0]).lstrip('\r')
                self.assertNotEqual(scanline, header[0])
                self.assertEqual(len(scanline), 48)
                self.assertNotIn('paroles', frames[0])
            finally:
                console.finish()

    def test_wide_terminal_displays_the_supplied_banner_above_status(self):
        banner = Path(__file__).with_name('launcher_banner.txt').read_text(encoding='ascii').splitlines()
        log, console = io.StringIO(), io.StringIO()
        history = '[INCONNU] paroles\n'
        with (patch('sys.stdout', console),
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(200, 30))):
            mirror_output(io.StringIO(history), log)

        rows = visible_console_rows(console.getvalue())
        self.assertEqual(len(banner), 9)
        self.assertEqual([row[2:-2].rstrip() for row in rows[1:10]], banner)
        self.assertIn(' OVERFLOW ', rows[11])
        self.assertEqual(overflow_rows(rows), ['paroles'])
        self.assertEqual(log.getvalue(), history)

    def test_smaller_terminals_get_a_reduced_banner_that_fits(self):
        for columns, height in ((184, 30), (170, 40), (120, 30), (100, 24), (80, 24), (60, 30), (50, 30), (80, 14)):
            with self.subTest(size=(columns, height)):
                rows = [re.sub(r'\x1b\[[?\d;]*[a-zA-Z]', '', row) for row in _header(columns, height, 0)]
                if height >= 14 and columns > 117:
                    expected = '#########'
                elif height >= 13 and columns > 84:
                    expected = '██████╗'
                elif height >= 13 and columns > 68:
                    expected = '|____/'
                else:
                    expected = '█'
                self.assertTrue(any(expected in row for row in rows))
                self.assertEqual(len({len(row) for row in rows}), 1)
                self.assertLess(len(rows[0]), columns)
                self.assertLessEqual(len(rows), height - 5)

    def test_banner_alternates_diagonals_without_changing_frame_size(self):
        def art_at(phase):
            return [re.sub(r'\x1b\[[?\d;]*[a-zA-Z]', '', row) for row in _header(200, 30, phase)[1:-1]]

        ascii_art = art_at(0)
        unicode_art = art_at(_BANNER_HOLD_TICKS)
        self.assertIn('/', ascii_art[0])
        self.assertIn('╱', unicode_art[0])
        self.assertIn('╲', unicode_art[0])
        self.assertEqual(unicode_art, [row.replace('/', '╱').replace('\\', '╲') for row in ascii_art])
        self.assertEqual(art_at(_BANNER_HOLD_TICKS * 2), ascii_art)

    def test_banner_tracks_valorant_theme_without_new_log_messages(self):
        green = '\x1b[38;2;43;255;136m'
        red = '\x1b[38;2;255;43;63m'
        turned_red = Event()
        returned_to_green = Event()

        class Terminal(io.StringIO):
            def write(self, text):
                result = super().write(text)
                if red in text:
                    turned_red.set()
                elif green in text and turned_red.is_set():
                    returned_to_green.set()
                return result

        with (tempfile.TemporaryDirectory() as tmp,
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(200, 30))):
            flag = Path(tmp) / 'valorant-theme'
            stream = Terminal()
            console = ConsoleOutput(stream, flag)
            try:
                console.write('[INCONNU] paroles\n')
                self.assertIn(green, stream.getvalue())
                flag.touch()
                self.assertTrue(turned_red.wait(timeout=2))
                flag.unlink()
                self.assertTrue(returned_to_green.wait(timeout=2))
                self.assertEqual(stream.getvalue().count('paroles'), 1)
            finally:
                console.finish()

    def test_now_playing_box_refreshes_without_new_logs(self):
        showed_track = Event()
        cleared_track = Event()

        class Terminal(io.StringIO):
            def write(self, text):
                result = super().write(text)
                if 'Cards · Doja Cat' in text:
                    showed_track.set()
                elif 'Aucune lecture' in text and showed_track.is_set():
                    cleared_track.set()
                return result

        with (tempfile.TemporaryDirectory() as tmp,
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(100, 24)),
              patch('launcher_console._VHS_INTERVAL', 0.02)):
            path = Path(tmp) / 'now-playing.json'
            stream = Terminal()
            console = ConsoleOutput(stream, now_playing_path=path)
            try:
                console.write('[PHOSPHO] prêt\n')
                self.assertIn('Aucune lecture', stream.getvalue())
                pending = path.with_suffix('.tmp')
                pending.write_text(json.dumps(['Cards', 'Doja Cat']), encoding='utf-8')
                pending.replace(path)
                self.assertTrue(showed_track.wait(timeout=2))
                rows = visible_console_rows(stream.getvalue())
                box_row = next(i for i, row in enumerate(rows) if 'NOW PLAYING' in row)
                expected_width = 99 if 'BOX SCREEN' in rows[1] else len(rows[0])
                self.assertEqual(len(rows[box_row]), expected_width)
                self.assertIn('Cards · Doja Cat', rows[box_row + 1])
                self.assertIn('PHOSPHO + VOIX', rows[box_row + 3])
                self.assertIn('prêt', rows[box_row + 4])
                console.clear_now_playing()
                self.assertTrue(cleared_track.wait(timeout=2))
            finally:
                console.finish()

    def show(self, history, size=(160, 60)):
        stream = io.StringIO()
        with (patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=size),
              patch('launcher_console.threading.Thread')):
            console = ConsoleOutput(stream)
            for line in history.splitlines(True):
                console.write(line)
        return visible_console_rows(stream.getvalue()), stream.getvalue()

    def box(self, rows, title):
        top = next(i for i, row in enumerate(rows) if f' {title} ' in row)
        end = next(i for i in range(top, len(rows)) if '└' in rows[i])
        return '\n'.join(rows[top:end])

    def test_every_tag_of_the_code_has_a_box(self):
        folder = Path(__file__).parent
        missing = {}
        for path in folder.glob('*.py'):
            if '.before-' in path.name or path.name.startswith('test_'):
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            tags = re.findall(r'(?:print|_afficher)\(\s*f?"\[([^\]\n{]{2,21})\] ', text) + re.findall(r'_debug\("([^"]+)"', text)
            for tag in tags:
                if tag.upper() not in _BOX_TAGS | {'WARN', 'OK'}:
                    missing.setdefault(tag, set()).add(path.name)
        self.assertEqual(missing, {}, 'à ranger dans _BOX_GROUPS (launcher_console.py)')

    def test_known_categories_never_go_in_overflow(self):
        history = ('[Karaoké] morceau aligné\n[Local] réponse locale\n[GPU] Suprim prête\n[MISSION] dossier écrit\n'
                   '[LYRICS] [X] Aucun candidat\n[LYRICS] 48 lignes\n[ETAPE] 50e écoute\n[POULS] 72 bpm\n')
        rows, raw = self.show(history)
        self.assertNotIn('OVERFLOW', raw)
        for title, text in (('ATELIER IA', 'morceau aligné'), ('CLAUDE + LOCAL', 'réponse locale'), ('LED', 'Suprim prête'),
                            ('PHOSPHO AGIT', 'dossier écrit'), ('BPM + LYRICS', '[X] Aucun candidat'),
                            ('BPM + LYRICS', '48 lignes'), ('YEUX', '72 bpm')):
            self.assertIn(text, self.box(rows, title))
        self.assertIn('\x1b[91m[X] Aucun candidat', raw)

    def test_lines_glued_by_two_programs_are_separated(self):
        rows, raw = self.show('[YT] Chynna @ 2.4s[LYRICS] YouTube: Chynna\n----------------------------------------[PC] mesure lente\n')
        self.assertIn('YouTube: Chynna', self.box(rows, 'BPM + LYRICS'))
        self.assertIn('mesure lente', self.box(rows, 'SERVEUR + PC'))
        self.assertNotIn('OVERFLOW', raw)

    def test_a_small_window_names_the_hidden_boxes(self):
        history = ''.join(f'[{tag}] ligne {tag}\n' for tag in ('LAUNCHER', 'IPHONE', 'VUE', 'MENAGE', 'CLAUDE', 'LED', 'PANEL',
                                                               'PC', 'MISSION', 'KARAOKÉ'))
        rows, raw = self.show(history, (90, 24))
        self.assertLessEqual(len(rows), 24)
        shown = overflow_rows(rows)
        self.assertEqual(len(shown), 1)
        self.assertTrue(shown[0].startswith('Fenêtre trop petite, cadres cachés : '), shown)
        tall, raw = self.show(history, (160, 34))                     # assez large : deux par deux, tout tient
        self.assertNotIn('OVERFLOW', '\n'.join(tall))

    def test_a_python_trace_becomes_one_line_in_the_box_of_its_file(self):
        history = ('[LED] prêt\nTraceback (most recent call last):\n'
                   '  File "C:\\Users\\tour\\box-screen\\led_fans.py", line 12, in run\n    _run_inner(stop_event)\n'
                   '  File "C:\\Python\\openrgb\\network.py", line 3, in send\n    ~~~~^^^\nopenrgb.utils.OpenRGBDisconnected\n')
        rows, raw = self.show(history)
        self.assertIn('Erreur dans led_fans.py : openrgb.utils.OpenRGBDisconnected', self.box(rows, 'LED'))
        self.assertNotIn('_run_inner', raw)
        self.assertNotIn('OVERFLOW', raw)

    def test_library_chatter_and_closed_pages_are_not_shown(self):
        history = ('[PHOSPHO] prêt\nINFO: [environment.cc:12] Creating LiteRT environment\n'
                   'WARNING: Logging before InitGoogle() is written to STDERR\n'
                   'C:\\x\\librosa\\rhythm.py:289: UserWarning: n_fft=384 is too large\n  return stft(\n'
                   "----------------------------------------\nException occurred during processing of request from ('1', 2)\n"
                   'Traceback (most recent call last):\n  File "C:\\Python\\socketserver.py", line 3, in handle\n'
                   'ConnectionAbortedError: [WinError 10053] An established connection was aborted\n')
        rows, raw = self.show(history)
        self.assertNotIn('OVERFLOW', raw)
        self.assertNotRegex(raw, 'LiteRT|InitGoogle|stft|10053|Exception')

    def test_lines_without_a_box_go_in_the_overflow_box_with_their_color(self):
        history = '[INCONNU] Vidéo synchronisée\n[NOUVEAU] Page prête\n[ERROR] Plus de réseau\n'
        log, console = io.StringIO(), io.StringIO()
        with (patch('sys.stdout', console),
              patch('launcher_console.enable_style', return_value=True),
              patch('launcher_console.shutil.get_terminal_size', return_value=(120, 30))):
            mirror_output(io.StringIO(history), log)

        rows = visible_console_rows(console.getvalue())
        self.assertEqual(overflow_rows(rows), ['Vidéo synchronisée', 'Page prête', 'Plus de réseau'])
        top = next(i for i, row in enumerate(rows) if ' OVERFLOW ' in row)
        self.assertEqual({len(row) for row in rows[top:top + 5]}, {len(rows[top])})
        self.assertIn('\x1b[91mPlus de réseau', console.getvalue())

    def test_console_highlights_an_error_without_the_category(self):
        rendered = format_line('[LED] Erreur de connexion\n')
        self.assertNotIn('[LED]', rendered)
        self.assertIn('\x1b[91mErreur de connexion\x1b[0m\n', rendered)

    def test_no_color_disables_styling_even_for_a_terminal(self):
        terminal = Mock()
        terminal.isatty.return_value = True
        with patch.dict(os.environ, {'NO_COLOR': '1'}):
            self.assertFalse(enable_style(terminal))

    def test_large_existing_log_is_rotated_on_the_first_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'launcher-watchdog.log'
            previous = b'x' * 40
            path.write_bytes(previous)
            with closing(WatchdogLog(path, maxBytes=32, backupCount=1, encoding='utf-8')) as log:
                log.write('Demarrage\n')
            self.assertEqual(path.read_text(encoding='utf-8'), 'Demarrage\n')
            self.assertEqual(path.with_suffix('.log.1').read_bytes(), previous)

    def test_rotation_during_child_output_keeps_only_one_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'launcher-watchdog.log'
            backup = path.with_suffix('.log.1')
            backup.write_text('vieux journal', encoding='utf-8')
            first = 'première ligne\n'
            second = 'deuxième ligne\n'
            with patch('sys.stdout', None), closing(
                    WatchdogLog(path, maxBytes=25, backupCount=1, encoding='utf-8')) as log:
                mirror_output(io.StringIO(first + second), log)
            self.assertEqual(backup.read_text(encoding='utf-8'), first)
            self.assertEqual(path.read_text(encoding='utf-8'), second)
            self.assertFalse(path.with_suffix('.log.2').exists())

    def test_startup_grace(self):
        self.assertFalse(stalled(Path('missing-heartbeat'), 100, 159))

    def test_missing_frame_after_startup(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            self.assertTrue(stalled(Path(tmp) / 'missing', 100, 161))

    def test_frame_timeout_and_recovery(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            heartbeat = Path(tmp) / 'frame'
            heartbeat.touch()
            os.utime(heartbeat, (150, 150))
            self.assertFalse(stalled(heartbeat, 100, 179))
            self.assertTrue(stalled(heartbeat, 100, 181))
            os.utime(heartbeat, (181, 181))
            self.assertFalse(stalled(heartbeat, 100, 182))

    def test_blocked_process_is_killed(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired('launcher', 5), 1]
        stop_child(child)
        child.terminate.assert_called_once()
        child.kill.assert_called_once()

    def test_graceful_stop_first(self):
        # Le launcher reçoit la demande d'arrêt, finit son image et sort : pas de terminate
        with tempfile.TemporaryDirectory() as tmp:
            req = Path(tmp) / 'stop-request'
            child = Mock()
            child.poll.side_effect = [None, 75]
            child.wait.return_value = 75
            stop_child(child, req)
            self.assertTrue(req.exists())
            child.terminate.assert_not_called()

    def test_graceful_stop_ignored_then_forced(self):
        with tempfile.TemporaryDirectory() as tmp:
            child = Mock()
            child.poll.return_value = None
            child.wait.side_effect = [subprocess.TimeoutExpired('launcher', 5), 0]
            stop_child(child, Path(tmp) / 'stop-request')
            child.terminate.assert_called_once()

    def test_old_launcher_found_by_port(self):
        out = """
Connexions actives

  Proto  Adresse locale         Adresse distante       Etat
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1100
  TCP    0.0.0.0:7420           0.0.0.0:0              LISTENING       5120
  TCP    127.0.0.1:7422         0.0.0.0:0              ECOUTE          5004
  TCP    127.0.0.1:7420         127.0.0.1:53211        ESTABLISHED     5120
  TCP    127.0.0.1:53211        127.0.0.1:7420         ESTABLISHED     9999
  TCP    [::]:7420              [::]:0                 LISTENING       5120
  TCP    0.0.0.0:17420          0.0.0.0:0              LISTENING       7777
"""
        self.assertEqual(listening_pids(out, (7422, 7420)), {5120, 5004})


if __name__ == '__main__':
    unittest.main()

