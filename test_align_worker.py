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


class Extraits(unittest.TestCase):
    """Extraits de 15 s (extraits.py) : début du morceau, silence du départ sauté."""

    def test_silence_du_depart(self):
        log = ("[silencedetect @ 0x1] silence_start: 0\n[silencedetect @ 0x1] silence_end: 2.437 | "
               "silence_duration: 2.437\n[silencedetect @ 0x1] silence_start: 41.2\n")
        self.assertEqual(worker.silence_debut(log), 2.44)

    def test_morceau_qui_commence_tout_de_suite(self):
        self.assertEqual(worker.silence_debut(""), 0.0)
        self.assertEqual(worker.silence_debut("silence_start: 12.5\nsilence_end: 13.1\n"), 0.0)

    def test_premiere_minute_muette(self):
        with self.assertRaisesRegex(ValueError, "Pas de son"):
            worker.silence_debut("silence_start: 0\n")

    def test_coupe_demandee_a_ffmpeg(self):
        cmd = worker.ffmpeg_coupe("in.webm", 2.44, 15, "out.ogg", "opus")
        self.assertEqual(cmd[cmd.index("-ss") + 1], "2.44")
        self.assertEqual(cmd[cmd.index("-t") + 1], "15")
        self.assertLess(cmd.index("-ss"), cmd.index("-i"))
        filtre = cmd[cmd.index("-af") + 1]
        self.assertIn("afade=t=out:st=14:d=1", filtre)
        self.assertIn("loudnorm", filtre)
        self.assertIn("libopus", cmd)
        self.assertIn("libvorbis", worker.ffmpeg_coupe("in", 0, 15, "out", "vorbis"))

    def test_extrait_ecrit_a_l_endroit_donne(self):
        def run(cmd, **kw):
            if "silencedetect" in " ".join(cmd):
                return SimpleNamespace(returncode=0, stderr="silence_start: 0\nsilence_end: 1.5\n")
            if "libopus" in cmd:
                return SimpleNamespace(returncode=1, stderr="Unknown encoder 'libopus'")
            Path(cmd[-1]).write_bytes(b"OggS" + b"x" * 100)
            return SimpleNamespace(returncode=0, stderr="")

        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as dest:
            sortie = Path(dest, "123456.ogg")
            job = {"artist": "A", "title": "B", "duration": 150, "sortie": str(sortie), "longueur": 15}
            with patch.object(worker, "download_audio", return_value=(str(Path(directory, "audio.webm")), "vid")):
                out = worker.extrait(job, directory, run=run)
            self.assertEqual(out, {"source": "vid", "debut": 1.5, "duree": 15.0})
            self.assertTrue(sortie.read_bytes().startswith(b"OggS"))
            self.assertFalse(Path(dest, "123456.ogg.part").exists())

    def test_calcul_d_extrait_dit_quelle_etape_a_echoue(self):
        job = {"kind": "extrait", "artist": "A", "title": "B"}
        for error, stage in [(worker.AudioDownloadError("HTTP Error 403"), "Téléchargement audio"),
                             (RuntimeError("ffmpeg : boum"), "Coupe")]:
            with (self.subTest(stage=stage), tempfile.TemporaryDirectory() as directory,
                  patch.object(worker, "extrait", side_effect=error), patch.object(worker, "align") as align_):
                worker.compute(job, directory)
                report = json.loads(Path(directory, "result.json").read_text(encoding="utf-8"))
                self.assertEqual(report["error"], f"{stage} : {error}")
                align_.assert_not_called()

    def test_extraits_d_abord_puis_karaoke(self):
        import threading
        stop = threading.Event()
        calls = []

        def one(base, s):
            calls.append(base)
            if base == "align":
                stop.set()
            return False

        with patch.object(worker, "run_one", side_effect=one), patch.object(worker, "analyse_prete", return_value=False):
            worker.run(stop)
        self.assertEqual(calls, ["mixage", "extraits", "skip", "align"])

    def test_extraits_puis_analyse_puis_karaoke(self):
        import threading
        stop = threading.Event()
        calls = []

        def one(base, s):
            calls.append(base)
            if base == "align":
                stop.set()
            return False

        with patch.object(worker, "run_one", side_effect=one), patch.object(worker, "analyse_prete", return_value=True):
            worker.run(stop)
        self.assertEqual(calls, ["mixage", "extraits", "skip", "analyse", "align"])

    def test_une_analyse_passe_avant_le_karaoke(self):
        import threading
        stop = threading.Event()
        calls = []

        def one(base, s):
            calls.append(base)
            if base == "analyse":
                stop.set()
            return base == "analyse"

        with patch.object(worker, "run_one", side_effect=one), patch.object(worker, "analyse_prete", return_value=True):
            worker.run(stop)
        self.assertEqual(calls, ["mixage", "extraits", "skip", "analyse"])

    def test_skip_refuse_une_autre_version(self):
        with tempfile.TemporaryDirectory() as d, patch.object(worker, "download_audio", return_value=("x", "autreversio")), \
                patch("builtins.print"):
            worker.compute({"kind": "skip", "video_id": "abcdefghijk", "artist": "A", "title": "T"}, d)
            self.assertIn("plus sur YouTube", json.loads(Path(d, "result.json").read_text(encoding="utf-8"))["error"])

    def test_analyse_ecrit_le_fichier(self):
        with tempfile.TemporaryDirectory() as directory:
            sortie = Path(directory, "abc.json")
            job = {"id": "x", "kind": "analyse", "artist": "A", "title": "T", "duration": 200, "sortie": str(sortie)}
            fake = SimpleNamespace(analyser=lambda path: {"duree": 200.0, "temps": [0.5], "parties": []})
            with patch.object(worker, "download_audio", return_value=("audio.webm", "vid12345678")), \
                    patch.dict(sys.modules, {"analyse_calcul": fake}):
                worker.compute(job, directory)
            report = json.loads(Path(directory, "result.json").read_text(encoding="utf-8"))
            self.assertEqual(report, {"source": "vid12345678", "duree": 200.0})
            data = json.loads(sortie.read_text(encoding="utf-8"))
            self.assertEqual((data["source"], data["artist"], data["title"]), ("vid12345678", "A", "T"))
            self.assertFalse(Path(directory, "abc.json.part").exists())

    def test_analyse_echec_renvoie_une_erreur(self):
        with tempfile.TemporaryDirectory() as directory:
            job = {"id": "x", "kind": "analyse", "artist": "A", "title": "T", "duration": 200,
                   "sortie": str(Path(directory, "abc.json"))}
            with patch.object(worker, "download_audio", side_effect=worker.AudioDownloadError("403")):
                worker.compute(job, directory)
            report = json.loads(Path(directory, "result.json").read_text(encoding="utf-8"))
            self.assertEqual(report["error"], "Téléchargement audio : 403")

    def test_routes_des_extraits(self):
        with patch.object(worker, "urlopen", return_value=io.BytesIO(b"null")) as open_url:
            self.assertIsNone(worker.api("job", base="extraits"))
        self.assertTrue(open_url.call_args.args[0].full_url.endswith("/api/extraits/job"))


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
