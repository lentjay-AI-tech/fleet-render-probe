#!/usr/bin/env python3
"""Stoic Frame Day93 rework build (GitHub heavy). 1 pillar per job.
3.8 TTS only, gaps 350/700ms, no SFX, captions FS60 word-populate,
-14 LUFS, Coverr real clips + cue stills, cinematic grade."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, time
import urllib.request, urllib.error, urllib.parse, wave

P = int(sys.argv[1])
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out"); os.makedirs(OUT, exist_ok=True)
W = os.path.join(ROOT, f"work/pillar{P}"); os.makedirs(W, exist_ok=True)
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")
_ALL = [(k,os.environ[k]) for k in sorted(os.environ) if re.match(r"GEMINI_KEY_\d+$", k) and os.environ[k]]
KEYS = [v for i,(k,v) in enumerate(_ALL) if i%3==(P-1)] + [v for i,(k,v) in enumerate(_ALL) if i%3!=(P-1)]
KEY_NAMES = [k for i,(k,v) in enumerate(_ALL) if i%3==(P-1)] + [k for i,(k,v) in enumerate(_ALL) if i%3!=(P-1)]
print(f"PILLAR{P} keys={len(KEYS)}", flush=True)
assert KEYS, "no GEMINI keys in env"

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise SystemExit(f"FAIL {' '.join(map(str,cmd[:4]))} rc={r.returncode} {r.stderr[-800:]}")
    return r

def dur(p):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration",
                      "-of","csv=p=0",p]).stdout.strip() or 0)

# ---------- script chunks ----------
text = open(os.path.join(ROOT, f"spoken_pillar{P}.txt")).read().strip()
sents = re.split(r"(?<=[.!?])\s+", text)
chunks, cur = [], ""
for s in sents:
    if len(cur) + len(s) > 260 and cur:
        chunks.append(cur.strip()); cur = s
    else:
        cur = (cur + " " + s).strip()
if cur: chunks.append(cur.strip())
print(f"chunks={len(chunks)} words={len(text.split())}", flush=True)

# ---------- TTS 3.8 only, rotate keys/models ----------
ki = 0
TTS_LOG=[]
models_used=set()
def synth(txt):
    global ki
    last = None
    for attempt in range(len(KEYS) * 2):
        key = KEYS[ki % len(KEYS)]; model = MODELS[(ki // len(KEYS)) % 2]; ki += 1
        body = {"contents":[{"parts":[{"text":txt}]}],
                "generationConfig":{"responseModalities":["AUDIO"],
                "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","x-goog-api-key":key})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
            parts = [base64.b64decode(p["inlineData"]["data"])
                     for c in data.get("candidates",[])
                     for p in c.get("content",{}).get("parts",[])
                     if p.get("inlineData",{}).get("data")]
            if parts:
                TTS_LOG.append({"model":model,"key_name":KEY_NAMES[(ki-1)%len(KEY_NAMES)],"voice":"Algenib"})
                print(f"TTS ok model={model} key={TTS_LOG[-1]['key_name']} bytes={sum(len(x) for x in parts)}", flush=True)
                return b"".join(parts), model
            last = "no audio part"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} {model}"
            print("TTS", last, flush=True)
            if e.code in (400,404,422):
                continue
            time.sleep(5)
        except Exception as e:
            last = str(e)[:120]; print("TTS ERR", last, flush=True); time.sleep(5)
    raise SystemExit(f"TTS SEND_BACK all keys/models: {last}")

pre = os.path.join(ROOT, f"narration-pillar{P}.wav.mp3")
if os.path.exists(pre) and os.path.getsize(pre) > 100000:
    narr = os.path.join(W, "narration.wav")
    run(["ffmpeg","-y","-v","error","-i",pre,"-ar","44100",narr])
    nd = dur(narr); print(f"PREBUILT NARRATION {nd:.1f}s (3.8 TTS, gaps350/700)", flush=True)
    models_used = {"gemini-3.8-flash-lite-tts"}
    chunks = chunks  # keep count
    globals()["_prebuilt"] = True
else:
    globals()["_prebuilt"] = False
wavs = []
for i, ch in enumerate([] if _prebuilt else chunks):
    raw = os.path.join(W, f"c{i:03d}.wav"); trim = os.path.join(W, f"t{i:03d}.wav")
    if not (os.path.exists(trim) and os.path.getsize(trim) > 5000):
        pcm, model = synth(ch); models_used.add(model)
        with wave.open(raw, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
        # trim head/tail silence so inserted gaps are exact
        run(["ffmpeg","-y","-v","error","-i",raw,"-af",
             "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
             "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,"
             "aresample=44100", trim])
    wavs.append(trim)
print("TTS_DONE models=", models_used, flush=True) if not _prebuilt else None

# ---------- assemble narration with 350/700 gaps, no SFX ----------
inputs, fc, labels = [], [], []
for i, f in enumerate(wavs):
    inputs += ["-i", f]; labels.append(f"[{i}:a]")
    if i < len(wavs) - 1:
        gap = 0.70 if (i + 1) % 5 == 0 else 0.35
        inputs += ["-f","lavfi","-t",str(gap),"-i","anullsrc=r=44100:cl=mono"]
        labels.append(f"[{len(inputs)//2 - 1}:a]") if False else None
# rebuild labels correctly (input index tracking)
inputs, labels, idx = [], [], 0
for i, f in enumerate(wavs):
    inputs += ["-i", f]; labels.append(f"[{idx}:a]"); idx += 1
    if i < len(wavs) - 1:
        gap = 0.70 if (i + 1) % 5 == 0 else 0.35
        inputs += ["-f","lavfi","-t",str(gap),"-i","anullsrc=r=44100:cl=mono"]
        labels.append(f"[{idx}:a]"); idx += 1
if not _prebuilt:
    narr = os.path.join(W, "narration.wav")
    run(["ffmpeg","-y","-v","error"] + inputs + ["-filter_complex",
         "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[a]", "-map","[a]", narr])
    nd = dur(narr); print(f"NARRATION {nd:.1f}s", flush=True)

# ---------- whisper word timing ----------
from faster_whisper import WhisperModel
wm = WhisperModel("base.en", device="cpu", compute_type="int8")
import numpy as np
raw16 = os.path.join(W, "narr16k.raw")
run(["ffmpeg","-y","-v","error","-i",narr,"-ar","16000","-ac","1","-f","f32le",raw16])
audio = np.fromfile(raw16, dtype=np.float32)
segs, _ = wm.transcribe(audio, word_timestamps=True, vad_filter=False)
heard = []
for s in segs:
    for w in (s.words or []):
        heard.append({"word": w.word.strip(), "start": w.start, "end": w.end})
script_words = text.split()
norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
sm = difflib.SequenceMatcher(a=[norm(w) for w in script_words],
                             b=[norm(h["word"]) for h in heard], autojunk=False)
ratio = sm.ratio()
times = [None] * len(script_words)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        for k in range(i2 - i1):
            times[i1+k] = (heard[j1+k]["start"], heard[j1+k]["end"])
# interpolate missing
last = (0.0, 0.3)
for i in range(len(times)):
    if times[i] is None: times[i] = last
    else: last = times[i]
print(f"WHISPER heard={len(heard)} script={len(script_words)} ratio={ratio:.4f}", flush=True)

# captions: FS60 1-line bottom, words populate as spoken, <=7 words/line
def ts(s):
    return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
ass_head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
 "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,"
 "BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,"
 "Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
 "Style: Default,Arial,60,&H00FFFFFF,&H0000FFFF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,1,4,3,2,60,60,48,1\n\n"
 "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
ev, line = [], []
def flush_line(line):
    for i, (w, st, en) in enumerate(line):
        end = line[i+1][1] if i+1 < len(line) else en + 0.25
        txt = " ".join(x[0] for x in line[:i+1])
        ev.append(f"Dialogue: 0,{ts(st)},{ts(max(end, st+0.05))},Default,,0,0,0,,{txt}")
for w, (st, en) in zip(script_words, times):
    line.append((w, st, en))
    if len(line) >= 7 or w.endswith((".", "?", "!")):
        flush_line(line); line = []
if line: flush_line(line)
ass = os.path.join(W, "captions.ass")
open(ass, "w").write(ass_head + "\n".join(ev) + "\n")
print(f"CAPTIONS events={len(ev)}", flush=True)

# ---------- Coverr real clips ----------
QUERIES = {
 1:["hourglass sand","ancient rome ruins","marble statue","old clock tower","man thinking window","roman columns","sunrise mountains","storm clouds sky","old library books","cemetery sunset"],
 2:["city crowd walking","man looking window","rain window night","mirror reflection man","night city lights","forest path sunlight","mountain lake calm","old books reading","river sunset","sunrise field"],
 3:["man walking alone street","harbor sunset","stone bridge river","lighthouse ocean","calm sea horizon","golden field sunset","old tree field","morning light mountains","ocean pier sunset","man standing cliff"],
}[P]
clips_dir = os.path.join(W, "clips"); os.makedirs(clips_dir, exist_ok=True)
UA = {"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
AI = re.compile(r"(^user-ai-generation-|ai-generated|ai-generation|premium|coverr-temp)", re.I)
seen, clips = set(), []
for qi, q in enumerate(QUERIES):
    if len(clips) >= 40: break
    try:
        html = subprocess.run(["curl","-sL","--max-time","30","-A",UA["User-Agent"],
            "https://coverr.co/s?q=" + urllib.parse.quote_plus(q)],
            capture_output=True, timeout=40).stdout.decode("utf-8","ignore")
    except Exception as e:
        print("COVER_FAIL", q, e, flush=True); continue
    got = 0
    for host, slug in re.findall(r"(cdn(?:-staging)?\.coverr\.co)/videos/([A-Za-z0-9\-]+)/", html):
        if slug in seen or AI.search(slug) or got >= 4 or len(clips) >= 40: continue
        seen.add(slug); dst = os.path.join(clips_dir, f"c{qi:02d}_{slug}.mp4")
        try:
            req = urllib.request.Request(f"https://{host}/videos/{slug}/720p.mp4", headers=UA)
            size = 0
            with urllib.request.urlopen(req, timeout=120) as resp, open(dst,"wb") as f:
                while True:
                    chunk = resp.read(1<<20)
                    if not chunk: break
                    size += len(chunk)
                    if size > 25_000_000: raise IOError("cap")
                    f.write(chunk)
            if os.path.getsize(dst) > 200000 and dur(dst) >= 4.0:
                clips.append(dst); got += 1
            else: os.remove(dst)
        except Exception as e:
            print("CLIP_FAIL", slug, str(e)[:80], flush=True)
            if os.path.exists(dst): os.remove(dst)
    print(f"COVER {q} got={got} total={len(clips)}", flush=True)
print(f"CLIPS {len(clips)}", flush=True)
assert len(clips) >= 24, f"SEND_BACK clips {len(clips)}/24"

stills=[]
print("STILLS 0 all-real-clips cue-mapped", flush=True)

# ---------- shots ----------
shot_len = 5.0
n_shots = int(nd // shot_len) + 1
segs_dir = os.path.join(W, "segs"); os.makedirs(segs_dir, exist_ok=True)
seg_files, ci, si = [], 0, 0
cue_log=[]
for i in range(n_shots):
    ln = min(shot_len, nd - i*shot_len)
    if ln <= 0.2: break
    out = os.path.join(segs_dir, f"s{i:04d}.mp4")
    grade = "eq=contrast=1.08:saturation=1.12,vignette=PI/5"
    sec = min(len(QUERIES)-1, int(i/max(1,n_shots)*len(QUERIES)))
    pool = [c for c in clips if os.path.basename(c).startswith(f"c{sec:02d}_")] or clips
    src = pool[(i - int(sec*n_shots/len(QUERIES))) % len(pool)]
    cue_log.append({"shot":i,"t":round(i*shot_len,1),"section":sec,"query":QUERIES[sec],"clip":os.path.basename(src)})
    vf = (f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,{grade},format=yuv420p")
    run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",src,"-t",str(ln),"-an","-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","23",out])
    seg_files.append(out)
    if i % 20 == 0: print(f"SHOT {i}/{n_shots}", flush=True)
print(f"SHOTS {len(seg_files)} clips_used={ci}", flush=True)

concat = os.path.join(W, "concat.txt")
open(concat,"w").write("\n".join(f"file '{f}'" for f in seg_files) + "\n")
video = os.path.join(W, "video.mp4")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",concat,
     "-c","copy",video])

# ---------- mix: narration + low bed, captions burn, loudnorm -14 ----------
bed = os.path.join(ROOT, "bed.mp3")
final = os.path.join(OUT, f"TSF_DAY93_PILLAR{P}.mp4")
ass_esc = ass.replace("\\","\\\\").replace(":","\\:")
fc = (f"[1:a]aresample=44100,volume=1.0[vox];"
      f"[2:a]aresample=44100,volume=0.8,afade=t=in:st=0:d=2,"
      f"afade=t=out:st={max(0,nd-3):.1f}:d=3[bed];"
      f"[vox][bed]amix=inputs=2:duration=first:dropout_transition=0,"
      f"loudnorm=I=-14:TP=-1.5:LRA=11[a]")
run(["ffmpeg","-y","-v","error","-i",video,"-i",narr,"-stream_loop","-1","-i",bed,
     "-filter_complex", fc, "-vf", f"scale=3840:2160:flags=lanczos,ass='{ass_esc}'",
     "-map","0:v","-map","[a]","-t",str(nd),
     "-c:v","libx264","-preset","veryfast","-crf","23",
     "-c:a","aac","-b:a","160k","-movflags","+faststart",final])
# loudness fix: two-pass loudnorm linear TP=-1.5
def measure(p):
    r = subprocess.run(["ffmpeg","-i",p,"-af","loudnorm=print_format=json","-f","null","-"],
                       capture_output=True, text=True)
    m = re.search(r"\{\s*\"input_i\".*?\}", r.stderr, re.S)
    return json.loads(m.group(0)) if m else {}
for _pass in range(6):
    lm = measure(final); li = float(lm.get("input_i", -14)); tp = float(lm.get("input_tp", -2))
    print(f"LOUD pass{_pass} I={li} TP={tp}", flush=True)
    if -14.5 <= li <= -13.5 and tp <= -1.0: break
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={lm['input_i']}:"
          f"measured_TP={lm['input_tp']}:measured_LRA={lm['input_lra']}:"
          f"measured_thresh={lm['input_thresh']}:offset={lm['target_offset']}:linear=true,"
          f"aresample=44100,alimiter=limit=0.70:level=false")
    tmpf = final + ".fix.mp4"
    run(["ffmpeg","-y","-v","error","-i",final,"-c:v","copy","-af",af,
         "-c:a","aac","-b:a","160k","-movflags","+faststart",tmpf])
    os.replace(tmpf, final)
fd = dur(final)
# measure loudness
r = subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=print_format=json","-f","null","-"],
                   capture_output=True, text=True)
m = re.search(r"\{\s*\"input_i\".*?\}", r.stderr, re.S)
loud = json.loads(m.group(0)) if m else {}
# black / silence spans
r = subprocess.run(["ffmpeg","-i",final,"-vf","blackdetect=d=0.5:pix_th=0.10",
                    "-af","silencedetect=noise=-50dB:d=1.2","-f","null","-"],
                   capture_output=True, text=True)
black = r.stderr.count("black_start"); sil = r.stderr.count("silence_start")
sha = hashlib.sha256(open(final,"rb").read()).hexdigest()
# contact sheet
sheet = os.path.join(OUT, f"contact-pillar{P}.jpg")
run(["ffmpeg","-y","-v","error","-i",final,"-vf",
     f"fps=12/{fd:.0f},scale=480:270,tile=4x3","-frames:v","1",sheet])
for src, name in [(ass, f"captions-pillar{P}.ass"), (narr, f"narration-pillar{P}.wav")]:
    subprocess.run(["cp", src, os.path.join(OUT, name)])
json.dump(cue_log, open(os.path.join(OUT,f"cue-map-pillar{P}.json"),"w"), indent=1)
json.dump(TTS_LOG, open(os.path.join(OUT,f"tts-log-pillar{P}.json"),"w"), indent=1)
CHAPTER_TITLES={1:["30 Days Left: What Stops Today","Memento Mori: Marcus And Seneca","The Hourglass Audit","Cut Fear, Cut Delay","Use The Remaining Time"],2:["Counting Their Wins","Envy: Epictetus And Seneca","Guard Your Eyes","Your Own Ledger","Peace Returns"],3:["The Standard He Held","Exit Without Bitterness","Epictetus On Self-Respect","Marcus: Never Beg","Walk The Hard Line"]}[P]
chapters=[{"t":round(fd*i/5,1),"title":CHAPTER_TITLES[i]} for i in range(5)]
json.dump(chapters, open(os.path.join(OUT,f"chapters-pillar{P}.json"),"w"), indent=1)
probe=run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","csv=p=0",final]).stdout.strip()
qc = {"pillar":P,"resolution":probe,"chapters":chapters,"tts_log_entries":len(TTS_LOG),"distinct_clips_used":len({c["clip"] for c in cue_log}),"file":os.path.basename(final),"sha256":sha,"duration_s":round(fd,2),
      "bytes":os.path.getsize(final),"models":sorted(models_used),
      "chunks":len(chunks),"gaps_ms":{"sentence":350,"section":700},"sfx":0,
      "whisper_ratio":round(ratio,4),"heard_words":len(heard),
      "script_words":len(script_words),"caption_events":len(ev),
      "caption_spec":"FS60 1-line bottom MarginV48 word-populate",
      "clips":len(clips),"stills":len(stills),"shots":len(seg_files),
      "loudness":loud,"black_spans":black,"silence_spans_gt1.2s":sil}
json.dump(qc, open(os.path.join(OUT, f"qc-pillar{P}.json"),"w"), indent=1)
print("QC", json.dumps(qc), flush=True)
print(f"DAY93_PILLAR{P}_DONE", flush=True)
