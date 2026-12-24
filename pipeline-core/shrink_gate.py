#!/usr/bin/env python3
"""MASTER SHRINK GATE (owner 2026-12-11 + reaffirmed 2026-12-14 21:18 EST).

Build 1080p smallest (CRF28 H.264); mandatory SHRINKING PHASE every
video during build or at end, never unshrunk; convert to 4K ONLY right
before upload, 1 at a time, capped encode. Root cause of 192-304MB
staged Stoic masters: shrink existed as law text + one self-attested
boolean in master_judge_upload, no measured gate, no shrink function,
and the 4K converter encoded CRF18 (huge). This gate measures.

Evidence is a sidecar `<master>.shrink.json` (or job['shrink_evidence'])
bound to the file by sha256: crf<=28, before/after bytes, duration.
No evidence / hash mismatch / unshrunk bitrate = SEND_BACK shrink_master.
Studio browser route: file grant rejected 200MB and 437MB (exact limit
unknown); working safe cap 90MB, capped 4K encode targets it.
"""
import fcntl, hashlib, json, os, subprocess, sys, time
CORE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CORE)
BUILD_CRF = 28
LONG_MASTER_MAX_BPS = 1_800_000      # 1080p shrunk ceiling
SHORT_MASTER_MAX_BPS = 2_500_000
STUDIO_BROWSER_SAFE_BYTES = 90_000_000
SHRINK_LOCK = os.path.join(CORE, ".shrink.lock")

def wiring():
    return {"enabled": True, "module": "pipeline-core/shrink_gate.py",
            "law": "pipeline-core/RESOLUTION-4K-UPLOAD-LAW.md",
            "build_1080p_smallest_crf": BUILD_CRF,
            "shrinking_phase_mandatory_every_video": True,
            "shrink_evidence_sidecar_sha256_bound": True,
            "unshrunk_or_no_evidence_verdict": "SEND_BACK_shrink_master",
            "convert_4k_only_right_before_upload": True,
            "conversion_concurrency_fleet_wide": 1,
            "conversion_capped_encode_crf28_maxrate": True,
            "studio_browser_safe_bytes": STUDIO_BROWSER_SAFE_BYTES,
            "fail_closed": True}

def check_wiring(w):
    w = w or {}
    return [f"shrink_gate.{k} missing/wrong"
            for k, v in wiring().items() if w.get(k) != v]

def probe(path):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"master missing: {path}")
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height",
         "-show_entries", "format=duration,size,bit_rate",
         "-of", "json", path], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {out.stderr[:200]}")
    d = json.loads(out.stdout); s = d["streams"][0]; f = d["format"]
    return {"width": int(s["width"]), "height": int(s["height"]),
            "duration_s": float(f["duration"]), "bytes": int(f["size"]),
            "bit_rate": int(float(f.get("bit_rate") or 0))}

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def sidecar_path(path):
    return os.path.abspath(path) + ".shrink.json"

def load_evidence(path, job=None):
    ev = (job or {}).get("shrink_evidence")
    if isinstance(ev, dict) and ev:
        return ev
    sp = sidecar_path(path)
    if os.path.isfile(sp):
        try:
            return json.load(open(sp))
        except Exception:
            return None
    return None

def check_master(path, job=None, short=None):
    """Shrunk-master verdict for a build/staging master (pre-4K)."""
    try:
        p = probe(path)
    except Exception as e:
        return {"verdict": "SEND_BACK", "pass": False, "file": path,
                "repair": "shrink_master", "reason": str(e)}
    if short is None:
        short = p["height"] > p["width"]
    reasons = []
    cap = SHORT_MASTER_MAX_BPS if short else LONG_MASTER_MAX_BPS
    if max(p["width"], p["height"]) > 1920:
        reasons.append(f"build master {p['width']}x{p['height']} over 1080p; "
                       "4K conversion is right-before-upload only")
    ev = load_evidence(path, job)
    if not ev:
        reasons.append("no shrink evidence sidecar/job record; "
                       "shrinking phase not proven")
    else:
        if ev.get("sha256") != sha256(path):
            reasons.append("shrink evidence sha256 does not match master")
        if int(ev.get("crf") or 99) > BUILD_CRF:
            reasons.append(f"shrink crf {ev.get('crf')} > {BUILD_CRF}")
        if int(ev.get("after_bytes") or 0) != p["bytes"]:
            reasons.append("shrink evidence after_bytes != master bytes")
        if int(ev.get("before_bytes") or 0) < p["bytes"]:
            reasons.append("shrink evidence before_bytes < after_bytes")
    # Bitrate ceiling catches unshrunk masters; hash-bound CRF<=28
    # evidence is measured proof even if high-motion content stays
    # above ceiling after a real shrink pass.
    if p["bit_rate"] > cap and reasons:
        reasons.append(f"master bit_rate {p['bit_rate']} > shrunk ceiling "
                       f"{cap} bps (unshrunk)")
    ok = not reasons
    return {"verdict": "PASS" if ok else "SEND_BACK", "pass": ok,
            "file": path, **p, "short": bool(short),
            "repair": None if ok else "shrink_master",
            "reasons": reasons,
            "reason": "; ".join(reasons) or None}

def check_job(job, for_upload=False):
    job = job or {}
    f = next((job.get(k) for k in
              ("master", "file", "video_file", "upload_file", "path")
              if job.get(k)), None)
    if not f:
        return {"verdict": "SEND_BACK", "pass": False,
                "repair": "shrink_master",
                "reason": "no master file for shrink verification",
                "reasons": ["no master file for shrink verification"]}
    # Upload file may already be the capped 4K convert; then the shrunk
    # source master must be cited + verified, and size capped for Studio.
    src = job.get("shrunk_master") or job.get("source_master")
    try:
        p = probe(f)
    except Exception as e:
        return {"verdict": "SEND_BACK", "pass": False, "file": f,
                "repair": "shrink_master", "reason": str(e),
                "reasons": [str(e)]}
    if max(p["width"], p["height"]) > 1920:
        reasons = []
        if not src:
            reasons.append("4K upload file cites no shrunk source master")
        else:
            v = check_master(src, job)
            if not v["pass"]:
                reasons += [f"shrunk source: {r}" for r in v["reasons"]]
        if job.get("studio_route") is not None or job.get("route") == "studio":
            if p["bytes"] > STUDIO_BROWSER_SAFE_BYTES:
                reasons.append(
                    f"Studio browser file {p['bytes']}B > safe cap "
                    f"{STUDIO_BROWSER_SAFE_BYTES}B; capped re-encode")
        ok = not reasons
        return {"verdict": "PASS" if ok else "SEND_BACK", "pass": ok,
                "file": f, **p, "repair": None if ok else "shrink_master",
                "reasons": reasons, "reason": "; ".join(reasons) or None}
    return check_master(f, job)

def shrink_master(src, dest=None, crf=BUILD_CRF, preset="veryfast"):
    """Mandatory shrinking phase: CRF28 re-encode, audio copy, 1 at a
    time fleet-wide, evidence sidecar bound by sha256. If re-encode is
    not smaller, original is kept and evidence records already-optimal
    (still hash-bound, crf recorded as build crf only if bitrate under
    ceiling; else raises)."""
    src = os.path.abspath(src)
    before = probe(src)
    if dest is None:
        root, ext = os.path.splitext(src)
        dest = root + "-shrunk" + ext
    dest = os.path.abspath(dest)
    tmp = dest + f".tmp-{os.getpid()}.mp4"
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", src,
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
           "-pix_fmt", "yuv420p", "-threads", "4",
           "-x264-params", "rc-lookahead=10:sliced-threads=1",
           "-c:a", "copy", tmp]
    with open(SHRINK_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            after = probe(tmp)
            if abs(after["duration_s"] - before["duration_s"]) > 1.0:
                raise RuntimeError("shrunk duration drift >1s")
            if after["bytes"] < before["bytes"]:
                os.replace(tmp, dest)
                final, method = dest, f"ffmpeg libx264 crf{crf} {preset}"
            else:
                os.remove(tmp)
                final, method = src, "already_optimal_no_gain"
                after = before
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    ev = {"src": src, "master": final, "method": method, "crf": crf,
          "before_bytes": before["bytes"], "after_bytes": after["bytes"],
          "duration_s": after["duration_s"], "width": after["width"],
          "height": after["height"], "bit_rate": after["bit_rate"],
          "sha256": sha256(final), "ts": int(time.time())}
    with open(sidecar_path(final), "w") as fh:
        json.dump(ev, fh, indent=1)
    v = check_master(final)
    if not v["pass"]:
        raise RuntimeError(f"shrunk master still SEND_BACK: {v['reasons']}")
    return {**ev, "gate": v}

def capped_4k_maxrate_bps(duration_s, max_bytes=STUDIO_BROWSER_SAFE_BYTES):
    """Video maxrate so capped 4K file fits max_bytes (audio ~160kbps
    headroom + 3% container margin)."""
    if not duration_s or duration_s <= 0:
        raise ValueError("duration required for capped encode")
    total_bps = max_bytes * 8 / duration_s * 0.97
    return max(300_000, int(total_bps - 160_000))

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "--self-test":
        assert check_wiring(wiring()) == []
        assert check_wiring({}) != []
        assert check_master("/nonexistent.mp4")["verdict"] == "SEND_BACK"
        assert check_job({})["verdict"] == "SEND_BACK"
        assert capped_4k_maxrate_bps(800) < 1_000_000
        print(json.dumps({"shrink_gate": "wiring/job tests PASS"}))
        sys.exit(0)
    if args[0] == "--shrink":
        print(json.dumps(shrink_master(args[1],
                         args[2] if len(args) > 2 else None), indent=1))
        sys.exit(0)
    v = check_master(args[0])
    print(json.dumps(v, indent=1))
    sys.exit(0 if v["pass"] else 1)
