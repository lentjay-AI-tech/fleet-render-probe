#!/usr/bin/env python3
"""Babylon Gacrux revoice: true Google Gemini TTS voice Gacrux (named Scripture
voice), humanized pacing/breathing, no SFX, ASR word-populate captions never
ahead, v3 visuals/footage retimed per scene, -14 LUFS TP<=-1, thumbnail 93 kept.
Owner: NO generic voice ever (old track was google-translate-tts mapped Gacrux)."""
import base64, difflib, hashlib, json, math, os, re, struct, subprocess, sys, time
import urllib.request, urllib.error, wave
from concurrent.futures import ThreadPoolExecutor

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SB = json.load(open("wis-v3/wis-babylon/storyboard.json"))
SCENES = SB["scenes"]; N = len(SCENES)
V3 = "wis-babylon-final-v3.mp4"
OUT = "out"; os.makedirs(OUT, exist_ok=True); os.makedirs("work", exist_ok=True)
VOICE = "Gacrux"
MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview",
          "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-lite-tts"]
KEYS = []
for i in range(1, 9):
    v = os.environ.get(f"GEMINI_KEY_{i}", "").strip()
    if v and v not in KEYS: KEYS.append(v)
for name in ("GEMINI_API_KEY",):
    v = os.environ.get(name, "").strip()
    if v and v not in KEYS: KEYS.append(v)
for line in os.environ.get("GEMINI_KEYS_ENV", "").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        vv = line.split("=", 1)[1].strip().strip('"').strip("'")
        if vv and vv not in KEYS: KEYS.append(vv)
print("KEYS available", len(KEYS), "voice", VOICE, flush=True)
assert KEYS, "no Gemini keys in env"
MODELS_USED = {}

def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode:
        print("FAIL", cmd[:6], r.stderr[-1500:], flush=True); sys.exit(1)
    return r

def dur_of(path):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration",
                      "-of","csv=p=0",path]).stdout.strip())

def tts(text, out, slot):
    last = ""
    for rnd in range(8):
        for mi, model in enumerate(MODELS):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            body = {"contents":[{"parts":[{"text":text}]}],
                    "generationConfig":{"responseModalities":["AUDIO"],
                      "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":VOICE}}}}}
            for k in range(len(KEYS)):
                key = KEYS[(slot + k + mi) % len(KEYS)]
                req = urllib.request.Request(url, data=json.dumps(body).encode(),
                    headers={"Content-Type":"application/json","x-goog-api-key":key})
                try:
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        data = json.load(resp)
                    pcm = base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
                    if len(pcm) < 4000: raise ValueError("pcm too short")
                    w = wave.open(out,"wb"); w.setnchannels(1); w.setsampwidth(2)
                    w.setframerate(24000); w.writeframes(pcm); w.close()
                    MODELS_USED[out] = model
                    print("TTS OK", out, VOICE, model, flush=True); return
                except urllib.error.HTTPError as e:
                    last = f"HTTP {e.code} {model}"
                    if e.code in (400,404): break
                    time.sleep(10)
                except Exception as e:
                    last = f"{type(e).__name__} {model}"; time.sleep(10)
        print("TTS backoff", out, rnd, last, flush=True); time.sleep(25)
    print("TTS FAILED", out, last, flush=True); raise SystemExit(2)

# 3-sentence chunks: prosody resets, consistent single voice, plain narration only
CH = 3
chunks = [SCENES[i:i+CH] for i in range(0, N, CH)]
tasks = [(" ".join(s["narration"] for s in c), f"work/chunk{j}.wav", j)
         for j, c in enumerate(chunks)]
with ThreadPoolExecutor(max_workers=min(9, len(KEYS))) as ex:
    list(ex.map(lambda a: tts(*a), tasks))

from faster_whisper import WhisperModel
for _try in range(6):
    try:
        _asr = WhisperModel("base", device="cpu", compute_type="int8"); break
    except Exception as e:
        print("whisper load retry", _try, type(e).__name__, flush=True); time.sleep(20)
else: raise SystemExit(3)
def transcribe(path):
    import numpy as np
    w = wave.open(path,"rb"); sr = w.getframerate(); n = w.getnframes()
    raw = w.readframes(n); w.close()
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)/32768.0
    if sr != 16000:
        idx = np.linspace(0, len(a)-1, int(len(a)*16000/sr))
        a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
    segs,_ = _asr.transcribe(a, language="en", word_timestamps=True,
                             vad_filter=False, beam_size=5)
    return [{"w":w.word.strip(),"start":w.start,"end":w.end}
            for seg in segs for w in (seg.words or [])]

def norm(w): return re.sub(r"[^a-z0-9']","",w.lower())
def align(sw, aw, lo, hi):
    """Map script words to ASR times; interpolate unmatched inside [lo,hi]."""
    sm = difflib.SequenceMatcher(a=[norm(x) for x in sw],
                                 b=[norm(x["w"]) for x in aw], autojunk=False)
    st=[None]*len(sw); en=[None]*len(sw); matched=0
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag in ("equal","replace") and i2-i1==j2-j1:
            for k in range(i2-i1):
                st[i1+k]=aw[j1+k]["start"]; en[i1+k]=aw[j1+k]["end"]
                if tag=="equal": matched+=1
    known=[(k,st[k]) for k in range(len(sw)) if st[k] is not None]
    for k in range(len(sw)):
        if st[k] is None:
            prev=[x for x in known if x[0]<k]; nxt=[x for x in known if x[0]>k]
            a=prev[-1][1] if prev else lo; b=nxt[0][1] if nxt else hi
            ak=prev[-1][0] if prev else -1; bk=nxt[0][0] if nxt else len(sw)
            st[k]=a+(b-a)*(k-ak)/max(1,bk-ak)
        if en[k] is None: en[k]=st[k]+0.25
    return st,en,matched

# split chunks into sentence wavs at ASR word boundaries
for j,c in enumerate(chunks):
    aw = transcribe(f"work/chunk{j}.wav")
    sw = [w for s in c for w in s["narration"].split()]
    cdur = dur_of(f"work/chunk{j}.wav")
    st,en,_ = align(sw, aw, 0.0, cdur)
    cuts=[0.0]; idx=0
    for s in c[:-1]:
        idx += len(s["narration"].split())
        cuts.append((en[idx-1]+st[idx])/2)
    cuts.append(cdur)
    for m in range(len(c)):
        run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{cuts[m]:.3f}",
             "-to",f"{cuts[m+1]:.3f}","-i",f"work/chunk{j}.wav",
             "-c:a","pcm_s16le",f"work/s{j*CH+m:02d}.wav"])
    print(f"CHUNK {j} asr={len(aw)} script={len(sw)}", flush=True)

def trim_wav(path, thresh=0.012, pad=0.04):
    w=wave.open(path,"rb"); n=w.getnframes(); sr=w.getframerate()
    raw=w.readframes(n); w.close()
    s=struct.unpack(f"<{len(raw)//2}h",raw)
    peak=max(1,max(abs(x) for x in s)); thr=peak*thresh
    a=next((i for i,x in enumerate(s) if abs(x)>thr),0)
    b=next((i for i in range(len(s)-1,-1,-1) if abs(s[i])>thr),len(s)-1)
    a=max(0,a-int(pad*sr)); b=min(len(s),b+int(pad*sr))
    w=wave.open(path,"wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(struct.pack(f"<{b-a}h",*s[a:b])); w.close()
    return (b-a)/sr

sent_dur=[trim_wav(f"work/s{i:02d}.wav") for i in range(N)]
for i,s in enumerate(SCENES):
    print(f"SENT {i:02d} {sent_dur[i]:.2f}s {len(s['narration'].split())}w", flush=True)

# humanized breathing: varied gaps, longer on hook/reveal/list beats
LONG={2,6,27,30,34,36,43}; LIST={28,29}
PATTERN=[0.42,0.50,0.38,0.55,0.45,0.40,0.52,0.44]
gaps=[]
for i in range(N-1):
    gaps.append(0.68 if i in LONG else 0.58 if i in LIST else PATTERN[i%len(PATTERN)])
LEAD,TAIL=0.25,0.90
new_starts=[]; t=LEAD
for i in range(N):
    new_starts.append(t); t+=sent_dur[i]+(gaps[i] if i<N-1 else TAIL)
TOTAL=t
words_total=sum(len(s["narration"].split()) for s in SCENES)
speech=sum(sent_dur)
print(f"TOTAL {TOTAL:.2f}s speech {speech:.2f}s wpm {words_total/speech*60:.0f}", flush=True)

def silence(path,secs):
    run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i",
         "anullsrc=r=24000:cl=mono","-t",f"{secs:.3f}","-c:a","pcm_s16le",path])
silence("work/lead.wav",LEAD); silence("work/tail.wav",TAIL)
for g in sorted(set(gaps)): silence(f"work/gap{int(round(g*100))}.wav",g)
with open("work/narr.txt","w") as f:
    f.write(f"file '{os.path.abspath('work/lead.wav')}'\n")
    for i in range(N):
        f.write(f"file '{os.path.abspath(f'work/s{i:02d}.wav')}'\n")
        f.write(f"file '{os.path.abspath('work/tail.wav' if i==N-1 else f'work/gap{int(round(gaps[i]*100))}.wav')}'\n")
run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0",
     "-i","work/narr.txt","-c:a","pcm_s16le","work/narration.wav"])

# ASR word timing on assembled narration -> captions never ahead (+0.04 lag)
asr=transcribe("work/narration.wav")
script_words=[{"scene":i,"w":w} for i,s in enumerate(SCENES) for w in s["narration"].split()]
starts,ends,matched=align([x["w"] for x in script_words],asr,0.0,TOTAL)
print(f"ASR words={len(asr)} script={len(script_words)} matched={matched}",flush=True)
json.dump({"asr":asr,"script_starts":starts,"matched":matched,
           "script_words":len(script_words)},open(f"{OUT}/asr-words.json","w"),indent=1)
def ts(x):
    h,m,s=int(x//3600),int(x%3600//60),x%60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".",",")
idx=0; srt=[]
for i,s in enumerate(SCENES):
    nw=len(s["narration"].split()); a,b=starts[idx],ends[idx+nw-1]; idx+=nw
    srt.append(f"{i+1}\n{ts(a)} --> {ts(b)}\n{s['narration']}\n")
open(f"{OUT}/captions.srt","w").write("\n".join(srt))

# retime v3 visuals per scene, cover old caption pill, redraw word-populate
old_starts=[]; t=0.0
for s in SCENES: old_starts.append(t); t+=s["duration"]
def esc(x): return x.replace("\\","\\\\").replace(":","\\:").replace("'","’").replace("%","\\%").replace(",","\\,")
factors=[]; cap_sizes=[]; parts=[]; idx=0
for i,s in enumerate(SCENES):
    old_d=s["duration"]
    new_d=(LEAD if i==0 else 0)+sent_dur[i]+(gaps[i] if i<N-1 else TAIL)
    factor=new_d/old_d; factors.append(round(factor,3))
    words=s["narration"].split(); ws=starts[idx:idx+len(words)]; idx+=len(words)
    sz=60
    while sz>34 and len(s["narration"])*0.56*sz>1760: sz-=2
    cap_sizes.append(sz)
    base=new_starts[i]-(LEAD if i==0 else 0)
    draws=["drawbox=x=0:y=ih-96:w=iw:h=96:color=0x0d1526@1:t=fill"]
    for k in range(1,len(words)+1):
        a=max(0.0,ws[k-1]-base+0.04)
        b=(ws[k]-base+0.04) if k<len(words) else new_d+1
        if b<=a: b=a+0.05
        text=" ".join(words[:k])
        draws.append(f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize={sz}:fontcolor=white:"
                     f"x=(w-text_w)/2:y=h-48-text_h/2:enable='between(t\\,{a:.3f}\\,{b:.3f})'")
    vf=f"setpts={factor:.5f}*PTS,fps=24,"+",".join(draws)
    out=f"work/p{i:02d}.mp4"; parts.append(out)
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{old_starts[i]:.3f}","-t",f"{old_d:.3f}",
         "-i",V3,"-an","-vf",vf,"-frames:v",str(round(new_d*24)),
         "-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
         "-video_track_timescale","24000",out])
    print(f"SEG {i:02d} old{old_d:.2f} new{new_d:.2f} x{factor:.2f} cap{sz}",flush=True)
with open("work/all.txt","w") as f:
    f.write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0",
     "-i","work/all.txt","-c","copy","work/video.mp4"])

# mix: gentle comp + limiter, two-pass loudnorm -14 LUFS TP -1.5, no SFX/music
run(["ffmpeg","-nostdin","-v","error","-y","-i","work/narration.wav","-af",
     "acompressor=threshold=-18dB:ratio=3:attack=5:release=200:makeup=2,"
     "alimiter=limit=0.84:attack=5:release=50","-c:a","pcm_s16le","work/narration-proc.wav"])
r=run(["ffmpeg","-nostdin","-i","work/narration-proc.wav","-af",
       "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],check=False)
meas=json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
af=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
    f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
    f"offset={meas['target_offset']}:linear=true,aresample=48000")
FINAL=f"{OUT}/wis-babylon-final-v5-gacrux.mp4"
run(["ffmpeg","-nostdin","-v","error","-y","-i","work/video.mp4","-i","work/narration-proc.wav",
     "-map","0:v","-map","1:a","-c:v","copy","-af",af,"-c:a","aac","-b:a","192k",
     "-movflags","+faststart","-shortest",FINAL])

# verify final + voice prosody metrics (listen proxy: pitch/energy/pace)
r=run(["ffmpeg","-nostdin","-i",FINAL,"-af","loudnorm=print_format=json","-f","null","-"],check=False)
fin=json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
r=run(["ffmpeg","-nostdin","-i",FINAL,"-af","silencedetect=noise=-45dB:d=0.8","-f","null","-"],check=False)
sil08=r.stderr.count("silence_start")
r=run(["ffmpeg","-nostdin","-i",FINAL,"-vf","blackdetect=d=0.5:pix_th=0.10","-f","null","-"],check=False)
black=r.stderr.count("black_start")
sha=hashlib.sha256(open(FINAL,"rb").read()).hexdigest(); fdur=dur_of(FINAL)
run(["ffmpeg","-nostdin","-v","error","-y","-i",FINAL,"-vn","-ac","1","-ar","16000","work/final16k.wav"])
fasr=[x["w"] for x in transcribe("work/final16k.wav")]
sm2=difflib.SequenceMatcher(a=[norm(x["w"]) for x in script_words],
                            b=[norm(x) for x in fasr],autojunk=False)
fmatched=sum(b.size for b in sm2.get_matching_blocks())

def prosody(path):
    import numpy as np
    w=wave.open(path,"rb"); sr=w.getframerate(); n=w.getnframes()
    a=np.frombuffer(w.readframes(n),dtype=np.int16).astype(np.float64)/32768.0; w.close()
    frame=int(sr*0.04); pitches=[]; rms=[]
    for i in range(0,len(a)-frame,frame):
        seg=a[i:i+frame]; e=float(np.sqrt(np.mean(seg**2))); rms.append(e)
        if e<0.02: continue
        seg=seg-seg.mean(); corr=np.correlate(seg,seg,mode="full")[len(seg)-1:]
        lo,hi=int(sr/300),int(sr/60)
        if hi>=len(corr): continue
        lag=lo+int(np.argmax(corr[lo:hi]))
        if corr[lag]>0.35*corr[0]: pitches.append(sr/lag)
    p=np.array(pitches); r=np.array([x for x in rms if x>0.005])
    db=20*np.log10(np.maximum(r,1e-6))
    return {"pitch_median_hz":round(float(np.median(p)),1) if len(p) else None,
            "pitch_iqr_hz":round(float(np.percentile(p,75)-np.percentile(p,25)),1) if len(p) else None,
            "pitch_frames":int(len(p)),
            "rms_db_p10":round(float(np.percentile(db,10)),1),
            "rms_db_p90":round(float(np.percentile(db,90)),1),
            "peak_dbfs":round(float(20*math.log10(max(1e-6,np.max(np.abs(a))))),2)}
pros=prosody("work/narration.wav")
print(f"FINAL dur={fdur:.2f} LUFS={fin['input_i']} TP={fin['input_tp']} sil0.8={sil08} "
      f"black={black} asr={fmatched}/{len(script_words)} prosody={pros} sha={sha}",flush=True)

CHAP=[(0,"A Hand Wrote on the Wall"),(3,"The Feast and the Sacred Vessels"),
      (10,"The Writing Appears"),(16,"Daniel Is Remembered"),
      (22,"Nebuchadnezzar's Warning"),(28,"Mene, Tekel, Peres"),
      (34,"Babylon Falls That Night"),(37,"Pride, Mercy, and the Scales"),
      (44,"Next: Ten Plagues Broke Egypt")]
def mmss(x): return f"{int(x//60):02d}:{int(x%60):02d}"
chapters="\n".join(f"{mmss(0 if i==0 else new_starts[i])} {name}" for i,name in CHAP)
open(f"{OUT}/chapters.txt","w").write(chapters+"\n")
run(["ffmpeg","-nostdin","-v","error","-y","-i",FINAL,"-vf",
     "fps=1/6,scale=480:270,tile=7x6","-frames:v","1",f"{OUT}/contact.jpg"])
run(["ffmpeg","-nostdin","-v","error","-y","-i",FINAL,"-vf",
     "fps=1/3,scale=320:180,tile=10x9","-frames:v","1",f"{OUT}/dense.jpg"])
for j,at in enumerate([2,30,60,100,140,fdur-5]):
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{at:.1f}","-i",FINAL,
         "-frames:v","1","-q:v","3",f"{OUT}/frame{j}.jpg"])
model_str=",".join(sorted(set(MODELS_USED.values())))
ledger={"voice":VOICE,"engine":"Google Gemini TTS","model":model_str,
  "chunk_models":[MODELS_USED.get(f"work/chunk{j}.wav") for j in range(len(chunks))],
  "chunks":len(chunks),"chunk_sentences":CH,"scenes":N,"words":words_total,
  "speech_s":round(speech,2),"wpm":round(words_total/speech*60),
  "gaps_s":gaps,"lead":LEAD,"tail":TAIL,
  "sentence_dur_s":[round(x,2) for x in sent_dur],
  "scene_retime_factors":factors,"caption_sizes":cap_sizes,
  "caption_lag_s":0.04,"asr_matched_narration":matched,
  "asr_matched_final":fmatched,"prosody":pros,
  "duration_s":round(fdur,2),"lufs":float(fin["input_i"]),
  "true_peak":float(fin["input_tp"]),"silence_gt_0.8s":sil08,
  "black_segments":black,"sha256":sha,"size_bytes":os.path.getsize(FINAL),
  "chapters":chapters,"credit":"AnimatedWonder Kids","thumbnail_score":93,
  "base":"wis-babylon-final-v3.mp4 run 50993189609","sfx":"none"}
json.dump(ledger,open(f"{OUT}/ledger.json","w"),indent=1)
open(f"{OUT}/STATUS-REVOICE.md","w").write(
 f"# Babylon revoice v5 Gacrux — {VOICE} Google Gemini TTS ({model_str})\n"
 f"Final wis-babylon-final-v5-gacrux.mp4 {fdur:.2f}s {os.path.getsize(FINAL)}B "
 f"{fin['input_i']} LUFS TP {fin['input_tp']} sha256 {sha}\n"
 f"3-sentence chunks x{len(chunks)}, varied breathing gaps 0.38-0.68s, no SFX/music. "
 f"WPM {ledger['wpm']}, prosody {json.dumps(pros)}. ASR final {fmatched}/{len(script_words)} words. "
 f"Captions ASR word-populate 1-line bottom size60-fit, +0.04s lag never ahead. "
 f"Visuals/footage v3 retimed per scene x{min(factors)}-{max(factors)}, credit "
 f"AnimatedWonder Kids on screen + description. Thumbnail 93 kept.\nChapters:\n{chapters}\n")
print("DONE",json.dumps({k:ledger[k] for k in
  ["voice","model","duration_s","lufs","true_peak","sha256","wpm"]}),flush=True)
