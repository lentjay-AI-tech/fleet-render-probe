"""4K UPLOAD LAW (owner 2026-12-11 06:13 EST, fleet-wide, no question).
EVERYTHING goes up in 4K: every channel, every pipeline, INCLUDING thumbnails.
- Thumbnails: master/upscale to 3840px long edge BEFORE Studio apply.
  YouTube custom-thumbnail limit is 2MB: compress JPEG quality down to fit
  <=2MB at 3840. If Studio still rejects, step down to max accepted size
  (3840 -> 3200 -> 2560 -> 1920 -> 1280 long edge), log every rejection.
- Videos: BUILT at 1080p smallest file, converted to 4K right before upload,
  conversions ONE AT A TIME (file lock) so the box never clogs.
  Longs 3840x2160, Shorts 2160x3840.
Judge sees lower-quality proxy, told 4K clearer at upload (existing law).
"""
import datetime, fcntl, io, json, os, subprocess, time
from PIL import Image, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
FALLBACK_LOG = os.path.join(BASE, "4k-upload-fallback.log")
CONVERT_LOCK = os.path.join(BASE, ".4k-convert.lock")
LONG_EDGE_4K = 3840
YOUTUBE_THUMB_MAX_BYTES = 2 * 1024 * 1024  # 2MB hard limit
SAFE_MAX_BYTES = int(1.95 * 1024 * 1024)   # margin under the limit
STEP_DOWN_EDGES = [3840, 3200, 2560, 1920, 1280]


def _log_fallback(rec):
    with open(FALLBACK_LOG, "a") as f:
        f.write(json.dumps({"ts": datetime.datetime.now().isoformat(timespec="seconds"), **rec}) + "\n")


def _encode_jpeg(img, max_bytes=SAFE_MAX_BYTES):
    """Highest JPEG quality that fits max_bytes; returns (bytes, quality) or (None, None)."""
    buf = io.BytesIO()  # fast path: most thumbs fit 2MB at q95
    img.save(buf, "JPEG", quality=95, optimize=True, progressive=True)
    if len(buf.getvalue()) <= max_bytes:
        return buf.getvalue(), 95
    lo, hi, best = 30, 94, None
    while lo <= hi:
        q = (lo + hi) // 2
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            best = (data, q); lo = q + 1
        else:
            hi = q - 1
    return best if best else (None, None)


def _resized(img, long_edge):
    scale = long_edge / max(img.size)
    return img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)


def thumbnail_to_4k(src, dest=None):
    """Upscale thumbnail to 3840 long edge, compressed <=2MB for YouTube.
    Returns dict with dest/dims/bytes/quality/long_edge/fallback flag.
    Only steps below 3840 if 3840 cannot fit 2MB even at quality 30 (logged)."""
    src = os.path.abspath(src)
    if dest is None:
        root, _ = os.path.splitext(src)
        dest = root + "-4k.jpg"
    img = Image.open(src).convert("RGB")
    orig = img.size
    for edge in STEP_DOWN_EDGES:
        cand = _resized(img, edge)
        if edge > max(orig):  # upscale: mild sharpen so it is not soft 4K
            cand = cand.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
        data, quality = _encode_jpeg(cand)
        if data is not None:
            with open(dest, "wb") as f:
                f.write(data)
            out = {"src": src, "thumbnail_4k": dest, "width": cand.width, "height": cand.height,
                   "long_edge": max(cand.size), "bytes": len(data), "quality": quality,
                   "under_2mb": len(data) <= YOUTUBE_THUMB_MAX_BYTES,
                   "fallback_below_4k": edge < LONG_EDGE_4K}
            if out["fallback_below_4k"]:
                _log_fallback({"kind": "thumbnail_cannot_fit_2mb_at_3840", **out})
            return out
    raise RuntimeError(f"thumbnail cannot fit 2MB at any step-down size: {src}")


def studio_rejected_fallback(src, rejected_edge, reason=""):
    """Studio rejected an upload copy: produce next step-down size, LOG it.
    Call repeatedly on each rejection until accepted = max accepted size."""
    smaller = [e for e in STEP_DOWN_EDGES if e < rejected_edge]
    if not smaller:
        _log_fallback({"kind": "thumbnail_rejected_at_minimum", "src": src,
                       "rejected_edge": rejected_edge, "reason": reason})
        return None
    edge = smaller[0]
    root, _ = os.path.splitext(os.path.abspath(src))
    dest = f"{root}-{edge}.jpg"
    img = Image.open(src).convert("RGB")
    cand = _resized(img, edge)
    data, quality = _encode_jpeg(cand)
    if data is None:
        return studio_rejected_fallback(src, edge, reason + " (also >2MB)")
    with open(dest, "wb") as f:
        f.write(data)
    out = {"src": src, "thumbnail_fallback": dest, "width": cand.width, "height": cand.height,
           "long_edge": edge, "bytes": len(data), "quality": quality,
           "rejected_edge": rejected_edge, "reason": reason}
    _log_fallback({"kind": "thumbnail_studio_rejected_step_down", **out})
    return out


def _mem_available_mb():
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except Exception:
        pass
    return None

def convert_video_to_4k(src, dest=None, short=False, preset="veryfast", crf=28,
                        maxrate_bps=None,
                        audio_copy=True, sliced_threads=True, log_path=None,
                        threads=4, memory_floor_mb=2048, wait_for_memory_s=1800):
    """Direct 4K conversion right before upload (owner 2026-12-13):
    single-pass streaming ffmpeg file->temp file in dest dir -> atomic
    rename. No whole-file RAM, no captured-output stockpile (stderr to
    log file / DEVNULL), threads capped (default 4, filter_threads 2,
    x264 sliced-threads + rc-lookahead=10 to cap frame-buffer memory),
    ONE conversion fleet-wide (file lock), queues until MemAvailable
    >=2GB floor (wait_for_memory_s, then raises = HOLD, never blast),
    temp intermediate cleaned on any failure. Audio stream-copied by
    default so mastered -14 LUFS/TP is untouched. Longs 3840x2160,
    Shorts 2160x3840, exact-probed before return. Respect heavy locks:
    callers already inside heavy-run keep that lock; this adds the
    conversion lock + memory queue, never parallel conversions."""
    src = os.path.abspath(src)
    if dest is None:
        root, _ = os.path.splitext(src)
        dest = root + "-4k.mp4"
    dest = os.path.abspath(dest)
    if os.path.abspath(src) == dest:
        raise ValueError("4K dest must differ from src (never overwrite master)")
    w, h = (2160, 3840) if short else (3840, 2160)
    threads = max(1, min(int(threads), 4))
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    tmp = dest + f".tmp-{os.getpid()}.mp4"
    cmd = ["ffmpeg", "-nostdin", "-y", "-i", src,
           "-filter_threads", "2", "-vf", vf, "-c:v", "libx264",
           "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
           "-threads", str(threads)]
    xp = ["rc-lookahead=10"]
    if sliced_threads:
        xp.append("sliced-threads=1")
    if maxrate_bps:
        cmd += ["-maxrate", str(int(maxrate_bps)),
                "-bufsize", str(int(maxrate_bps) * 2)]
    cmd += ["-x264-params", ":".join(xp)]
    cmd += ["-c:a", "copy"] if audio_copy else ["-c:a", "aac", "-b:a", "160k"]
    cmd += [tmp]  # no +faststart: single direct pass, no rewrite pass
    with open(CONVERT_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one 4K conversion at a time, ever
        deadline = time.time() + max(0, wait_for_memory_s)
        while True:
            avail = _mem_available_mb()
            if avail is None or avail >= memory_floor_mb:
                break
            if time.time() >= deadline:
                raise RuntimeError(
                    f"4K conversion HOLD: MemAvailable {avail}MB < "
                    f"{memory_floor_mb}MB floor after queue wait")
            time.sleep(30)
        try:
            if log_path:
                with open(log_path, "ab") as log:
                    log.write((f"\n[convert_video_to_4k direct] {' '.join(cmd)}\n").encode())
                    log.flush()
                    subprocess.run(cmd, check=True, stdout=log, stderr=log)
            else:
                subprocess.run(cmd, check=True,
                               stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height", "-of", "json", tmp],
                capture_output=True, text=True, timeout=120)
            stream = json.loads(probe.stdout)["streams"][0]
            if (stream["width"], stream["height"]) != (w, h):
                raise RuntimeError(
                    f"converted {stream['width']}x{stream['height']} != {w}x{h}")
            os.replace(tmp, dest)  # atomic, same filesystem
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)  # intermediate cleaned, pass or fail
    return {"src": src, "video_4k": dest, "width": w, "height": h,
            "bytes": os.path.getsize(dest), "short": bool(short),
            "direct_streaming": True, "threads": threads,
            "memory_floor_mb": memory_floor_mb}

if __name__ == "__main__":
    import sys
    print(json.dumps(thumbnail_to_4k(sys.argv[1]), indent=1))
