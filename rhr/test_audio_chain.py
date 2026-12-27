#!/usr/bin/env python3
"""Audio true-peak/splice regression tests (owner law 2026-12-27):
single limiter last, no post gain, float48k, crossfaded splices,
pauses 0.45-0.70s. Run: python3 -m unittest test_audio_chain -v"""
import array, json, os, shutil, subprocess, sys, tempfile, types, unittest, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.modules.setdefault('voiceforge', types.ModuleType('voiceforge'))  # import stub only
import rhr_hybrid_render as H
import revoice as R

HERE = os.path.dirname(os.path.abspath(__file__))
def src(name): return open(os.path.join(HERE, name)).read()

class TestLaw(unittest.TestCase):
    def test_pause_cap(self):
        for mod in (H, R):
            self.assertEqual(mod.cap_pause(1.2), 0.70)
            self.assertEqual(mod.cap_pause(0.1), 0.45)
            self.assertEqual(mod.cap_pause(0.55), 0.55)
    def test_single_limiter_no_int16(self):
        h = src('rhr_hybrid_render.py')
        self.assertEqual(h.count('alimiter='), 1, 'double limiter regressed')
        self.assertNotIn('pcm_s16le', h)
        self.assertNotIn('pcm_s16le', src('revoice.py'))
        self.assertIn('pcm_f32le', h); self.assertIn('pcm_f32le', src('revoice.py'))
    def test_splice_filter_crossfaded_float48k(self):
        f = H.splice_filter(100.0, 2.0, 80.0)
        self.assertEqual(f.count('acrossfade='), 2)
        self.assertIn('c1=qsin:c2=qsin', f)
        self.assertIn('aresample=48000', f); self.assertIn('sample_fmts=fltp', f)
        self.assertNotIn('alimiter', f); self.assertNotIn('volume=', f)
    def test_join_filter(self):
        f = R.build_join_filter(4)
        self.assertEqual(f.count('acrossfade='), 3)
        self.assertIn('channel_layouts=mono', f)
        self.assertTrue(R.build_join_filter(1).endswith('[aout]'))
    def test_plan_pause_edits(self):
        disp = ['One.', 'Two.', 'Three']
        times = [(0.0, 1.0), (1.1, 2.0), (3.5, 4.0)]  # gaps 0.1 (insert), 1.5 (cap)
        cuts = R.plan_pause_edits(disp, times)
        self.assertEqual(len(cuts), 2)
        self.assertAlmostEqual(cuts[0][1], 0.35, places=6)
        self.assertAlmostEqual(cuts[1][1], -0.80, places=6)
        # remove-only mode never inserts
        self.assertEqual(len(R.plan_pause_edits(disp, times, insert=False)), 1)
    def test_apply_pause_edits_faded(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 'n.wav'); sr = 48000
            smp = array.array('f', [0.5] * sr)  # 1s constant: hard splice would step 0.5
            with wave.open(p, 'wb') as w:
                w.setnchannels(1); w.setsampwidth(4); w.setframerate(sr)
                w.writeframes(smp.tobytes())
            R.apply_pause_edits(p, [(0.5, 0.45)])
            with wave.open(p, 'rb') as w:
                out = array.array('f'); out.frombytes(w.readframes(w.getnframes()))
            self.assertAlmostEqual(len(out) / sr, 1.45, places=3)
            steps = max(abs(out[i+1] - out[i]) for i in range(len(out) - 1))
            self.assertLess(steps, 0.01, f'splice click step {steps}')
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg absent')
    def test_join_parts_float48k(self):
        with tempfile.TemporaryDirectory() as td:
            parts = []
            for i, freq in enumerate((440, 660)):
                p = os.path.join(td, f'p{i}.wav'); parts.append(p)
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi',
                                '-i', f'sine=frequency={freq}:sample_rate=24000', '-t', '0.5',
                                '-c:a', 'pcm_s16le', p], check=True)
            out = os.path.join(td, 'joined.wav'); R.join_parts(parts, out)
            probe = json.loads(subprocess.run(
                ['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name,sample_rate,channels',
                 '-of', 'json', out], capture_output=True, text=True, check=True).stdout)
            st = probe['streams'][0]
            self.assertEqual((st['codec_name'], st['sample_rate'], st['channels']),
                             ('pcm_f32le', '48000', 1))

if __name__ == '__main__':
    unittest.main()
