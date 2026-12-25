"""Opening-FIT preflight helpers (Ep46 loop25, Burns footage/Murch edit).

Root: hook cues 0-2 were CLIP-only generic picks; vision judged a
midpoint full-frame squash, hook protection evaporated in the vision
reassign tiers, and the t=2 storefront gate only fired post-render
(~47min burn per failure). Fix: before vision/render, extract the
exact t=2 rendered frame (same scale/crop/eq filter chain as render)
for hook-eligible candidates in CLIP order, ask the identical t2 gate
question, pin the first yes to the t=2 cue. None pass = fail fast.
The pin survives vision reassign; if vision later judges it bad, the
candidate loop reruns excluding it instead of generic reassign.
"""

# Verbatim t2-storefront gate question (post-render _gate, unchanged).
T2_QUESTION = ("Does this frame clearly show a level, legible storefront or "
  "drugstore/store frontage filling the frame? Answer no if tilted/Dutch-angle, "
  "dominated by cars/street traffic, soft/unreadable signage, blank, cartoon, "
  "title card, or unrelated closeup.")
GATE_SUFFIX = ' Return ONLY JSON {"yes":true|false,"seen":"3-6 words"}. When unsure, yes=false.'
HOOK_TOPICS = ("pharmacy", "store", "closing", "shelf")
T2 = 2.0
import re as _re
# loop25c (51764631863): named-exterior assets (storefront/drug-store/
# grocery-closes in id/title) rank ahead of generic interiors at equal
# CLIP; generic CLIP prune had starved the opening pool to 28.
EXTERIOR_NAME = _re.compile(
    r"storefront|shopfront|drug.?store|grocery.?store|store.?clos|"
    r"empty.?store|main.?street.?merchant|supermarkets.?drug", _re.I)


def exterior_bonus(p):
    return 0.04 if EXTERIOR_NAME.search(
        f"{p.get('id','')} {p.get('title','')}") else 0.0


def render_vf(seg_len):
    """Exact render filter chain for one cue segment (single source)."""
    return (f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
            f"fps=30,eq=brightness=0.07:contrast=0.96,"
            f"tpad=stop_mode=clone:stop_duration={seg_len:.3f},format=yuv420p")


def midpoint_offset(win_start, win_end, seg_len, pdur):
    """Deterministic EP46 segment offset: centred on window midpoint."""
    pdur = max(0.1, float(pdur or 0.1))
    seg_len = max(0.1, min(float(seg_len or 0.1), pdur))
    bound = max(0.0, pdur - seg_len)
    lo = min(max(float(win_start), 0.0), bound)
    hi = min(max(float(win_end) - seg_len, lo), bound)
    mid = (float(win_start) + float(win_end)) / 2
    return min(max(mid - seg_len / 2, lo), hi)


def t2_piece(cues, t=T2):
    """(cue_index, piece_start, piece_end) for the piece rendered at t.

    Timeline pieces extend each cue to the next cue's start; piece 0
    starts at 0. cues: sequence of dicts with s/e.
    """
    for ci, c in enumerate(cues):
        start = 0.0 if ci == 0 else c["s"]
        end = cues[ci + 1]["s"] if ci + 1 < len(cues) else max(c["e"], c["s"] + 0.8)
        if start <= t < end:
            return ci, start, end
    raise ValueError(f"no cue piece contains t={t}")


def cue_piece(cues, ci):
    """(piece_start, piece_end) rendered for cue ci (loop27 hook pin)."""
    start = 0.0 if ci == 0 else cues[ci]["s"]
    end = cues[ci + 1]["s"] if ci + 1 < len(cues) else max(cues[ci]["e"], cues[ci]["s"] + 0.8)
    return start, end


def t2_source_time(win_start, win_end, pdur, piece_start, piece_end, t=T2):
    """Source timestamp of the exact frame rendered at timeline t."""
    seg_len = piece_end - piece_start
    off = midpoint_offset(win_start, win_end, seg_len, pdur)
    return off + (t - piece_start)


def rank_candidates(pool, ci, assign, asset_uses, cap, asset_cap,
                    exclude=(), limit=96, per_asset=4):
    """Hook-eligible windows, CLIP desc, adjacency respected.

    loop25d (51773844827): uses/asset caps do NOT exclude — full
    assignment exhausts caps before the pin, starving candidates to
    44/96 and excluding named storefront assets. The pin steals one
    slot and rebuild repairs caps by swapping a later cue. Neighbours'
    assets stay excluded (adjacent-repeat gate).
    """
    exclude = set(exclude)
    cur = assign[ci].get("window_id")
    neigh = {assign[j]["asset"] for j in (ci - 1, ci + 1)
             if 0 <= j < len(assign) and assign[j].get("asset")}
    cand = []
    for p in pool:
        if p.get("topic") not in HOOK_TOPICS:
            continue
        if p["window_id"] in exclude:
            continue
        if p["id"] in neigh:
            continue
        cand.append(p)  # loop25d cap-blind, repair after pin
    cand.sort(key=lambda p: (-(p.get("clip_store", p.get("clip", 0)) + exterior_bonus(p)), -p.get("clip", 0), p["uses"],
                             asset_uses.get(p["id"], 0), p["window_id"]))
    # run51760169589: top12 crowded by one asset (Troubles1925_2 x6), all
    # interiors, fail-fast. Cap windows per asset + deepen: a real
    # storefront deeper in CLIP order must be reachable.
    out, per = [], {}
    for p in cand:
        if per.get(p["id"], 0) >= per_asset:
            continue
        per[p["id"]] = per.get(p["id"], 0) + 1
        out.append(p)
        if len(out) >= limit:
            break
    return out


def offset_variants(win_start, win_end, seg_len, pdur):
    """Non-midpoint segment offsets inside the window (loop25c).

    A window whose midpoint is an interior may still contain a legible
    storefront seconds away; the pinned offset then becomes the exact
    rendered segment start, so the t=2 gate frame is unchanged in kind.
    """
    pdur = max(0.1, float(pdur or 0.1))
    seg_len = max(0.1, min(float(seg_len or 0.1), pdur))
    bound = max(0.0, pdur - seg_len)
    lo = min(max(float(win_start), 0.0), bound)
    hi = min(max(float(win_end) - seg_len, lo), bound)
    mid = midpoint_offset(win_start, win_end, seg_len, pdur)
    out = []
    for frac in (0.2, 0.35, 0.65, 0.8):
        off = round(lo + frac * (hi - lo), 3)
        if abs(off - mid) > 1.0 and all(abs(off - o) > 1.0 for o in out):
            out.append(off)
    return out


def asset_scan_offsets(dur, seg_len, max_asks=30):
    """Coarse full-asset offsets for pass3 (loop25d): a legible
    storefront may sit outside every ranked 30s window midpoint."""
    dur = max(0.1, float(dur or 0.1))
    seg_len = max(0.1, min(float(seg_len or 0.1), dur))
    hi = max(0.0, dur - seg_len)
    if hi <= 0:
        return [0.0]
    step = max(12.0, hi / max(1, max_asks - 1))
    out, t = [], 0.0
    while t <= hi and len(out) < max_asks:
        out.append(round(t, 3)); t += step
    if out[-1] < hi and len(out) < max_asks:
        out.append(round(hi, 3))
    return out


def first_yes(candidates, ask):
    """First candidate ask(p) approves; None if none (caller fails fast)."""
    for p in candidates:
        if ask(p):
            return p
    return None


def partition_bad(bad, pinned):
    """Split vision-bad cues: pinned (rerun candidate loop) vs generic."""
    pinned_bad = [ci for ci in bad if ci in pinned]
    generic_bad = [ci for ci in bad if ci not in pinned]
    return pinned_bad, generic_bad


def snap_insert(insert_at, cues, min_piece=0.4):
    """Snap infomercial insert to a cue boundary if splitting the cue at
    insert_at would leave a <min_piece sliver segment (51812299848:
    cue490 piece 0.161s, seg output can never pass the >=0.3s floor).
    All downstream audio/caption/chapter math uses the snapped value,
    so the whole cue plays on one side of the infomercial."""
    for ci, c in enumerate(cues):
        s, e = c["s"], max(c["e"], c["s"] + 0.8)
        if s < insert_at < e:
            nxt = cues[ci + 1]["s"] if ci + 1 < len(cues) else e
            post_end = nxt if nxt > e else e  # tl gap-fill extension
            if insert_at - s < min_piece:
                return round(s, 3)
            if post_end - insert_at < min_piece:
                return round(min(e, nxt) if nxt > insert_at else e, 3)
            return insert_at
    return insert_at
