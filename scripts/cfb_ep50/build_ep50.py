#!/usr/bin/env python3
"""Ep50 Harts GitHub-side build: Orus TTS, visuals, captions, infomercial splice, QC."""
import base64, json, os, re, subprocess, sys, time, wave
import requests

B = "bundle"; W = "work"; OUT = "out-ep50"
os.makedirs(W, exist_ok=True); os.makedirs(OUT, exist_ok=True)
def run(cmd, **kw):
    print("+", " ".join(str(c)[:120] for c in cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode: print(r.stdout[-3000:]); print(r.stderr[-3000:]); raise SystemExit(f"FAIL {cmd[0]} {r.returncode}")
    return r
def dur(p):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).stdout.strip())

paras = [p.strip() for p in open(f"{B}/narration.txt").read().split("\n\n") if p.strip()]
print("paras", len(paras), "words", sum(len(p.split()) for p in paras))

# ---------- TTS: Gemini, named voice Orus ----------
keys = []
for i in range(1, 9):
    v = os.environ.get(f"GEMINI_KEY_{i}", "").strip()
    if v: keys.append(v)
for tok in re.split(r"[\s,;]+", os.environ.get("GEMINI_KEYS_ENV", "")):
    tok = tok.split("=", 1)[-1].strip().strip('"\'')
    if tok.startswith("AIza") and tok not in keys: keys.append(tok)
if os.environ.get("GEMINI_API_KEY"): keys.append(os.environ["GEMINI_API_KEY"])
print("gemini keys", len(keys)); assert keys
VOICE = "Orus"; MODEL = "gemini-2.5-flash-preview-tts"
# chunk per paragraph into <=700-char sentence groups, keep para index
chunks = []  # (para_idx, text)
for pi, p in enumerate(paras):
    sents = re.split(r"(?<=[.!?])\s+", p); cur = ""
    for s in sents:
        if len(cur) + len(s) > 2400 and cur: chunks.append((pi, cur)); cur = s
        else: cur = (cur + " " + s).strip()
    if cur: chunks.append((pi, cur))
print("tts chunks", len(chunks))
os.makedirs(f"{W}/tts", exist_ok=True)
ki = 0
for ci, (pi, text) in enumerate(chunks):
    out = f"{W}/tts/{ci:03d}.wav"
    if os.path.exists(out) and os.path.getsize(out) > 10000: continue
    body = {"contents": [{"parts": [{"text": "Read aloud in a grave, measured documentary narrator voice, natural breathing, never rushed:\n" + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
              "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}}}
    ok = False
    for attempt in range(30):
        k = keys[ki % len(keys)]; ki += 1
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                              headers={"x-goog-api-key": k, "Content-Type": "application/json"}, json=body, timeout=180)
        except Exception as e:
            print(ci, "net", e); time.sleep(5); continue
        if r.status_code == 200:
            try:
                data = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                pcm = base64.b64decode(data)
                with wave.open(out, "wb") as wf:
                    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes(pcm)
                ok = True; break
            except Exception as e: print(ci, "parse", e, r.text[:300])
        else:
            print(ci, "http", r.status_code, r.text[:200]); time.sleep(20 if r.status_code in (429,402,403) else 4)
    if not ok: raise SystemExit(f"TTS chunk {ci} failed")
    print("tts", ci, "/", len(chunks), round(dur(out),1), flush=True)

# concat narration with 0.35s gaps; record para start times
para_start = {}; t = 0.0; lst = open(f"{W}/concat.txt", "w")
for ci, (pi, _) in enumerate(chunks):
    if pi not in para_start: para_start[pi] = t
    lst.write(f"file 'tts/{ci:03d}.wav'\n"); t += dur(f"{W}/tts/{ci:03d}.wav") + 0.35
lst.close()
run(["ffmpeg","-y","-f","concat","-safe","0","-i",f"{W}/concat.txt","-af","aresample=48000,apad=pad_dur=0.35","-c:a","pcm_s16le",f"{W}/narration.wav"])
ND = dur(f"{W}/narration.wav"); print("narration dur", ND)
json.dump({"para_start": para_start, "chunks": len(chunks)}, open(f"{W}/timing.json","w"))

# ---------- Whisper word timings ----------
from faster_whisper import WhisperModel
model = WhisperModel("base", device="cpu", compute_type="int8")
segs, info = model.transcribe(f"{W}/narration.wav", word_timestamps=True, language="en", vad_filter=True)
words = []
for s in segs:
    for w in (s.words or []): words.append({"w": w.word.strip(), "s": w.start, "e": w.end})
json.dump(words, open(f"{OUT}/whisper-words.json","w"))
def norm(s): return re.sub(r"[^a-z0-9 ]","",s.lower()).split()
script_w = norm(" ".join(paras)); heard_w = norm(" ".join(w["w"] for w in words))
from collections import Counter
inter = sum((Counter(script_w) & Counter(heard_w)).values())
asr_ratio = inter / max(1, len(script_w)); print("ASR ratio", round(asr_ratio,4), len(script_w), len(heard_w))

# ---------- Visuals: stills cycle, slow crop-pan variants ----------
assets = sorted([f for f in os.listdir(f"{B}/assets") if f.lower().endswith((".jpg",".png")) and f not in ("storefront.jpg","toy-department.jpg","grocery-store-old.jpg","clothing-rack.jpg","grocery-1950s.jpg","closed-sign.jpg","price-tags.jpg")])
print("assets", assets); assert len(assets) >= 8
SEG = 8.0; nseg = int(ND // SEG) + 1
os.makedirs(f"{W}/segs", exist_ok=True)
# keyword routing per paragraph time
kw = [("basement|grocery|grocer|supermarket","grocery"),("toy|christmas|layaway","toy"),
      ("cloth|school|dress|shoe","clothing"),("price|cheap|bargain|discount","price"),
      ("columbus|ohio|town","columbus"),("closed|conversion|signs came|empty|gone","empty"),
      ("cart|aisle|shopper","shopping"),("warehouse|distribution","warehouse"),
      ("street|main street","ohio-main"),("storefront|building","storefront")]
import random
_order = assets[:]; random.Random(50).shuffle(_order)
def asset_for(time_s):
    seg = int(time_s // SEG)
    if seg % 4 == 0:
        pi = max([p for p, st in para_start.items() if st <= time_s], default=0)
        txt = paras[pi].lower()
        for pat, key in kw:
            if key in ("storefront","toy"): continue
            if re.search(pat, txt):
                m = [a for a in assets if key in a]
                if m: return m[0]
    return _order[seg % len(_order)]
for i in range(nseg):
    a = asset_for(i * SEG); out = f"{W}/segs/{i:04d}.mp4"
    if os.path.exists(out): continue
    d = 1 if i % 2 == 0 else -1
    vf = (f"scale=2200:1238:force_original_aspect_ratio=increase,crop=1920:1080:"
          f"x='(in_w-1920)/2+{d}*60*sin(2*PI*t/{SEG})':y='(in_h-1080)/2+30*sin(2*PI*t/{SEG}+1)',"
          f"eq=saturation=0.92:contrast=1.04,fps=30,format=yuv420p")
    run(["ffmpeg","-y","-loop","1","-t",str(SEG),"-i",f"{B}/assets/{a}","-vf",vf,
         "-c:v","libx264","-preset","ultrafast","-crf","20","-an",out])
with open(f"{W}/segs.txt","w") as f:
    for i in range(nseg): f.write(f"file 'segs/{i:04d}.mp4'\n")
run(["ffmpeg","-y","-f","concat","-safe","0","-i",f"{W}/segs.txt","-c","copy",f"{W}/visuals.mp4"])

# ---------- Music bed (fixed level, chapter tracks looped) ----------
tracks = [f"{B}/music/{x}" for x in ["inescapable.m4a","event-departure.m4a","inception.m4a","heaven-and-hell.m4a","requiem-in-cello.m4a"] if os.path.exists(f"{B}/music/{x}")]
with open(f"{W}/bed.txt","w") as f:
    for _ in range(6):
        for tr in tracks: f.write(f"file '{os.path.abspath(tr)}'\n")
run(["ffmpeg","-y","-f","concat","-safe","0","-i",f"{W}/bed.txt","-t",str(ND),
     "-af","aresample=48000,volume=0.055,afade=t=in:d=2,afade=t=out:st="+str(max(0,ND-3))+":d=3",
     "-c:a","pcm_s16le",f"{W}/bed.wav"])
run(["ffmpeg","-y","-i",f"{W}/visuals.mp4","-i",f"{W}/narration.wav","-i",f"{W}/bed.wav",
     "-filter_complex","[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]",
     "-map","0:v","-map","[a]","-t",str(ND),"-c:v","copy","-c:a","aac","-b:a","192k",f"{W}/main.mp4"])

# ---------- Infomercial splice before mid plug (para 20, idx19) ----------
INF = f"{W}/infomercial.mp4"; has_inf = os.path.exists(INF)
insert_at = para_start.get(19, ND/2); inf_dur = dur(INF) if has_inf else 0.0
print("insert_at", insert_at, "inf_dur", inf_dur)
if has_inf:
    run(["ffmpeg","-y","-i",INF,"-vf","scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
         "-af","aresample=48000","-c:v","libx264","-preset","ultrafast","-crf","20","-c:a","aac","-b:a","192k","-ar","48000",f"{W}/inf-norm.mp4"])
    run(["ffmpeg","-y","-i",f"{W}/main.mp4","-t",str(insert_at),"-c:v","libx264","-preset","ultrafast","-crf","20","-c:a","aac","-b:a","192k",f"{W}/partA.mp4"])
    run(["ffmpeg","-y","-ss",str(insert_at),"-i",f"{W}/main.mp4","-c:v","libx264","-preset","ultrafast","-crf","20","-c:a","aac","-b:a","192k",f"{W}/partB.mp4"])
    with open(f"{W}/splice.txt","w") as f:
        for x in ["partA.mp4","inf-norm.mp4","partB.mp4"]: f.write(f"file '{x}'\n")
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",f"{W}/splice.txt","-c","copy",f"{W}/spliced.mp4"])
else:
    run(["cp",f"{W}/main.mp4",f"{W}/spliced.mp4"])

# ---------- Captions: ASS FS60 1-line bottom, karaoke word-populate + SRT ----------
def shift(t): return t + inf_dur if t >= insert_at else t
def ats(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60; return f"{h}:{m:02d}:{s:05.2f}"
def sts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60; return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".",",")
events = []; srt = []; idx = 1
groups = [words[i:i+6] for i in range(0, len(words), 6)]
for g in groups:
    if not g: continue
    st, en = shift(g[0]["s"]), shift(g[-1]["e"])
    kara = "".join("{\\k%d}%s " % (max(1,int((w["e"]-w["s"])*100)), w["w"]) for w in g).strip()
    events.append(f"Dialogue: 0,{ats(st)},{ats(en)},Default,,0,0,0,,{kara}")
    srt.append(f"{idx}\n{sts(st)} --> {sts(en)}\n{' '.join(w['w'] for w in g)}\n"); idx += 1
# infomercial captions
if has_inf and os.path.exists(f"{B}/infomercial-captions.srt"):
    raw = open(f"{B}/infomercial-captions.srt").read()
    for blk in re.split(r"\n\n+", raw.strip()):
        m = re.search(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)\n(.*)", blk, re.S)
        if not m: continue
        def pt(h,mi,s): return int(h)*3600+int(mi)*60+float(s.replace(",","."))
        st = insert_at + pt(*m.groups()[:3]); en = insert_at + pt(*m.groups()[3:6])
        txt = m.group(7).replace("\n"," ").strip()
        events.append(f"Dialogue: 0,{ats(st)},{ats(en)},Default,,0,0,0,,{txt}")
        srt.append(f"{idx}\n{sts(st)} --> {sts(en)}\n{txt}\n"); idx += 1
events.sort(key=lambda e: e.split(",")[1])
header = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\n"
 "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
 "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,48,1\n\n[Events]\n"
 "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
open(f"{OUT}/ep50-captions.ass","w").write(header + "\n".join(events) + "\n")
open(f"{OUT}/ep50-captions.srt","w").write("\n".join(srt))

# ---------- Final: burn captions, loudnorm -14 TP-1.5, upscale 4K ----------
r = run(["ffmpeg","-i",f"{W}/spliced.mp4","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S); meas = json.loads(m.group(0)) if m else {}
print("loudnorm meas", meas)
ln = (f"acompressor=threshold=-18dB:ratio=4:attack=5:release=200,loudnorm=I=-14:TP=-3:LRA=11:measured_I={meas.get('input_i','-20')}:measured_TP={meas.get('input_tp','-3')}"
      f":measured_LRA={meas.get('input_lra','11')}:measured_thresh={meas.get('input_thresh','-30')}:offset={meas.get('target_offset','0')}:linear=false,aresample=48000,volume=2.6dB,alimiter=limit=0.70:level=false")
run(["ffmpeg","-y","-i",f"{W}/spliced.mp4","-vf",f"ass={OUT}/ep50-captions.ass,scale=3840:2160:flags=lanczos",
     "-af",ln,"-c:v","libx264","-preset","ultrafast","-crf","21","-c:a","aac","-b:a","192k","-ar","48000",
     "-movflags","+faststart",f"{OUT}/final-ep50-4k.mp4"])
FD = dur(f"{OUT}/final-ep50-4k.mp4")
r = run(["ffmpeg","-i",f"{OUT}/final-ep50-4k.mp4","-af","loudnorm=I=-14:TP=-1.5:print_format=json","-f","null","-"])
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S); fin = json.loads(m.group(0)) if m else {}
# contact sheet 12 frames
run(["ffmpeg","-y","-i",f"{OUT}/final-ep50-4k.mp4","-vf",f"fps=12/{FD},scale=480:270,tile=4x3","-frames:v","1",f"{OUT}/contact-sheet.jpg"])
run(["cp",f"{B}/ep50-harts-thumbnail-final.jpg",f"{OUT}/ep50-harts-thumbnail-final.jpg"])

# chapters
chap_defs = [(0,"Cold Open"),(2,"Born in a Basement"),(4,"The Grocer Who Built It"),(6,"The Discount Idea"),
 (7,"Side by Side"),(8,"The Family Center"),(10,"What a Store Meant"),(12,"The Fortress Years"),
 (15,"The Discount Decade"),(18,"The Plus Idea"),(20,"The Takeover"),(23,"The Decision"),
 (25,"Conversion and the Long Goodbye"),(29,"The Parent Falls"),(33,"What Harts Proved")]
chapters = []
for pi, name in chap_defs:
    t = shift(para_start.get(pi, 0))
    chapters.append((t, name))
if has_inf: chapters.append((insert_at, "Paid promotion"))
chapters.sort()
def ct(t):
    t=int(t); return f"{t//3600}:{t%3600//60:02d}:{t%60:02d}" if t>=3600 else f"{t//60}:{t%60:02d}"
chap_lines = [f"{ct(t)} {n}" for t,n in chapters]
pkg = json.load(open(f"{B}/package.json"))
pkg["chapters"] = chap_lines
pkg["description"] = pkg["description"].replace("{CHAPTERS}", "\n".join(chap_lines))
json.dump(pkg, open(f"{OUT}/ep50-upload-package.json","w"), indent=1)
qc = {"voice":"Orus","model":MODEL,"narration_dur":round(ND,1),"final_dur":round(FD,1),
 "insert_at":round(insert_at,1),"infomercial_dur":round(inf_dur,1),"asr_ratio":round(asr_ratio,4),
 "script_words":len(script_w),"heard_words":len(heard_w),"caption_events":len(events),
 "loudness_I":fin.get("input_i"),"true_peak":fin.get("input_tp"),"chapters":chap_lines,
 "assets_used":len(assets),"segments":nseg}
json.dump(qc, open(f"{OUT}/qc.json","w"), indent=1)
print("QC", json.dumps(qc))
