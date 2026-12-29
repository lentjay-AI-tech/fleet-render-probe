#!/usr/bin/env python3
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

PKT = sys.argv[1] if len(sys.argv) > 1 else "packet"
FPS = 12
d = json.load(open(os.path.join(PKT, "lines/assembly.json")))
durs, gaps = d["line_durations_s"], d["gaps_ms"]
intro = 600.0 - (sum(durs) + sum(gaps) / 1000.0)
starts = [0.0]
t = intro
for i in range(31):
    starts.append(t)
    t += durs[i] + (gaps[i] / 1000.0 if i < 30 else 0)
# segments: (start, end, cue_index) seg0 intro cue01, seg i+1 cue i+1
segs = [(0.0, intro, 1)]
for i in range(31):
    end = starts[i + 2] if i < 30 else 600.0
    segs.append((starts[i + 1], end, i + 1))
assert abs(segs[-1][1] - 600.0) < 0.01, segs[-1]
assets = {}
for f in os.listdir(os.path.join(PKT, "assets")):
    m = re.match(r"cue(\d+)-", f)
    if m:
        assets[int(m.group(1))] = os.path.join(PKT, "assets", f)
assert len(assets) == 31, assets

# parse ASS
ass = open(os.path.join(PKT, "cap-korea.ass")).read().splitlines()
header = [l for l in ass if not l.startswith("Dialogue:")]
events = []
def parse_ts(s):
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)
def fmt_ts(x):
    x = max(0.0, x)
    h = int(x // 3600); m = int((x % 3600) // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"
for l in ass:
    if l.startswith("Dialogue:"):
        parts = l.split(",", 9)
        events.append((parse_ts(parts[1]), parse_ts(parts[2]), parts))
print(f"events={len(events)} intro={intro:.3f} segs={len(segs)}", flush=True)

os.makedirs("segs", exist_ok=True)
jobs = []
for idx, (start, end, cue) in enumerate(segs):
    dur = end - start
    frames = round(end * FPS) - round(start * FPS)
    sliced = []
    for es, ee, parts in events:
        if ee <= start or es >= end:
            continue
        p = list(parts)
        p[1] = fmt_ts(max(es, start) - start)
        p[2] = fmt_ts(min(ee, end) - start)
        sliced.append(",".join(p))
    ass_path = f"segs/seg{idx:02d}.ass"
    open(ass_path, "w").write("\n".join(header + sliced) + "\n")
    src = assets[cue]
    is_img = src.lower().endswith((".jpg", ".jpeg", ".png"))
    inp = (["-loop", "1", "-framerate", str(FPS), "-i", src] if is_img
           else ["-stream_loop", "-1", "-i", src])
    vf = (f"scale=3840:2160:force_original_aspect_ratio=increase:flags=bilinear,"
          f"crop=3840:2160,fps={FPS},setsar=1,format=yuv420p,ass={ass_path}")
    cmd = (["ffmpeg", "-v", "error", "-y"] + inp +
           ["-vf", vf, "-frames:v", str(frames), "-an",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-maxrate", "7000k", "-bufsize", "14000k", "-g", "120",
            "-threads", "1", "-video_track_timescale", str(FPS * 1000),
            f"segs/seg{idx:02d}.mp4"])
    jobs.append((idx, cmd, len(sliced)))

def run(job):
    idx, cmd, nev = job
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(f"seg{idx:02d} rc={r.returncode} cap_events={nev} {r.stderr[-300:]}", flush=True)
    return r.returncode

with ThreadPoolExecutor(max_workers=4) as ex:
    rcs = list(ex.map(run, jobs))
assert all(r == 0 for r in rcs), rcs

with open("segs/list.txt", "w") as f:
    for idx in range(len(segs)):
        f.write(f"file 'seg{idx:02d}.mp4'\n")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
                "-i", "segs/list.txt", "-i", os.path.join(PKT, "audio-korea.m4a"),
                "-map", "0:v", "-map", "1:a", "-c", "copy",
                "-movflags", "+faststart", "final-korea-2000.mp4"], check=True)
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                      "stream=codec_name,width,height,r_frame_rate,duration",
                      "-show_entries", "format=duration,size",
                      "-of", "default=noprint_wrappers=1", "final-korea-2000.mp4"],
                     capture_output=True, text=True).stdout)
