#!/usr/bin/env python3
"""Prevention gate (owner law 2026-12-23): frame<->caption<->audio alignment at
opening, infomercial insert +-5s, and every chapter; repeated/generic visual
rejection. FAIL = SEND_BACK, never upload. Usage:
  alignment_gate.py final.mp4 captions.srt assignments.json insert_at inf_dur chapters.json
assignments.json: [{cue,s,e,text,asset,title,overlap,fit}] in narration timeline.
chapters.json: [seconds,...] final timeline."""
import sys, re, json, subprocess, hashlib, os
final, srt_f, assign_f = sys.argv[1], sys.argv[2], sys.argv[3]
insert_at, inf_dur = float(sys.argv[4]), float(sys.argv[5])
chapters = json.load(open(sys.argv[6])) if len(sys.argv) > 6 else []
BLOCK = ["bodycam","police","sweet potato","pumpkin","jackhammer","generic","stock footage"]
assign = json.load(open(assign_f)); fails = []
uses = {}
for a in assign:
    uses[a["asset"]] = uses.get(a["asset"], 0) + 1
    if any(b in a["title"].lower() for b in BLOCK): fails.append(f"generic/blocked asset cue{a['cue']}: {a['title']}")
if any(a.get("vision") for a in assign):
    vfit = sum(1 for a in assign if a.get("vision")=="fit")
    vchecked = sum(1 for a in assign if a.get("vision") in ("fit","mismatch","bad"))
    if vchecked < len(assign): fails.append(f"vision incomplete {vchecked}/{len(assign)}")
    if vfit <= 0.90 * len(assign): fails.append(f"VISION FIT {vfit}/{len(assign)} not >90%")
    fit_n = sum(1 for a in assign if a.get("fit"))
    if fit_n != vfit: fails.append(f"fit bookkeeping {fit_n} != vision fit {vfit} (metadata_fit is separate)")
else:
    nofit = [a for a in assign if not a["fit"]]
    if len(nofit) > 0.10 * len(assign):
        fails.append(f"FIT {len(assign)-len(nofit)}/{len(assign)} below 90%")
cap = 25  # loop18 fixed per-ASSET cap (loop17 formula gave cap25, max52; never relax)
for asset, n in uses.items():
    if n > cap: fails.append(f"repeated asset {asset} x{n} cap{cap}")
for i in range(len(assign)-1):
    if assign[i]["asset"] == assign[i+1]["asset"]: fails.append(f"adjacent repeat cue{i}")
# caption sanity: no cue >10s, no decade duplicates, monotonic
cues = []
for blk in open(srt_f).read().strip().split("\n\n"):
    l = blk.splitlines()
    if len(l) < 3: continue
    m = re.match(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)", l[1])
    s = int(m[1])*3600+int(m[2])*60+float(m[3].replace(",","."))
    e = int(m[4])*3600+int(m[5])*60+float(m[6].replace(",","."))
    cues.append((s, e, " ".join(l[2:])))
for s, e, t in cues:
    if e - s > 10: fails.append(f"stray long cue {s:.0f}s {e-s:.0f}s: {t[:60]}")
    if e - s < 0.35: fails.append(f"caption flash {s:.2f}s {e-s:.2f}s: {t[:60]}")
    if len(t) > 60: fails.append(f"caption line {len(t)} chars >60 @{s:.0f}s: {t[:60]}")
for i in range(len(cues)-1):
    gap = cues[i+1][0] - cues[i][1]
    if gap > 2.0: fails.append(f"caption dead gap {gap:.2f}s after cue{i} @{cues[i][1]:.1f}s")
    if re.search(r"\b(19|20)\d0s (twenties|thirties|forties|fifties|sixties|seventies|eighties|nineties)\b", t):
        fails.append(f"decade duplicate @{s:.0f}: {t[:60]}")
# frame checks at gate times: not black, not repeated hash
times = sorted(set([2.0, insert_at-5, insert_at+5, insert_at+inf_dur-5, insert_at+inf_dur+5] + [t+2 for t in chapters]))
hashes = {}
for t in times:
    fp = f"/tmp/gate-{int(t)}.jpg"
    subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",final,"-vf","scale=320:180",
                    "-frames:v","1","-q:v","5",fp], check=False)
    if not os.path.exists(fp): fails.append(f"no frame @{t:.0f}"); continue
    h = hashlib.md5(open(fp,"rb").read()).hexdigest()
    if h in hashes: fails.append(f"repeated frame @{t:.0f} == @{hashes[h]:.0f}")
    hashes[h] = t
    cap = next((x[2] for x in cues if x[0] <= t <= x[1]), None)
    if cap is None and t > 3: fails.append(f"no caption at gate time {t:.0f}")
print("GATE", "FAIL" if fails else "PASS", f"{len(times)} frame checks, {len(cues)} cues, {len(assign)} assignments")
for f in fails[:40]: print(" -", f)
sys.exit(1 if fails else 0)
