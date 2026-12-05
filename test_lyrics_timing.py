import unittest
from unittest.mock import patch
import lyrics_source as source

class LyricsTimingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(source, "_backup_cache"))
        self.enterContext(patch.object(source, "_flush_cache_if_dirty"))

    def test_intro_has_no_line_until_first_timestamp(self):
        self.assertEqual(source._current_idx([(10,'one'),(20,'two')],9.9),-1)
        self.assertEqual(source._current_idx([(10,'one'),(20,'two')],10),0)
        self.assertEqual(source._current_idx([(10,'one'),(20,'two')],20),1)

    def test_manual_offset_applies_immediately_in_seconds(self):
        cache={source._cache_key('A','B'):{'offset':-18.8}}
        with patch.object(source,'_state',{'artist':'A','title':'B'}), patch.object(source,'_calibrated_offset',-18.8), patch.object(source,'_get_disk_cache',return_value=cache), patch.object(source,'_mark_cache_dirty'), patch.object(source,'_flush_cache_if_dirty'):
            source.set_song_offset('A','B',0.3)
            self.assertEqual(source._calibrated_offset,0.3)
            self.assertEqual(cache[source._cache_key('A','B')]['offset'],0.3)
            self.assertEqual(cache[source._cache_key('A','B')]['offset_source'],'manual')

    def test_other_song_does_not_shift_current_playback(self):
        with patch.object(source,'_state',{'artist':'A','title':'B'}), patch.object(source,'_calibrated_offset',0), patch.object(source,'_get_disk_cache',return_value={}):
            source.set_song_offset('Other','Track',2)
            self.assertEqual(source._calibrated_offset,0)

    def test_uncached_song_saves_and_restores_manual_half_second(self):
        cache = {}
        with patch.object(source, '_get_disk_cache', return_value=cache), patch.object(source, '_mark_cache_dirty'), patch.object(source, '_flush_cache_if_dirty') as flush:
            source.set_song_offset('New', 'Song', 0.5)
            flush.assert_called_once()
            self.assertEqual(source._load_offset('New', 'Song'), (0.5, True))
            self.assertEqual(source._load_offset('Next', 'Song'), (None, False))
            self.assertIsNone(source._get_cached_lyrics('New', 'Song'))
            source._set_cached_lyrics('New', 'Song', [(1, 'line')], '', 2)
            self.assertEqual(source._load_offset('New', 'Song'), (0.5, True))

    def test_invalid_offsets_rejected(self):
        for value in (float('nan'),float('inf'),61,-61):
            with self.assertRaises(ValueError): source.set_song_offset('A','B',value)

    def test_youtube_and_windows_share_lyrics_through_extension_dropouts(self):
        frames = []
        now = 100.0
        windows_title = 'Doja Cat - Paint The Town Red (Official Video)'
        windows = ('dojacat', windows_title, 5.0)
        steps = iter([
            (101.0, ('first', 'Doja Cat', 'Paint The Town Red', 6.0), windows),
            (105.0, None, (*windows[:2], 10.0)),
            (106.0, ('first', 'Doja Cat', 'Paint The Town Red', 11.0), windows),
            (108.1, ('second', 'Charli xcx', 'Guess', 1.0), windows),
            (112.0, None, ('Charli xcx', 'Guess (Official Video)', 4.5)),
            (114.5, None, ('Little Simz', 'Gorilla', 1.0)),
            (117.0, None, ('Little Simz', 'Gorilla', 435.866702)),
            (121.0, None, ('Little Simz', 'Gorilla', 435.866702)),
            (15000.0, None, ('Little Simz', 'Gorilla', 435.866702)),
            (15002.0, None, ('Little Simz', 'Gorilla', 0.0)),
            (15004.0, None, ('Little Simz', 'Gorilla', 0.0)),
            (15006.0, None, ('Little Simz', 'Gorilla', 2.0)),
            (15009.0, ('third', 'Remix (DJ X)', 'Next song', 1.0), None),
            (15012.5, None, None),
        ])
        lookups = []

        def load_lyrics(*args, **kwargs):
            lookups.append((args[1], source.get_state()))
            return {'synced': [(0.0, 'line')]}

        def advance(_):
            nonlocal now, windows
            frames.append(source.get_state())
            step = next(steps, None)
            if step is None:
                source._running = False
                return
            now, packet, windows = step
            if packet:
                source.set_youtube_position(*packet)

        with (patch.multiple(source, _running=True, _state=None, _youtube_pos=None,
                             _youtube_pos_t=None, _youtube_artist=None, _youtube_title=None,
                             _youtube_video_id=None, _youtube_last_video_id=None,
                             _youtube_video_ids_seen={}, _youtube_captions_tried=False,
                             _youtube_moved_t=None, _youtube_duration=None),
              patch.object(source.time, 'monotonic', side_effect=lambda: now),
              patch.object(source.time, 'sleep', side_effect=advance),
              patch('bpm_source._get_now_playing', return_value=None),
              patch.object(source, '_winrt_fetch', side_effect=lambda: windows),
              patch.object(source, '_get_disk_cache', return_value={}),
              patch.object(source, '_load_lyrics_for', side_effect=load_lyrics),
              patch.object(source, '_apply_lyrics_refinement', side_effect=lambda lyrics: lyrics),
              patch.object(source, '_apply_pending_choice', side_effect=lambda lyrics, *_: lyrics),
              patch.object(source, '_align_state'), patch.object(source, '_karaoke_for'),
              patch.object(source, '_translation_for'),
              patch.object(source, '_is_playing', side_effect=lambda: now != 15004.0)):
            source._run()

        # Windows voit le morceau en premier, puis l'extension arrive avec son propre nom : on passe
        # une fois sur le nom de l'extension (un seul nom par morceau, donc un seul décalage gardé),
        # puis les coupures de l'extension ne rechargent plus rien.
        self.assertEqual([frame['title'] for frame in frames],
                         [windows_title] + ['Paint The Town Red'] * 3 + ['Guess'] * 2
                         + ['Gorilla'] * 7 + ['Next song'] * 2)
        self.assertEqual([title for title, _ in lookups],
                         [windows_title, 'Paint The Town Red', 'Guess', 'Gorilla', 'Next song'])
        for title, loading_state in lookups:
            self.assertEqual(loading_state['title'], title)
            self.assertEqual(loading_state['lines'], [])
            self.assertTrue(loading_state['loading'])
        self.assertEqual([frame['raw_position'] for frame in frames],
                         [5.0, 6.0, 10.0, 11.0, 1.0, 4.5, 1.0, 435.866702,
                          439.866702, 439.866702, 0.0, 0.0, 2.0, 1.0, 1.0])
        self.assertFalse(frames[9]['playing'])
        self.assertFalse(frames[11]['playing'])
        self.assertTrue(frames[12]['playing'])

if __name__=='__main__': unittest.main()
