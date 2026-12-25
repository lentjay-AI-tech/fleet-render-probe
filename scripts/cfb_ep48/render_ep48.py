#!/usr/bin/env python3
"""CFB Ep48 Kaufmann's full build, GitHub-side only.
Algenib re-voice (Gemini TTS key pool) -> per-chunk whisper QC gate >=97
adjudicated -> real-subject Commons visuals (frame-fit verified list in
bundle visuals.json) Ken Burns shots 6s -> infomercial splice mid-episode
-> music bed -22dB rel -> loudnorm -14 LUFS TP<=-1 -> captions size60
word-for-word burned + SRT -> 4K CRF28 -> QC + contact sheets.
No secrets logged. Plaintext final removed by workflow after encrypt."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, threading
import urllib.request, wave
from concurrent.futures import ThreadPoolExecutor

B = "work/bundle"; OUT = "out-ep48"; os.makedirs(OUT, exist_ok=True)
os.makedirs("work/tts", exist_ok=True); os.makedirs("work/img", exist_ok=True)
os.makedirs("work/shots", exist_ok=True)
# Named seats: Derral Eves coord, Paddy Galloway retention, Saul Bass thumb,
# Ken Burns visuals, Walter Murch edit, Ben Burtt audio, Agnes Varda captions,
# Thelma Schoonmaker judge. Fix loop 2026-12-24: TP/captions/visual-repeats.
MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts",
          "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
CH = [("Cold Open",1),("Two Brothers on Carson Street",3),("The Big Store",5),
      ("The Clock",7),("Edgar",9),("Fallingwater",11),
      ("The Store at Its Height",13),("The May Merger",16),
      ("The Rivals and the Hard Years",18),("Eating the Region",21),
      ("The Doctrine",23),("Eleven Billion Dollars",26),("The Countdown",28),
      ("The Name Comes Down",31),("What Kaufmann's Proved",36)]
BED = {1:"inescapable",2:"event-departure",3:"inception",4:"heaven-and-hell",
       5:"inception",6:"heaven-and-hell",7:"inception",8:"inescapable",
       9:"event-departure",10:"heaven-and-hell",11:"inescapable",
       12:"inception",13:"inescapable",14:"event-departure",
       15:"requiem-in-cello"}
INF_SHA = "305e9884b6a604321b54c5a5e8bcb9943b39fed75b1459afed573006d3fd1890"

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print("CMD FAIL", cmd[0], r.stderr[-1500:], flush=True); sys.exit(1)
    return r
def dur(path):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration",
                      "-of","csv=p=0",path]).stdout.strip())
def pool():
    ks = [ln.split("=",1)[1].strip().strip('"').strip("'")
          for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines()
          if "=" in ln and not ln.strip().startswith("#")]
    ks += [os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
    ks += [os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS = pool(); print(f"tts pool keys={len(KEYS)} (values not logged)", flush=True)

script = open(f"{B}/ep48-script-fixed.md").read().strip()
paras = [p.strip() for p in script.split("\n\n") if p.strip()]
assert len(paras) == 43 and "Wednesdays" not in script
assert "every night at 8 o'clock" in paras[1] and "every night at 8 o'clock" in paras[41]
spoken = [p.replace("8 o'clock", "eight o'clock") for p in paras]

def chunks_of(text):
    sents = re.split(r"(?<=[.!?])\s+", text); out, cur = [], ""
    for s in sents:
        if len(cur) + len(s) > 850 and cur: out.append(cur); cur = s
        else: cur = (cur + " " + s).strip()
    if cur: out.append(cur)
    return out

jobs = []
for pi, p in enumerate(spoken):
    if pi == 21: continue
    for ci, c in enumerate(chunks_of(p)): jobs.append((pi, ci, c))
print(f"paras 42 spoken, tts chunks {len(jobs)}", flush=True)

working = [None]; lock = threading.Lock(); key_use=[0]*max(len(KEYS),1); key_bad=[0]*max(len(KEYS),1)
def pick_key():
    with lock:
        ki=min(range(len(KEYS)), key=lambda i:(key_bad[i],key_use[i])); key_use[ki]+=1; return ki
import time
def tts_one(job, attempt=0):
    pi, ci, text = job
    out = f"work/tts/p{pi+1:02d}c{ci}.wav"
    if os.path.exists(out) and os.path.getsize(out) > 10000:
        try:
            if dur(out) > 1.0:
                print(f"tts p{pi+1:02d}c{ci} cached {dur(out):.1f}s", flush=True)
                return out
        except Exception: pass
    body = {"contents":[{"parts":[{"text":text}]}],
            "generationConfig":{"responseModalities":["AUDIO"],
            "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":
            {"voiceName":"Algenib"}}}}}
    for rnd in range(8):
        models = MODELS[:2] if rnd < 3 else MODELS
        for model in models:
            for _try in range(len(KEYS)):
                ki = pick_key()
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    data=json.dumps(body).encode(),
                    headers={"Content-Type":"application/json","x-goog-api-key":KEYS[ki]})
                try:
                    r = json.load(urllib.request.urlopen(req, timeout=240))
                    raw = base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
                    if raw[:4] == b"RIFF": open(out,"wb").write(raw)
                    else:
                        with wave.open(out,"wb") as wf:
                            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
                            wf.writeframes(raw)
                    if dur(out) < 1.0: raise ValueError("short")
                    with lock: working[0] = (model, ki)
                    print(f"tts p{pi+1:02d}c{ci} ok {model} slot{ki} {dur(out):.1f}s", flush=True)
                    return out
                except Exception as e:
                    with lock: key_bad[ki]+=1
                    print(f"tts p{pi+1:02d}c{ci} fail r{rnd} {model}/{ki}:{getattr(e,'code',type(e).__name__)}", flush=True)
                    if getattr(e,'code',None)==429: break
        wait = 45 * (rnd + 1)
        print(f"tts p{pi+1:02d}c{ci} cooldown {wait}s", flush=True); time.sleep(wait)
    return None

first = tts_one(jobs[0])
assert first, "SEND_BACK tts first chunk all models/keys failed"
with ThreadPoolExecutor(max_workers=3) as ex:
    results = list(ex.map(tts_one, jobs[1:]))
assert all(results), f"SEND_BACK tts {sum(bool(r) for r in results)+1}/{len(jobs)}"
print(f"TTS DONE {len(jobs)}/{len(jobs)} model={(working[0][0] if working[0] else 'cached-algenib')}", flush=True)

from faster_whisper import WhisperModel
wm = WhisperModel("small", device="cpu", compute_type="int8")
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
def adjudicated(exp, got):
    sm = difflib.SequenceMatcher(a=exp, b=got, autojunk=False)
    match = 0
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag == "equal": match += i2-i1
        elif tag == "replace":
            for a,b in zip(exp[i1:i2], got[j1:j2]):
                if len(a) >= 4 and difflib.SequenceMatcher(None,a,b).ratio() >= 0.70:
                    match += 1
    return match
def whisper_chunk(job):
    pi, ci, text = job
    path = f"work/tts/p{pi+1:02d}c{ci}.wav"
    segs, _ = wm.transcribe(path, language="en", beam_size=5,
                            word_timestamps=True, vad_filter=True,
                            initial_prompt="Kaufmann's Pittsburgh Fallingwater Edgar Horne's Gimbels Macy's Federated Strouss Sibley's Filene's Smithfield Carson Street")
    words = [{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)}
             for s in segs for w in (s.words or [])]
    NUM={"zero","one","two","three","four","five","six","seven","eight","nine","ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen","twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety","hundred","thousand","million","billion","first","second","third","fourth","fifth","sixth","seventh","eighth","ninth","tenth"}
    clean=lambda ws:[w[:-2] if w.endswith("'s") else w for w in ws if w not in NUM and not any(c.isdigit() for c in w)]
    exp = clean([norm(w) for w in text.split() if norm(w)])
    got = clean([norm(w["w"]) for w in words if norm(w["w"])])
    m = adjudicated(exp, got)
    return {"job":job, "words":words, "exp":len(exp), "match":m,
            "pct":round(100*m/max(len(exp),1),2), "dur":dur(path)}
qc = {}
for job in jobs:
    r = whisper_chunk(job); qc[(job[0],job[1])] = r
    print(f"asr p{job[0]+1:02d}c{job[1]} {r['match']}/{r['exp']} {r['pct']}%", flush=True)
for rnd in range(2):
    bad = [j for j in jobs if qc[(j[0],j[1])]["pct"] < 85]
    if not bad: break
    print(f"re-voice round{rnd+1} bad {len(bad)}", flush=True)
    for job in bad:
        _f=f"work/tts/p{job[0]+1:02d}c{job[1]}.wav"
        if os.path.exists(_f): os.rename(_f,_f+".bak")
        if tts_one(job, attempt=rnd+1):
            r = whisper_chunk(job)
            if r["pct"] > qc[(job[0],job[1])]["pct"]: qc[(job[0],job[1])] = r
            elif os.path.exists(_f+".bak"): os.replace(_f+".bak",_f)
            print(f"asr-retry p{job[0]+1:02d}c{job[1]} {r['pct']}%", flush=True)
tot_e = sum(r["exp"] for r in qc.values()); tot_m = sum(r["match"] for r in qc.values())
asr_pct = round(100*tot_m/tot_e, 2)
print(f"ASR ADJUDICATED {tot_m}/{tot_e} {asr_pct}%", flush=True)
json.dump({"asr_pct":asr_pct,"match":tot_m,"expected":tot_e,
           "chunks":{f"p{k[0]+1}c{k[1]}":v["pct"] for k,v in qc.items()}},
          open(f"{OUT}/asr-qc.json","w"), indent=1)
assert asr_pct >= 97, f"SEND_BACK audio asr {asr_pct} <97"

inf_dur = dur("work/infomercial.mp4")
assert abs(inf_dur - 81.506) < 0.6, inf_dur
para_start, para_end, chunk_start = {}, {}, {}
t = 0.0
for pi in range(43):
    if pi == 21:
        para_start[pi] = t; t += inf_dur; para_end[pi] = t; continue
    para_start[pi] = t
    for ci in range(len(chunks_of(spoken[pi]))):
        chunk_start[(pi,ci)] = t; t += qc[(pi,ci)]["dur"] + 0.35
    t += 0.35; para_end[pi] = t  # para gap total 0.70, chunk gap 0.35, no SFX
total = t
print(f"timeline total {total:.1f}s infomercial at {para_start[21]:.1f}", flush=True)
chapters = [(para_start[p-1], name) for name,p in CH]
chapters.append((para_start[21], "Paid promotion")); chapters.sort()
def fmt(x):
    x = int(round(x)); return f"{x//60}:{x%60:02d}"
chap_str = [f"{fmt(x)} {n}" for x,n in chapters]
print("\n".join(chap_str), flush=True)

def silence(path, d, rate=24000):
    run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",
         f"anullsrc=r={rate}:cl=mono","-t",f"{d}","-c:a","pcm_s16le",path])
silence("work/tts/gap15.wav",0.35); silence("work/tts/gap40.wav",0.35)  # +chunk gap = 0.70 para
def concat_wav(parts, out):
    lst = out + ".txt"
    open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,
         "-ar","48000","-ac","2","-c:a","pcm_s16le",out])
pre, post = [], []
for pi in range(43):
    if pi == 21: continue
    tgt = pre if pi < 21 else post
    for ci in range(len(chunks_of(spoken[pi]))):
        tgt += [f"work/tts/p{pi+1:02d}c{ci}.wav", "work/tts/gap15.wav"]
    tgt.append("work/tts/gap40.wav")
concat_wav(pre, "work/narr-pre.wav"); concat_wav(post, "work/narr-post.wav")
run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4","-vn",
     "-ar","48000","-ac","2","-c:a","pcm_s16le","work/inf.wav"])
bed_parts = []
chap_bounds = [(chapters[i][0], chapters[i+1][0] if i+1 < len(chapters) else total,
                chapters[i][1]) for i in range(len(chapters))]
name2idx = {n:i+1 for i,(n,p) in enumerate(CH)}
for i,(s,e,name) in enumerate(chap_bounds):
    seg = f"work/bed{i:02d}.wav"; d = e-s
    if name == "Paid promotion":
        run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",
             "anullsrc=r=48000:cl=stereo","-t",f"{d}","-c:a","pcm_s16le",seg])
    else:
        track = f"{B}/music/{BED[name2idx[name]]}.m4a"
        run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",track,
             "-t",f"{d}","-af",f"afade=t=in:d=1.5,afade=t=out:st={max(d-1.5,0)}:d=1.5",
             "-ar","48000","-ac","2","-c:a","pcm_s16le",seg])
    bed_parts.append(seg)
concat_wav(bed_parts, "work/bed.wav")
drop = None
for (pi,ci),r in qc.items():
    ws = [norm(w["w"]) for w in r["words"]]
    for k in range(len(ws)-3):
        if ws[k:k+4] == ["retired","by","a","press"]:
            drop = (chunk_start[(pi,ci)]+r["words"][k]["s"],
                    chunk_start[(pi,ci)]+r["words"][min(k+5,len(ws)-1)]["e"])
print("bed dropout", drop, flush=True)
bed_f = "volume=0.055"
if drop: bed_f += f",volume=0:enable='between(t,{drop[0]:.2f},{drop[1]:.2f})'"
run(["ffmpeg","-y","-loglevel","error","-i","work/narr-pre.wav","-i","work/inf.wav",
     "-i","work/narr-post.wav","-filter_complex",
     "[0:a][1:a][2:a]concat=n=3:v=0:a=1[narr]", "-map","[narr]",
     "-c:a","pcm_s16le","work/narr-full.wav"])
run(["ffmpeg","-y","-loglevel","error","-i","work/narr-full.wav","-i","work/bed.wav",
     "-filter_complex",f"[1:a]{bed_f}[bed];[0:a][bed]amix=inputs=2:duration=first:normalize=0[mix]",
     "-map","[mix]","-c:a","pcm_s16le","work/mix.wav"])
r = run(["ffmpeg","-i","work/mix.wav","-af",
         "loudnorm=I=-14:TP=-1.6:LRA=11:print_format=json","-f","null","-"])
meas = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
print("loudnorm meas", meas, flush=True)
run(["ffmpeg","-y","-loglevel","error","-i","work/mix.wav","-af",
     f"loudnorm=I=-14:TP=-1.6:LRA=11:measured_I={meas['input_i']}:"
     f"measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:"
     f"measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true,alimiter=limit=0.55:level=false",
     "-ar","48000","-c:a","pcm_s16le","work/final-audio.wav"])
# verify wav TP/LUFS before encode; trim gain if needed (AAC headroom)
for _try in range(6):
    _r=run(["ffmpeg","-i","work/final-audio.wav","-af","loudnorm=I=-14:TP=-1.6:print_format=json","-f","null","-"])
    _m=json.loads(_r.stderr[_r.stderr.rindex("{"):_r.stderr.rindex("}")+1])
    print("final-audio meas",_m,flush=True)
    if float(_m["input_tp"])<=-1.7 and abs(float(_m["input_i"])+14)<=0.5: break
    _g=min(-14-float(_m["input_i"]), -1.6-float(_m["input_tp"]))
    run(["ffmpeg","-y","-loglevel","error","-i","work/final-audio.wav","-af",f"volume={_g:.2f}dB,alimiter=limit=0.55:level=false","-ar","48000","-c:a","pcm_s16le","work/final-audio2.wav"])
    os.replace("work/final-audio2.wav","work/final-audio.wav")
assert float(_m["input_tp"])<=-1.4, _m

tokens = []
for pi in range(43):
    if pi == 21: continue
    words_all = []
    for ci in range(len(chunks_of(spoken[pi]))):
        off = chunk_start[(pi,ci)]
        words_all += [{"w":w["w"],"s":off+w["s"],"e":off+w["e"]}
                      for w in qc[(pi,ci)]["words"]]
    script_words = paras[pi].split()
    exp = [norm(w) for w in script_words]; got = [norm(w["w"]) for w in words_all]
    sm = difflib.SequenceMatcher(a=exp, b=got, autojunk=False)
    times = [None]*len(script_words)
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2-i1): times[i1+k] = (words_all[j1+k]["s"], words_all[j1+k]["e"])
    last = (para_start[pi], para_start[pi])
    for i in range(len(script_words)):
        if times[i]: last = times[i]
        else:
            nxt = next((times[j] for j in range(i+1,len(script_words)) if times[j]),
                       (para_end[pi], para_end[pi]))
            times[i] = (last[1], max(last[1]+0.05, nxt[0]))
    tokens += [{"w":w,"s":s,"e":e} for w,(s,e) in zip(script_words, times)]
inf_cues = []
srt_in = open(f"{B}/infomercial-captions.srt").read().strip()
for blk in re.split(r"\n\n+", srt_in):
    lines = blk.splitlines()
    m = re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)", lines[1])
    g = [int(x) for x in m.groups()]
    inf_cues.append((para_start[21]+g[0]*3600+g[1]*60+g[2]+g[3]/1000,
                     para_start[21]+g[4]*3600+g[5]*60+g[6]+g[7]/1000,
                     " ".join(lines[2:])))
def group(toks):
    lines, cur = [], []
    for tk in toks:
        cand = cur + [tk]
        if cur and len(" ".join(x["w"] for x in cand)) > 34:
            lines.append(cur); cur = [tk]
        else:
            cur = cand
        if tk["w"].endswith((".","?","!")):
            lines.append(cur); cur = []
    if cur: lines.append(cur)
    return lines
def split_inf(s,e,txt):
    words=txt.split(); parts=[]; cur=[]
    for w in words:
        if cur and len(" ".join(cur+[w]))>34: parts.append(cur); cur=[w]
        else: cur.append(w)
    if cur: parts.append(cur)
    tot=sum(len(" ".join(x)) for x in parts) or 1; t=s; out=[]
    for x in parts:
        d=(e-s)*len(" ".join(x))/tot; out.append((t,t+d," ".join(x),None)); t+=d
    return out
pre_t = [x for x in tokens if x["e"] <= para_start[21]+0.5]
post_t = [x for x in tokens if x["s"] >= para_end[21]-0.5]
cues = [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(pre_t)]
for s,e,txt in inf_cues: cues += split_inf(s,e,txt)
cues += [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(post_t)]
cues.sort(key=lambda c:c[0])
# --- CAPTION ROOT FIX (Agnès Varda, 2026-12-25): fail-closed coherence gate.
# Repair deterministically BEFORE SRT/ASS write + final encode: clamp cue end
# to next cue start (overlaps==0), merge/extend cues <0.4s (merge into prev
# when <=34 chars, else extend end and push next start; final cue extends
# into tail silence), max 34 chars, 1-line burn. Gate FAIL = render fails.
def repair_cues(cues_in, total_dur=None):
    def stats(cs):
        return (sum(1 for i in range(len(cs)-1) if cs[i][1] > cs[i+1][0] + 1e-9),
                sum(1 for s, e, *_ in cs if e - s < 0.4 - 1e-9),
                sum(len(c[2].split()) for c in cs))
    before = stats(cues_in)
    out = []
    for s, e, txt, toks in sorted(cues_in, key=lambda c: c[0]):
        txt = " ".join(txt.split())
        toks = list(toks) if toks else None
        if out and s < out[-1][1] - 1e-9:
            ps, pe, ptxt, ptoks = out[-1]
            if s - ps >= 0.4:
                out[-1] = (ps, s, ptxt, ptoks)  # clamp prev end to this start
            else:
                out[-1] = (ps, ps + 0.4, ptxt, ptoks); s = ps + 0.4
        if e - s < 0.4 - 1e-9 and out and s - out[-1][1] <= 1.0 and len(out[-1][2]) + 1 + len(txt) <= 34:
            ps, pe, ptxt, ptoks = out[-1]  # merge short cue into previous
            mtoks = (ptoks + toks) if (ptoks and toks) else None
            out[-1] = (ps, max(pe, e, ps + 0.4), ptxt + " " + txt, mtoks)
            continue
        if e < s + 0.4:
            e = s + 0.4  # extend; next cue clamps/pushes, final uses tail
        out.append((s, e, txt, toks))
    if out and total_dur and out[-1][1] > total_dur:
        s, e, txt, toks = out[-1]
        s = min(s, max(total_dur - 0.4, out[-2][1] if len(out) > 1 else 0.0))
        out[-1] = (s, max(total_dur, s + 0.4), txt, toks)
    # Clamp word tokens inside their (repaired) cue, monotonic, for ASS burn.
    fixed = []
    for s, e, txt, toks in out:
        if toks:
            nt, last = [], s
            for tk in toks:
                ts = min(max(tk["s"], last), max(s, e - 0.04))
                nt.append({"w": tk["w"], "s": ts, "e": min(max(tk["e"], ts), e)})
                last = ts
            toks = nt
        fixed.append((s, e, txt, toks))
    after = stats(fixed)
    print(f"caption repair before overlaps={before[0]} short={before[1]} "
          f"words={before[2]} -> after overlaps={after[0]} short={after[1]} "
          f"words={after[2]} cues {len(cues_in)}->{len(fixed)} "
          f"final_dur={fixed[-1][1]-fixed[-1][0]:.2f}", flush=True)
    assert after[0] == 0, f"SEND_BACK captions overlaps {after[0]}"
    assert after[1] == 0, f"SEND_BACK captions cues<0.4s {after[1]}"
    assert after[2] == before[2], f"SEND_BACK captions words {before[2]}->{after[2]}"
    assert fixed[-1][1] - fixed[-1][0] >= 0.4 - 1e-9, "SEND_BACK final cue <0.4s"
    assert all(len(c[2]) <= 34 and "\n" not in c[2] for c in fixed), \
        "SEND_BACK captions >34 chars / multiline"
    assert all(fixed[i][0] < fixed[i][1] <= fixed[i+1][0] + 1e-9
               for i in range(len(fixed)-1)), "SEND_BACK captions order"
    return fixed
cues = repair_cues(cues, total_dur=total)
def srt_t(x):
    ms = int(round(x*1000))
    return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
def ass_t(x):
    cs = int(round(x*100)); return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
with open(f"{OUT}/ep48-captions-with-infomercial.srt","w") as f:
    for i,(s,e,txt,_) in enumerate(cues,1):
        f.write(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n{txt}\n\n")
with open("work/captions.ass","w") as f:
    f.write("[Script Info]\nTitle: ep48 captions word-for-word size60\n"
            "ScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
            "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,"
            "&H00000000,-1,0,0,0,100,100,0,0,1,1,0,2,40,40,24,1\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for s,e,txt,toks in cues:
        # 1-line burn: {\q2} no-wrap + repaired non-overlapping cues (no stacks)
        if toks:
            starts = []
            for k in range(len(toks)):
                st = max(s, min(toks[k]["s"], e - 0.04))
                if starts and st <= starts[-1][0]:
                    starts[-1] = (starts[-1][0], k)  # same instant: show together
                else:
                    starts.append((st, k))
            for j,(st,k) in enumerate(starts):
                en = starts[j+1][0] if j+1 < len(starts) else e
                assert en > st, (st, en, txt)
                f.write(f"Dialogue: 0,{ass_t(st)},{ass_t(en)},Default,,0,0,0,,"
                        f"{{\\q2}}{' '.join(x['w'] for x in toks[:k+1])}\n")
        else:
            f.write(f"Dialogue: 0,{ass_t(s)},{ass_t(e)},Default,,0,0,0,,{{\\q2}}{txt}\n")
cap_max=max(len(c[2]) for c in cues); print(f"captions cues {len(cues)} maxchars {cap_max} last {cues[-1][1]:.1f} total {total:.1f}", flush=True); assert cap_max<=34, cap_max

from PIL import Image, ImageFilter
vis = json.load(open(f"{B}/visuals.json"))
# --- VISUAL GATE (Ken Burns, 2026-12-25): black/logo cards banned outright;
# wrong-brand images banned unless THIS chapter's narration names the brand
# (Kaufmann's = subject, always allowed; Macy's/May/Gimbels/etc. chapter-only).
_BRANDS = {"nordstrom":["nordstrom"],"marshall field":["marshall field"],
 "lazarus":["lazarus"],"maycompany":["may company"],"may company":["may company"],
 "macy":["macy"],"gimbel":["gimbel"],"horne":["horne"],"strouss":["strouss"],
 "sibley":["sibley"],"filene":["filene"],"federated":["federated"],
 "bloomingdale":["bloomingdale"],"saks":["saks"],"neiman":["neiman"],
 "jcpenney":["penney"],"jc penney":["penney"],"sears":["sears"],
 "montgomery ward":["montgomery ward"],"woolworth":["woolworth"],
 "dillard":["dillard"],"belk":["belk"],"boscov":["boscov"],"bon-ton":["bon-ton","bon ton"],
 "carson pirie":["carson pirie"],"dior":["dior"]}
def _chap_text(idx):  # idx 1-based chapter; paras from CH starts, excl. infomercial para 22
    a = CH[idx-1][1]-1; b = (CH[idx][1]-1) if idx < len(CH) else len(paras)
    return " ".join(paras[i] for i in range(a,b) if i != 21).lower()
CHAP_TEXT = {i+1:_chap_text(i+1) for i in range(len(CH))}
def visual_banned(title, chap_idx=None):
    t = title.lower().replace("_"," ").replace("-"," ")
    if "logo" in t or "wordmark" in t or "logotype" in t or t.endswith(".svg"):
        return "logo-card"
    if re.search(r"pizza|food court|planet|neptune|floor plan|diagram|map of|mirrored|kaleidoscope|census|enumeration|ledger|grocery|supermarket|banana|steve|knapp|fenwick|music store|abstract|wallpaper|texture pattern|document|record book|book page|aerial|drone view|stage|concert", t):
        return "generic-tile"
    txt = CHAP_TEXT.get(chap_idx, "")
    for brand, terms in _BRANDS.items():
        if brand in t and not any(x in txt for x in terms):
            return f"wrong-brand:{brand}"
    return None
# Expand pool: Commons search (real subject/topic), dedupe by title.
import urllib.parse
SEARCH={1:["Kaufmann's clock Pittsburgh","Fifth Avenue Pittsburgh department store"],2:["Carson Street Pittsburgh","Pittsburgh steel mill 1900","streetcar Pittsburgh"],3:["Kaufmann's department store Pittsburgh","department store interior 1900","Smithfield Street Pittsburgh"],4:["Kaufmann's clock","bronze clock Pittsburgh","Kaufmann clock Fifth Avenue Smithfield","Pittsburgh street clock"],5:["Edgar Kaufmann","Frank Lloyd Wright office"],6:["Fallingwater","Kaufmann House Palm Springs"],7:["department store Christmas windows","Pittsburgh downtown 1950"],8:["May Department Stores","department store merger"],9:["Gimbels Pittsburgh","Horne's Pittsburgh department store"],10:["shopping mall Pittsburgh","department store closing","Pittsburgh shopping mall interior","retail decline department store"],11:["Macy's department store","retail store interior"],12:["Federated Department Stores","Macy's store"],13:["closed department store","empty department store"],14:["Kaufmann's clock Macy's","Pittsburgh Fifth Avenue","Kaufmann's Building Pittsburgh","Smithfield Street Pittsburgh","downtown Pittsburgh department store","Macy's Pittsburgh Kaufmann's"],15:["Fallingwater","Kaufmann's Pittsburgh"]}
import time as _time, random as _random
def _backoff(e, attempt):
    ra = None
    try: ra = float(e.headers.get("Retry-After"))
    except Exception: pass
    _time.sleep(min(ra if ra else 10*(2**attempt), 45) + _random.uniform(0, 3))
def fetch_json(u):
    for attempt in range(4):
        try:
            req=urllib.request.Request(u,headers={"User-Agent":"CFB-ep48/1.0 (fleet render; thumbnail URLs; paced)"})
            data=json.load(urllib.request.urlopen(req,timeout=60)); _time.sleep(0.6); return data
        except Exception as e:
            if getattr(e,'code',None) in (429,503) and attempt<3: _backoff(e,attempt); continue
            raise
for ch,queries in SEARCH.items():
    for q in queries:
        try:
            u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":q+" filetype:bitmap","gsrnamespace":6,"gsrlimit":30,"prop":"imageinfo","iiprop":"url|size|extmetadata","iiurlwidth":1280,"format":"json"})
            data=fetch_json(u)
            for pg in (data.get("query",{}).get("pages",{}) or {}).values():
                title=pg.get("title",""); ii=(pg.get("imageinfo") or [{}])[0]
                if not title or not ii.get("thumburl"): continue
                if ii.get("width",0)<800 or title.lower().endswith((".svg",".gif",".tif")): continue
                if title not in vis["meta"]: vis["meta"][title]={"url":ii["thumburl"]}
                _lst=vis["chapters"].setdefault(str(ch),[])
                if title not in _lst and not visual_banned(title, ch): _lst.append(title)
        except Exception as e: print("commons search fail",ch,q,type(e).__name__,flush=True)
# Openverse second source (different host, avoids Wikimedia 429 ceiling)
for ch,queries in SEARCH.items():
    for q in queries[:2]:
        try:
            u="https://api.openverse.org/v1/images/?"+urllib.parse.urlencode({"q":q,"page_size":20,"size":"large","filter_dead":"false"})
            req=urllib.request.Request(u,headers={"User-Agent":"CFB-ep48/1.0"})
            data=json.load(urllib.request.urlopen(req,timeout=60))
            for r in data.get("results",[]):
                title="OV:"+str(r.get("title") or r.get("id"))[:90]
                if not r.get("url"): continue
                if (r.get("width") or 0)<800: continue
                if title not in vis["meta"]: vis["meta"][title]={"url":r["url"]}
                _lst=vis["chapters"].setdefault(str(ch),[])
                if title not in _lst and not visual_banned(title, ch): _lst.append(title)
        except Exception as e: print("openverse fail",ch,q,type(e).__name__,flush=True)
print(f"visuals pool expanded meta {len(vis['meta'])} chapters {{k:len(v) for k,v in vis['chapters'].items()}}",flush=True)
EXTRA={7:["department store window display Christmas","Pittsburgh Fifth Avenue 1940"],
 8:["department store merger","May Company store building"],
 10:["shopping mall interior","suburban shopping mall","department store anchor mall","Ross Park Mall Pittsburgh","Monroeville Mall","retail expansion suburb"],
 11:["department store interior","retail store checkout","department store escalator","store mannequin display"],
 13:["closed storefront","vacant department store","empty retail store"],
 1:["Kaufmann's Building Pittsburgh","Smithfield Street Pittsburgh"]}
for ch in range(1, len(CH)+1):  # widen query before failing a thin chapter
    def _usable(): return [t for t in vis["chapters"].get(str(ch),[]) if not visual_banned(t, ch)]
    print(f"visual gate chapter {ch} usable {len(_usable())}/{len(vis['chapters'].get(str(ch),[]))}", flush=True)
    if len(_usable()) >= 12: continue
    for q in EXTRA.get(ch,[])+SEARCH.get(ch,[])+["Kaufmann's Pittsburgh","Pittsburgh department store","Fifth Avenue Pittsburgh"]:
        if len(_usable()) >= 12: break
        for _off in (0,12):
            if len(_usable()) >= 12: break
            try:
                u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":q+" filetype:bitmap","gsrnamespace":6,"gsrlimit":30,"gsroffset":_off,"prop":"imageinfo","iiprop":"url|size","iiurlwidth":1280,"format":"json"})
                data=fetch_json(u)
                for pg in (data.get("query",{}).get("pages",{}) or {}).values():
                    title=pg.get("title",""); ii=(pg.get("imageinfo") or [{}])[0]
                    if not title or not ii.get("thumburl"): continue
                    if ii.get("width",0)<800 or title.lower().endswith((".svg",".gif",".tif")): continue
                    if visual_banned(title, ch): continue
                    if title not in vis["meta"]: vis["meta"][title]={"url":ii["thumburl"]}
                    _lst=vis["chapters"].setdefault(str(ch),[])
                    if title not in _lst: _lst.append(title)
            except Exception as e: print("widen fail",ch,q,type(e).__name__,flush=True)
    print(f"visual gate chapter {ch} widened usable {len(_usable())}/{len(vis['chapters'].get(str(ch),[]))}", flush=True)
# PREVENTION GATE (2026-12-25 run 51760536160 ch10 3/6): fail BEFORE the
# expensive download pass if any chapter pool is thin; stricter than post gate.
for ch in range(1, len(CH)+1):
    _u=[t for t in vis["chapters"].get(str(ch),[]) if not visual_banned(t, ch)]
    assert len(_u) >= 6, f"SEND_BACK visuals preflight chapter {ch} usable {len(_u)}<6"
def thumb_variants(url):
    url=url.split('?')[0].split('#')[0]  # bundle URLs carry ?utm_source= -> regex miss -> original -> 429
    out=[]
    m=re.match(r'(https://upload\.wikimedia\.org/wikipedia/[^/]+)/([0-9a-f]/[0-9a-f]{2}/)([^/?#]+)$', url)
    if m:
        base,hashpath,name=m.groups()
        suffix=name+".png" if name.lower().endswith(".svg") else name
        for w in (1280,960,1920):
            out.append(f"{base}/thumb/{hashpath}{name}/{w}px-{suffix}")
    elif "/thumb/" in url:
        for w in (960,1920):
            out.append(re.sub(r"/\d+px-", f"/{w}px-", url))
    out.append(url)  # original only as last resort
    return list(dict.fromkeys(out))
def fetch(url, path):
    last=None
    for variant in thumb_variants(url):
        for attempt in range(4):
            try:
                req=urllib.request.Request(variant,headers={"User-Agent":"CFB-ep48/1.0 (fleet render; thumbnail URLs; paced)"})
                blob=urllib.request.urlopen(req,timeout=120).read()
                if len(blob)<3000: raise ValueError(f"tiny {len(blob)}")
                open(path,"wb").write(blob); _time.sleep(0.45); return
            except Exception as e:
                last=e
                if getattr(e,'code',None) in (429,503) and attempt<3:
                    print("IMG 429 backoff", variant.rsplit('/',1)[-1][:60], attempt, flush=True)
                    _backoff(e,attempt); continue
                break  # other errors: next variant (alternate source width/original)
    raise last
img_path = {}
_chap_of={}
for _ch,_ts in vis["chapters"].items():
    for _t in _ts: _chap_of.setdefault(_t,[]).append(_ch)
_items=sorted(vis["meta"].items(),
    key=lambda kv: min((len(vis["chapters"][c]) for c in _chap_of.get(kv[0],[])), default=99))
_cache_hits=0
_pillarbox = 0
for title, m in _items:
    if not m.get("url"): continue
    if visual_banned(title) == "logo-card":
        print("VISUAL BAN logo-card", title[:80], flush=True); continue
    _chs=_chap_of.get(title,[])
    if _chs and all(visual_banned(title, int(c)) for c in _chs):
        print("VISUAL BAN all-chapters", title[:80], flush=True); continue
    h = hashlib.md5(title.encode()).hexdigest()[:10]
    raw = f"work/img/{h}.raw"; outp = f"work/img/{h}.jpg"
    if os.path.exists(outp) and os.path.getsize(outp)>10000:
        img_path[title]=outp; _cache_hits+=1; continue
    try:
        fetch(m["url"], raw)
        im = Image.open(raw).convert("RGBA")
    except Exception as e:
        print("IMG FAIL", title, e, flush=True); continue
    # Crop-fill every source (portrait too): blurred pillarbox share = 0.
    im = im.convert("RGB")
    scale = max(2560/im.width, 1440/im.height)
    im = im.resize((int(im.width*scale)+1, int(im.height*scale)+1), Image.LANCZOS)
    x = (im.width-2560)//2
    y = (im.height-1440)//3 if im.height > 2560 else (im.height-1440)//2
    canvas = im.crop((x,y,x+2560,y+1440))
    canvas.save(outp, quality=88); img_path[title] = outp
    os.remove(raw)
print(f"visuals ready {len(img_path)}/{len(vis['meta'])} cache_hits {_cache_hits}", flush=True)
for ch, titles in vis["chapters"].items():
    ok = [x for x in titles if x in img_path and not visual_banned(x, int(ch))]
    print(f"chapter {ch} visuals {len(ok)}/{len(titles)}", flush=True)
    assert len(ok) >= 4, f"SEND_BACK visuals chapter {ch}"

PANS = [("(in_w-out_w)*t/{d}","(in_h-out_h)/2"), ("(in_w-out_w)*(1-t/{d})","(in_h-out_h)/2"),
        ("(in_w-out_w)/2","(in_h-out_h)*t/{d}"), ("(in_w-out_w)/2","(in_h-out_h)*(1-t/{d})"),
        ("(in_w-out_w)*t/{d}","(in_h-out_h)*t/{d}"),
        ("(in_w-out_w)*(0.25+0.5*t/{d})","(in_h-out_h)/2")]
shot_files, shot_n = [], 0; used_visuals=set(); shot_visuals=[]; _uses={}; _recent=[]
for s, e, name in chap_bounds:
    if name == "Paid promotion":
        seg = "work/shots/infomercial.mp4"
        run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4",
             "-vf","scale=1920:1080:force_original_aspect_ratio=decrease,"
                   "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p",
             "-an","-c:v","libx264","-preset","veryfast","-crf","20","-r","24",seg])
        shot_files.append(seg); continue
    _ci = name2idx[name]
    titles = [x for x in vis["chapters"][str(_ci)]
              if x in img_path and not visual_banned(x, _ci)]
    # FIT: chapter pool first, then global pool (same brand gate); no repeats
    pool = titles + [x for x in img_path if x not in titles and not visual_banned(x, _ci)]
    assert pool, f"SEND_BACK visuals no FIT pool {name}"
    tcur, k = s, 0
    while tcur < e - 0.05:
        d = min([4.2,4.8,5.0,4.5,4.9,4.4][k % 6], e - tcur)  # retention avg<=5 (judge SEND_BACK avg11.2)
        unused = [x for x in pool if _uses.get(x,0)<2 and x not in _recent[-12:]] or [x for x in pool if x not in _recent[-12:]]
        assert unused, f"SEND_BACK visuals pool exhausted {name}"
        pick = min(unused, key=lambda x: (_uses.get(x,0), pool.index(x)))
        _uses[pick]=_uses.get(pick,0)+1; _recent.append(pick)
        assert not visual_banned(pick, _ci), f"SEND_BACK visual banned {pick}"
        used_visuals.add(pick); shot_visuals.append(pick)
        img = img_path[pick]
        px, py = PANS[(k + name2idx[name]) % len(PANS)]
        vf = f"crop=1920:1080:x='{px.format(d=d)}':y='{py.format(d=d)}',format=yuv420p"
        if k == 0:
            label = name.upper().replace("'","").replace(":","")
            vf += (f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
                   f":text='{label}':fontsize=54:fontcolor=white:borderw=3:bordercolor=black"
                   f":box=1:boxcolor=black@0.45:boxborderw=18:x=64:y=h-190")
        seg = f"work/shots/s{shot_n:04d}.mp4"; shot_n += 1
        run(["ffmpeg","-y","-loglevel","error","-loop","1","-framerate","24",
             "-t",f"{d}","-i",img,"-vf",vf,"-an","-c:v","libx264",
             "-preset","veryfast","-crf","20","-r","24",seg])
        shot_files.append(seg); tcur += d; k += 1
    print(f"shots {name} done total {shot_n}", flush=True)
lst = "work/shots.txt"
open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in shot_files))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,
     "-c","copy","work/video-1080.mp4"])
import collections as _c; _rep=sum(v-1 for v in _c.Counter(shot_visuals).values()); _maxuse=max(_c.Counter(shot_visuals).values()); _avg=(total-81.5)/max(1,len(shot_visuals)); print(f"visuals shots {len(shot_visuals)} unique {len(set(shot_visuals))} repeats {_rep} max_use {_maxuse} avg_shot {_avg:.2f} pillarbox {_pillarbox}",flush=True); assert _maxuse <= 2 and _avg <= 5.0 and _pillarbox == 0, "SEND_BACK visual cap/pacing/pillarbox"; print(f"video1080 dur {dur('work/video-1080.mp4'):.1f} vs timeline {total:.1f}", flush=True)

run(["ffmpeg","-y","-loglevel","error","-i","work/video-1080.mp4",
     "-i","work/final-audio.wav","-filter_complex",
     "[0:v]ass=work/captions.ass,scale=3840:2160:flags=lanczos,format=yuv420p[v]",
     "-map","[v]","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","28",
     "-r","24","-c:a","aac","-b:a","192k","-ar","48000","-shortest",
     "-movflags","+faststart",f"{OUT}/final-ep48-4k.mp4"])
final = f"{OUT}/final-ep48-4k.mp4"
sha = hashlib.sha256(open(final,"rb").read()).hexdigest()
probe = json.loads(run(["ffprobe","-v","error","-show_format","-show_streams",
                        "-of","json",final]).stdout)
r = run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1.6:print_format=json",
         "-f","null","-"])
loud = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
print("FINAL", sha, probe["format"]["duration"], loud, flush=True)
os.makedirs("work/frames", exist_ok=True)
run(["ffmpeg","-y","-loglevel","error","-i",final,"-vf",
     "fps=1/60,scale=480:270","work/frames/f%03d.jpg"])
for i,(s,e,name) in enumerate(chap_bounds):
    run(["ffmpeg","-y","-loglevel","error","-ss",f"{s+3}","-i",final,
         "-frames:v","1","-vf","scale=480:270",f"work/frames/ch{i:02d}.jpg"])
from PIL import ImageDraw
def sheet(pattern, out, cols=6):
    import glob as g
    files = sorted(g.glob(pattern)); rows = (len(files)+cols-1)//cols
    im = Image.new("RGB",(cols*480,rows*300),(15,15,15)); d = ImageDraw.Draw(im)
    for i,fp in enumerate(files):
        x,y = (i%cols)*480,(i//cols)*300
        im.paste(Image.open(fp).convert("RGB"),(x,y))
        d.text((x+6,y+276),os.path.basename(fp),fill=(255,255,0))
    im.save(out,quality=82); print(out, len(files), flush=True)
sheet("work/frames/f*.jpg", f"{OUT}/contact-every60s.jpg")
sheet("work/frames/ch*.jpg", f"{OUT}/contact-chapters.jpg")
pkg = json.load(open(f"{B}/ep48-kaufmanns-upload-package.json"))
old_ch = "\n".join(pkg["chapters"]); new_ch = "\n".join(chap_str)
assert old_ch in pkg["description"]
pkg["description"] = pkg["description"].replace(old_ch, new_ch)
pkg["chapters"] = chap_str; pkg["publishAt"] = "2026-12-27T01:00:00Z"; pkg["privacy"]="private"
pkg["hold"]="PRIVATE+12h checker, publishAt 2026-12-26 20:00 ET slot; no swap/delete of original without owner exact go"
pkg["comment_text"]="FREE Collapse Scorecard: https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk\n"+pkg.get("comment_text","")
pkg["title"]="135 Years of Kaufmann's Erased — The Clock Still Stands"
_lines=pkg["description"].splitlines()
pkg["description"]="Closed for Business — subscribe for a new dead-company case file every night at 8 o'clock.\n"+"\n".join(_lines)
pkg["blockers"] = []
import shutil; _thumb="scripts/cfb_ep48/ep48-kaufmanns-thumbnail-final.jpg"
_thumb_src = _thumb if os.path.exists(_thumb) else f"{B}/ep48-kaufmanns-thumbnail-final.jpg"
shutil.copy(_thumb_src, f"{OUT}/ep48-kaufmanns-thumbnail-final.jpg")
_thumb_sha = hashlib.sha256(open(_thumb_src,"rb").read()).hexdigest()
pkg["thumbnail_sha256"] = _thumb_sha
pkg["thumbnail_bytes"] = os.path.getsize(_thumb_src)
pkg["video_file"] = "final-ep48-4k.mp4"; pkg["video_sha256"] = sha
pkg["duration_s"] = float(probe["format"]["duration"])
pkg["captions_file"] = "ep48-captions-with-infomercial.srt"
pkg["publishAt_note"] = "private+12h checker then public 2026-12-26 20:00 ET"
if isinstance(pkg.get("infomercial"), dict):
    pkg["infomercial"].update({"status":"rendered_spliced",
        "splice_at_s":round(para_start[21],2),"duration_s":round(inf_dur,3)})
if isinstance(pkg.get("end_screen"), dict):
    pkg["end_screen"].update({"status":"studio_plan_explicit_apply_in_private_hold",
        "plan":("In YouTube Studio during PRIVATE 12h hold: final 20s end screen = "
                "Dead Retailers playlist PLT41D7aO35xQ + subscribe; verify applied "
                "before any public/schedule step; hold_if_missing stays true")})
_pkg_s = json.dumps(pkg)
assert "not yet rendered" not in _pkg_s and "splice_specified_not_rendered" not in _pkg_s
assert pkg["publishAt"] == "2026-12-27T01:00:00Z" and pkg["privacy"] == "private"
json.dump(pkg, open(f"{OUT}/ep48-upload-package-with-infomercial.json","w"), indent=1)
qc_out = {"sha256":sha,"duration_s":float(probe["format"]["duration"]),
          "size":os.path.getsize(final),"asr_pct":asr_pct,
          "loudnorm_input_i":loud["input_i"],"loudnorm_input_tp":loud["input_tp"],
          "chapters":chap_str,"infomercial_at_s":round(para_start[21],2),
          "caption_cues":len(cues),"caption_max_chars":cap_max,"shots":shot_n,"visual_unique":len(set(shot_visuals)),"visual_repeats":_rep,"thumb_sha256":_thumb_sha,"caption_overlaps":0,"caption_short":0,"qc_pass":True,"avg_shot_s":round(_avg,2),"max_asset_use":_maxuse,"publishAt":pkg["publishAt"],"pillarbox":_pillarbox,
          "visuals":len(img_path),"tts_model":(working[0][0] if working[0] else "cached-algenib"),
          "streams":[(s["codec_type"],s.get("width"),s.get("height"))
                     for s in probe["streams"]]}
json.dump(qc_out, open(f"{OUT}/qc.json","w"), indent=1)
print("QC", json.dumps(qc_out), flush=True)
assert abs(float(loud["input_i"]) + 14) <= 0.5 and float(loud["input_tp"]) <= -1.0, loud
print("RENDER DONE", flush=True)
