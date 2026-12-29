#!/usr/bin/env python3
"""MAGI-2 render v3 (Dede Allen, top-ticker cure 2026-12-28 22:12 ET owner order):
NO blue chapter/info box, NO bottom ticker, NO static top bar alone.
Chapter/kicker/headline/stat/sub/credit scroll CONTINUOUSLY as TOP ticker
(overlays/top-ticker-strip.png, 72px@1080 -> 144@2160, red BREAKING AI block
fixed left in broadcast-frame, scroll x=mod((t+seg_start)*speed, strip_w),
hstack wrap). Captions normal bottom MarginV (no ticker collision).
v2 base: zoompan/ping-pong/overlays. Original v2 doc:
3840x2160 12fps 7200f 600.0s, cumulative rounding, per-seg ASS slice, concat+mux.
CURE (a) zoompan pan/zoom motion on stills (rotate zoom-in/zoom-out/pan by cue).
CURE (b) overlay PNGs from bundle overlays/ (OPTIONAL; absent = v1 visuals+motion):
  broadcast frame on ALL segments, lower-thirds on host/caller first lines
  (default Alexa cue01, Marcus cue16, Elena cue21, 6s), supers per cue.
  overlays/map.json if present overrides; see dede-render-cure-prep.md for schema.
  Auto-discovery aliases used when no map entry. Map referencing a missing
  file fails loud; overlays dir present without a frame warns, does not fail.
CURE (c) hard cuts (xfade-free), captions burned LAST, MarginV set to 36 (PlayResY 2160) when a broadcast frame is present:
  Saul frame ticker y924-996/1080, caption zone y>=996/1080, so captions sit BELOW ticker.
Order per segment: base -> supers -> broadcast frame -> lower-thirds -> ass.
"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
PKT = sys.argv[1] if len(sys.argv) > 1 else "packet"
FPS, TOTAL, W, H = 12, 600.0, 3840, 2160
def pick(*pats):
    for p in pats:
        g = sorted(glob.glob(os.path.join(PKT, p)))
        if g: return g[0]
    raise SystemExit(f"missing in packet: {pats} have={os.listdir(PKT)}")
asm = pick("assembly.json", "lines/assembly.json")
cap = pick("cap.ass", "cap-*.ass", "*.ass")
aud = pick("audio.m4a", "*.m4a")
d = json.load(open(asm)); durs, gaps = d["line_durations_s"], d["gaps_ms"]
N = len(durs); assert len(gaps) >= N-1, (N, len(gaps))
intro = TOTAL - (sum(durs) + sum(gaps[:N-1])/1000.0)
assert 0 <= intro < 60, intro
starts, t = [], intro
for i in range(N):
    starts.append(t); t += durs[i] + (gaps[i]/1000.0 if i < N-1 else 0)
segs = [(0.0, intro, 1)] if intro > 0.04 else []
for i in range(N):
    segs.append((starts[i], starts[i+1] if i < N-1 else TOTAL, i+1))
assert abs(segs[-1][1]-TOTAL) < 0.01
assets = {}
for f in os.listdir(os.path.join(PKT, "assets")):
    m = re.match(r"cue(\d+)-", f)
    if m: assets[int(m.group(1))] = os.path.join(PKT, "assets", f)
assert sorted(assets) == list(range(1, N+1)), (N, sorted(assets))

# ---- overlays -------------------------------------------------------------
OVD = os.path.join(PKT, "overlays")
ov_files = sorted(os.listdir(OVD)) if os.path.isdir(OVD) else []
def ov_path(name):
    p = name if os.path.isabs(name) else os.path.join(OVD, name)
    assert os.path.isfile(p), f"overlay in map.json missing: {name} have={ov_files}"
    return p
def ov_find(*pats):
    for p in pats:
        g = sorted(glob.glob(os.path.join(OVD, p)))
        if g: return g[0]
    return None
omap = {}
if os.path.isfile(os.path.join(OVD, "map.json")):
    omap = json.load(open(os.path.join(OVD, "map.json")))
frame = None
if omap.get("broadcast_frame"): frame = ov_path(omap["broadcast_frame"])
elif ov_files: frame = ov_find("broadcast-frame*.png", "broadcast_frame*.png",
                               "frame*.png", "*broadcast*.png")
# lower_thirds: {name: {file, cues:[..], duration}} or {name: "file.png"}
LT_DEFAULT_CUES = {"alexa": [1], "marcus": [16], "elena": [21]}
lower = []  # (path, cue, offset_s, dur_s)
lt_map = omap.get("lower_thirds") or {}
for name in sorted(set(LT_DEFAULT_CUES) | set(lt_map)):
    ent = lt_map.get(name)
    if isinstance(ent, str): ent = {"file": ent}
    ent = ent or {}
    path = ov_path(ent["file"]) if ent.get("file") else ov_find(
        f"lower-third-{name}*.png", f"lower_third_{name}*.png",
        f"lt-{name}*.png", f"lt_{name}*.png", f"lower-{name}*.png", f"*{name}*lower*.png")
    if not path: continue
    for cue in ent.get("cues", LT_DEFAULT_CUES.get(name, [])):
        if isinstance(cue, dict):
            lower.append((path, int(cue["cue"]), float(cue.get("offset", 0.0)),
                          float(cue.get("duration", ent.get("duration", 6.0)))))
        else:
            lower.append((path, int(cue), float(ent.get("offset", 0.0)),
                          float(ent.get("duration", 6.0))))
# supers: {"5": "file.png" | {file, offset, duration}} ; auto super-cueNN*.png
supers = {}  # cue -> [(path, offset, dur_or_None)]
for k, ent in (omap.get("supers") or {}).items():
    for e in (ent if isinstance(ent, list) else [ent]):
        if isinstance(e, str): e = {"file": e}
        supers.setdefault(int(k), []).append(
            (ov_path(e["file"]), float(e.get("offset", 0.0)),
             float(e["duration"]) if e.get("duration") else None))
for k, names in (omap.get("cues") or {}).items():  # generic per-cue overlays
    for nm in (names if isinstance(names, list) else [names]):
        supers.setdefault(int(k), []).append((ov_path(nm), 0.0, None))
if not omap.get("supers"):
    for f in ov_files:
        m = re.match(r"(?:super[-_]?cue|cue)(\d+)[-_].*\.png$", f, re.I)
        if m and "lower" not in f.lower():
            supers.setdefault(int(m.group(1)), []).append(
                (os.path.join(OVD, f), 0.0, None))
# ---- top ticker (v3) -------------------------------------------------------
ticker = None
tk_ent = omap.get("top_ticker") or {}
if tk_ent.get("file"): ticker = ov_path(tk_ent["file"])
elif ov_files: ticker = ov_find("top-ticker-strip*.png", "top_ticker*.png")
TK_BLOCK = int(tk_ent.get("block_px_1080", 360)) * 2      # @2160
TK_H = int(tk_ent.get("height_px_1080", 72)) * 2           # @2160
TK_SPEED = float(tk_ent.get("speed_px_s_1080", 150))      # strip px/s (@1080 scale)
TK_W = 0
if ticker:
    r = subprocess.run(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=width,height","-of","csv=p=0",ticker],
        capture_output=True, text=True)
    TK_W, tk_h = (int(x) for x in r.stdout.strip().split(","))
    assert TK_W > (W - TK_BLOCK)//2 and tk_h > 0, (TK_W, tk_h)
    TK_STRIP_H = tk_h
print(f"OVERLAYS dir={bool(ov_files)} frame={os.path.basename(frame) if frame else None} "
      f"lower={[(os.path.basename(p), c) for p, c, _, _ in lower]} "
      f"supers={ {c: [os.path.basename(p) for p, _, _ in v] for c, v in sorted(supers.items())} } "
      f"top_ticker={os.path.basename(ticker) if ticker else None} strip_w={TK_W} "
      f"block={TK_BLOCK} height={TK_H} speed={TK_SPEED} bottom_ticker=NONE marginv={'orig' if ticker else '36-if-frame'}",
      flush=True)
if ov_files and not frame:
    print("WARN overlays present but no broadcast frame matched aliases/map", flush=True)

ass = open(cap).read().splitlines()
header = [l for l in ass if not l.startswith("Dialogue:")]
if frame and not ticker:  # v2 only: captions below bottom ticker. v3 top ticker = normal MarginV
    hdr = []
    for l in header:
        if l.startswith("Style:"):
            f = l.split(",")
            if len(f) >= 23: f[21] = "36"; l = ",".join(f)
        hdr.append(l)
    header = hdr
def parse_ts(s):
    h, m, sec = s.split(":"); return int(h)*3600 + int(m)*60 + float(sec)
def fmt_ts(x):
    x = max(0.0, x); return f"{int(x//3600)}:{int((x%3600)//60):02d}:{x%60:05.2f}"
events = []
for l in ass:
    if l.startswith("Dialogue:"):
        p = l.split(",", 9); events.append((parse_ts(p[1]), parse_ts(p[2]), p))
tot_frames = sum(round(e*FPS)-round(s*FPS) for s, e, _ in segs)
print(f"cues={N} events={len(events)} intro={intro:.3f} segs={len(segs)} frames={tot_frames}", flush=True)
assert tot_frames == 7200, tot_frames
SPLIT_FRAC = {1:.667,2:.5,4:.457,5:.604,6:.524,7:.5,8:.587,9:.438,10:.58,11:.587,
 12:.5,13:.418,14:.489,16:.5,17:.5,18:.5,19:.352,21:.375,22:.396,24:.49,
 26:.476,27:.543,28:.69,29:.511,30:.525,31:.367}  # sentence boundary per cue
def probe_dur(path):
    r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
        "-of","csv=p=0",path], capture_output=True, text=True)
    return float(r.stdout.strip() or 8.0)
os.makedirs("segs", exist_ok=True); jobs = []
for idx, (start, end, cue) in enumerate(segs):
    frames = round(end*FPS) - round(start*FPS)
    seg_dur = frames / FPS
    sliced = []
    for es, ee, parts in events:
        if ee <= start or es >= end: continue
        p = list(parts); p[1] = fmt_ts(max(es, start)-start); p[2] = fmt_ts(min(ee, end)-start)
        sliced.append(",".join(p))
    ap = f"segs/seg{idx:02d}.ass"; open(ap, "w").write("\n".join(header+sliced)+"\n")
    src = assets[cue]; img = src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    if img:  # (a) Walter: push-in 1.00->1.08; still >14s = 2 sub-cuts at
        # sentence boundary (full frame -> detail crop 1.14->1.22, quadrant alt)
        inp = ["-i", src]
        pre = ("[0:v]scale=4608:2592:force_original_aspect_ratio=increase:flags=bilinear,"
               "crop=4608:2592,split=2[za][zb];")
        if seg_dur > 14.0:
            f1 = max(12, round(frames * SPLIT_FRAC.get(cue, 0.5))); f2 = frames - f1
            qx, qy = [(0.25,0.3),(0.75,0.3),(0.25,0.7),(0.75,0.7)][cue % 4]
            base = (pre +
              f"[za]zoompan=z='1+0.08*on/{f1}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={f1}:s={W}x{H}:fps={FPS}[va];"
              f"[zb]zoompan=z='1.14+0.08*on/{f2}':x='(iw-iw/zoom)*{qx}':y='(ih-ih/zoom)*{qy}'"
              f":d={f2}:s={W}x{H}:fps={FPS}[vb];"
              f"[va][vb]concat=n=2:v=1:a=0,setsar=1,format=yuv420p[v0]")
        else:
            base = (pre.replace(",split=2[za][zb];", ",") +
              f"zoompan=z='1+0.08*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v0]")
    else:  # Walter: ping-pong mp4 (fwd+reverse loop, no jump cut).
        # cue01 recut expected in assets-cured (0-3.2s); ping-pong any length.
        # Reverse at <=1920 wide to bound RAM, upscale after loop.
        inp = ["-i", src]
        src_f = max(2, round(probe_dur(src) * FPS))
        base = (f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase:flags=bilinear,"
                f"crop=1920:1080,fps={FPS},trim=end_frame={src_f},setpts=PTS-STARTPTS,"
                f"split=2[pa][pb];[pb]reverse[pr];[pa][pr]concat=n=2:v=1:a=0,"
                f"loop=loop=-1:size={2*src_f},trim=end_frame={frames},setpts=PTS-STARTPTS,"
                f"scale={W}:{H}:flags=bilinear,setsar=1,format=yuv420p[v0]")
    # (b) overlays in order: supers -> frame -> lower-thirds ; (c) ass last
    sup = supers.get(cue, [])
    layers = [(p, off, dur) for p, off, dur in sup if "text-card" not in os.path.basename(p)]
    if frame: layers.append((frame, 0.0, None))
    layers += [(p, off, dur) for p, off, dur in sup if "text-card" in os.path.basename(p)]
    layers += [(p, off, dur) for p, c, off, dur in lower if c == cue]
    fc, prev = [base], "v0"
    for j, (path, off, dur) in enumerate(layers, start=1):
        inp += ["-loop", "1", "-framerate", str(FPS), "-i", path]
        fc.append(f"[{j}:v]scale={W}:{H},format=rgba[ov{j}]")
        en = f":enable='between(t,{off:.3f},{min(off+dur, seg_dur) if dur else seg_dur:.3f})'" \
             if (off > 0 or dur) else ""
        fc.append(f"[{prev}][ov{j}]overlay=0:0{en}[v{j}]"); prev = f"v{j}"
    if ticker:  # v3: continuous scrolling TOP ticker, global-time offset per seg
        j = len(layers) + 1
        inp += ["-loop", "1", "-framerate", str(FPS), "-i", ticker]
        win = (W - TK_BLOCK)//2  # strip is @1080 scale, upscaled 2x after crop
        fc.append(f"[{j}:v]split=2[ta{j}][tb{j}];[ta{j}][tb{j}]hstack=inputs=2,format=rgba,"
                  f"crop=w={win}:h={TK_STRIP_H}:x='mod((t+{start:.3f})*{TK_SPEED}\\,{TK_W})':y=0,"
                  f"scale={W-TK_BLOCK}:{TK_H}:flags=bilinear[tk{j}]")
        fc.append(f"[{prev}][tk{j}]overlay={TK_BLOCK}:0[v{j}]"); prev = f"v{j}"
    fc.append(f"[{prev}]ass={ap}[vout]")
    jobs.append((idx, ["ffmpeg", "-v", "error", "-y"] + inp +
        ["-filter_complex", ";".join(fc), "-map", "[vout]", "-frames:v", str(frames), "-an",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-maxrate", "7000k",
         "-bufsize", "14000k", "-g", "120", "-threads", "1",
         "-video_track_timescale", str(FPS*1000), f"segs/seg{idx:02d}.mp4"], len(sliced)))
def run(j):
    idx, cmd, nev = j; r = subprocess.run(cmd, capture_output=True, text=True)
    print(f"seg{idx:02d} rc={r.returncode} cap={nev} {r.stderr[-300:]}", flush=True); return r.returncode
with ThreadPoolExecutor(max_workers=4) as ex: rcs = list(ex.map(run, jobs))
assert all(r == 0 for r in rcs), rcs
open("segs/list.txt", "w").write("".join(f"file 'seg{i:02d}.mp4'\n" for i in range(len(segs))))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "segs/list.txt",
    "-i", aud, "-map", "0:v", "-map", "1:a", "-c", "copy", "-movflags", "+faststart",
    "final-magi2-2200.mp4"], check=True)
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
    "stream=codec_name,width,height,r_frame_rate,duration", "-show_entries", "format=duration,size",
    "-of", "default=noprint_wrappers=1", "final-magi2-2200.mp4"], capture_output=True, text=True).stdout)
