import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import mixage


class Mixage(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(mixage, "DIR", Path(root)))
        self.enterContext(patch.object(mixage, "_demande", {}))
        self.game = self.enterContext(patch("karaoke_align.in_game", return_value=False))
        self.track = dict(video_id="AbC12345_-Z", title="Titre", artist="Artiste", duration=160)

    def test_demande_groupee_et_ouverture_dans_le_bon_onglet(self):
        vid = self.track["video_id"]
        mixage.demander(self.track)
        travail = mixage.job()
        mixage.demander(self.track)
        self.assertIsNone(mixage.job())
        self.assertFalse(mixage.ouvrir("autreVideo1"))
        self.assertTrue(mixage.ouvrir(vid))
        self.assertFalse(mixage.ouvrir(vid))
        self.assertTrue(mixage.heartbeat(travail["id"]))
        self.game.return_value = True
        self.assertFalse(mixage.heartbeat(travail["id"]))
        self.assertIsNone(mixage.job())
        self.game.return_value = False
        reprise = mixage.job()
        self.assertNotEqual(travail["id"], reprise["id"])
        self.assertFalse(mixage.finish(dict(id=travail["id"], error="ancien")))
        self.assertTrue(mixage.finish(dict(id=reprise["id"], error="réessayer")))
        self.assertEqual(mixage.etat(vid), "réessayer")
        mixage.demander(self.track)
        self.assertIsNotNone(mixage.job())

    def test_cache_sur_disque_et_noms_des_pistes(self):
        vid = self.track["video_id"]
        (mixage.DIR / vid).mkdir()
        for nom in mixage.PISTES:
            (mixage.DIR / vid / (nom + ".ogg")).write_bytes(b"OggS")
        mixage.demander(self.track)
        self.assertEqual(mixage.etat(vid), "prêt")
        self.assertIsNone(mixage.job())
        self.assertIsNone(mixage.piste("../analyses", "bass"))
        self.assertIsNone(mixage.piste(vid, "../bass"))

    def test_aucun_morceau_et_duree_inconnue(self):
        for track in (None, self.track | {"duration": 0}, self.track | {"duration": 601}):
            self.assertNotIn("video", mixage.demander(track))
            self.assertIsNone(mixage.job())

    def test_sans_cuda_le_mixeur_signale_la_cause_avant_le_telechargement(self):
        import align_worker
        torch = MagicMock()
        torch.cuda.is_available.return_value = False
        with patch.dict(sys.modules, torch=torch, soundfile=MagicMock()), patch.object(align_worker, "download_audio") as dl:
            align_worker.compute(self.track | {"kind": "mixage"}, mixage.DIR)
            dl.assert_not_called()
        erreur = json.loads((mixage.DIR / "result.json").read_text("utf-8"))["error"]
        self.assertIn("CUDA indisponible", erreur)

    def test_le_mixeur_demande_cuda(self):
        torch = MagicMock()
        torch.cuda.is_available.return_value = True
        audio = ("morceau.wav", self.track["video_id"])
        with (patch("align_worker.download_audio", return_value=audio),
              patch("analyse_calcul.separer_stereo", return_value=(None, MagicMock(), mixage.PISTES, 44100)) as sep,
              patch.dict(sys.modules, torch=torch, soundfile=MagicMock())):
            mixage.fabriquer(self.track, mixage.DIR)
        sep.assert_called_once_with(audio[0], device="cuda")

    def test_ecriture_ogg_par_blocs_stereo_jusqua_la_derniere_trame(self):
        import numpy as np
        taille = mixage.TRAMES_PAR_BLOC_OGG
        self.assertLessEqual(taille, 8192)
        samples = np.arange(2 * (2 * taille + 17), dtype="float32").reshape(2, -1).T
        sf = MagicMock()
        with patch.dict(sys.modules, soundfile=sf):
            mixage.ecrire_piste("voix.ogg", samples, 44100)
        sf.SoundFile.assert_called_once_with("voix.ogg", "w", samplerate=44100, channels=2, subtype="VORBIS")
        sortie = sf.SoundFile.return_value.__enter__.return_value
        blocs = [appel.args[0] for appel in sortie.write.call_args_list]
        self.assertEqual([len(bloc) for bloc in blocs], [taille, taille, 17])
        np.testing.assert_array_equal(np.concatenate(blocs), samples)
