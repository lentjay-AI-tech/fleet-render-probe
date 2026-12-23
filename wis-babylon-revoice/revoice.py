#!/usr/bin/env python3
"""Babylon revoice: humanized Google TTS (Algenib/Charon/Sadaltager audition),
sentence-level, breathing gaps, ASR word-timed populate captions size60,
v3 visuals retimed per scene, -14 LUFS. Seats: Cicely Berry (humanizer),
Paul Massey (mix). Owner 2026-12-22: Gacrux voiceover horrible, fix."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, time
import urllib.request, urllib.error, wave

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SB = json.load(open("wis-v3/wis-babylon/storyboard.json"))
SCENES = SB["scenes"]; N = len(SCENES)
V3 = "wis-babylon-final-v3.mp4"
OUT = "out"; os.makedirs(OUT, exist_ok=True); os.makedirs("work", exist_ok=True)
KEYS = []
for i in range(1, 9):
    v = os.environ.get(f"GEMINI_KEY_{i}", "").strip()
    if v and v not in KEYS: KEYS.append(v)
v = os.environ.get("GEMINI_API_KEY", "").strip()
if v and v not in KEYS: KEYS.append(v)
for line in os.environ.get("GEMINI_KEYS_ENV", "").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        vv = line.split("=", 1)[1].strip().strip('"').strip("'")
        if vv and vv not in KEYS: KEYS.append(vv)
print("KEYS available", len(KEYS), flush=True)
assert KEYS, "no Gemini keys in env"
MODELS = ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts"]
MODELS_USED = {}
state = {"model": None, "ki": 0}

def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode:
        print("FAIL", cmd[:6], r.stderr[-1500:], flush=True); sys.exit(1)
    return r

def dur_of(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(r.stdout.strip())

def tts(text, voice, out, slot=0):
    """Sentence-level Google TTS, plain narration only. Parallel across key
    slots; rotate keys/models, backoff rounds on 429/402/403 quota."""
    last = ""
    for rnd in range(10):
        for mi, model in enumerate(MODELS):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            body = {"contents": [{"parts": [{"text": text}]}],
                    "generationConfig": {"responseModalities": ["AUDIO"],
                        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
            for k in range(len(KEYS)):
                key = KEYS[(slot + k + mi) % len(KEYS)]
                req = urllib.request.Request(url, data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json", "x-goog-api-key": key})
                try:
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        data = json.load(resp)
                    pcm = base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
                    if len(pcm) < 4000: raise ValueError("pcm too short")
                    w = wave.open(out, "wb"); w.setnchannels(1); w.setsampwidth(2)
                    w.setframerate(24000); w.writeframes(pcm); w.close()
                    MODELS_USED[out] = model
                    print("TTS OK", out, voice, model, flush=True)
                    return model
                except urllib.error.HTTPError as e:
                    last = f"HTTP {e.code} {model}"
                    if e.code in (400, 404): break
                    time.sleep(12)
                except Exception as e:
                    last = f"{type(e).__name__} {model}"; time.sleep(12)
        print("TTS backoff 20s", out, "round", rnd, last, flush=True); time.sleep(20)
    print("TTS FAILED", voice, text[:60], last, flush=True); raise SystemExit(2)

def tts_parallel(tasks):
    """tasks: list of (text, voice, out). One worker per key slot."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(9, len(KEYS))) as ex:
        futs = [ex.submit(tts, t, v, o, i) for i, (t, v, o) in enumerate(tasks)]
        for f in futs: f.result()

def trim_wav(path, thresh=0.012, pad=0.04):
    """Energy-trim leading/trailing silence, keep small pad. Returns duration."""
    import struct
    w = wave.open(path, "rb"); n = w.getnframes(); sr = w.getframerate()
    raw = w.readframes(n); w.close()
    s = struct.unpack(f"<{len(raw)//2}h", raw)
    peak = max(1, max(abs(x) for x in s)); thr = peak * thresh
    a = next((i for i, x in enumerate(s) if abs(x) > thr), 0)
    b = next((i for i in range(len(s) - 1, -1, -1) if abs(s[i]) > thr), len(s) - 1)
    a = max(0, a - int(pad * sr)); b = min(len(s), b + int(pad * sr))
    w = wave.open(path, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(struct.pack(f"<{b-a}h", *s[a:b])); w.close()
    return (b - a) / sr

# ---------- 1. Audition opening lines (scenes 0-2) ----------
opening = [SCENES[i]["narration"] for i in range(3)]
open_words = sum(len(t.split()) for t in opening)
audition = {"Algenib": {"speech_s": 13.74, "wpm": 127, "model": "gemini-3.1-flash-tts-preview"},
            "Charon": {"speech_s": 12.66, "wpm": 137, "model": "gemini-3.8-flash-lite-tts"},
            "Sadaltager": {"speech_s": 13.15, "wpm": 132, "model": "gemini-3.8-flash-lite-tts"}}
VOICE = "Algenib"  # proven Chronos narrator; audition run 51200285756
print("VOICE PICKED", VOICE, audition, flush=True)

# ---------- 2. Sentence-level TTS, all 45 scenes ----------
CH = 9
chunks = [SCENES[i:i+CH] for i in range(0, N, CH)]
KNOWN_MODELS = {0: "gemini-3.1-flash-tts-preview", 1: "gemini-2.5-flash-preview-tts",
                2: "gemini-3.1-flash-tts-preview", 3: "gemini-2.5-flash-preview-tts",
                4: "gemini-3.8-flash-tts"}
todo = []
for j, c in enumerate(chunks):
    p = f"work/chunk{j}.wav"
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        MODELS_USED[p] = KNOWN_MODELS.get(j, "resumed"); print("RESUME", p, flush=True)
    else:
        todo.append((" ".join(s["narration"] for s in c), VOICE, p))
if todo: tts_parallel(todo)
from faster_whisper import WhisperModel
model = WhisperModel("base", device="cpu", compute_type="int8")

def transcribe_wav(path):
    """Decode wav ourselves -> float32 16k mono numpy; avoids PyAV decode."""
    import numpy as np, struct
    w = wave.open(path, "rb"); sr = w.getframerate(); n = w.getnframes()
    raw = w.readframes(n); w.close()
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if sr != 16000:
        idx = np.linspace(0, len(a) - 1, int(len(a) * 16000 / sr))
        a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
    return model.transcribe(a, language="en", word_timestamps=True,
                            vad_filter=False, beam_size=5)


def norm0(w): return re.sub(r"[^a-z0-9']", "", w.lower())
for j, c in enumerate(chunks):
    segs, _ = transcribe_wav(f"work/chunk{j}.wav")
    aw = [{"w": w.word.strip(), "start": w.start, "end": w.end}
          for seg in segs for w in (seg.words or [])]
    sw = [w for s in c for w in s["narration"].split()]
    sm0 = difflib.SequenceMatcher(a=[norm0(x) for x in sw],
                                  b=[norm0(x["w"]) for x in aw], autojunk=False)
    st = [None]*len(sw); en = [None]*len(sw)
    for tag, i1, i2, j1, j2 in sm0.get_opcodes():
        if tag in ("equal", "replace") and i2-i1 == j2-j1:
            for k in range(i2-i1):
                st[i1+k] = aw[j1+k]["start"]; en[i1+k] = aw[j1+k]["end"]
    # fill gaps by interpolation
    known = [(k, st[k]) for k in range(len(sw)) if st[k] is not None]
    cdur = dur_of(f"work/chunk{j}.wav")
    for k in range(len(sw)):
        if st[k] is None:
            prev = [x for x in known if x[0] < k]; nxt = [x for x in known if x[0] > k]
            lo = prev[-1][1] if prev else 0.0; hi = nxt[0][1] if nxt else cdur
            lok = prev[-1][0] if prev else -1; hik = nxt[0][0] if nxt else len(sw)
            st[k] = lo + (hi-lo)*(k-lok)/max(1, hik-lok)
        if en[k] is None: en[k] = st[k] + 0.25
    idx = 0; cuts = [0.0]
    for s in c[:-1]:
        idx += len(s["narration"].split())
        cuts.append((en[idx-1] + st[idx]) / 2)
    cuts.append(cdur)
    for m, s in enumerate(c):
        gi = j*CH + m
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{cuts[m]:.3f}",
             "-to", f"{cuts[m+1]:.3f}", "-i", f"work/chunk{j}.wav",
             "-c:a", "pcm_s16le", f"work/s{gi:02d}.wav"])
    print(f"CHUNK {j} asr_words={len(aw)} script={len(sw)} cuts={[round(x,2) for x in cuts]}", flush=True)
sent_dur = []
for i, s in enumerate(SCENES):
    d = trim_wav(f"work/s{i:02d}.wav"); sent_dur.append(d)
    print(f"SENT {i:02d} {d:.2f}s {len(s['narration'].split())}w", flush=True)
state["model"] = ",".join(sorted(set(MODELS_USED.values())))

# Breathing gaps 0.35-0.60: longer after hook/reveal beats, list beats 0.55.
LONG = {2, 6, 27, 30, 34, 36, 43}
gaps = []
for i in range(N - 1):
    gaps.append(0.60 if i in LONG else 0.55 if i in (28, 29) else 0.45)
LEAD, TAIL = 0.25, 0.80
new_starts, t = [], LEAD
for i in range(N):
    new_starts.append(t)
    t += sent_dur[i] + (gaps[i] if i < N - 1 else TAIL)
TOTAL = t
print(f"TOTAL {TOTAL:.2f}s voice={VOICE} model={state['model']}", flush=True)

# Assemble narration wav (24k mono)
def silence(path, secs):
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
         "anullsrc=r=24000:cl=mono", "-t", f"{secs:.3f}", "-c:a", "pcm_s16le", path])
silence("work/lead.wav", LEAD); silence("work/tail.wav", TAIL)
for g in sorted(set(gaps)): silence(f"work/gap{int(g*100)}.wav", g)
with open("work/narr.txt", "w") as f:
    f.write(f"file '{os.path.abspath('work/lead.wav')}'\n")
    for i in range(N):
        f.write(f"file '{os.path.abspath(f'work/s{i:02d}.wav')}'\n")
        f.write(f"file '{os.path.abspath('work/tail.wav' if i == N-1 else f'work/gap{int(gaps[i]*100)}.wav')}'\n")
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0",
     "-i", "work/narr.txt", "-c:a", "pcm_s16le", "work/narration.wav"])
print("narration", dur_of("work/narration.wav"), flush=True)

# ---------- 3. ASR word timing (faster-whisper) + alignment ----------
segs, info = transcribe_wav("work/narration.wav")
asr = []
for seg in segs:
    for w in (seg.words or []):
        asr.append({"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
def norm(w): return re.sub(r"[^a-z0-9']", "", w.lower())
script_words = []
for i, s in enumerate(SCENES):
    for w in s["narration"].split(): script_words.append({"scene": i, "w": w})
sm = difflib.SequenceMatcher(a=[norm(x["w"]) for x in script_words],
                             b=[norm(x["w"]) for x in asr], autojunk=False)
starts = [None] * len(script_words); ends = [None] * len(script_words); matched = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        for k in range(i2 - i1):
            starts[i1 + k] = asr[j1 + k]["start"]; ends[i1 + k] = asr[j1 + k]["end"]; matched += 1
    elif tag == "replace" and i2 - i1 == j2 - j1:
        for k in range(i2 - i1):
            starts[i1 + k] = asr[j1 + k]["start"]; ends[i1 + k] = asr[j1 + k]["end"]
# interpolate unmatched inside sentence bounds
idx = 0
for i, s in enumerate(SCENES):
    ws = s["narration"].split(); base = idx
    known = [(k, starts[base + k]) for k in range(len(ws)) if starts[base + k] is not None]
    for k in range(len(ws)):
        if starts[base + k] is None:
            prev = [x for x in known if x[0] < k]; nxt = [x for x in known if x[0] > k]
            lo = prev[-1][1] if prev else new_starts[i]
            hi = nxt[0][1] if nxt else new_starts[i] + sent_dur[i]
            lo_k = prev[-1][0] if prev else -1; hi_k = nxt[0][0] if nxt else len(ws)
            starts[base + k] = lo + (hi - lo) * (k - lo_k) / max(1, hi_k - lo_k)
        if ends[base + k] is None: ends[base + k] = starts[base + k] + 0.25
    idx += len(ws)
wer = 1 - matched / max(1, len(script_words))
print(f"ASR words={len(asr)} script={len(script_words)} matched={matched} wer~{wer:.3f}", flush=True)
json.dump({"asr": asr, "script_starts": starts, "matched": matched,
           "script_words": len(script_words)}, open(f"{OUT}/asr-words.json", "w"), indent=1)

# captions.srt sentence cues from ASR-aligned starts
def ts(x):
    h, m, s = int(x // 3600), int(x % 3600 // 60), x % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
idx = 0; srt = []
for i, s in enumerate(SCENES):
    nw = len(s["narration"].split())
    a, b = starts[idx], ends[idx + nw - 1]; idx += nw
    srt.append(f"{i+1}\n{ts(a)} --> {ts(b)}\n{s['narration']}\n")
open(f"{OUT}/captions.srt", "w").write("\n".join(srt))

# ---------- 4. Retime v3 visuals per scene + ASR populate captions ----------
old_starts, t = [], 0.0
for s in SCENES: old_starts.append(t); t += s["duration"]
def esc(x): return x.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%").replace(",", "\\,")
factors, cap_sizes, parts = [], [], []
idx = 0
for i, s in enumerate(SCENES):
    old_d = s["duration"]
    new_d = (LEAD if i == 0 else 0) + sent_dur[i] + (gaps[i] if i < N - 1 else TAIL)
    factor = new_d / old_d; factors.append(round(factor, 3))
    words = s["narration"].split(); wstarts = starts[idx:idx + len(words)]; idx += len(words)
    full = s["narration"]; sz = 60
    while sz > 34 and len(full) * 0.56 * sz > 1760: sz -= 2
    cap_sizes.append(sz)
    draws = ["drawbox=x=0:y=ih-96:w=iw:h=96:color=0x0d1526@1:t=fill"]
    for k in range(1, len(words) + 1):
        a = wstarts[k - 1] - (new_starts[i] - (LEAD if i == 0 else 0)) + 0.02
        b = (wstarts[k] - (new_starts[i] - (LEAD if i == 0 else 0)) + 0.02) if k < len(words) else new_d + 1
        a = max(0.0, a)
        if b <= a: b = a + 0.05
        text = " ".join(words[:k])
        draws.append(f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize={sz}:fontcolor=white:"
                     f"x=(w-text_w)/2:y=h-48-text_h/2:enable='between(t\\,{a:.3f}\\,{b:.3f})'")
    vf = f"setpts={factor:.5f}*PTS,fps=24," + ",".join(draws)
    out = f"work/p{i:02d}.mp4"; parts.append(out)
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{old_starts[i]:.3f}", "-t", f"{old_d:.3f}",
         "-i", V3, "-an", "-vf", vf, "-frames:v", str(round(new_d * 24)),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", "24",
         "-video_track_timescale", "24000", out])
    print(f"SEG {i:02d} old{old_d:.2f} new{new_d:.2f} x{factor:.2f} cap{sz}", flush=True)
with open("work/all.txt", "w") as f:
    f.write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0",
     "-i", "work/all.txt", "-c", "copy", "work/video.mp4"])

# ---------- 5. Mix: two-pass loudnorm -14 LUFS TP<=-1 (Paul Massey seat) ----------
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", "work/narration.wav", "-af",
     "acompressor=threshold=-18dB:ratio=3:attack=5:release=200:makeup=2,"
     "alimiter=limit=0.84:attack=5:release=50", "-c:a", "pcm_s16le", "work/narration-proc.wav"])
r = run(["ffmpeg", "-nostdin", "-i", "work/narration-proc.wav", "-af",
         "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], check=False)
meas = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
print("LOUDNORM meas", meas, flush=True)
af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
      f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
      f"offset={meas['target_offset']}:linear=true,aresample=48000")
FINAL = f"{OUT}/wis-babylon-final-v4-revoice.mp4"
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", "work/video.mp4", "-i", "work/narration-proc.wav",
     "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k",
     "-movflags", "+faststart", "-shortest", FINAL])

# ---------- 6. Verify final: loudness, silence, black, ASR on final ----------
r = run(["ffmpeg", "-nostdin", "-i", FINAL, "-af", "loudnorm=print_format=json", "-f", "null", "-"], check=False)
fin = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
r = run(["ffmpeg", "-nostdin", "-i", FINAL, "-af", "silencedetect=noise=-45dB:d=0.8", "-f", "null", "-"], check=False)
sil08 = r.stderr.count("silence_start")
r = run(["ffmpeg", "-nostdin", "-i", FINAL, "-vf", "blackdetect=d=0.5:pix_th=0.10", "-f", "null", "-"], check=False)
black = r.stderr.count("black_start")
sha = hashlib.sha256(open(FINAL, "rb").read()).hexdigest()
fdur = dur_of(FINAL)
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", FINAL, "-vn", "-ac", "1", "-ar", "16000", "work/final16k.wav"])
segs, _ = transcribe_wav("work/final16k.wav")
fasr = [w.word.strip() for seg in segs for w in (seg.words or [])]
sm2 = difflib.SequenceMatcher(a=[norm(x["w"]) for x in script_words],
                              b=[norm(x) for x in fasr], autojunk=False)
fmatched = sum(b.size for b in sm2.get_matching_blocks())
print(f"FINAL dur={fdur:.2f} LUFS={fin['input_i']} TP={fin['input_tp']} sil0.8={sil08} black={black} "
      f"asr_matched={fmatched}/{len(script_words)} sha={sha}", flush=True)

# chapters from new starts
CH = [(0, "A Hand Wrote on the Wall"), (3, "The Feast and the Sacred Vessels"),
      (10, "The Writing Appears"), (16, "Daniel Is Remembered"),
      (22, "Nebuchadnezzar's Warning"), (28, "Mene, Tekel, Peres"),
      (34, "Babylon Falls That Night"), (37, "Pride, Mercy, and the Scales"),
      (44, "Next: Ten Plagues Broke Egypt")]
def mmss(x): return f"{int(x//60):02d}:{int(x%60):02d}"
chapters = "\n".join(f"{mmss(new_starts[i] - LEAD if i == 0 else new_starts[i])} {name}" for i, name in CH)
chapters = "00:00 " + chapters.split(" ", 1)[1]
open(f"{OUT}/chapters.txt", "w").write(chapters + "\n")

run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", FINAL, "-vf",
     "fps=1/6,scale=480:270,tile=7x6", "-frames:v", "1", f"{OUT}/contact.jpg"])
run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", FINAL, "-vf",
     "fps=1/3,scale=320:180,tile=10x9", "-frames:v", "1", f"{OUT}/dense.jpg"])
for j, at in enumerate([2, 30, 60, 100, 140, fdur - 5]):
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{at:.1f}", "-i", FINAL,
         "-frames:v", "1", "-q:v", "3", f"{OUT}/frame{j}.jpg"])

ledger = {"voice": VOICE, "model": state["model"], "chunk_models": [MODELS_USED.get(f"work/chunk{j}.wav") for j in range(len(chunks))], "audition": audition,
          "scenes": N, "words": len(script_words), "gaps_s": gaps, "lead": LEAD, "tail": TAIL,
          "sentence_dur_s": [round(x, 2) for x in sent_dur],
          "scene_retime_factors": factors, "caption_sizes": cap_sizes,
          "asr_matched_narration": matched, "asr_matched_final": fmatched,
          "duration_s": round(fdur, 2), "lufs": float(fin["input_i"]), "true_peak": float(fin["input_tp"]),
          "silence_gt_0.8s": sil08, "black_segments": black, "sha256": sha,
          "size_bytes": os.path.getsize(FINAL), "chapters": chapters,
          "credit": "AnimatedWonder Kids", "base": "wis-babylon-final-v3.mp4 run 50993189609"}
json.dump(ledger, open(f"{OUT}/ledger.json", "w"), indent=1)
open(f"{OUT}/STATUS-REVOICE.md", "w").write(
    f"# Babylon revoice v4 — voice {VOICE} ({state['model']})\n"
    f"Final wis-babylon-final-v4-revoice.mp4 {fdur:.2f}s {os.path.getsize(FINAL)}B "
    f"{fin['input_i']} LUFS TP {fin['input_tp']} sha256 {sha}\n"
    f"Audition {json.dumps(audition)} picked {VOICE}. Gaps 0.45/0.55/0.60, no SFX. "
    f"ASR matched {fmatched}/{len(script_words)} words final. Captions ASR word-populate "
    f"1-line bottom size60-fit, never ahead (+0.02s). Visuals v3 retimed per scene "
    f"(factors {min(factors)}-{max(factors)}), credit AnimatedWonder Kids on screen + description.\n"
    f"Chapters:\n{chapters}\n")
print("DONE", json.dumps({k: ledger[k] for k in
      ["voice", "model", "duration_s", "lufs", "true_peak", "sha256"]}), flush=True)
