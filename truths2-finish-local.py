#!/usr/bin/env python3
import json, os, re, subprocess, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "pylib")
from faster_whisper import WhisperModel
m = WhisperModel("small", device="cpu", compute_type="int8", download_root="models")
segs, info = m.transcribe("audio.wav", word_timestamps=True, vad_filter=True)
words = []
for s in segs:
    for w in s.words or []:
        words.append([w.word.strip(), round(w.start, 3), round(w.end, 3)])
words = [w for w in words if w[0]]
json.dump(words, open("words.json", "w"))
open("transcript.txt", "w").write(" ".join(w[0] for w in words))
print("WORDS", len(words), "dur", words[-1][2] if words else 0)
# cues: max 7 words / 42 chars / 2.8s, break on sentence end
cues, cur = [], []
for w in words:
    cur.append(w)
    txt = " ".join(x[0] for x in cur)
    if len(cur) >= 7 or len(txt) > 42 or cur[-1][2] - cur[0][1] > 2.8 or re.search(r"[.!?]$", w[0]):
        cues.append(cur); cur = []
if cur: cues.append(cur)
def ts(t, comma=False):
    h, m_, s = int(t//3600), int(t%3600//60), t % 60
    return f"{h:02d}:{m_:02d}:{s:06.3f}".replace(".", "," if comma else ".")
with open("captions.srt", "w") as f:
    for i, c in enumerate(cues, 1):
        f.write(f"{i}\n{ts(c[0][1],1)} --> {ts(max(c[-1][2],c[0][1]+0.3),1)}\n{' '.join(x[0] for x in c)}\n\n")
# ASS 1280x720, bottom, fontsize 60 scaled for 720p design (60 at 1080 -> 40)
with open("captions.ass", "w") as f:
    f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,DejaVu Sans,40,&H00FFFFFF,&H00000000,&H80000000,-1,1,3,1,2,40,40,36\n"
            "Style: CTA,DejaVu Sans,44,&H0000FFFF,&H00000000,&H80000000,-1,1,3,1,2,40,40,110\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Text\n")
    for c in cues:
        txt = " ".join(x[0] for x in c).replace("{", "").replace("}", "")
        f.write(f"Dialogue: 0,{ts(c[0][1])},{ts(max(c[-1][2],c[0][1]+0.3))},Cap,{txt}\n")
    dur = words[-1][2]
    f.write(f"Dialogue: 1,{ts(max(0,dur-8))},{ts(dur+2)},CTA,Subscribe — claim vs tested, every week\n")
print("CUES", len(cues))
# loudness measure
r = subprocess.run(["ffmpeg", "-i", "src.mp4", "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True)
mm = re.search(r"\{\s*\"input_i\".*?\}", r.stderr, re.S)
ln = json.loads(mm.group(0)); print("LOUD", ln)
# build small 720 with captions+CTA, loudnorm -14
vf = "ass=captions.ass"
af = (f"loudnorm=I=-12.9:TP=-1:LRA=11:measured_I={ln['input_i']}:measured_TP={ln['input_tp']}"
      f":measured_LRA={ln['input_lra']}:measured_thresh={ln['input_thresh']}:offset={ln['target_offset']}:linear=true")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "src.mp4", "-vf", vf, "-af", af,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
                "small.mp4"], check=True)
# upscale 4K pre-upload
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "small.mp4", "-vf", "scale=3840:2160:flags=lanczos",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "copy", "final-4k.mp4"], check=True)
for f in ("small.mp4", "final-4k.mp4"):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size",
                        "-show_entries", "stream=width,height", "-of", "json", f], capture_output=True, text=True)
    print(f, r.stdout)
r = subprocess.run(["ffmpeg", "-i", "final-4k.mp4", "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True)
print("FINAL_LOUD", re.search(r"\{\s*\"input_i\".*?\}", r.stderr, re.S).group(0))
# contact sheet 12 frames
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "final-4k.mp4", "-vf",
                "fps=1/35,scale=480:270,tile=4x3", "-frames:v", "1", "sheet.jpg"], check=True)
print("DONE")
# sentence timestamps for chapter anchors
sent, start = [], words[0][1]
for w in words:
    sent.append(w[0])
    if re.search(r"[.!?]$", w[0]):
        print(f"SENT {start:.0f} {' '.join(sent)[:110]}"); sent = []; start = w[2]
