import sys
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import align_worker as worker
from align_worker import align


class Worker(unittest.TestCase):
    def test_audio_et_paroles_sans_reseau(self):
        youtube, stable, whisper = MagicMock(), MagicMock(), MagicMock()
        ydl = youtube.YoutubeDL.return_value.__enter__.return_value
        audio = {"duration": 12, "webpage_url": "version", "id": "test"}
        ydl.extract_info.side_effect = [{"entries": [dict(audio, duration=20, id="autre"), audio]}, audio]
        whisper.audio.SAMPLE_RATE = 1
        whisper.load_audio.return_value = [0] * 12
        model = stable.load_model.return_value
        model.detect_language.return_value = (None, {"fr": 1})
        words = [SimpleNamespace(word=" Mon", start=1.0, end=1.5),
                 SimpleNamespace(word=" écran", start=1.5, end=2.0)]
        model.align.return_value.segments = [SimpleNamespace(words=words)]
        job = {"artist": "A", "title": "B", "duration": 12, "lines": [[1, "Mon écran"]]}
        with patch.dict(sys.modules, torch=MagicMock(), yt_dlp=youtube, stable_whisper=stable, whisper=whisper):
            output = align(job, ".")
        self.assertEqual([[0, 3, 1, 1.5], [4, 9, 1.5, 2]], output["lines"]["0"])
        self.assertEqual("fr", model.align.call_args.kwargs["language"])
        self.assertEqual("Mon écran", model.align.call_args.args[1])   # une ligne à la fois, dans sa fenêtre
        opts = youtube.YoutubeDL.call_args.args[0]
        self.assertEqual(["ejs:github"], opts["remote_components"])
        self.assertEqual({"deno": {}, "node": {}}, opts["js_runtimes"])

    def test_api_retries_a_heartbeat_with_the_same_job(self):
        with patch.object(worker, "urlopen", side_effect=[URLError(TimeoutError()), io.BytesIO(b"true")]) as open_url:
            self.assertTrue(worker.api("heartbeat", {"id": "morceau"}))
        first, second = [call.args[0] for call in open_url.call_args_list]
        self.assertIs(first, second)
        self.assertEqual(json.loads(second.data), {"id": "morceau"})

    def test_api_reports_route_and_does_not_repeat_a_reservation(self):
        with patch.object(worker, "urlopen", side_effect=URLError(TimeoutError("timed out"))) as open_url:
            with self.assertRaisesRegex(OSError, r"/align/job.*timed out"):
                worker.api("job")
        open_url.assert_called_once()

    def test_api_does_not_retry_a_refused_result(self):
        error = HTTPError("http://localhost", 403, "Forbidden", {}, None)
        with patch.object(worker, "urlopen", side_effect=error) as open_url:
            with self.assertRaisesRegex(OSError, r"/align/result.*403"):
                worker.api("result", {"id": "morceau"})
        open_url.assert_called_once()

    def test_calculation_reports_which_stage_failed(self):
        job = {"artist": "A", "title": "B"}
        for error, stage in [(worker.AudioDownloadError("HTTP Error 403"), "Téléchargement audio"),
                             (RuntimeError("modèle absent"), "Alignement")]:
            with (self.subTest(stage=stage), tempfile.TemporaryDirectory() as directory,
                  patch.object(worker, "align", side_effect=error)):
                worker.compute(job, directory)
                report = json.loads(Path(directory, "result.json").read_text(encoding="utf-8"))
                self.assertEqual(report["error"], f"{stage} : {error}")

    def test_second_pass_recovers_only_a_collapsed_first_word(self):
        def result(start, end, next_end):
            words = [SimpleNamespace(word=" Le", start=start, end=end),
                     SimpleNamespace(word=" soleil", start=end, end=next_end)]
            return SimpleNamespace(segments=[SimpleNamespace(words=words)])

        model = MagicMock()
        model.align.side_effect = [result(1.2, 1.2, 1.7), result(1.08, 1.2, 1.8)]
        self.assertEqual(worker.align_line(model, [], "Le soleil", "fr", 0),
                         [[0, 2, 1.08, 1.2], [3, 9, 1.2, 1.7]])
        self.assertFalse(model.align.call_args.kwargs["presplit"])

        model.align.side_effect = [result(1.2, 1.2, 1.7), result(0.1, 1.2, 1.8)]
        self.assertEqual(worker.align_line(model, [], "Le soleil", "fr", 0)[0], [0, 2, 1.2, 1.2])


class Fenetres(unittest.TestCase):
    def test_decalage_et_vitesse_du_morceau(self):
        """Chaque ligne est cherchée là où elle tombe vraiment : lrc × vitesse + décalage."""
        youtube, stable, whisper = MagicMock(), MagicMock(), MagicMock()
        ydl = youtube.YoutubeDL.return_value.__enter__.return_value
        audio = {"duration": 100, "webpage_url": "v", "id": "t"}
        ydl.extract_info.side_effect = [audio, audio]
        whisper.audio.SAMPLE_RATE = 1
        whisper.load_audio.return_value = list(range(100))
        model = stable.load_model.return_value
        model.detect_language.return_value = (None, {"en": 1})
        model.align.return_value.segments = [SimpleNamespace(words=[SimpleNamespace(word=" ooh", start=1.5, end=2.0)])]
        job = {"artist": "A", "title": "B", "duration": 100, "video_id": "tJkPh2vluFQ",
               "lines": [[10, "ooh"], [20, "ooh"]], "offset": 52.25, "speed": 0.984, "calibrated": True}
        with patch.dict(sys.modules, torch=MagicMock(), yt_dlp=youtube, stable_whisper=stable, whisper=whisper):
            out = align(job, ".")
        first_clip = model.align.call_args_list[0].args[0]
        self.assertEqual(first_clip[0], int(10 * 0.984 + 52.25 - 1.5))       # fenêtre autour de 62 s
        self.assertAlmostEqual(out["lines"]["0"][0][2], 60.59 + 1.5, places=1)


class Decoupage(unittest.TestCase):
    def test_apostrophe_et_ponctuation(self):
        from align_worker import word_times
        line = "J'ai vu, bébé"
        pieces = [(" J'", 1.0, 1.2), ("ai", 1.2, 1.5), (" vu", 1.5, 1.8), (",", 1.8, 1.8), (" Bébé", 2.0, 2.6)]
        self.assertEqual(word_times(line, pieces), [[0, 4, 1.0, 1.5], [5, 8, 1.5, 1.8], [9, 13, 2.0, 2.6]])

    def test_mot_sans_heure(self):
        from align_worker import word_times
        self.assertIsNone(word_times("un deux", [(" un", 1, 2)]))

    def test_recherche_sans_les_mentions_youtube(self):
        from align_worker import search_terms
        self.assertEqual(search_terms("Little Simz", "Backseat | A COLORS SHOW (Clip Officiel)")[1],
                         "Little Simz Backseat | A COLORS SHOW")

    def test_video_ecoutee_puis_recherche(self):
        from align_worker import pick_url
        ydl = MagicMock()
        ydl.extract_info.side_effect = [Exception("Video unavailable"),
                                        {"entries": [{"id": "x", "duration": 200, "webpage_url": "u"}]}]
        self.assertEqual(pick_url(ydl, {"video_id": "tJkPh2vluFQ", "artist": "A", "title": "B", "duration": 201}), "u")
