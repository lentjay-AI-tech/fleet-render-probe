"""Loop28 (run 51794293153): full-file Whisper dropped a whole 27.36s
spliced CTA segment (words 2375.46 -> 2402.82, dossier count 0/0) while
rv-cta.mp3 was present (28.98s) -- ASR segment dropout, not missing audio.

Fix: any narration word-gap >4s is re-transcribed as a targeted clip and
the recovered words are spliced in BEFORE alignment/cues. Downstream
gates are unchanged and fail-closed (exactly-one dossier CTA count==1,
stale-leak, caption dead-gap): if the clip still hears nothing, or hears
a duplicate, the same asserts fire. This module only finds gaps and
splices; the caller owns ffmpeg/Whisper.
"""

GAP_THRESHOLD_S = 4.0
CLIP_PAD_S = 1.5  # context pad each side; pad words filtered by midpoint


def find_word_gaps(words, threshold=GAP_THRESHOLD_S, narration_dur=None):
    """Return [(gap_start, gap_end), ...] for every silence between
    consecutive heard words longer than `threshold`, plus head/tail
    gaps when narration_dur is known. Exactly-threshold is not a gap."""
    gaps = []
    if not words:
        if narration_dur and narration_dur > threshold:
            gaps.append((0.0, round(float(narration_dur), 2)))
        return gaps
    if words[0]["s"] > threshold:
        gaps.append((0.0, words[0]["s"]))
    for prev, nxt in zip(words, words[1:]):
        if nxt["s"] - prev["e"] > threshold:
            gaps.append((prev["e"], nxt["s"]))
    if narration_dur and narration_dur - words[-1]["e"] > threshold:
        gaps.append((words[-1]["e"], round(float(narration_dur), 2)))
    return gaps


def clip_window(gap, narration_dur=None, pad=CLIP_PAD_S):
    """Padded extraction window for a gap, clamped to the narration."""
    t0 = max(0.0, gap[0] - pad)
    t1 = gap[1] + pad
    if narration_dur:
        t1 = min(float(narration_dur), t1)
    return round(t0, 2), round(t1, 2)


def splice_gap_words(words, gap, clip_words):
    """Splice clip-recovered words (absolute narration times) into the
    word list. Only words whose midpoint lies strictly inside the gap
    are kept, so padded context cannot duplicate the boundary words.
    Kept words are clamped inside the gap; result stays time-sorted.
    Returns (new_words, recovered_count)."""
    g0, g1 = gap
    kept = []
    for w in clip_words:
        mid = (w["s"] + w["e"]) / 2.0
        if not (g0 < mid < g1):
            continue
        s = round(min(max(w["s"], g0), g1), 2)
        e = round(min(max(w["e"], s), g1), 2)
        if e <= s:
            e = round(min(g1, s + 0.05), 2)
        if e <= s:
            continue
        kept.append({"w": w["w"], "s": s, "e": e})
    kept.sort(key=lambda x: (x["s"], x["e"]))
    merged = sorted(words + kept, key=lambda x: (x["s"], x["e"]))
    return merged, len(kept)
