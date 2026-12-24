#!/usr/bin/env python3
"""RESOLUTION 4K DIRECT-UPLOAD GATE (owner 2026-12-11 + reaffirmed
2026-12-13 21:20-21:22 EST: all uploads 4K, converted directly, no
memory stockpiling, all channels/agents, background autonomous).

Hard rule: the file handed to ANY upload path (API token, Studio,
finisher/upload_pkg, upload_shorts, master judge) must ffprobe EXACTLY
3840x2160 (long) or 2160x3840 (Short). Non-4K = SEND_BACK to direct
conversion (upscale_4k.convert_video_to_4k: single-pass streaming
ffmpeg file->temp->atomic rename, capped threads, 1 conversion at a
time fleet-wide, waits for >=2GB MemAvailable, no whole-file RAM,
intermediates cleaned). Build/staging masters may stay 1080p smallest
(conversion right before upload); staging PASS is NOT upload PASS.
Sole retroactive exception: Chronos Ep01/Ep02 already-live 1080p
(owner-ordered 2026-12-12 for those 2 only) — never re-uploaded for
this, and the exception cannot be claimed for any other video.
"""
import json, os, subprocess, sys
CORE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CORE)
LONG_4K = (3840, 2160)
SHORT_4K = (2160, 3840)
CHRONOS_EXCEPTION_IDS = {"R0vwheHll_s", "E7pUYQrF4bc"}  # Ep01, Ep02 live

def wiring():
    return {"enabled": True, "module": "pipeline-core/resolution_4k_gate.py",
            "law": "pipeline-core/RESOLUTION-4K-UPLOAD-LAW.md",
            "long_upload_exact_px": "3840x2160",
            "short_upload_exact_px": "2160x3840",
            "ffprobe_verified_before_any_upload": True,
            "non_4k_verdict": "SEND_BACK_convert_4k_direct",
            "direct_conversion": "single_pass_streaming_temp_atomic_rename",
            "no_memory_stockpiling": True,
            "conversion_concurrency_fleet_wide": 1,
            "conversion_memory_floor_mb": 2048,
            "conversion_threads_capped": 4,
            "intermediates_cleaned_after_pass": True,
            "all_channels_all_agents": True,
            "background_autonomous_hands_off": True,
            "chronos_ep01_ep02_live_1080_exception_only": True,
            "shrink_gate": "pipeline-core/shrink_gate.py",
            "shrink_before_4k_required": True,
            "conversion_capped_crf28": True,
            "fail_closed": True}

def check_wiring(w):
    w = w or {}
    return [f"resolution_4k_gate.{k} missing/wrong"
            for k, v in wiring().items() if w.get(k) != v]

def probe(path):
    """(width,height) display dims via ffprobe; rotation applied.
    Raises on missing/unprobeable (fail closed)."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"upload file missing: {path}")
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:stream_side_data=rotation",
         "-of", "json", path], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"ffprobe failed rc={out.returncode}: {out.stderr[:200]}")
    streams = json.loads(out.stdout).get("streams") or []
    if not streams:
        raise RuntimeError("no video stream")
    s = streams[0]; w, h = int(s["width"]), int(s["height"])
    rot = 0
    for sd in s.get("side_data_list") or []:
        rot = sd.get("rotation", rot) or rot
    if abs(int(rot)) % 180 == 90:
        w, h = h, w
    return w, h

def expected(short):
    return SHORT_4K if short else LONG_4K

def check_file(path, short=None):
    """Exact-4K verdict. short=None infers orientation from probe."""
    try:
        w, h = probe(path)
    except Exception as e:
        return {"verdict": "SEND_BACK", "pass": False, "file": path,
                "repair": "convert_4k_direct", "reason": str(e)}
    if short is None:
        short = h > w
    ew, eh = expected(short)
    ok = (w, h) == (ew, eh)
    return {"verdict": "PASS" if ok else "SEND_BACK", "pass": ok,
            "file": path, "width": w, "height": h, "short": bool(short),
            "expected": f"{ew}x{eh}",
            "repair": None if ok else "convert_4k_direct",
            "reason": None if ok else
            f"upload file {w}x{h} is not exact 4K {ew}x{eh}; "
            "direct-convert right before upload, never upload as-is"}

def _job_file(job):
    for k in ("file", "video_file", "master", "upload_file", "path"):
        if job.get(k):
            return job[k]
    return None

def _job_short(job):
    if job.get("short") is not None:
        return bool(job["short"])
    if job.get("is_short") is not None:
        return bool(job["is_short"])
    kind = str(job.get("kind") or job.get("format") or "").lower()
    if "short" in kind:
        return True
    if kind in ("long", "long-form", "longform", "episode"):
        return False
    return None

def check_job(job):
    job = job or {}
    vid = job.get("video_id") or job.get("youtube_id")
    if vid in CHRONOS_EXCEPTION_IDS and job.get("already_live"):
        return {"verdict": "PASS", "pass": True, "exception":
                "chronos_ep01_ep02_live_1080_owner_ordered_no_reupload",
                "video_id": vid}
    f = _job_file(job)
    if not f:
        return {"verdict": "SEND_BACK", "pass": False,
                "repair": "convert_4k_direct",
                "reason": "no upload file to ffprobe-verify exact 4K"}
    return check_file(f, short=_job_short(job))

def ensure_4k(src, dest=None, short=None, wait_for_memory_s=1800):
    """Autonomous direct conversion: already-exact returns as-is, else
    convert (streaming, capped, queued) and re-probe exact. Raises on
    failure/timeout — caller HOLDs, never uploads non-4K."""
    v = check_file(src, short=short)
    if v["pass"]:
        return {"video_4k": src, "width": v["width"], "height": v["height"],
                "converted": False, "bytes": os.path.getsize(src)}
    if short is None:
        short = v.get("short", False)
    # SHRINK BEFORE 4K (owner 2026-12-14 21:18): unshrunk/no-evidence
    # master never converts; shrink phase first, fail closed.
    import shrink_gate
    sv = shrink_gate.check_master(src, short=bool(short))
    if not sv["pass"]:
        raise RuntimeError(
            "SEND_BACK shrink_master before 4K conversion: "
            + "; ".join(sv["reasons"]))
    import upscale_4k
    out = upscale_4k.convert_video_to_4k(
        src, dest=dest, short=bool(short),
        wait_for_memory_s=wait_for_memory_s)
    v2 = check_file(out["video_4k"], short=bool(short))
    if not v2["pass"]:
        raise RuntimeError(f"converted file still not exact 4K: {v2}")
    out["converted"] = True
    out["gate"] = v2
    return out

def audit_pipelines():
    import default_pipeline as dp
    rows = {}
    for p in dp.PIPELINES:
        job = dp.default_wiring(p)
        rows[p] = {"wiring_errors": check_wiring(job.get("resolution_4k_gate")),
                   "default_verdict": dp.check(job)[0]}
    return {"pipelines": len(rows),
            "pass": sum(not r["wiring_errors"] and r["default_verdict"] == "PASS"
                        for r in rows.values()),
            "rows": rows}

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--audit" in args:
        a = audit_pipelines()
        print(json.dumps({k: a[k] for k in ("pipelines", "pass")}))
        sys.exit(0 if a["pipelines"] > 0 and a["pass"] == a["pipelines"] else 1)
    if not args or args[0] == "--self-test":
        assert check_wiring(wiring()) == []
        assert check_wiring({}) != [] and check_wiring(None) != []
        assert check_file("/nonexistent.mp4")["verdict"] == "SEND_BACK"
        assert check_job({})["verdict"] == "SEND_BACK"
        assert check_job({"video_id": "R0vwheHll_s",
                          "already_live": True})["pass"]
        assert not check_job({"video_id": "R0vwheHll_s",
                              "file": "/nonexistent.mp4"})["pass"]
        print(json.dumps({"resolution_4k_gate": "wiring/job tests PASS"}))
        sys.exit(0)
    short = True if "--short" in args else False if "--long" in args else None
    v = check_file(args[0], short=short)
    print(json.dumps(v))
    sys.exit(0 if v["pass"] else 1)
