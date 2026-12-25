import unittest

from opening_gate import (GATE_SUFFIX, T2_QUESTION, exterior_bonus, first_yes,
                          midpoint_offset, asset_scan_offsets, cue_piece, offset_variants, partition_bad,
                          rank_candidates, render_vf, snap_insert, t2_piece, t2_source_time)


def win(wid, topic="store", clip=0.0, uses=0):
    return {"id": wid.split("#")[0], "window_id": wid, "topic": topic,
            "clip": clip, "uses": uses, "win_start": 10.0, "win_end": 40.0,
            "dur": 200.0}


class OpeningGateTest(unittest.TestCase):
    def test_gate_question_unchanged_verbatim(self):
        self.assertEqual(
            T2_QUESTION,
            "Does this frame clearly show a level, legible storefront or "
            "drugstore/store frontage filling the frame? Answer no if "
            "tilted/Dutch-angle, dominated by cars/street traffic, "
            "soft/unreadable signage, blank, cartoon, title card, or "
            "unrelated closeup.")
        self.assertIn('{"yes":true|false', GATE_SUFFIX)

    def test_t2_piece_and_source_math(self):
        cues = [{"s": 0.4, "e": 3.0}, {"s": 3.0, "e": 6.0}]
        ci, start, end = t2_piece(cues)
        self.assertEqual((ci, start, end), (0, 0.0, 3.0))
        # window 10-40, seg 3s: offset = 25-1.5=23.5; t=2 -> 25.5 source
        self.assertEqual(midpoint_offset(10.0, 40.0, 3.0, 200.0), 23.5)
        self.assertEqual(t2_source_time(10.0, 40.0, 200.0, start, end), 25.5)
        # t2 in second cue: piece starts at cue start, offset within seg
        cues2 = [{"s": 0.0, "e": 1.5}, {"s": 1.5, "e": 5.0}]
        ci, start, end = t2_piece(cues2)
        self.assertEqual((ci, start, end), (1, 1.5, 5.0))
        self.assertAlmostEqual(
            t2_source_time(10.0, 40.0, 200.0, start, end),
            midpoint_offset(10.0, 40.0, 3.5, 200.0) + 0.5)

    def test_midpoint_clamps_inside_window_and_eof(self):
        # seg longer than window: offset pinned to window start bound
        self.assertEqual(midpoint_offset(10.0, 40.0, 35.0, 200.0), 10.0)
        # window near EOF: offset+seg never past duration
        off = midpoint_offset(180.0, 199.0, 10.0, 200.0)
        self.assertLessEqual(off + 10.0, 200.0)

    def test_render_filter_equality(self):
        vf = render_vf(3.0)
        self.assertEqual(
            vf,
            "scale=1920:1080:force_original_aspect_ratio=increase,"
            "crop=1920:1080,fps=30,eq=brightness=0.07:contrast=0.96,"
            "tpad=stop_mode=clone:stop_duration=3.000,format=yuv420p")
        # preflight appends only the gate downscale to the render chain
        self.assertTrue((vf + ",scale=768:432").startswith(
            "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080"))

    def test_rank_clip_desc_caps_adjacency_exclude(self):
        pool = [win("A#0", clip=0.05), win("B#0", clip=0.09),
                win("C#0", clip=0.07, uses=15),          # window cap
                win("D#0", topic="street", clip=0.99),   # not hook topic
                win("E#0", clip=0.08),                   # neighbour asset
                win("F#0", clip=0.06)]
        assign = [{"asset": "X", "window_id": "X#0"},
                  {"asset": "Y", "window_id": "Y#0"},
                  {"asset": "E", "window_id": "E#0"}]
        got = rank_candidates(pool, 1, assign, {"F": 25}, cap=15,
                              asset_cap=25, exclude={"A#0"})
        # loop25d cap-blind: C (window cap) + F (asset cap) stay eligible
        self.assertEqual([p["window_id"] for p in got], ["B#0", "C#0", "F#0"])
        # current window stays eligible even at cap (uses count this cue)
        pool2 = [win("Y#0", clip=0.01, uses=15)]
        self.assertEqual(
            [p["window_id"] for p in rank_candidates(
                pool2, 1, assign, {"Y": 25}, 15, 25)], ["Y#0"])

    def test_first_yes_and_fail_fast_none(self):
        cands = [win("A#0"), win("B#0"), win("C#0")]
        asked = []
        got = first_yes(cands, lambda p: asked.append(p["window_id"]) or
                        p["window_id"] == "B#0")
        self.assertEqual(got["window_id"], "B#0")
        self.assertEqual(asked, ["A#0", "B#0"])  # stops at first yes
        self.assertIsNone(first_yes(cands, lambda p: False))

    def test_rank_per_asset_cap_deepens_past_crowding(self):
        pool = [win(f"A#{i}", clip=0.9 - i * 0.01) for i in range(6)]
        pool += [win("B#0", clip=0.1), win("C#0", clip=0.05)]
        assign = [{"asset": "X", "window_id": "X#0"},
                  {"asset": "Y", "window_id": "Y#0"},
                  {"asset": "Z", "window_id": "Z#0"}]
        got = [p["window_id"] for p in rank_candidates(pool, 1, assign, {}, 15, 25)]
        self.assertEqual(got, ["A#0", "A#1", "A#2", "A#3", "B#0", "C#0"])  # loop25c per_asset=4

    def test_offset_variants_inside_window_not_midpoint(self):
        offs = offset_variants(10.0, 40.0, 2.84, 200.0)
        self.assertTrue(offs)
        for o in offs:
            self.assertGreaterEqual(o, 10.0)
            self.assertLessEqual(o + 2.84, 40.0)
            self.assertGreater(abs(o - midpoint_offset(10.0, 40.0, 2.84, 200.0)), 1.0)
        self.assertEqual(offset_variants(10.0, 12.0, 2.84, 200.0), [])

    def test_exterior_name_bonus_ranks_storefront_first(self):
        pool = [win("Troubles1925_2#14", clip=0.05),
                win("Artist_Paints_Empty_Storefront_Windows#0", clip=0.03)]
        for p in pool: p["clip_store"] = p["clip"]; p["title"] = ""
        assign = [{"asset": "X", "window_id": "X#0"},
                  {"asset": "Y", "window_id": "Y#0"},
                  {"asset": "Z", "window_id": "Z#0"}]
        got = [p["window_id"] for p in rank_candidates(pool, 1, assign, {}, 15, 25)]
        self.assertEqual(got[0], "Artist_Paints_Empty_Storefront_Windows#0")
        self.assertGreater(exterior_bonus(pool[1]), 0)
        self.assertEqual(exterior_bonus(pool[0]), 0.0)

    def test_asset_scan_offsets_cover_duration(self):
        offs = asset_scan_offsets(600.0, 2.84)
        self.assertLessEqual(len(offs), 30)
        self.assertEqual(offs[0], 0.0)
        self.assertLessEqual(offs[-1] + 2.84, 600.0)
        self.assertGreater(offs[-1], 500.0)
        self.assertEqual(asset_scan_offsets(2.0, 2.84), [0.0])

    def test_cue_piece_hook_cues(self):
        cues = [{"s": 0.4, "e": 1.7}, {"s": 1.7, "e": 4.5}, {"s": 4.56, "e": 7.0}]
        self.assertEqual(cue_piece(cues, 0), (0.0, 1.7))
        self.assertEqual(cue_piece(cues, 1), (1.7, 4.56))
        self.assertEqual(cue_piece(cues, 2), (4.56, 7.0))

    def test_pin_survives_generic_reassign(self):
        pinned = {1: "B#0"}
        pinned_bad, generic_bad = partition_bad([1, 5, 9], pinned)
        self.assertEqual(pinned_bad, [1])       # rerun candidate loop
        self.assertEqual(generic_bad, [5, 9])   # generic tiers only these

    def test_snap_insert_kills_sliver_pieces(self):
        # 51812299848: 0.161s piece at insert split -> seg fail
        cues = [{"s": 1190.0, "e": 1196.0}, {"s": 1196.0, "e": 1199.0},
                {"s": 1199.0, "e": 1202.0}]
        self.assertEqual(snap_insert(1196.161, cues), 1196.0)   # pre sliver
        cues2 = [{"s": 1193.0, "e": 1196.161}, {"s": 1196.161, "e": 1199.0}]
        self.assertEqual(snap_insert(1196.0, cues2), 1196.161)  # post sliver
        self.assertEqual(snap_insert(1197.5, cues), 1197.5)     # healthy split
        self.assertEqual(snap_insert(1196.0, cues), 1196.0)     # on boundary


if __name__ == "__main__":
    unittest.main()
