"""Caption dead-gap gate (Varda/Murch, loop24).

Root cause 2026-12-25 run 51730835005: SRT/ASS clamp held a cue through an
inter-cue pause only when the pause was <=2.5s and capped cue end at s+6.0,
so a real 4.76s narration pause at cue 34 survived as a dead gap and the
<=2.0s assert fired only after the ~75min segment render.

Fix: hold the cue through a real pause up to HOLD_MAX seconds (cue stays on
screen during silence, never ahead of speech). A pause longer than HOLD_MAX
is a genuine hole, not a pause: preflight fails fast before footage/render
instead of masking it with an unbounded hold.
"""
HOLD_MAX = 10.0
DEAD_GAP_MAX = 2.0


def hold_end(e, nxt):
    """Extend cue end e to next cue start nxt through a real pause."""
    if nxt is not None and 0 < nxt - e <= HOLD_MAX:
        return nxt
    return e


def clamp_end(s, e, nxt):
    """SRT cue end: hold through pause, else min duration 0.4 / max 6.0 cap.

    The 6.0s cap must not truncate a held cue back into a dead gap.
    """
    held = hold_end(e, nxt)
    if held != e:
        return max(held, s + 0.4)
    return min(max(e, s + 0.4), s + 6.0)


def preflight(intervals, label="captions"):
    """Fail fast on a pause too long to hold through. intervals: [(s, e)].

    Returns max pause. Raises AssertionError before any render burn when a
    pause exceeds HOLD_MAX (post-clamp dead gap would exceed DEAD_GAP_MAX).
    """
    pauses = [intervals[i + 1][0] - intervals[i][1]
              for i in range(len(intervals) - 1)]
    if pauses and max(pauses) > HOLD_MAX:
        i = pauses.index(max(pauses))
        raise AssertionError(
            f"caption preflight {label}: pause {max(pauses):.2f}s at cue {i} "
            f"> hold max {HOLD_MAX}s (dead gap would exceed {DEAD_GAP_MAX}s)")
    return max(pauses) if pauses else 0.0


def dead_gaps(cues):
    """cues: [(s, e, ...)] -> inter-cue gaps."""
    return [cues[i + 1][0] - cues[i][1] for i in range(len(cues) - 1)]
