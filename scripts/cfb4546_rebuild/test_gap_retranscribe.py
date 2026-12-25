import re
import unittest

from gap_retranscribe import clip_window, find_word_gaps, splice_gap_words


def W(w, s, e):
    return {"w": w, "s": s, "e": e}


def dossier_count(words):
    heard = " ".join(w["w"].lower() for w in words)
    return len(re.findall(r"\bdossier (?:opens|open|closes|close)\b", heard))


class GapRetranscribeTest(unittest.TestCase):
    def test_run51794293153_cta_gap_found(self):
        # words jumped 2375.46 "1985." -> 2402.82 "Subscribe," (27.36s)
        words = [W("start", 0.0, 2374.50), W("in", 2374.50, 2374.90),
                 W("1985.", 2374.90, 2375.46), W("Subscribe,", 2402.82, 2403.40)]
        self.assertEqual(find_word_gaps(words), [(2375.46, 2402.82)])
        self.assertEqual(dossier_count(words), 0)  # gate would fail closed

    def test_exactly_threshold_is_not_a_gap(self):
        words = [W("a", 0.0, 1.0), W("b", 5.0, 6.0)]
        self.assertEqual(find_word_gaps(words), [])
        words[1]["s"] = 5.01
        self.assertEqual(find_word_gaps(words), [(1.0, 5.01)])

    def test_head_and_tail_gaps(self):
        words = [W("a", 6.0, 7.0), W("b", 8.0, 9.0)]
        self.assertEqual(find_word_gaps(words, narration_dur=20.0),
                         [(0.0, 6.0), (9.0, 20.0)])
        self.assertEqual(find_word_gaps([], narration_dur=20.0), [(0.0, 20.0)])
        self.assertEqual(find_word_gaps([], narration_dur=3.0), [])

    def test_splice_recovers_dossier_cta_exactly_once(self):
        words = [W("1985.", 2374.90, 2375.46), W("Subscribe,", 2402.82, 2403.40)]
        gap = (2375.46, 2402.82)
        clip = [W("The", 2376.0, 2376.2), W("Thrift", 2376.2, 2376.6),
                W("Drug", 2376.6, 2377.0), W("dossier", 2377.0, 2377.5),
                W("opens", 2377.5, 2378.0), W("Collapse", 2378.0, 2378.6)]
        merged, n = splice_gap_words(words, gap, clip)
        self.assertEqual(n, 6)
        self.assertEqual(dossier_count(merged), 1)  # count==1 assert passes
        self.assertEqual([w["s"] for w in merged],
                         sorted(w["s"] for w in merged))

    def test_pad_boundary_words_not_duplicated(self):
        words = [W("1985.", 2374.90, 2375.46), W("Subscribe,", 2402.82, 2403.40)]
        gap = (2375.46, 2402.82)
        # padded clip re-hears both boundary words: midpoints outside gap
        clip = [W("1985.", 2374.90, 2375.46), W("dossier", 2377.0, 2377.5),
                W("opens", 2377.5, 2378.0), W("Subscribe,", 2402.82, 2403.40)]
        merged, n = splice_gap_words(words, gap, clip)
        self.assertEqual(n, 2)
        self.assertEqual(dossier_count(merged), 1)
        self.assertEqual(sum(1 for w in merged if w["w"] == "Subscribe,"), 1)
        self.assertEqual(sum(1 for w in merged if w["w"] == "1985."), 1)

    def test_empty_clip_stays_fail_closed(self):
        words = [W("a", 0.0, 1.0), W("b", 30.0, 31.0)]
        merged, n = splice_gap_words(words, (1.0, 30.0), [])
        self.assertEqual((len(merged), n), (2, 0))
        self.assertEqual(dossier_count(merged), 0)  # assert still fires

    def test_duplicate_recovery_stays_fail_closed(self):
        words = [W("a", 0.0, 1.0), W("b", 60.0, 61.0)]
        clip = [W("dossier", 10.0, 10.5), W("opens", 10.5, 11.0),
                W("dossier", 40.0, 40.5), W("opens", 40.5, 41.0)]
        merged, n = splice_gap_words(words, (1.0, 60.0), clip)
        self.assertEqual(n, 4)
        self.assertEqual(dossier_count(merged), 2)  # assert still fires

    def test_kept_words_clamped_inside_gap(self):
        words = [W("a", 0.0, 1.0), W("b", 30.0, 31.0)]
        clip = [W("dossier", 0.5, 29.5), W("opens", 29.5, 30.4)]
        merged, n = splice_gap_words(words, (1.0, 30.0), clip)
        self.assertEqual(n, 2)
        for w in merged[1:-1]:
            self.assertGreaterEqual(w["s"], 1.0)
            self.assertLessEqual(w["e"], 30.0)
            self.assertGreater(w["e"], w["s"])

    def test_clip_window_padded_and_clamped(self):
        self.assertEqual(clip_window((2375.46, 2402.82), 2430.0),
                         (2373.96, 2404.32))
        self.assertEqual(clip_window((0.0, 6.0), 20.0), (0.0, 7.5))
        self.assertEqual(clip_window((9.0, 20.0), 20.0), (7.5, 20.0))


if __name__ == "__main__":
    unittest.main()
