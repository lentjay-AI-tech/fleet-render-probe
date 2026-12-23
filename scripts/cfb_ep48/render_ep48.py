#!/usr/bin/env python3
"""CFB Ep48 Kaufmann's full build, GitHub-side only.
Cached Algenib base + bounded Orus re-voice of bad chunks only (named, no generic; whole-episode Orus run 51345855190 got 6/67 in 350min, TTS quota 429/402 fleet-wide) -> per-chunk whisper QC gate >=97
adjudicated -> real-subject Commons visuals (frame-fit verified list in
bundle visuals.json) Ken Burns shots 6s -> infomercial splice mid-episode
-> music bed -22dB rel -> loudnorm -14 LUFS TP<=-1 -> captions size60
word-for-word burned + SRT -> 4K CRF28 -> QC + contact sheets.
No secrets logged. Plaintext final removed by workflow after encrypt."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, threading
import shutil, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor

B = "work/bundle"; OUT = "out-ep48"; os.makedirs(OUT, exist_ok=True)
os.makedirs("work/tts", exist_ok=True); os.makedirs("work/img", exist_ok=True)
os.makedirs("work/shots", exist_ok=True)
MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts",
          "gemini-2.5-pro-preview-tts", "gemini-3.8-flash-tts",
          "gemini-3.8-flash-lite-tts"]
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

working = [None]; lock = threading.Lock()
import time
VOICE = "Algenib"; REVOICE_VOICE = "Orus"
def tts_one(job, attempt=0, force=False, out=None, voice=None, max_rounds=8):
    voice = voice or VOICE
    pi, ci, text = job
    out = out or f"work/tts/p{pi+1:02d}c{ci}.wav"
    marker = open("work/tts/VOICE.txt").read().strip() if os.path.exists("work/tts/VOICE.txt") else ""
    cache_ok = not force and (marker == voice or (not marker and voice == "Algenib"))
    if cache_ok and os.path.exists(out) and os.path.getsize(out) > 10000:
        try:
            if dur(out) > 1.0:
                print(f"tts p{pi+1:02d}c{ci} cached {dur(out):.1f}s", flush=True)
                return out
        except Exception: pass
    body = {"contents":[{"parts":[{"text":text}]}],
            "generationConfig":{"responseModalities":["AUDIO"],
            "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":
            {"voiceName":voice}}}}}
    for rnd in range(max_rounds):
        models = MODELS[:1] if (rnd < 3 and max_rounds > 2) else MODELS
        for model in models:
            for ki in range(len(KEYS)):
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    data=json.dumps(body).encode(),
                    headers={"Content-Type":"application/json","x-goog-api-key":KEYS[(ki+attempt+rnd) % len(KEYS)]})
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
                    print(f"tts p{pi+1:02d}c{ci} fail r{rnd} {model}/{ki}:{getattr(e,'code',type(e).__name__)}", flush=True)
        wait = 45 * (rnd + 1)
        print(f"tts p{pi+1:02d}c{ci} cooldown {wait}s", flush=True); time.sleep(wait)
    return None

first = tts_one(jobs[0])
assert first, "SEND_BACK tts first chunk all models/keys failed"
with ThreadPoolExecutor(max_workers=3) as ex:
    results = list(ex.map(tts_one, jobs[1:]))
assert all(results), f"SEND_BACK tts {sum(bool(r) for r in results)+1}/{len(jobs)}"
open("work/tts/VOICE.txt","w").write(VOICE)
print(f"TTS DONE {len(jobs)}/{len(jobs)} voice={VOICE} model={(working[0] or ("cached",))[0]}", flush=True)

from faster_whisper import WhisperModel
wm = WhisperModel("medium", device="cpu", compute_type="int8")
PROMPT = ("Kaufmann's, Pittsburgh, Smithfield Street, Fifth Avenue, Fallingwater, "
          "Edgar Kaufmann, Frank Lloyd Wright, Filene's, Hecht's, Foley's, "
          "Famous-Barr, Strouss, Sibley's, McCurdy's, Hess's, O'Neil's, "
          "L. S. Ayres, Meier and Frank, Strawbridge's, Marshall Field's, "
          "Macy's, Federated, May Department Stores, Horne's, Gimbels, "
          "Jacob Kaufmann, Isaac Kaufmann, Carson Street, Birmingham, "
          "Youngstown, Rochester, Akron, Allentown, Franklin Toker.")
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
ONES = {"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,
        "eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,
        "fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,
        "nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,
        "seventy":70,"eighty":80,"ninety":90}
ORD = {"first":1,"second":2,"third":3,"fourth":4,"fifth":5,"sixth":6,"seventh":7,
       "eighth":8,"ninth":9,"tenth":10,"eleventh":11,"twelfth":12,"thirteenth":13,
       "fourteenth":14,"fifteenth":15,"sixteenth":16,"seventeenth":17,
       "eighteenth":18,"nineteenth":19,"twentieth":20,"thirtieth":30,
       "fortieth":40,"fiftieth":50,"sixtieth":60,"seventieth":70,"eightieth":80,
       "ninetieth":90,"hundredth":100}
PROPER = {}
for canon, variants in {
  "kaufmann": "kaufmanns kaufman kaufmans kauffman kauffmann coffman coffmans coffmann",
  "filene": "fillings filenes felline fellines feline felines fillene filine fellini fellinis",
  "hecht": "hechts heckts hecks hects hex",
  "foley": "foleys folies",
  "strouss": "strauss strous straus stross",
  "sibley": "sibleys sible sibly",
  "mccurdy": "mccurdys mccurdie mccurdy's",
  "hess": "hesses hesss",
  "oneil": "oneils o'neil o'neils oneal",
  "ayres": "ayers ayers' ayre",
  "meier": "meyer myer meiers meyers",
  "strawbridge": "strawbridges strawbridge's",
  "horne": "hornes horn",
  "gimbel": "gimbels gimbles",
  "macy": "macys macy's",
  "pittsburgher": "pittsburghers pittsburger pittsburgers",
  "toker": "tokar toker's",
  "baer": "bayer baers",
  "field": "fields field's",
  "barr": "barrs",
}.items():
    PROPER[canon] = canon
    for v in variants.split(): PROPER[v.replace("'","")] = canon
BRIT = {"organisation":"organization","reorganisation":"reorganization",
        "centralised":"centralized","recognised":"recognized","programme":"program",
        "centre":"center","colour":"color","glamour":"glamor",
        "civilisation":"civilization","deindustrialisation":"deindustrialization",
        "unauthorised":"unauthorized","advertised":"advertized"}
def canon(words):
    toks = []
    for w in words:
        w = w.lower().replace("\u2019","'")
        if re.fullmatch(r"\d{1,2}:\d{2}", w.strip(".,!?")):
            toks += [w.strip(".,!?").split(":")[0], "o'clock"]; continue
        for part in re.split(r"[-/]", w):
            part = part.strip(".,!?;:\"()[]{}")
            if not part: continue
            had_dollar = "$" in part
            part = part.replace("$","").replace(",","")
            if part.endswith("%"): toks += [part[:-1], "percent"]; continue
            if part in ("it's","that's","there's","what's","here's"):
                toks += [part[:-2], "is"]; continue
            if part == "let's": toks += ["let","us"]; continue
            if part == "cannot": toks += ["can","not"]; continue
            if part.endswith("n't") and len(part) > 3:
                toks += [part[:-3], "not"]; continue
            for suf, full in (("'re","are"),("'ve","have"),("'ll","will")):
                if part.endswith(suf): part = part[:-len(suf)]; toks.append(part); part = full; break
            if part.endswith("'s"): part = part[:-2]
            part = part.replace("'","")
            if part == "saint": part = "st"
            part = BRIT.get(part, part)
            for a,b in (("isation","ization"),("ised","ized"),("ising","izing")):
                if part.endswith(a): part = part[:-len(a)] + b
            part = PROPER.get(part, part)
            if part == "dollars": part = "dollar"
            if part == "junior": part = "jr"
            if part == "senior": part = "sr"
            if part and re.search(r"[a-z0-9]", part): toks.append(part)
            if had_dollar: toks.append("dollar")
    # join Fallingwater split
    joined, i = [], 0
    while i < len(toks):
        if toks[i:i+2] == ["falling","water"]: joined.append("fallingwater"); i += 2
        else: joined.append(toks[i]); i += 1
    DEC = {"twenties":20,"thirties":30,"forties":40,"fifties":50,"sixties":60,
           "seventies":70,"eighties":80,"nineties":90}
    dec, i = [], 0
    while i < len(joined):
        if joined[i] in ("eighteen","nineteen","twenty") and i+1 < len(joined) and joined[i+1] in DEC:
            dec.append(str(ONES[joined[i]]*100 + DEC[joined[i+1]]) + "s"); i += 2
        elif joined[i] in DEC:
            dec.append(str(DEC[joined[i]]) + "s"); i += 1
        elif joined[i:i+2] == ["two","thousands"]:
            dec.append("2000s"); i += 2
        else: dec.append(joined[i]); i += 1
    joined = dec
    merged, i = [], 0
    while i < len(joined):
        if joined[i].isdigit() and i+2 < len(joined) and joined[i+1] == "dollar" and joined[i+2] in ("thousand","million","billion"):
            merged.append(str(int(joined[i]) * {"thousand":10**3,"million":10**6,"billion":10**9}[joined[i+2]])); merged.append("dollar"); i += 3
        elif joined[i].isdigit() and i+1 < len(joined) and joined[i+1] in ("thousand","million","billion"):
            merged.append(str(int(joined[i]) * {"thousand":10**3,"million":10**6,"billion":10**9}[joined[i+1]])); i += 2
        else: merged.append(joined[i]); i += 1
    joined = merged
    # number phrases -> digit tokens (incl. year style eighteen seventy-one)
    out, i = [], 0
    while i < len(joined):
        t = joined[i]
        is_num = t in ONES or t in ORD or (t in ("a","an") and i+1 < len(joined)
                 and joined[i+1] in ("hundred","thousand","million","billion"))
        if not is_num: out.append(t); i += 1; continue
        j, phrase = i, []
        while j < len(joined) and (joined[j] in ONES or joined[j] in ORD
              or joined[j] in ("hundred","thousand","million","billion","and")
              or (joined[j] in ("a","an") and not phrase)):
            phrase.append(joined[j]); j += 1
            if phrase[-1] in ORD: break
        while phrase and phrase[-1] == "and": phrase.pop(); j -= 1
        ordinal = bool(phrase and phrase[-1] in ORD)
        vals = [1 if x in ("a","an") else ONES.get(x, ORD.get(x)) for x in phrase
                if x not in ("hundred","thousand","million","billion","and")]
        scales = [x for x in phrase if x in ("hundred","thousand","million","billion")]
        if not ordinal and not scales and len(vals) >= 2 and vals[0] in (18,19,20) \
                and 10 <= sum(vals[1:]) <= 99:
            out.append(str(vals[0]*100 + sum(vals[1:])))
        else:
            total, cur = 0, 0
            for x in phrase:
                if x == "and": continue
                if x in ("a","an"): cur += 1
                elif x in ONES or x in ORD: cur += ONES.get(x, ORD.get(x))
                elif x == "hundred": cur = max(cur,1) * 100
                elif x in ("thousand","million","billion"):
                    total += max(cur,1) * {"thousand":10**3,"million":10**6,"billion":10**9}[x]
                    cur = 0
            out.append(str(total+cur) + ("th" if ordinal else ""))
        i = j
    return [re.sub(r"(\d+)(st|nd|rd|th)$", r"\1th", t) for t in out]
def adjudicated(exp_raw, got_raw):
    exp, got = canon(exp_raw), canon(got_raw)
    sm = difflib.SequenceMatcher(a=exp, b=got, autojunk=False)
    match, diffs = 0, []
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag == "equal": match += i2-i1; continue
        if tag == "replace":
            if difflib.SequenceMatcher(None,"".join(exp[i1:i2]),
                                       "".join(got[j1:j2])).ratio() >= 0.85:
                match += i2-i1; continue
            for a,b in zip(exp[i1:i2], got[j1:j2]):
                if len(a) >= 4 and difflib.SequenceMatcher(None,a,b).ratio() >= 0.80:
                    match += 1
                else: diffs.append(f"{a}!={b}")
            diffs += [f"{a}!=-" for a in exp[i1+max(j2-j1,0):i2]]
        elif tag == "delete": diffs += [f"{a}!=-" for a in exp[i1:i2]]
    return match, len(exp), diffs
def whisper_chunk(job, path=None):
    pi, ci, text = job
    path = path or f"work/tts/p{pi+1:02d}c{ci}.wav"
    segs, _ = wm.transcribe(path, language="en", beam_size=5,
                            word_timestamps=True, vad_filter=True,
                            initial_prompt=PROMPT,
                            condition_on_previous_text=False)
    words = [{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)}
             for s in segs for w in (s.words or [])]
    m, n, diffs = adjudicated(text.split(), [w["w"] for w in words])
    return {"job":job, "words":words, "exp":n, "match":m, "diffs":diffs,
            "pct":round(100*m/max(n,1),2), "dur":dur(path)}
qc = {}
for job in jobs:
    r = whisper_chunk(job); qc[(job[0],job[1])] = r
    print(f"asr p{job[0]+1:02d}c{job[1]} {r['match']}/{r['exp']} {r['pct']}% "
          f"diffs={','.join(r['diffs'][:14])}", flush=True)
def overall():
    e = sum(r["exp"] for r in qc.values()); m = sum(r["match"] for r in qc.values())
    return round(100*m/e, 2), m, e
# Re-voice worst chunks with fresh Orus candidates (never cache); keep best only.
for rnd, thresh in enumerate((90, 95, 97)):
    pct_now, _, _ = overall()
    min_now = min(r["pct"] for r in qc.values())
    print(f"asr state round{rnd} overall {pct_now} min {min_now}", flush=True)
    if pct_now >= 97 and min_now >= 90: break
    if pct_now >= 97: thresh = 90
    bad = sorted([j for j in jobs if qc[(j[0],j[1])]["pct"] < thresh],
                 key=lambda j: qc[(j[0],j[1])]["pct"])
    if not bad: continue
    print(f"re-voice round{rnd+1} thresh{thresh} bad {len(bad)} overall {pct_now}", flush=True)
    def cand(job):
        out = f"work/tts/p{job[0]+1:02d}c{job[1]}.try.wav"
        return job, out if tts_one(job, attempt=rnd+1, force=True, out=out, voice=REVOICE_VOICE, max_rounds=2) else None
    with ThreadPoolExecutor(max_workers=3) as ex:
        cands = list(ex.map(cand, bad))
    for job, out in cands:
        if not out:
            print(f"asr-retry p{job[0]+1:02d}c{job[1]} TTS-FAIL keep old", flush=True); continue
        r = whisper_chunk(job, path=out)
        old = qc[(job[0],job[1])]["pct"]
        if r["pct"] > old:
            shutil.move(out, f"work/tts/p{job[0]+1:02d}c{job[1]}.wav")
            qc[(job[0],job[1])] = r; verdict = "KEEP-NEW"
        else:
            os.remove(out); verdict = "keep-old"
        print(f"asr-retry p{job[0]+1:02d}c{job[1]} {old}->{r['pct']}% {verdict} "
              f"diffs={','.join(r['diffs'][:14])}", flush=True)
asr_pct, tot_m, tot_e = overall()
print(f"ASR ADJUDICATED {tot_m}/{tot_e} {asr_pct}% voice={VOICE}", flush=True)
json.dump({"asr_pct":asr_pct,"match":tot_m,"expected":tot_e,"voice":VOICE,"revoice_voice":REVOICE_VOICE,
           "whisper":"medium+proper-noun-prompt",
           "chunks":{f"p{k[0]+1}c{k[1]}":v["pct"] for k,v in qc.items()},
           "diffs":{f"p{k[0]+1}c{k[1]}":v["diffs"] for k,v in qc.items() if v["diffs"]}},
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
        chunk_start[(pi,ci)] = t; t += qc[(pi,ci)]["dur"] + 0.15
    t += 0.25; para_end[pi] = t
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
silence("work/tts/gap15.wav",0.15); silence("work/tts/gap40.wav",0.40)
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
         "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json","-f","null","-"])
meas = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
print("loudnorm meas", meas, flush=True)
run(["ffmpeg","-y","-loglevel","error","-i","work/mix.wav","-af",
     f"loudnorm=I=-14:TP=-1.0:LRA=11:measured_I={meas['input_i']}:"
     f"measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:"
     f"measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true",
     "-ar","48000","-c:a","pcm_s16le","work/final-audio.wav"])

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
        cur.append(tk)
        if len(" ".join(x["w"] for x in cur)) >= 38 or tk["w"].endswith((".","?","!")):
            lines.append(cur); cur = []
    if cur: lines.append(cur)
    return lines
pre_t = [x for x in tokens if x["e"] <= para_start[21]+0.5]
post_t = [x for x in tokens if x["s"] >= para_end[21]-0.5]
cues = [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(pre_t)]
cues += [(s,e,txt,None) for s,e,txt in inf_cues]
cues += [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(post_t)]
cues.sort(key=lambda c:c[0])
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
        if toks:
            for k in range(len(toks)):
                st = toks[k]["s"]; en = toks[k+1]["s"] if k+1 < len(toks) else e
                if en <= st: en = st+0.04
                f.write(f"Dialogue: 0,{ass_t(st)},{ass_t(en)},Default,,0,0,0,,"
                        f"{' '.join(x['w'] for x in toks[:k+1])}\n")
        else:
            f.write(f"Dialogue: 0,{ass_t(s)},{ass_t(e)},Default,,0,0,0,,{txt}\n")
print(f"captions cues {len(cues)} last {cues[-1][1]:.1f} total {total:.1f}", flush=True)

from PIL import Image, ImageFilter
vis = json.load(open(f"{B}/visuals.json"))
def fetch(url, path, orig=None):
    last = None
    for attempt, u in enumerate([url, url, orig or url, url]):
        try:
            req = urllib.request.Request(u.split("?")[0], headers={
                "User-Agent":"CFB-ep48/1.0 (educational documentary; contact via github lentjay-AI-tech)"})
            open(path,"wb").write(urllib.request.urlopen(req, timeout=120).read())
            time.sleep(0.4); return
        except Exception as e:
            last = e; wait = 20 * (attempt + 1)
            print(f"IMG retry {attempt+1} wait{wait} {type(e).__name__} {getattr(e,'code','')}", flush=True)
            time.sleep(wait)
    raise last
img_path = {}
for title, m in vis["meta"].items():
    if not m.get("url"): continue
    h = hashlib.md5(title.encode()).hexdigest()[:10]
    raw = f"work/img/{h}.raw"; outp = f"work/img/{h}.jpg"
    try:
        fetch(m["url"], raw, m.get("orig"))
        im = Image.open(raw).convert("RGBA")
    except Exception as e:
        print("IMG FAIL", title, e, flush=True); continue
    is_logo = ("logo" in title.lower() or title.lower().endswith(".svg")
               or "Strouss" in title)
    if is_logo:
        canvas = Image.new("RGB",(2560,1440),(18,16,14))
        im.thumbnail((2000,900))
        canvas.paste(im, ((2560-im.width)//2,(1440-im.height)//2), im)
    elif im.width >= im.height:
        im = im.convert("RGB")
        scale = max(2560/im.width, 1440/im.height)
        im = im.resize((int(im.width*scale)+1, int(im.height*scale)+1), Image.LANCZOS)
        x = (im.width-2560)//2; y = (im.height-1440)//2
        canvas = im.crop((x,y,x+2560,y+1440))
    else:
        bg = im.convert("RGB").resize((2560,1440)).filter(ImageFilter.GaussianBlur(40))
        fg = im.convert("RGB"); fg.thumbnail((1440,1440))
        bg.paste(fg, ((2560-fg.width)//2, 0)); canvas = bg
    canvas.save(outp, quality=88); img_path[title] = outp
    os.remove(raw)
print(f"visuals ready {len(img_path)}/{len(vis['meta'])}", flush=True)
for ch, titles in vis["chapters"].items():
    ok = [x for x in titles if x in img_path]
    print(f"chapter {ch} visuals {len(ok)}/{len(titles)}", flush=True)
    assert len(ok) >= 4, f"SEND_BACK visuals chapter {ch}"

PANS = [("(in_w-out_w)*t/{d}","(in_h-out_h)/2"), ("(in_w-out_w)*(1-t/{d})","(in_h-out_h)/2"),
        ("(in_w-out_w)/2","(in_h-out_h)*t/{d}"), ("(in_w-out_w)/2","(in_h-out_h)*(1-t/{d})"),
        ("(in_w-out_w)*t/{d}","(in_h-out_h)*t/{d}"),
        ("(in_w-out_w)*(0.25+0.5*t/{d})","(in_h-out_h)/2")]
shot_files, shot_n, shot_cmds = [], 0, []
for s, e, name in chap_bounds:
    if name == "Paid promotion":
        seg = "work/shots/infomercial.mp4"
        shot_cmds.append(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4",
             "-vf","scale=1920:1080:force_original_aspect_ratio=decrease,"
                   "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p",
             "-an","-c:v","libx264","-preset","veryfast","-crf","20","-r","24",seg])
        shot_files.append(seg); continue
    titles = [x for x in vis["chapters"][str(name2idx[name])] if x in img_path]
    tcur, k = s, 0
    while tcur < e - 0.05:
        d = min(6.0, e - tcur)
        img = img_path[titles[k % len(titles)]]
        px, py = PANS[(k + name2idx[name]) % len(PANS)]
        vf = f"crop=1920:1080:x='{px.format(d=d)}':y='{py.format(d=d)}',format=yuv420p"
        if k == 0:
            label = name.upper().replace("'","").replace(":","")
            vf += (f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
                   f":text='{label}':fontsize=54:fontcolor=white:borderw=3:bordercolor=black"
                   f":box=1:boxcolor=black@0.45:boxborderw=18:x=64:y=h-190")
        seg = f"work/shots/s{shot_n:04d}.mp4"; shot_n += 1
        shot_cmds.append(["ffmpeg","-y","-loglevel","error","-loop","1","-framerate","24",
             "-t",f"{d}","-i",img,"-vf",vf,"-an","-c:v","libx264",
             "-preset","veryfast","-crf","20","-r","24",seg])
        shot_files.append(seg); tcur += d; k += 1
    print(f"shots {name} queued total {shot_n}", flush=True)
def run_shot(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0: raise RuntimeError(f"shot fail {cmd[-1]} {r.stderr[-800:]}")
    return r
with ThreadPoolExecutor(max_workers=4) as ex:
    list(ex.map(run_shot, shot_cmds))
print(f"shots rendered {len(shot_cmds)}/{len(shot_cmds)}", flush=True)
lst = "work/shots.txt"
open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in shot_files))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,
     "-c","copy","work/video-1080.mp4"])
print(f"video1080 dur {dur('work/video-1080.mp4'):.1f} vs timeline {total:.1f}", flush=True)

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
r = run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1:print_format=json",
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
pkg["chapters"] = chap_str; pkg["publishAt"] = "2026-12-27T01:00:00Z"
pkg["blockers"] = []
json.dump(pkg, open(f"{OUT}/ep48-upload-package-with-infomercial.json","w"), indent=1)
import shutil; shutil.copy(f"{B}/ep48-kaufmanns-thumbnail-final.jpg",
                           f"{OUT}/ep48-kaufmanns-thumbnail-final.jpg")
qc_out = {"sha256":sha,"duration_s":float(probe["format"]["duration"]),
          "size":os.path.getsize(final),"asr_pct":asr_pct,
          "loudnorm_input_i":loud["input_i"],"loudnorm_input_tp":loud["input_tp"],
          "chapters":chap_str,"infomercial_at_s":round(para_start[21],2),
          "caption_cues":len(cues),"shots":shot_n,
          "visuals":len(img_path),"tts_model":(working[0] or ("cached",))[0],"voice":VOICE,
          "streams":[(s["codec_type"],s.get("width"),s.get("height"))
                     for s in probe["streams"]]}
json.dump(qc_out, open(f"{OUT}/qc.json","w"), indent=1)
print("QC", json.dumps(qc_out), flush=True)
assert abs(float(loud["input_i"]) + 14) <= 0.6 and float(loud["input_tp"]) <= -0.9
print("RENDER DONE", flush=True)
