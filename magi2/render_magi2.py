#!/usr/bin/env python3
"""MAGI-2 22:00 generalized render (from korea2000/render_korea.py).
Packet: assets/cueNN-* (N=len(line_durations_s)), cap.ass, assembly.json, audio.m4a
3840x2160 12fps ultrafast crf28, cumulative frame rounding, total 7200f=600.0s,
per-segment ASS slice/shift, concat copy + AAC mux -> final-magi2-2200.mp4"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
PKT = sys.argv[1] if len(sys.argv) > 1 else "packet"
FPS, TOTAL = 12, 600.0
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
ass = open(cap).read().splitlines()
header = [l for l in ass if not l.startswith("Dialogue:")]
def parse_ts(s):
    h, m, sec = s.split(":"); return int(h)*3600 + int(m)*60 + float(sec)  # 0:09:60.00 -> 600.0
def fmt_ts(x):
    x = max(0.0, x); return f"{int(x//3600)}:{int((x%3600)//60):02d}:{x%60:05.2f}"
events = []
for l in ass:
    if l.startswith("Dialogue:"):
        p = l.split(",", 9); events.append((parse_ts(p[1]), parse_ts(p[2]), p))
tot_frames = sum(round(e*FPS)-round(s*FPS) for s, e, _ in segs)
print(f"cues={N} events={len(events)} intro={intro:.3f} segs={len(segs)} frames={tot_frames}", flush=True)
assert tot_frames == 7200, tot_frames
os.makedirs("segs", exist_ok=True); jobs = []
for idx, (start, end, cue) in enumerate(segs):
    frames = round(end*FPS) - round(start*FPS)
    sliced = []
    for es, ee, parts in events:
        if ee <= start or es >= end: continue
        p = list(parts); p[1] = fmt_ts(max(es, start)-start); p[2] = fmt_ts(min(ee, end)-start)
        sliced.append(",".join(p))
    ap = f"segs/seg{idx:02d}.ass"; open(ap, "w").write("\n".join(header+sliced)+"\n")
    src = assets[cue]; img = src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    inp = (["-loop","1","-framerate",str(FPS),"-i",src] if img else ["-stream_loop","-1","-i",src])
    vf = (f"scale=3840:2160:force_original_aspect_ratio=increase:flags=bilinear,"
          f"crop=3840:2160,fps={FPS},setsar=1,format=yuv420p,ass={ap}")
    jobs.append((idx, ["ffmpeg","-v","error","-y"]+inp+["-vf",vf,"-frames:v",str(frames),"-an",
        "-c:v","libx264","-preset","ultrafast","-crf","28","-maxrate","7000k","-bufsize","14000k",
        "-g","120","-threads","1","-video_track_timescale",str(FPS*1000),f"segs/seg{idx:02d}.mp4"], len(sliced)))
def run(j):
    idx, cmd, nev = j; r = subprocess.run(cmd, capture_output=True, text=True)
    print(f"seg{idx:02d} rc={r.returncode} cap={nev} {r.stderr[-300:]}", flush=True); return r.returncode
with ThreadPoolExecutor(max_workers=4) as ex: rcs = list(ex.map(run, jobs))
assert all(r == 0 for r in rcs), rcs
open("segs/list.txt","w").write("".join(f"file 'seg{i:02d}.mp4'\n" for i in range(len(segs))))
subprocess.run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i","segs/list.txt",
    "-i",aud,"-map","0:v","-map","1:a","-c","copy","-movflags","+faststart",
    "final-magi2-2200.mp4"], check=True)
print(subprocess.run(["ffprobe","-v","error","-show_entries",
    "stream=codec_name,width,height,r_frame_rate,duration","-show_entries","format=duration,size",
    "-of","default=noprint_wrappers=1","final-magi2-2200.mp4"],capture_output=True,text=True).stdout)
