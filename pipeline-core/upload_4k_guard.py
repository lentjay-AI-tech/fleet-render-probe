#!/usr/bin/env python3
"""UPLOAD 4K GUARD — legacy one-off uploader wiring (owner 2026-12-13
22:46 EST: fix the bypass, wire them the right way).

Injected at the top of every legacy upload script. Intercepts the
actual YouTube video-upload initiation (requests/AuthorizedSession
resumable-session POST, urllib, googleapiclient MediaFileUpload) and,
BEFORE any byte/session is created:
  - finds the video file(s) the script is about to upload (frame
    globals/locals, argv, nested dict/list values),
  - runs resolution_4k_gate.ensure_4k: exact 3840x2160 long /
    2160x3840 Short ffprobe-verified; non-4K auto direct-converts
    (streaming, temp+atomic rename, capped threads, 1 fleet-wide,
    queues until MemAvailable>=2GB, intermediates cleaned),
  - swaps the script's file variable(s) + X-Upload-Content-Length to
    the converted file,
  - fail-closed: no candidate / missing / unprobeable / conversion
    failure = RESOLUTION_4K_HOLD raised, upload never starts.
Resume PUTs (existing session, first chunk) cannot swap content, so a
non-exact-4K candidate there is HOLD — restart through the gated path.
Thumbnail-set calls are not video uploads and are not gated here.
Dry-run (tests): UPLOAD_4K_GUARD_DRY_RUN=1 checks exact-4K only,
never converts, raises HOLD on non-4K.
"""
import os, sys
CORE = os.path.dirname(os.path.abspath(__file__))
if CORE not in sys.path:
    sys.path.insert(0, CORE)
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
_cache = {}
_opened = []
_installed = False

def _is_video_upload(method, url):
    u = str(url or "")
    if "thumbnails" in u:
        return False
    if "googleapis.com/upload/youtube" in u and "/videos" in u:
        return str(method).upper() in ("POST", "PUT")
    if "youtube/v3/videos" in u and str(method).upper() == "POST":
        return True
    return False

def _candidates():
    found = []
    def add(v):
        if isinstance(v, str) and v.lower().endswith(VIDEO_EXT) \
                and os.path.isfile(v) and v not in found:
            found.append(v)
        elif isinstance(v, dict):
            for x in list(v.values())[:50]:
                add(x)
        elif isinstance(v, (list, tuple)):
            for x in list(v)[:50]:
                add(x)
    for a in sys.argv[1:]:
        add(a)
    for a in _opened:
        add(a)
    try:
        frame = sys._getframe(2)
    except ValueError:
        frame = None
    seen = 0
    while frame is not None and seen < 12:
        for ns in (frame.f_locals, frame.f_globals):
            for v in list(ns.values()):
                add(v)
        frame = frame.f_back
        seen += 1
    return found

def _swap(old, new):
    try:
        frame = sys._getframe(2)
    except ValueError:
        frame = None
    seen = 0
    while frame is not None and seen < 12:
        for ns in (frame.f_globals, frame.f_locals):
            for k, v in list(ns.items()):
                if v == old:
                    try:
                        ns[k] = new
                    except Exception:
                        pass
                elif isinstance(v, dict):
                    for dk, dv in list(v.items()):
                        if dv == old:
                            v[dk] = new
                elif isinstance(v, list):
                    for i, dv in enumerate(v):
                        if dv == old:
                            v[i] = new
        frame = frame.f_back
        seen += 1

def _is_u10_upload():
    """U10-DURATION-GATE-LAW (owner 2026-12-14): detect an Under 10
    Minute Truths upload from env/argv/caller globals so the 600s
    fail-closed duration gate runs before any upload byte."""
    if os.environ.get("U10_UPLOAD") == "1":
        return True
    marks = ("token_u10mt", "UCJvUuvvkUPl20l6bibu5e9A",
             "under-10-minute-truths", "under_10_minute_truths")
    hay = list(sys.argv)
    try:
        frame = sys._getframe(2)
    except ValueError:
        frame = None
    seen = 0
    while frame is not None and seen < 12:
        for v in list(frame.f_globals.values()) + list(frame.f_locals.values()):
            if isinstance(v, str):
                hay.append(v)
            elif isinstance(v, dict):
                hay += [x for x in v.values() if isinstance(x, str)]
        frame = frame.f_back; seen += 1
    return any(m in h for h in hay for m in marks)

def _u10_duration_enforce(cands):
    if not _is_u10_upload():
        return
    import u10_duration_gate
    for path in cands:
        u10_duration_gate.enforce(path=path)  # raises U10_DURATION_HOLD


def gate_upload(headers=None, resume=False):
    """Ensure every candidate is exact 4K. Returns {old: new}."""
    import resolution_4k_gate as gate
    cands = _candidates()
    if not cands:
        raise RuntimeError(
            "RESOLUTION_4K_HOLD: no upload video file found to "
            "ffprobe-verify exact 4K; refusing upload (fail-closed). "
            "Route through build5 upload_pkg/upload_shorts or set the "
            "video file variable before the upload call.")
    _u10_duration_enforce(cands)
    dry = os.environ.get("UPLOAD_4K_GUARD_DRY_RUN") == "1"
    out = {}
    for path in cands:
        if path in _cache:
            new = _cache[path]
        else:
            v = gate.check_file(path)
            if v["pass"]:
                new = path
            elif resume:
                raise RuntimeError(
                    f"RESOLUTION_4K_HOLD: resume session for non-4K "
                    f"{path} ({v.get('reason')}); restart the upload "
                    "through the gated path so it direct-converts.")
            elif dry:
                raise RuntimeError(
                    f"RESOLUTION_4K_HOLD (dry-run): {path} "
                    f"{v.get('reason')}")
            else:
                new = gate.ensure_4k(path)["video_4k"]
            _cache[path] = new
        out[path] = new
        if new != path:
            _swap(path, new)
            print(f"4K GATE: direct-converted {path} -> {new}",
                  flush=True)
    if headers is not None and out:
        # session length must match the (possibly converted) file the
        # script will stream; single-candidate is the legacy norm.
        new = list(out.values())[-1]
        for k in list(headers.keys()):
            if k.lower() == "x-upload-content-length":
                headers[k] = str(os.path.getsize(new))
    return out

def install():
    global _installed
    if _installed:
        return
    _installed = True
    # requests / AuthorizedSession
    try:
        import requests
        orig = requests.sessions.Session.request
        if not getattr(orig, "_4k_guarded", False):
            def request(self, method, url, **kw):
                if _is_video_upload(method, url):
                    resume = str(method).upper() == "PUT"
                    gate_upload(headers=kw.get("headers"),
                                resume=resume)
                return orig(self, method, url, **kw)
            request._4k_guarded = True
            requests.sessions.Session.request = request
    except Exception:
        pass
    # track video files opened for reading (inline-path uploads);
    # chunk PUT then HOLDs if that file is not exact 4K
    try:
        import builtins
        orig_bopen = builtins.open
        if not getattr(orig_bopen, "_4k_guarded", False):
            def open_(file, mode="r", *a, **kw):
                if isinstance(file, str) and "r" in str(mode) \
                        and file.lower().endswith(VIDEO_EXT) \
                        and file not in _opened:
                    _opened.append(file)
                return orig_bopen(file, mode, *a, **kw)
            open_._4k_guarded = True
            builtins.open = open_
    except Exception:
        pass
    # urllib
    try:
        import urllib.request as ur
        orig_open = ur.urlopen
        if not getattr(orig_open, "_4k_guarded", False):
            def urlopen(url, data=None, *a, **kw):
                full = getattr(url, "full_url", url)
                method = getattr(url, "get_method",
                                 lambda: "POST" if data else "GET")()
                if _is_video_upload(method, full):
                    gate_upload(resume=(method == "PUT"))
                return orig_open(url, data, *a, **kw)
            urlopen._4k_guarded = True
            ur.urlopen = urlopen
    except Exception:
        pass
    # googleapiclient MediaFileUpload (patch now or on import)
    def patch_media(mod):
        cls = getattr(mod, "MediaFileUpload", None)
        if cls is None or getattr(cls, "_4k_guarded", False):
            return
        orig_init = cls.__init__
        def __init__(self, filename, *a, **kw):
            import resolution_4k_gate as gate
            if os.environ.get("UPLOAD_4K_GUARD_DRY_RUN") == "1":
                v = gate.check_file(filename)
                if not v["pass"]:
                    raise RuntimeError(
                        f"RESOLUTION_4K_HOLD (dry-run): {filename} "
                        f"{v.get('reason')}")
            else:
                filename = gate.ensure_4k(filename)["video_4k"]
            return orig_init(self, filename, *a, **kw)
        cls.__init__ = __init__
        cls._4k_guarded = True
    try:
        import googleapiclient.http as gh
        patch_media(gh)
    except Exception:
        import importlib.abc, importlib.machinery
        class Hook(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name != "googleapiclient.http":
                    return None
                sys.meta_path.remove(self)
                spec = importlib.machinery.PathFinder.find_spec(
                    name, path)
                if spec and spec.loader:
                    orig_exec = spec.loader.exec_module
                    def exec_module(mod):
                        orig_exec(mod)
                        patch_media(mod)
                    spec.loader.exec_module = exec_module
                return spec
        sys.meta_path.insert(0, Hook())

HEADER = (
    "# === 4K UPLOAD GATE (owner 2026-12-13 22:46 EST) — wired the "
    "right way: exact 3840x2160/2160x3840 ffprobe-verified, non-4K "
    "direct-converts or HOLD, never bypass. Do not remove. ===\n"
    "import os as _os4k, sys as _sys4k\n"
    "_sys4k.path.insert(0, _os4k.path.expanduser("
    "'~/workspace/pipeline-core'))\n"
    "import upload_4k_guard as _g4k; _g4k.install()\n")


def audit_workspace(root=None, fix=False):
    """Scan for YouTube video-upload scripts lacking the 4K guard.
    fix=True injects HEADER (hourly autonomous audit self-fix)."""
    import re
    root = root or os.path.expanduser("~/workspace")
    skip = {"venv", "site-packages", "__pycache__", ".git",
            "node_modules"}
    pat = re.compile(r"googleapis\.com/upload/youtube|"
                     r"videos\(\)\.insert|MediaFileUpload|"
                     r"youtube/v3/videos")
    total = wired = blocked = 0
    unwired = []
    # Prevention gate (2026-12-23 audit): full os.walk+read timed out
    # >180s on this workspace; rg finds candidates in ~30s, same logic.
    candidates = None
    try:
        import subprocess
        r = subprocess.run(
            ["rg", "-l", "--no-ignore", "--glob", "*.py",
             "-g", "!.git/**", "-g", "!**/venv/**",
             "-g", "!**/site-packages/**", "-g", "!**/node_modules/**",
             "-g", "!**/__pycache__/**", pat.pattern, root],
            capture_output=True, text=True, timeout=300)
        if r.returncode in (0, 1):
            candidates = [x for x in r.stdout.splitlines() if x]
    except Exception:
        candidates = None
    if candidates is None:
        candidates = []
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip]
            candidates += [os.path.join(dirpath, f) for f in files
                           if f.endswith(".py")]
    for p in candidates:
        if True:
            try:
                t = open(p, errors="ignore").read()
            except Exception:
                continue
            if not pat.search(t) or os.path.abspath(p) == \
                    os.path.abspath(__file__):
                continue
            total += 1
            if "upload_4k_guard" in t or "resolution_4k_gate" in t \
                    or "ensure_4k" in t:
                wired += 1
            elif "HARD-BLOCKED" in t and "RESOLUTION_4K_HOLD" in t:
                blocked += 1
            else:
                unwired.append(p)
                if fix:
                    lines = t.splitlines(keepends=True)
                    i = 1 if lines and lines[0].startswith("#!") else 0
                    open(p, "w").write("".join(lines[:i]) + HEADER
                                        + "".join(lines[i:]))
    return {"total_upload_scripts": total, "wired": wired,
            "hard_blocked": blocked, "unwired": unwired,
            "fixed": len(unwired) if fix else 0}
if __name__ == "__main__":
    if "--audit" in sys.argv:
        import json
        r = audit_workspace(fix="--fix" in sys.argv)
        print(json.dumps(r))
        sys.exit(0 if not r["unwired"] or "--fix" in sys.argv else 1)
    install()
    print("upload_4k_guard installed OK")
