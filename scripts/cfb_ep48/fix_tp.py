#!/usr/bin/env python3
"""Audio-only true-peak fix: video copy, loudnorm TP=-1.6 (AAC overshoot
took TP -1.0 wav to -0.40 in final). Verify -14 LUFS / TP<=-0.9 or abort."""
import json, os, subprocess, sys
src = "work/a/final-ep48-4k.mp4"; dst = "work/a/final-ep48-4k-tpfix.mp4"
def measure(path):
    r = subprocess.run(["ffmpeg","-i",path,"-af",
        "loudnorm=I=-14:TP=-1.6:LRA=11:print_format=json","-f","null","-"],
        capture_output=True, text=True)
    return json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
m = measure(src); print("TPFIX before", m, flush=True)
af = (f"loudnorm=I=-14:TP=-1.6:LRA=11:measured_I={m['input_i']}:"
      f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
      f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
r = subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-map","0:v",
    "-map","0:a","-c:v","copy","-af",af,"-c:a","aac","-b:a","192k",
    "-ar","48000","-movflags","+faststart",dst], capture_output=True, text=True)
if r.returncode != 0:
    print(r.stderr[-1500:]); sys.exit(1)
m2 = measure(dst); print("TPFIX after", m2, flush=True)
assert abs(float(m2["input_i"]) + 14) <= 0.5 and float(m2["input_tp"]) <= -1.0, m2
os.replace(dst, src)
print("TPFIX PASS", m2["input_i"], m2["input_tp"], flush=True)
