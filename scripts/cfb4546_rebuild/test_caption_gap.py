import unittest

from caption_gap import HOLD_MAX, clamp_end, dead_gaps, hold_end, preflight


class CaptionGapTest(unittest.TestCase):
    def test_ep46_cue34_pause_held(self):
        # run 51730835005: 4.76s dead gap at cue 34 after render
        self.assertEqual(hold_end(100.0, 104.76), 104.76)
        self.assertEqual(clamp_end(97.0, 100.0, 104.76), 104.76)

    def test_small_pause_held(self):
        self.assertEqual(hold_end(10.0, 12.5), 12.5)

    def test_hold_max_boundary(self):
        self.assertEqual(hold_end(0.0, HOLD_MAX), HOLD_MAX)
        self.assertEqual(hold_end(0.0, HOLD_MAX + 0.01), 0.0)

    def test_no_next_cue(self):
        self.assertEqual(hold_end(10.0, None), 10.0)
        self.assertEqual(clamp_end(10.0, 12.0, None), 12.0)

    def test_six_second_cap_without_hold(self):
        self.assertEqual(clamp_end(0.0, 9.0, 30.0), 6.0)

    def test_cap_does_not_truncate_held_cue(self):
        # cue would cap at s+6=6.0, held end 9.5 must survive
        self.assertEqual(clamp_end(0.0, 5.0, 9.5), 9.5)

    def test_min_duration(self):
        self.assertEqual(clamp_end(10.0, 10.1, None), 10.4)

    def test_preflight_allows_real_pause(self):
        self.assertAlmostEqual(
            preflight([(0.0, 3.0), (7.76, 10.0)]), 4.76)

    def test_preflight_fails_fast_on_hole(self):
        with self.assertRaises(AssertionError):
            preflight([(0.0, 3.0), (92.0, 95.0)])  # loop17 89s hole class

    def test_clamped_sequence_dead_gap_assert(self):
        raw = [(0.0, 3.0), (7.76, 10.0), (11.0, 14.0), (18.5, 20.0)]
        out, prev_e = [], 0.0
        for i, (s0, e0) in enumerate(raw):
            nxt = raw[i + 1][0] if i + 1 < len(raw) else None
            s1 = max(s0, prev_e)
            e1 = clamp_end(s1, min(e0, nxt) if nxt and nxt > s1 else e0, nxt)
            out.append((s1, e1))
            prev_e = e1
        self.assertLessEqual(max(dead_gaps(out)), 2.0)
        self.assertTrue(all(out[i][1] <= out[i + 1][0]
                            for i in range(len(out) - 1)))


if __name__ == "__main__":
    unittest.main()
