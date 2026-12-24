"""U10 DURATION GATE LAW (owner 2026-12-14 05:00 EST).

Under 10 Minute Truths (UCJvUuvvkUPl20l6bibu5e9A): NO uploaded video
longer than 10:00 (600s). Live-stream broadcasts exempt. Existing
isf1wuTF3ic (10:25) grandfathered by owner; QD3wcGowfZs (58:46) set
private 2026-12-14, never re-publish/re-package it.
Fail-closed: unprobeable/missing duration = SEND_BACK/HOLD, upload
never starts. Wire into every U10 upload path + default_pipeline.
"""
import json, os, subprocess

CHANNEL_ID = "UCJvUuvvkUPl20l6bibu5e9A"
CHANNEL = "under-10-minute-truths"
MAX_SECONDS = 600
GRANDFATHERED = {"isf1wuTF3ic"}          # existing 10:25, owner-approved
REMOVED_PRIVATE = {"QD3wcGowfZs"}        # 58:46, private 2026-12-14

class U10DurationHold(Exception):
    pass

def probe_seconds(path):
    """ffprobe duration; None if unprobeable (fail-closed upstream)."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", str(path)],
            capture_output=True, text=True, timeout=60)
        return float(json.loads(out.stdout)["format"]["duration"])
    except Exception:
        return None

def gate(duration_s=None, path=None, is_live_stream=False, video_id=None):
    """Return verdict dict. PASS only if <=600s (or live/grandfathered)."""
    if video_id in REMOVED_PRIVATE:
        return {"verdict": "SEND_BACK", "reason": f"{video_id} removed-private over-10min, never publish/package"}
    if is_live_stream:
        return {"verdict": "PASS", "reason": "live-stream broadcast exempt"}
    if video_id in GRANDFATHERED:
        return {"verdict": "PASS", "reason": "grandfathered by owner 2026-12-14"}
    if duration_s is None and path:
        duration_s = probe_seconds(path)
    if duration_s is None:
        return {"verdict": "SEND_BACK", "reason": "duration unprobeable/missing, fail-closed HOLD"}
    if duration_s > MAX_SECONDS:
        return {"verdict": "SEND_BACK",
                "reason": f"duration {duration_s:.1f}s > 600s (10:00) on Under 10 Minute Truths",
                "duration_s": duration_s, "max_s": MAX_SECONDS}
    return {"verdict": "PASS", "duration_s": duration_s, "max_s": MAX_SECONDS}

def enforce(path=None, duration_s=None, is_live_stream=False, video_id=None):
    """Raise U10DurationHold unless PASS. Call before any U10 upload."""
    r = gate(duration_s=duration_s, path=path,
             is_live_stream=is_live_stream, video_id=video_id)
    if r["verdict"] != "PASS":
        raise U10DurationHold("U10_DURATION_HOLD: " + r["reason"])
    return r

def wiring(pipeline=None):
    return {"enabled": True,
            "law": "pipeline-core/U10-DURATION-GATE-LAW.md",
            "module": "pipeline-core/u10_duration_gate.py",
            "channel": CHANNEL, "channel_id": CHANNEL_ID,
            "max_seconds": MAX_SECONDS, "fail_closed": True,
            "live_streams_exempt": True,
            "grandfathered": sorted(GRANDFATHERED),
            "removed_private": sorted(REMOVED_PRIVATE),
            "applies_to_pipeline": CHANNEL}

def check_wiring(w, pipeline=None):
    # Wiring carried fleet-wide (enforcement is U10-only) so a missing
    # gate is SEND_BACK anywhere it could be dropped.
    w = w or {}; r = []
    for k, v in wiring().items():
        if w.get(k) != v:
            r.append(f"u10_duration_gate.{k} missing/wrong")
    return r

if __name__ == "__main__":
    assert gate(duration_s=599)["verdict"] == "PASS"
    assert gate(duration_s=600)["verdict"] == "PASS"
    assert gate(duration_s=601)["verdict"] == "SEND_BACK"
    assert gate(duration_s=3526)["verdict"] == "SEND_BACK"
    assert gate(duration_s=None)["verdict"] == "SEND_BACK"
    assert gate(duration_s=3600, is_live_stream=True)["verdict"] == "PASS"
    assert gate(duration_s=625, video_id="isf1wuTF3ic")["verdict"] == "PASS"
    assert gate(duration_s=3526, video_id="QD3wcGowfZs")["verdict"] == "SEND_BACK"
    assert check_wiring(wiring(), CHANNEL) == []
    assert check_wiring(None, CHANNEL)
    assert check_wiring(None, "closed-for-business")
    try:
        enforce(duration_s=601); raise AssertionError("should hold")
    except U10DurationHold:
        pass
    print("u10_duration_gate tests PASS: <=600 PASS / 601+ SEND_BACK / "
          "unprobeable HOLD / live exempt / grandfathered PASS / removed SEND_BACK")
