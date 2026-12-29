#!/usr/bin/env python3
"""CFB Ep54 Lazarus / Macy's full build, GitHub-side only.
Modelled exactly on scripts/cfb_ep53/render_ep53.py (Walter Murch seat,
2026-12-29), adapted Gold Circle -> Lazarus/Macy's: 34 paras, infomercial
replaces para 12 (index 11), opening subscribe para dropped, closing plug
Scorecard-first, 15 chapters + Paid promotion, private publishAt
2027-01-02T01:00:00Z.
Orus re-voice (named, no generic) via VoiceForge ONLY (owner correction
2026-12-27 01:10 ET: VoiceForge only, Gemini 3.8 TTS inside VoiceForge;
pipeline never calls Gemini/other TTS direct; fallback banned for final
audio; pre-VoiceForge cached audio never reused) -> per-chunk whisper QC
gate >=97 adjudicated -> real-subject Commons visuals (bundle visuals.json
if present, else Ep53 visual-manifest pool remapped to Ep54 chapters)
Ken Burns shots 6s -> infomercial splice mid-episode -> music bed -22dB rel
-> loudnorm -14 LUFS TP<=-1 -> captions size60 word-for-word burned + SRT
-> 4K CRF28 -> QC + contact sheets.
Bundle (work/bundle, coordinator-encrypted): SCRIPT.md, upload-package.json,
thumbnail.jpg, visuals.json {meta,chapters{"1".."15"}}, music/*.m4a
(inescapable,event-departure,inception,heaven-and-hell,requiem-in-cello),
infomercial-captions.srt. Infomercial: work/infomercial.mp4 (workflow).
No secrets logged. Plaintext final removed by workflow after encrypt."""
import base64, difflib, hashlib, json, os, re, shutil, subprocess, sys, threading
import urllib.request, wave
from concurrent.futures import ThreadPoolExecutor

B = "work/bundle"; OUT = "out-ep54"; os.makedirs(OUT, exist_ok=True)
os.makedirs("work/tts", exist_ok=True); os.makedirs("work/img", exist_ok=True)
os.makedirs("work/shots", exist_ok=True)
NPARA = 34; INF_PARA = 11; OPEN_PARA = 1; CTA_PARA = 32
SKIP_PARAS = {OPEN_PARA, INF_PARA}
CH = [("Cold Open",1),("One Room in Columbus, 1851",3),
      ("The Flagship on High Street",5),("Shillito and the Yacht",7),
      ("Federated's First President",9),
      ("Suburbs and the Last Rival Standing",10),
      ("City Center: Downtown's Last Bet",13),
      ("The Rival Federated Bought",14),("Project Hyphen",17),
      ("The Flagship Closes, 2004",18),
      ("Project Star: The Sixth of March, 2005",19),
      ("What Became of the Places",21),("The Human Ledger",24),
      ("Dress Rehearsal for America's Store Names",29),
      ("What Lazarus Proved",32)]
BED = {1:"inescapable",2:"event-departure",3:"inception",
       4:"heaven-and-hell",5:"inception",6:"heaven-and-hell",
       7:"event-departure",8:"inescapable",9:"inescapable",
       10:"requiem-in-cello",11:"inescapable",12:"event-departure",
       13:"event-departure",14:"inception",15:"requiem-in-cello"}
INF_SHA = "305e9884b6a604321b54c5a5e8bcb9943b39fed75b1459afed573006d3fd1890"

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print("CMD FAIL", cmd[0], r.stderr[-1500:], flush=True); sys.exit(1)
    return r
def dur(path):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration",
                      "-of","csv=p=0",path]).stdout.strip())


_script_path = f"{B}/ep54-script-fixed.md" if os.path.exists(f"{B}/ep54-script-fixed.md") else f"{B}/SCRIPT.md"
script = open(_script_path).read().strip()
paras = [p.strip() for p in script.split("\n\n") if p.strip()]
assert len(paras) == NPARA, f"SEND_BACK SCRIPT.md paras {len(paras)} != {NPARA}"
assert paras[OPEN_PARA].startswith("Subscribe to Closed for Business"), paras[OPEN_PARA][:80]
assert paras[INF_PARA].startswith("One pause in the case file"), paras[INF_PARA][:80]
assert "Lazarus" in paras[0] and "Value City" in paras[33]
# CTA FIX modelled on Ep53 (judge cta85 SEND_BACK): no opening CTA (para 2 is
# a pure Wed/Sat subscribe plug -> dropped, zero-duration skip); closing plug
# free Scorecard FIRST, then paid; comment line closes; daily 8PM, never
# Wednesdays/Saturdays. Prevention asserts fail rather than ship defective.
paras[CTA_PARA] = paras[CTA_PARA].replace(
    "new case files drop Wednesdays and Saturdays at eight",
    "new case files drop here every night at eight").replace(
    "new case files drop every night at eight o'clock",
    "new case files drop here every night at eight")
assert "every night at eight" in paras[CTA_PARA]
_old = "One more time on the product, Collapse Case Files"
_new = ("And the plug, one more time, because it is how these files get made. "
 "First, free: grab the free Collapse Scorecard, five warning signs and a fill-in "
 "scorecard that scores any company in about ten minutes. The link is first in the "
 "description and the pinned comment. Then, if you want the full system: "
 "Collapse Case Files")
assert _old in paras[CTA_PARA]; paras[CTA_PARA] = paras[CTA_PARA].replace(_old, _new)
if "leave a comment" not in paras[CTA_PARA]:
    paras[CTA_PARA] += " And if you have any ideas for new episodes, please leave a comment."
assert "free Collapse Scorecard" in paras[CTA_PARA] and paras[CTA_PARA].index("Scorecard") < paras[CTA_PARA].index("Collapse Case Files")
_spoken_text = "\n\n".join(p for i, p in enumerate(paras) if i not in SKIP_PARAS)
assert "Wednesdays" not in _spoken_text and "Saturdays" not in _spoken_text
_reuse = os.environ.get("REUSE_TTS_RUN_ID", "").strip()
spoken = list(paras)

def chunks_of(text):
    sents = re.split(r"(?<=[.!?])\s+", text); out, cur = [], ""
    for s in sents:
        if len(cur) + len(s) > 850 and cur: out.append(cur); cur = s
        else: cur = (cur + " " + s).strip()
    if cur: out.append(cur)
    return out

jobs = []
for pi, p in enumerate(spoken):
    if pi in SKIP_PARAS: continue
    for ci, c in enumerate(chunks_of(p)): jobs.append((pi, ci, c))
print(f"paras {NPARA-len(SKIP_PARAS)} spoken, tts chunks {len(jobs)}", flush=True)
working = [None]; lock = threading.Lock(); cool_until = {}
# Prevention 2026-12-25 (51797455691 350-min burn): 403/401/400 dead-key
# slots are excluded permanently (slot6 403 x850 never cooled before);
# pool-wide 429 with zero successes fail-fasts instead of 6 cooldown
# rounds x 2 workers burning the whole workflow timeout. Cache artifact
# still uploads via workflow always() step, so rerun reuses landed chunks.
dead_slots = set(); consec_fails = [0]; any_ok = [False]
import time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cfb_ep53"))  # VoiceForge lives with Ep53 scripts
from voiceforge import synth as voiceforge_synth  # VoiceForge ONLY route
VF_VOICE_ID = "es-ES-AlvaroNeural"  # VoiceForge preset mapping inside to Orus
def _vf_marker_ok(out):
    try:
        m = json.load(open(out + ".vf.json"))
        return str(m.get("engine","")).startswith("voiceforge-gemini-3.8-inside:") and str(m.get("engine","")).endswith(":Orus")
    except Exception:
        return False
_synth_calls=[0]
def tts_one(job, attempt=0, force=False):
    pi, ci, text = job
    out = f"work/tts/p{pi+1:02d}c{ci}.wav"
    # Pre-VoiceForge cache (e.g. run 52040741541, direct-Gemini voiced) has no
    # .vf.json marker and is NEVER reused as final audio: revoice via VoiceForge.
    if not force and os.path.exists(out) and os.path.getsize(out) > 10000 and _vf_marker_ok(out):
        try:
            if dur(out) > 1.0:
                print(f"tts p{pi+1:02d}c{ci} cached-voiceforge {dur(out):.1f}s", flush=True)
                return out
        except Exception: pass
    speak = text
    if force:
        for a,b in [("Lazarus","Laz-uh-rus"),("Macy's","May-sees"),
                    ("Bloomingdale's","Blooming-dale's"),
                    ("Filene's","Fy-leen's"),("Shillito","Shill-uh-toe"),
                    ("Schottenstein","Shot-en-stine"),
                    ("Federated","Fed-er-ated")]:
            speak = speak.replace(a,b)
    for rnd in range(2):
        try:
            _synth_calls[0]+=1
            mp3, meta = voiceforge_synth(speak, VF_VOICE_ID, speaker_boost=False,
                                         fmt="mp3", engine="voiceforge",
                                         require_38_inside=True)
            engine = str(meta.get("engine",""))
            assert engine.startswith("voiceforge-gemini-3.8-inside:") and engine.endswith(":Orus"), engine
            assert not meta.get("fallback_labeled"), engine
            run(["ffmpeg","-y","-v","error","-i",str(mp3),"-ar","24000","-ac","1",
                 "-sample_fmt","s16",out])
            if dur(out) < 1.0: raise ValueError("short")
            json.dump({"engine":engine,"voice":"Orus","via":"voiceforge"},
                      open(out + ".vf.json","w"))
            with lock: working[0]=(engine,0); any_ok[0]=True; consec_fails[0]=0
            print(f"tts p{pi+1:02d}c{ci} ok {engine} {dur(out):.1f}s", flush=True)
            return out
        except Exception as e:
            with lock: consec_fails[0]+=1
            print(f"tts p{pi+1:02d}c{ci} voiceforge fail r{rnd}: {type(e).__name__} {str(e)[:160]}", flush=True)
            if rnd == 0: time.sleep(60)
    return None

# CURE 2026-12-28 cache-only: reuse run => all chunks marker-valid cached
# or abort BEFORE any voicing (0 revoice, narration unchanged).
if _reuse.isdigit():
    _missing=[f"p{pi+1:02d}c{ci}" for pi,ci,_t in jobs
              if not (os.path.exists(f"work/tts/p{pi+1:02d}c{ci}.wav")
                      and os.path.getsize(f"work/tts/p{pi+1:02d}c{ci}.wav")>10000
                      and _vf_marker_ok(f"work/tts/p{pi+1:02d}c{ci}.wav"))]
    print(f"cache-only reuse={_reuse} cached {len(jobs)-len(_missing)}/{len(jobs)} missing {_missing}",flush=True)
    assert not _missing, f"SEND_BACK cache-only missing {_missing} voicing NOT started"
first = tts_one(jobs[0])
assert first, "SEND_BACK tts first chunk VoiceForge 3.8-inside failed"
with ThreadPoolExecutor(max_workers=2) as ex:
    results = list(ex.map(tts_one, jobs[1:]))
assert all(results), f"SEND_BACK tts {sum(bool(r) for r in results)+1}/{len(jobs)}"
assert not _reuse.isdigit() or _synth_calls[0]==0, f"SEND_BACK revoice {_synth_calls[0]} cache-only"
print(f"TTS DONE {len(jobs)}/{len(jobs)} model={working[0][0] if working[0] else 'cached'}", flush=True)

from faster_whisper import WhisperModel
wm = WhisperModel("small", device="cpu", compute_type="int8")
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
# Name-alias / format adjudication 2026-12-26: whisper writes years and
# amounts as digits (1988, 6.6) and merges home town->hometown, splits
# Bloomingdale's/Richway; expected script spells them out. Same spoken
# words, different tokenization was costing >47 words at 96.23% (need +47
# for 97). Canonicalize BOTH sides identically; gate stays 97, fuzzy 0.78.
_ALIAS = {"campo":"campeau","campeo":"campeau","compo":"campeau","campos":"campeau",
 "lazaris":"lazarus","lazaras":"lazarus","lazareth":"lazarus",
 "coles":"kohls","coals":"kohls","kohl":"kohls","kohls":"kohls",
 "filenes":"filenes","philenes":"filenes","bloomingdales":"bloomingdales",
 "richs":"richs","macys":"macys","kmarts":"kmarts"}
_ONES={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,
 "eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,
 "fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19}
_TENS={"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90}
def _numseq(toks,i):
    # spelled number at i -> (digit-string, next_i) or None; handles years
    # (nineteen eighty-eight), thousands, hundred, point decimals.
    j=i; val=None
    if toks[j] in _ONES and j+1<len(toks) and toks[j+1] in ("thousand","hundred"):
        val=_ONES[toks[j]]*(1000 if toks[j+1]=="thousand" else 100); j+=2
        if j<len(toks) and toks[j]=="and": j+=1
        rest=_numseq(toks,j)
        if rest and int(rest[0])<1000: return (str(val+int(rest[0])),rest[1])
        return (str(val),j)
    if toks[j] in _TENS:
        val=_TENS[toks[j]]; j+=1
        if j<len(toks) and toks[j] in _ONES and _ONES[toks[j]]<10:
            val+=_ONES[toks[j]]; j+=1
    elif toks[j] in _ONES:
        val=_ONES[toks[j]]; j+=1
        # year form: nineteen eighty-eight / two thousand handled above
        if val>=10 and j<len(toks) and (toks[j] in _TENS or toks[j] in _ONES):
            rest=_numseq(toks,j)
            if rest and len(rest[0])<=2:
                return (str(val*100+int(rest[0])),rest[1])
    else: return None
    if j<len(toks) and toks[j]=="point" and j+1<len(toks) and toks[j+1] in _ONES:
        return (f"{val}.{_ONES[toks[j+1]]}",j+2)
    return (str(val),j)
def canon(toks):
    toks=[t.replace("'","") for t in toks if t]
    out=[]; i=0
    while i<len(toks):
        t=toks[i]
        if i+1<len(toks) and (t,toks[i+1]) in (("home","town"),("gold","circle"),("laza","rus"),("macy","s"),
                ("rich","way"),("blooming","dales"),("blooming","dale")):
            out.append(t+toks[i+1]); i+=2; continue
        if t in _ONES or t in _TENS:
            r=_numseq(toks,i)
            if r: out.append(r[0]); i=r[1]; continue
        out.append(_ALIAS.get(t,t)); i+=1
    return out
def adjudicated(exp, got):
    exp, got = canon(exp), canon(got)
    sm = difflib.SequenceMatcher(a=exp, b=got, autojunk=False)
    match = 0
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag == "equal": match += i2-i1
        elif tag == "replace":
            for a,b in zip(exp[i1:i2], got[j1:j2]):
                if len(a) >= 5 and difflib.SequenceMatcher(None,a,b).ratio() >= 0.78:
                    match += 1
    return match
def whisper_chunk(job):
    pi, ci, text = job
    path = f"work/tts/p{pi+1:02d}c{ci}.wav"
    segs, _ = wm.transcribe(path, language="en", beam_size=5,
                            word_timestamps=True, vad_filter=True,
                            initial_prompt="Lazarus, Macy's, Federated, Fred Lazarus, Simon Lazarus, Shillito, Bloomingdale's, Filene's, Columbus, Ohio, Project Hyphen, Project Star, Value City.")
    words = [{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)}
             for s in segs for w in (s.words or [])]
    _n2 = lambda w: re.sub(r"[^a-z0-9'.]", "", w.lower()).strip(".")
    exp = [_n2(w) for w in re.split(r"[\s\-]+", text) if _n2(w)]
    got = [_n2(w["w"]) for w in words if _n2(w["w"])]
    m = adjudicated(exp, got); nexp = len(canon(exp))
    return {"job":job, "words":words, "exp":nexp, "match":m,
            "pct":round(100*m/max(nexp,1),2), "dur":dur(path)}
qc = {}
for job in jobs:
    r = whisper_chunk(job); qc[(job[0],job[1])] = r
    print(f"asr p{job[0]+1:02d}c{job[1]} {r['match']}/{r['exp']} {r['pct']}%", flush=True)
# Re-voice fix 2026-12-26 (51896744472 ASR 95.89<97): old loop called
# tts_one() which returned the CACHED wav, so bad chunks never changed.
# Force-regen worst-first (<97), keep-best with backup restore, stop at
# projected >=97.2. Gate unchanged.
for rnd in range(6):
    if _reuse.isdigit(): break  # cache-only: no revoice, gate below decides
    tot_e0 = sum(r["exp"] for r in qc.values()); tot_m0 = sum(r["match"] for r in qc.values())
    if 100*tot_m0/max(tot_e0,1) >= 97.2: break
    bad = sorted([j for j in jobs if qc[(j[0],j[1])]["pct"] < 97],
                 key=lambda j: qc[(j[0],j[1])]["pct"])[:16]
    if not bad: break
    print(f"re-voice round{rnd+1} bad {len(bad)} proj {100*tot_m0/tot_e0:.2f}%", flush=True)
    for job in bad:
        path = f"work/tts/p{job[0]+1:02d}c{job[1]}.wav"; bak = path + ".bak"
        if os.path.exists(path): os.replace(path, bak)
        if tts_one(job, attempt=rnd+1, force=True):
            r = whisper_chunk(job)
            print(f"asr-retry p{job[0]+1:02d}c{job[1]} {r['pct']}% was {qc[(job[0],job[1])]['pct']}%", flush=True)
            if r["pct"] > qc[(job[0],job[1])]["pct"]:
                qc[(job[0],job[1])] = r
                if os.path.exists(bak): os.remove(bak)
            else:
                os.replace(bak, path)
        elif os.path.exists(bak):
            os.replace(bak, path)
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
for pi in range(NPARA):
    if pi == INF_PARA:
        para_start[pi] = t; t += inf_dur; para_end[pi] = t; continue
    if pi == OPEN_PARA:
        para_start[pi] = t; para_end[pi] = t; continue
    para_start[pi] = t
    for ci in range(len(chunks_of(spoken[pi]))):
        chunk_start[(pi,ci)] = t; t += qc[(pi,ci)]["dur"] + 0.35
    t += 0.40; para_end[pi] = t
total = t
print(f"timeline total {total:.1f}s infomercial at {para_start[INF_PARA]:.1f}", flush=True)
chapters = [(para_start[p-1], name) for name,p in CH]
chapters.append((para_start[INF_PARA], "Paid promotion")); chapters.sort()
assert len(chapters) == 16 and chapters[6][1] == "Paid promotion" and chapters[7][1].startswith("City Center"), chapters
assert abs((para_end[INF_PARA]-para_start[INF_PARA])-inf_dur)<0.01  # paid span == inf only
def fmt(x):
    x = int(round(x)); return f"{x//60}:{x%60:02d}"
chap_str = [f"{fmt(x)} {n}" for x,n in chapters]
print("\n".join(chap_str), flush=True)

def silence(path, d, rate=24000):
    run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",
         f"anullsrc=r={rate}:cl=mono","-t",f"{d}","-c:a","pcm_s16le",path])
silence("work/tts/gap15.wav",0.35); silence("work/tts/gap40.wav",0.40)
def concat_wav(parts, out):
    lst = out + ".txt"
    open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,
         "-ar","48000","-ac","2","-c:a","pcm_s16le",out])
pre, post = [], []
for pi in range(NPARA):
    if pi in SKIP_PARAS: continue
    tgt = pre if pi < INF_PARA else post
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
        track = f"{B}/music/{BED[name2idx.get(name,8)]}.m4a"
        run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",track,
             "-t",f"{d}","-af",f"afade=t=in:d=1.5,afade=t=out:st={max(d-1.5,0)}:d=1.5",
             "-ar","48000","-ac","2","-c:a","pcm_s16le",seg])
    bed_parts.append(seg)
concat_wav(bed_parts, "work/bed.wav")
drop = None
for (pi,ci),r in qc.items():
    ws = [norm(w["w"]) for w in r["words"]]
    for k in range(len(ws)-5):
        if ws[k:k+6] == ["it","erased","its","own","founding","name"]:
            drop = (chunk_start[(pi,ci)]+r["words"][k]["s"],
                    chunk_start[(pi,ci)]+r["words"][min(k+6,len(ws)-1)]["e"])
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
         "loudnorm=I=-14:TP=-2.0:LRA=11:print_format=json","-f","null","-"])
meas = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
print("loudnorm meas", meas, flush=True)
run(["ffmpeg","-y","-loglevel","error","-i","work/mix.wav","-af",
     f"loudnorm=I=-14:TP=-2.0:LRA=11:measured_I={meas['input_i']}:"
     f"measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:"
     f"measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=false,aresample=192000,alimiter=limit=0.794:level=false:attack=5:release=50,aresample=48000",
     "-ar","48000","-c:a","pcm_s16le","work/final-audio.wav"])
tokens = []
for pi in range(NPARA):
    if pi in SKIP_PARAS: continue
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
    inf_cues.append((para_start[INF_PARA]+g[0]*3600+g[1]*60+g[2]+g[3]/1000,
                     para_start[INF_PARA]+g[4]*3600+g[5]*60+g[6]+g[7]/1000,
                     " ".join(lines[2:])))
def group(toks):
    lines, cur = [], []
    for tk in toks:
        cur.append(tk)
        if len(" ".join(x["w"] for x in cur)) >= 38 or tk["w"].endswith((".","?","!")):
            lines.append(cur); cur = []
    if cur: lines.append(cur)
    return lines
pre_t = [x for x in tokens if x["e"] <= para_start[INF_PARA]+0.5]
post_t = [x for x in tokens if x["s"] >= para_end[INF_PARA]-0.5]
cues = [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(pre_t)]
cues += [(s,e,txt,None) for s,e,txt in inf_cues]
cues += [(l[0]["s"],l[-1]["e"]," ".join(x["w"] for x in l),l) for l in group(post_t)]
cues.sort(key=lambda c:c[0])
# CURE captions: overlaps0, min>=0.8s, cps<=25 (merge flash, split fast,
# extend into gaps, clamp). Prevention gate asserts after sanitize.
def _sanitize(cues):
    cues=[list(c) for c in sorted(cues,key=lambda c:c[0])]
    def merge(a,b):
        toks=(a[3]+b[3]) if (a[3] and b[3]) else (a[3] or b[3])
        return [a[0],max(a[1],b[1]),a[2]+" "+b[2],toks]
    def extend(cs):
        for i,c in enumerate(cs):
            nxt=cs[i+1][0] if i+1<len(cs) else total
            want=c[0]+max(0.8,len(c[2])/25.0)
            c[1]=min(max(c[1],want),max(c[1],nxt-0.04)) if i+1<len(cs) else min(max(c[1],want),total)
            if i+1<len(cs) and c[1]>nxt-0.04: c[1]=max(c[0]+0.2,nxt-0.04)
        return cs
    # CURE5: merge <3-word cues into neighbours (single-word cue defect)
    def merge_short(cs):
        i=0
        while len(cs)>1 and i<len(cs):
            if len(cs[i][2].split())<3:
                if i>0: cs[i-1:i+1]=[merge(cs[i-1],cs[i])]; i=max(0,i-1)
                else: cs[i:i+2]=[merge(cs[i],cs[i+1])]
            else: i+=1
        return cs
    cues=merge_short(cues)
    # resolve overlaps by merging overlapping neighbours
    i=0
    while i<len(cues)-1:
        if cues[i][1]>cues[i+1][0]+0.001:
            cues[i:i+2]=[merge(cues[i],cues[i+1])]
        else: i+=1
    cues=extend(cues)
    for _ in range(600):
        bad=[i for i,c in enumerate(cues) if c[1]-c[0]<0.8 or len(c[2])/max(c[1]-c[0],0.01)>25]
        if not bad: break
        i=bad[0]
        if i+1<len(cues): cues[i:i+2]=[merge(cues[i],cues[i+1])]
        elif i>0: cues[i-1:i+1]=[merge(cues[i-1],cues[i])]; i-=1
        else: break
        c=cues[i]
        if len(c[2])>56 and c[1]-c[0]>=1.7 and len(c[2].split())>=6:
            w=c[2].split(); h=len(w)//2
            t1=c[3][:len(c[3])//2] if c[3] else None; t2=c[3][len(c[3])//2:] if c[3] else None
            mid=c[0]+(c[1]-c[0])*len(" ".join(w[:h]))/len(c[2])
            cues[i:i+1]=[[c[0],mid-0.02," ".join(w[:h]),t1],[mid+0.02,c[1]," ".join(w[h:]),t2]]
        cues=extend(cues)
    changed=True
    while changed:
        changed=False
        for i,c in enumerate(cues):
            if len(c[2])>56 and c[1]-c[0]>=1.7 and len(c[2].split())>=6:
                w=c[2].split();h=len(w)//2
                t1=c[3][:len(c[3])//2] if c[3] else None;t2=c[3][len(c[3])//2:] if c[3] else None
                mid=c[0]+(c[1]-c[0])*len(" ".join(w[:h]))/len(c[2])
                cues[i:i+1]=[[c[0],mid-0.02," ".join(w[:h]),t1],[mid+0.02,c[1]," ".join(w[h:]),t2]]
                changed=True;break
    cues=merge_short(cues); cues=extend(cues)
    # merged-short may breach cps/min: re-merge violators, never split <3
    for _ in range(600):
        bad=[i for i,c in enumerate(cues) if c[1]-c[0]<0.8 or len(c[2])/max(c[1]-c[0],0.01)>25]
        if not bad: break
        i=bad[0]
        if i+1<len(cues): cues[i:i+2]=[merge(cues[i],cues[i+1])]
        elif i>0: cues[i-1:i+1]=[merge(cues[i-1],cues[i])]
        else: break
        cues=extend(cues)
    cues=merge_short(cues)
    return [tuple(c) for c in cues]
cues=_sanitize(cues)
_ov=sum(1 for i in range(len(cues)-1) if cues[i][1]>cues[i+1][0]+0.001)
_mind=min(c[1]-c[0] for c in cues); _maxcps=max(len(c[2])/(c[1]-c[0]) for c in cues)
_minw=min(len(c[2].split()) for c in cues)
print(f"caption gate cues {len(cues)} overlaps {_ov} min {_mind:.2f} maxcps {_maxcps:.1f} minwords {_minw}",flush=True)
assert _ov==0 and _mind>=0.8 and _maxcps<=25.01 and _minw>=3, f"SEND_BACK captions ov{_ov} min{_mind} cps{_maxcps} minwords{_minw}"
def srt_t(x):
    ms = int(round(x*1000))
    return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
def ass_t(x):
    cs = int(round(x*100)); return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
with open(f"{OUT}/ep54-captions-with-infomercial.srt","w") as f:
    for i,(s,e,txt,_) in enumerate(cues,1):
        f.write(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n{txt}\n\n")
with open("work/captions.ass","w") as f:
    f.write("[Script Info]\nTitle: ep54 captions word-for-word size60\n"
            "ScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
            "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,"
            "&H90000000,-1,0,0,0,100,100,0,0,3,6,0,2,40,40,36,1\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    _ass_events=0
    for s,e,txt,toks in cues:
        if s>=para_start[INF_PARA]-0.05 and e<=para_end[INF_PARA]+0.05:
            continue  # single layer: infomercial baked captions only
        _ass_events+=1
        if toks:
            for k in range(len(toks)):
                st = toks[k]["s"]; en = toks[k+1]["s"] if k+1 < len(toks) else e
                if en <= st: en = st+0.04
                f.write(f"Dialogue: 0,{ass_t(st)},{ass_t(en)},Default,,0,0,0,,"
                        f"{' '.join(x['w'] for x in toks[:k+1])}\n")
        else:
            f.write(f"Dialogue: 0,{ass_t(s)},{ass_t(e)},Default,,0,0,0,,{txt}\n")
print(f"captions cues {len(cues)} last {cues[-1][1]:.1f} total {total:.1f}", flush=True)
assert _ass_events>0  # double-caption gate: no ASS event inside inf span (skipped above)
from PIL import Image, ImageFilter
_vis_path = f"{B}/visuals.json"
vis = json.load(open(_vis_path)) if os.path.exists(_vis_path) else {"meta": {}, "chapters": {}}
vis.setdefault("meta", {}); vis.setdefault("chapters", {})
print(f"bundle visuals.json {'present' if os.path.exists(_vis_path) else 'ABSENT manifest-only'} meta {len(vis['meta'])} chapters {len(vis['chapters'])}", flush=True)
_fetch_last=[0.0]; _fetch_429=[0]
def fetch(url, path):
    # CURE4: paced fetch (1280px thumbs), skip-on-429 (no retry storm)
    for _try in range(2):
        _gap=1.6 if "wikimedia.org" in url else 0.35
        _wait=_gap-(time.time()-_fetch_last[0])
        if _wait>0: time.sleep(_wait)
        _fetch_last[0]=time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent":"ClosedForBusinessEp54/1.0 (documentary; contact via github lentjay-AI-tech)"})
            open(path,"wb").write(urllib.request.urlopen(req, timeout=60).read()); return True
        except Exception as _e:
            if "429" in str(_e):
                _fetch_429[0]+=1; print("fetch 429 skip",url[:90],flush=True); return False
            if _try==1:
                print("fetch fail skip",str(_e)[:100],flush=True); return False
            print("fetch retry",_try,str(_e)[:100],flush=True); time.sleep(5)
    return False
# CURE4 visuals (Ken Burns seat): pre-seeded >=270 asset manifest in repo
# (scripts/cfb_ep53/visual-manifest.json) so render is not live-dependent;
# resume-cursor live top-up only if pool<270, 120-300s 429 cooldown, cursor
# never restarts (no duplicate passes). repeat<=4 / no repeat <600s /
# chapter-openings distinct / chapter_fit>=85, bans on title/tags/credit
# ONLY (not description), full-frame crop-fill (no pillarbox).
BAN=("apple store","apple inc","police","palm","citywalk","select city","meny",
     "florida","strip mall","norway","norwegian","tehran","mitsukoshi","vantaa",
     "saket","dadeland","paradise beach","indiatlantic","shoprite",
     "hudson","snow","becky","cafe","parking","toronto","santa","neon",
     "garage","pipes","pipe","plumbing","dog","hitter","store closing",
     "closing down sale","bed bath","british home stores","galeria",
     "franklin farm","christmas in","holiday window","xmas",
     # CURE5 legible-text purge: profanity/foreign/wrong-brand signage
     "bershka","miniso","hinterleiter","xpect","bellbowrie","mabley","venta",
     "castle","polar","graffiti","boarded","fuck","shit","bitch","chinese",
     "hong kong","shenzhen","sweden","netherlands","utrecht","rotterdam",
     "brighton","london road","berlin","karstadt","panamá","asunción",
     "brasilia","hamilton ontario","allentown","hess brothers","cromwell",
     "vases","rock arch","aeon","wing on","wellcome supermarket","guangfu",
     "aldi","dhl","teddy bear","red owl","(house)","log building","kisatchie",
     "tip tray","co-op department","centro comercial","mariscal",
     "hoog catharijne","markthal","hk np","hk sw","grocery",
     # CURE6 defect purge (judge cure5 SEND_BACK visuals84-86)
     "mall of america","dollar tree","kohl","dublin","abdalla","circle food","food circle",
     "myer","gingerbread","bench","logo","column","fruit","produce","vegetable","café",
     "coffee","masked","face mask","covid","pandemic","military","usns","munitions","navy",
     "air force","u.s. army","sailor","iraq","tesco","bangkok","phuket","poznan","guangzhou",
     "hachioji","cotabato","tagbilaran","lynnmall","arran mall","catharines","isarcenter",
     "gum shopping","dos mares","dlt department","flower mall","usda","entomology","calculator",
     "oil on canvas","coal company","law enforcement","tornado","george floyd","discount tire",
     "bookstore","micro living","general custer","backplate","color checker","boundary house",
     "rowhouse","cornerstore","piggly","supermarket","publix","karaoke","crystal bridge restaurant",
     "brown-hayes","nlrb","prospectus","pan american airways","fema","skinner meat","meat packing",
     "railway express truck","kenworth","factory truck","pickup truck","american dream mall",
     "centenial plaza","clearview mall","cordoba shopping","fisherman's wharf","mid city mall",
     "north riverside","pacsun","millenia","the bay christmas","empty lot","hampstead mall",
     "antique mall","courthouse tower","amc movie","food court","bloomingdale trail",
     "woolworth building","protest, columbus","photocopy of","floor plan","yerevan","hyundai department",
     "tokyu","busan lotte","cebit","cuecat","bunnings","oldsmobile","launch pad","beverly hills polo",
     "europe","european","cityscape","skyline","cathedral","kmart (closing)","closing) - tabb",
     # CURE7 defect purge (judge cure6 SEND_BACK visuals78-89): stairs/elevator/
     # ceiling/red-ball/rock-wall/climbing/parcel + Lancome repeat + dark/dirt openings
     "stair","elevator","escalator","ceiling","red ball","rock wall","climbing","parcel",
     "lancome","lanc\u00f4me","eastland mall","dirt","dark floor","construction","basement",
     # CURE9 defect purge (judge cure8 SEND_BACK 3/3 visuals84-88 fit85.4):
     # bar/rock-arch/Target-COVID/Spanish-VENTA/Woolworth-mausoleum/ACE/
     # European-painting/ceiling/flooded/scanner-closeup subjects+brands
     "woolworth","bellotto","dresden","zwinger","sotheby","painting","mausoleum",
     "cemetery","tomb","ace hardware","rock arch","natural arch","arches","se vende",
     "flood","barcode-hand-scanner","hand scanner",
     "executive offices","oak molding","southglenn","primark","express store",
     # CURE10 defect purge (judge cure9 PASS92 SEND_BACK89/88 visuals84-91):
     # pink-house debt, antique register, Edwardian Christmas, vintage-car
     # takeover, generic mall/office, JCPenney/Rio Grande repeats
     "rio grande","albuquerque","new mexico","penney","jcpenney","office",
     "antique","christmas shoppers","1898","edwardian","vintage car",
     "classic car","crested butte","ski season","small, redecorated",
     "markthal","rotterdam","phuket","clearview mall","american dream","giovanni","randall park")
BAN_SLUGS={"department-store-era","barcode-checkout","target-store",
 # CURE6 bundle purge: logo card + profanity/boarded Kmart bundle asset +
 # generic/wrong-subject bundle slugs (skyline/Walmart/Hudson/modern aerial)
 "gold-circle-logo","kmart-empty-interior","columbus-today",
 "liquidation-sale","shopping-mall-1970s","store-aisle-era","stockroom-era",
 "toronto-takeover"}
CAP1=("liquidation-sale",)
_meta_text={}; _tag={}
_DENY_RE=re.compile(r"\b(cat|kitten|bench|house|houses|door|doorway|mask|masked|cafe|owl|tank|hotel|bar|tavern|pub|saloon|ace|edwardian)\b|\b202[0-2]\b|202[0-2]-\d{2}-\d{2}|\b202[0-2]\d{4}\b")  # cure9 bar/ACE/COVID-era dates
def _banned(t):
    x=(t+" "+_meta_text.get(t,"")).lower()
    return (t in BAN_SLUGS or any(b in x for b in BAN) or bool(_DENY_RE.search(x))
            or any(ord(c)>0x2e7f for c in t))  # CJK signage = foreign-sign gate
vis_credits=[]
import urllib.parse as _up

_CHQ={
 "Cold Open":[("Lazarus department store Columbus",["lazarus"]),("Columbus Ohio downtown historic",["columbus"]),("department store building",["department store"])],
 "One Room in Columbus, 1851":[("Columbus Ohio downtown historic",["columbus"]),("Ohio main street historic",["ohio","main street"]),("department store building historic",["department store"])],
 "The Flagship on High Street":[("Lazarus department store",["lazarus"]),("department store building",["department store"]),("Columbus Ohio downtown",["columbus"])],
 "Shillito and the Yacht":[("department store building historic",["department store"]),("Bloomingdale's store building",["bloomingdale"]),("Filene's department store",["filene"])],
 "Federated's First President":[("Federated Department Stores",["federated"]),("Lazarus department store",["lazarus"]),("department store building",["department store"])],
 "Suburbs and the Last Rival Standing":[("shopping mall interior",["mall"]),("shopping plaza Ohio",["plaza","shopping center"]),("department store interior",["department store","interior"])],
 "City Center: Downtown's Last Bet":[("Columbus City Center mall",["city center","columbus"]),("shopping mall interior",["mall"]),("downtown Columbus Ohio",["columbus","downtown"])],
 "The Rival Federated Bought":[("Macy's Herald Square",["macy"]),("Federated Department Stores",["federated"]),("department store building",["department store"])],
 "Project Hyphen":[("Macy's department store",["macy"]),("Lazarus department store",["lazarus"]),("department store sign",["department store","sign"])],
 "The Flagship Closes, 2004":[("Lazarus department store Columbus",["lazarus"]),("closed department store",["closed","vacant","empty"]),("Columbus Ohio downtown",["columbus"])],
 "Project Star: The Sixth of March, 2005":[("Macy's department store sign",["macy"]),("Lazarus department store",["lazarus"]),("department store sign",["department store","sign"])],
 "What Became of the Places":[("former department store",["former","department store"]),("empty shopping mall",["empty","mall"]),("vacant storefront downtown",["vacant","storefront"])],
 "The Human Ledger":[("department store window display",["window display","department"]),("Christmas window display department store",["christmas","window"]),("Lazarus department store",["lazarus"])],
 "Dress Rehearsal for America's Store Names":[("Macy's Herald Square",["macy"]),("Bloomingdale's store building",["bloomingdale"]),("department store building",["department store"])],
 "What Lazarus Proved":[("Lazarus department store Columbus",["lazarus"]),("Columbus Ohio downtown",["columbus"]),("department store building",["department store"])],
}
_FIT={"Cold Open":["lazarus","columbus","department store"],
 "One Room in Columbus, 1851":["columbus","lazarus","department store","main street","ohio"],
 "The Flagship on High Street":["lazarus","department store","columbus","christmas window","window display"],
 "Shillito and the Yacht":["department store","bloomingdale","filene","lazarus","federated"],
 "Federated's First President":["federated","lazarus","department store","bloomingdale","filene"],
 "Suburbs and the Last Rival Standing":["mall","plaza","department store","shopping center","lazarus"],
 "City Center: Downtown's Last Bet":["city center","mall","columbus","downtown","department store","plaza"],
 "The Rival Federated Bought":["macy","federated","bloomingdale","filene","department store"],
 "Project Hyphen":["macy","lazarus","federated","department store"],
 "The Flagship Closes, 2004":["lazarus","columbus","department store","closed","vacant","empty","former"],
 "Project Star: The Sixth of March, 2005":["macy","lazarus","federated","department store"],
 "What Became of the Places":["former","vacant","empty","abandoned","dead mall","mall","department store","columbus"],
 "The Human Ledger":["lazarus","christmas","window","department store","columbus"],
 "Dress Rehearsal for America's Store Names":["macy","bloomingdale","filene","federated","department store"],
 "What Lazarus Proved":["lazarus","columbus","department store","federated","macy"]}
def _series(t): return re.sub(r'[^a-z ]','',re.sub(r'\d+','',t.lower())).strip()
_series_n={}; _seen_url=set()
for _t in list(vis["meta"]): _series_n[_series(_t)]=_series_n.get(_series(_t),0)+1
_429={"commons":0,"openverse":0}
def _get_json(_u,src):
    for _try in range(2):
        try:
            _req=urllib.request.Request(_u,headers={"User-Agent":"ClosedForBusinessEp54/1.0 (documentary; contact via github lentjay-AI-tech)"})
            _d=json.load(urllib.request.urlopen(_req,timeout=60))
            if isinstance(_d,dict) and _d.get("error"):
                print(src,"api-busy",str(_d["error"])[:100],flush=True); _429[src]+=1; return {}
            return _d
        except Exception as _e:
            print(src,"retry",_try,type(_e).__name__,str(_e)[:100],flush=True)
            if "429" in str(_e): _429[src]+=1; return {}
            time.sleep(5)
    return {}
def _accept(_t,_url,_text,_ch):
    if _t in _tag: _tag[_t].add(_ch); return False
    if not _t or not _url or _url in _seen_url or _t in vis["meta"]: return False
    if _series_n.get(_series(_t),0)>=3: return False
    _meta_text[_t]=_text
    if _banned(_t): del _meta_text[_t]; return False
    vis["meta"][_t]={"url":_url}; _seen_url.add(_url)
    _series_n[_series(_t)]=_series_n.get(_series(_t),0)+1
    _tag.setdefault(_t,set()).add(_ch); return True
def _commons(_ch,_q,_keys):
    _u=("https://commons.wikimedia.org/w/api.php?action=query&format=json"
        "&generator=search&gsrnamespace=6&gsrlimit=100&prop=imageinfo"
        "&iiprop=url|extmetadata|size&iiurlwidth=1280&gsrsearch="
        +_up.quote(_q+" filetype:bitmap"))
    _data=_get_json(_u,"commons"); _acc=0
    for _pg in (_data.get("query",{}).get("pages",{}) or {}).values():
        if _acc>=7: break
        _t=_pg.get("title","").replace("File:","")
        _ii=(_pg.get("imageinfo") or [{}])[0]; _em=_ii.get("extmetadata",{}) or {}
        _lic=str((_em.get("LicenseShortName",{}) or {}).get("value",""))
        _desc=re.sub("<[^>]+>"," ",str((_em.get("ImageDescription",{}) or {}).get("value","")))[:400]
        _artist=re.sub("<[^>]+>","",str((_em.get("Artist",{}) or {}).get("value","")))[:80]
        _text=(_desc+" "+_artist+" "+_lic).lower()
        if not _ii.get("thumburl"): continue
        if any(x in _lic for x in ("NC","ND","SA")): continue
        if not any(x in _lic for x in ("CC0","Public domain","CC BY","PD")): continue
        if _ii.get("width",0)<800 or _ii.get("height",0)<400: continue
        if not any(k in (_t+" "+_text).lower() for k in _keys): continue
        if _accept(_t,_ii["thumburl"],(_artist+" "+_lic).lower(),_ch):
            _acc+=1; vis_credits.append(f"{_t} — {_lic} — {_artist} (Wikimedia Commons)")
    print(f"commons [{_ch}] {_q}: +{_acc} pool {len(vis['meta'])}",flush=True); return _acc
def _openverse(_ch,_q,_keys):
    _u=("https://api.openverse.org/v1/images/?page_size=50&license_type=commercial"
        "&filter_dead=false&q="+_up.quote(_q))
    _data=_get_json(_u,"openverse"); _acc=0
    for _r in _data.get("results",[]) or []:
        if _acc>=7: break
        _t=str(_r.get("title") or "")[:90]; _url=_r.get("url") or ""
        _tags=" ".join(str(x.get("name","")) for x in (_r.get("tags") or []))
        _text=(_tags+" "+str(_r.get("creator") or "")+" "+str(_r.get("license") or "")).lower()
        if str(_r.get("license") or "").lower() not in ("cc0","by","pdm"): continue
        if (_r.get("width") or 0)<800 or ((_r.get("height") or 9999)<400): continue
        if not any(k in (_t+" "+_text).lower() for k in _keys): continue
        if _accept(_t,_url,_text,_ch):
            _acc+=1; vis_credits.append(f"{_t} — {_r.get('license','CC')} — {_r.get('creator','')} (Openverse)")
    print(f"openverse [{_ch}] {_q}: +{_acc} pool {len(vis['meta'])}",flush=True); return _acc

_seeded=0
# Ep53 visual-manifest pool (321 Lazarus/Federated/Macy's/department-store
# titles) reused; Ep53 chapter tags remapped to Ep54 chapters, plus
# title-keyword tagging so every Ep54 chapter has a tagged pool.
_REMAP={"Cold Open":["Cold Open"],
 "The Empire That Built It":["Cold Open","One Room in Columbus, 1851","The Flagship on High Street","Federated's First President","What Lazarus Proved"],
 "The Discount Threat":[], "Founded 1967":["Suburbs and the Last Rival Standing","City Center: Downtown's Last Bet"],
 "The Seventies Spread":["Suburbs and the Last Rival Standing","City Center: Downtown's Last Bet","What Became of the Places"],
 "Outgunned in the Middle":[], "The Barcode Coup":[], "The Worthington Machine":[],
 "Christmas, Staff and Circulars":["The Flagship on High Street","The Human Ledger"],
 "The Ground Target Took":[],
 "The Trap Closes":["The Rival Federated Bought","Project Hyphen","Project Star: The Sixth of March, 2005","Dress Rehearsal for America's Store Names"],
 "The Six-Billion-Dollar Debt":["The Rival Federated Bought","Dress Rehearsal for America's Store Names"],
 "The Takeover Battle":["The Rival Federated Bought","Project Hyphen","Project Star: The Sixth of March, 2005","Dress Rehearsal for America's Store Names"],
 "Liquidation Autumn":["The Flagship Closes, 2004","Project Star: The Sixth of March, 2005","What Became of the Places"],
 "The Stores Became Hills":["What Became of the Places","Project Star: The Sixth of March, 2005"],
 "Aftershocks":["What Became of the Places","The Flagship Closes, 2004"],
 "What Might Have Been":["The Human Ledger","What Lazarus Proved","The Flagship on High Street"],
 "Share of Trust":["Cold Open","The Human Ledger","What Lazarus Proved","One Room in Columbus, 1851"],
 "What Gold Circle Proved":["What Lazarus Proved","Cold Open","Federated's First President"]}
_KWTAG=[("lazarus",["Cold Open","One Room in Columbus, 1851","The Flagship on High Street","Federated's First President","Project Hyphen","The Flagship Closes, 2004","Project Star: The Sixth of March, 2005","The Human Ledger","What Lazarus Proved"]),
 ("macy",["The Rival Federated Bought","Project Hyphen","Project Star: The Sixth of March, 2005","What Became of the Places","Dress Rehearsal for America's Store Names"]),
 ("federated",["Federated's First President","The Rival Federated Bought","Project Hyphen","Project Star: The Sixth of March, 2005"]),
 ("bloomingdale",["Shillito and the Yacht","Federated's First President","The Rival Federated Bought","Dress Rehearsal for America's Store Names"]),
 ("filene",["Shillito and the Yacht","Federated's First President","The Rival Federated Bought","Dress Rehearsal for America's Store Names"]),
 ("columbus",["Cold Open","One Room in Columbus, 1851","The Flagship on High Street","City Center: Downtown's Last Bet","What Became of the Places","The Human Ledger","What Lazarus Proved"]),
 ("city center",["City Center: Downtown's Last Bet"]),
 ("christmas",["The Flagship on High Street","The Human Ledger"]),
 ("window display",["The Flagship on High Street","The Human Ledger"]),
 ("mall",["Suburbs and the Last Rival Standing","City Center: Downtown's Last Bet","What Became of the Places"]),
 ("plaza",["Suburbs and the Last Rival Standing","City Center: Downtown's Last Bet","What Became of the Places"]),
 ("department store",["Cold Open","One Room in Columbus, 1851","The Flagship on High Street","Shillito and the Yacht","Federated's First President","Suburbs and the Last Rival Standing","The Rival Federated Bought","Project Hyphen","The Flagship Closes, 2004","Project Star: The Sixth of March, 2005","The Human Ledger","Dress Rehearsal for America's Store Names","What Lazarus Proved"])]
def _ep54_tags(title, ep53_chapters):
    tags=set()
    for _c in ep53_chapters or []: tags.update(_REMAP.get(_c,[]))
    _x=title.lower()
    for _k,_cs in _KWTAG:
        if _k in _x: tags.update(_cs)
    return tags
_manifest_candidates=["scripts/cfb_ep53/visual-manifest.json",
 os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","cfb_ep53","visual-manifest.json")]
_manifest_path=next((p for p in _manifest_candidates if os.path.exists(p)),_manifest_candidates[0])
if os.path.exists(_manifest_path):
    for _a in json.load(open(_manifest_path)):
        _t=_a["title"]; _tags=_ep54_tags(_t,_a.get("chapters",[]))
        if _t in vis["meta"]:
            for _ch in _tags: _tag.setdefault(_t,set()).add(_ch)
            continue
        _meta_text[_t]=(_a.get("credit","")+" "+_a.get("source","")).lower()
        if _banned(_t):
            del _meta_text[_t]; print("MANIFEST BANNED",_t,flush=True); continue
        vis["meta"][_t]={"url":_a["url"]}; _seen_url.add(_a["url"])
        _series_n[_series(_t)]=_series_n.get(_series(_t),0)+1
        for _ch in _tags: _tag.setdefault(_t,set()).add(_ch)
        vis_credits.append(f"{_t} \u2014 {_a['license']} \u2014 {_a['credit']} ({_a['source']})")
        _seeded+=1
print(f"visual manifest seeded {_seeded} pool {len(vis['meta'])}",flush=True)
assert _seeded>=200 or len(vis["meta"])>=230, f"SEND_BACK visual manifest seeded {_seeded}<200 and pool {len(vis['meta'])}<230 pre-encode abort"
_tasks=[("commons",_commons,_ch,_q,_keys) for _ch,_qs in _CHQ.items() for _q,_keys in _qs]
_tasks+=[("openverse",_openverse,_ch,_q,_keys) for _ch,_qs in _CHQ.items() for _q,_keys in _qs]
_cursor=0; _cooldowns=0
while _cursor<len(_tasks) and len(vis["meta"])<270:  # cure10: no live top-up at/above 270 (defect re-entry risk)
    _src,_fn,_ch,_q,_keys=_tasks[_cursor]
    _r429=_429[_src]; _fn(_ch,_q,_keys)
    if _429[_src]>_r429:
        _cooldowns+=1; _cd=min(300,120*_cooldowns)
        print(f"{_src} 429 cooldown {_cd}s resume cursor {_cursor}/{len(_tasks)} pool {len(vis['meta'])}",flush=True)
        time.sleep(_cd)
        _r429=_429[_src]; _fn(_ch,_q,_keys)
        if _429[_src]>_r429: print(f"{_src} 429 after cooldown: skip cursor {_cursor}",flush=True)
    _cursor+=1; time.sleep(2.5)
print(f"sourcing cursor {_cursor}/{len(_tasks)} cooldowns {_cooldowns} pool {len(vis['meta'])} 429s {_429}",flush=True)
print(f"visual expansion candidates {len(vis_credits)} pool {len(vis['meta'])}",flush=True)
img_path={}; _seen_hash={}
for title,m in list(vis["meta"].items()):
    if _banned(title): print("VISUAL BANNED",title,flush=True); continue
    if not m.get("url"): continue
    h=hashlib.md5(title.encode()).hexdigest()[:10]
    raw=f"work/img/{h}.raw"; outp=f"work/img/{h}.jpg"
    try:
        if m["url"].startswith("local:"): shutil.copy(f"{B}/"+m["url"][6:],raw)
        elif not fetch(m["url"],raw): print("IMG SKIP",title,flush=True); continue
        im=Image.open(raw).convert("RGBA")
    except Exception as e:
        print("IMG FAIL",title,e,flush=True); continue
    is_logo=("logo" in title.lower() or title.lower().endswith(".svg") or "Halle" in title)
    if is_logo:
        canvas=Image.new("RGB",(2560,1440),(245,242,235)); im.thumbnail((1280,760))
        canvas.paste(im,((2560-im.width)//2,(1440-im.height)//2),im)
        _px=canvas.convert("L"); _bb=_px.point(lambda v:0 if v>200 else 255).getbbox()
        if not (_bb and _bb[0]>=600 and _bb[2]<=1960):
            print("VISUAL LOGO-SKIP bbox",title,_bb,flush=True); os.remove(raw); continue
    else:
        im=im.convert("RGB")
        _white=sum(1 for p in im.resize((64,36)).convert("L").getdata() if p>235)/2304
        if _white>0.62: print("VISUAL WHITEOUT(snow/blank)",title,round(_white,2),flush=True); os.remove(raw); continue
        scale=max(2560/im.width,1440/im.height)
        im=im.resize((int(im.width*scale)+1,int(im.height*scale)+1),Image.LANCZOS)
        x=(im.width-2560)//2; y=(im.height-1440)//2
        canvas=im.crop((x,y,x+2560,y+1440))
    _h=hashlib.sha256(canvas.resize((64,36)).convert("L").tobytes()).hexdigest()
    if _h in _seen_hash:
        print("VISUAL DUPE-HASH",title,"=",_seen_hash[_h],flush=True); os.remove(raw); continue
    _seen_hash[_h]=title; canvas.save(outp,quality=88); img_path[title]=outp; os.remove(raw)
_base_n=len(img_path)
print(f"visual pool base {_base_n} target>=200 fetch429skips {_fetch_429[0]}",flush=True)
assert _base_n>=200, f"SEND_BACK visual pool {_base_n}<200 pre-encode abort"
for ch,titles in vis["chapters"].items():
    ok=[x for x in titles if x in img_path]
    print(f"chapter {ch} bundle visuals {len(ok)}/{len(titles)}",flush=True)
PANS=[("(in_w-out_w)*t/{d}","(in_h-out_h)/2"),("(in_w-out_w)*(1-t/{d})","(in_h-out_h)/2"),
      ("(in_w-out_w)/2","(in_h-out_h)*t/{d}"),("(in_w-out_w)/2","(in_h-out_h)*(1-t/{d})"),
      ("(in_w-out_w)*t/{d}","(in_h-out_h)*t/{d}"),("(in_w-out_w)*(1-t/{d})","(in_h-out_h)*(1-t/{d})"),
      ("(in_w-out_w)*(0.25+0.5*t/{d})","(in_h-out_h)/2"),("(in_w-out_w)/2","(in_h-out_h)*(0.25+0.5*t/{d})")]
_CL=[("lazarus","lazarus"),("macy","macy"),("city center","citycenter"),("gold circle","wrongbrand"),("kmart","wrongbrand"),("hills","wrongbrand"),
 ("federated","federated"),("macy","macy"),("bloomingdale","bloomingdale"),("sears","sears"),
 ("penney","penney"),("target","target"),("columbus","columbus"),("barcode","checkout"),
 ("checkout","checkout"),("register","checkout"),("warehouse","warehouse"),
 ("distribution","warehouse"),("liquidation","closing"),("closing","closing"),
 ("empty","closing"),("vacant","closing"),("mall","mall"),("aisle","interior"),
 ("shelves","interior"),("interior","interior"),("skyline","city"),("downtown","city"),
 ("main street","city"),("christmas","christmas"),("window","window"),("logo","sign"),
 ("sign","sign"),("plaza","plaza"),("shopping","plaza"),("store","storefront")]
def _cluster(t):
    x=t.lower()
    for k,v in _CL:
        if k in x: return v
    return _series(x).split()[0] if _series(x).split() else "other"

_use={}; _log=[]; _plan=[]; _chap_open=[]; _chap_open_pairs=[]
# Chapter openings subject-true (Ep53 cure7/9/10 intent, Ep54 subjects):
# primary subject per chapter; wrong-subject brands (Gold Circle/Kmart/
# Target/JCPenney/Sears/Hills) never open and are capped; Macy's is a
# co-subject here so uncapped, but barred before its story entry.
_OPEN_SUBJ=("lazarus","federated","department store","plaza","mall","christmas",
 "window","macy","bloomingdale","filene","vacant","empty","abandoned",
 "storefront","columbus","main street","store","sign","building","downtown",
 "city center","herald square","former","closed")
_OPEN_BAD=("interior","inside","floor","construction","eastland","cloud line","ashland",
 "columbus, ohio c.","stair","elevator","escalator","ceiling","parcel","lancome",
 "penney","dirt","basement","warehouse property (whittier)","excavation","school",
 "photography department","gold circle","kmart","k-mart","target","sears","hills","waldenbooks","postcard",
 "barcode","warehouse","loading dock","logo")
def _subject_ok(t):
    x=t.lower()
    return any(k in x for k in _OPEN_SUBJ) and not any(k in x for k in _OPEN_BAD)
_OPEN9={"Cold Open":["lazarus"],
 "One Room in Columbus, 1851":["lazarus","columbus","department store"],
 "The Flagship on High Street":["lazarus","department store"],
 "Shillito and the Yacht":["department store","bloomingdale","filene","lazarus"],
 "Federated's First President":["federated","lazarus","department store"],
 "Suburbs and the Last Rival Standing":["mall","plaza","shopping center","department store"],
 "City Center: Downtown's Last Bet":["city center","mall","columbus"],
 "The Rival Federated Bought":["macy","federated","bloomingdale"],
 "Project Hyphen":["macy","lazarus","department store"],
 "The Flagship Closes, 2004":["lazarus","columbus","department store"],
 "Project Star: The Sixth of March, 2005":["macy","lazarus"],
 "What Became of the Places":["former","vacant","empty","abandoned","dead mall","mall","department store"],
 "The Human Ledger":["lazarus","christmas window","window display","department store"],
 "Dress Rehearsal for America's Store Names":["macy","bloomingdale","department store"],
 "What Lazarus Proved":["lazarus"]}
_CH_BAN={_n:("macy",) for _n in ("One Room in Columbus, 1851","The Flagship on High Street",
 "Shillito and the Yacht","Federated's First President",
 "Suburbs and the Last Rival Standing","City Center: Downtown's Last Bet")}
def _curated(t,name):
    x=t.lower()
    if not _subject_ok(t): return False
    if not any(k in x for k in _OPEN9.get(name,_OPEN_SUBJ)): return False
    if any(k in x for k in _CH_BAN.get(name,())): return False
    if name not in ("The Flagship Closes, 2004","What Became of the Places","Project Star: The Sixth of March, 2005") and any(k in x for k in ("former","vacant","empty","abandoned","dead mall")): return False
    if name not in ("The Flagship on High Street","The Human Ledger") and any(k in x for k in ("christmas","window display")): return False
    return True
_CURATED_SETS={}
def _curated_cached(t,name):
    if name not in _CURATED_SETS:
        _CURATED_SETS[name]={x for x in img_path if _curated(x,name)}
    return t in _CURATED_SETS[name]
_ALLOW={_n:[_t for _t in img_path if _curated(_t,_n)] for _n,_p in CH}
print("ep54 opening allowlist sizes",{k:len(v) for k,v in _ALLOW.items()},flush=True)
assert all(_ALLOW[_n] for _n,_p in CH), f"SEND_BACK ep54 opening supply {[k for k,v in _ALLOW.items() if not v]}"
_BRANDS=(("jcpenney",("penney","jcp")),("target",("target",)),("kmart",("kmart","k-mart")),
 ("goldcircle",("gold circle",)),("sears",("sears",)),("hills",("hills department",)))
_brand_n={}
def _brand_of(t):
    x=t.lower()
    for _b,_ks in _BRANDS:
        if any(k in x for k in _ks): return _b
    return None
def _is_fit(t,preferred,name):
    return (t in preferred or name in _tag.get(t,()) or _curated_cached(t,name)
            or any(k in t.lower() for k in _FIT.get(name,[])))
def _pick(preferred,tcur,name,chap_opening):
    opening=tcur<75; cta=tcur>=para_start[CTA_PARA]
    fit=[t for t in img_path if _is_fit(t,preferred,name)]
    ctap=[t for t in img_path if any(k in t.lower() for k in ("lazarus","macy","federated","columbus","department store"))]
    tagged=[t for t in img_path if t in preferred or name in _tag.get(t,())]
    curated=[t for t in img_path if _curated_cached(t,name)]
    pools=[tagged,fit,ctap] if cta else [tagged,fit]
    if chap_opening: pools=[curated]
    elif tcur<60: pools=[curated]
    recent=[x for x in _log if tcur-x[0]<300]
    _order=[n for n,_p in CH]
    _idx=_order.index(name) if name in _order else -1
    _reserve=set()
    for _f in _order[_idx+1:_idx+3]: _reserve.update(_ALLOW.get(_f,[]))
    def ok(t,relax=0):
        if relax<3 and not chap_opening and tcur>=60 and t in _reserve and t not in _chap_open: return False
        if _banned(t): return False
        if any(b in t.lower() for b in _CH_BAN.get(name,())): return False
        if chap_opening and not _curated_cached(t,name): return False
        if tcur<60 and not chap_opening and not _curated_cached(t,name): return False
        if _use.get(t,0)>=4: return False
        if _brand_of(t): return False  # wrong-subject brand, hard, all relax
        if any(x[1]==t and tcur-x[0]<600 for x in _log): return False
        if chap_opening and t in _chap_open: return False
        if opening and t in [x[1] for x in _log if x[0]<75]: return False
        if cta and t in [x[1] for x in _log if x[0]>=para_start[CTA_PARA]]: return False
        if any(c in t.lower() for c in CAP1) and _use.get(t,0)>=1: return False
        c=_cluster(t)
        if not chap_opening and relax<3 and sum(1 for x in recent if x[2]==c)>=(4+relax): return False
        if not chap_opening and relax<1 and _log and c==_log[-1][2]: return False
        if not chap_opening and relax<3 and sum(1 for x in recent if _series(x[1])==_series(t))>=2+relax: return False
        return True
    for relax in (0,1,2,3,4):
        for pool in pools:
            cand=[t for t in pool if ok(t,relax)]
            if cand:
                def _pen(x):
                    _p=0
                    if not chap_opening and any(_curated_cached(x,_c) for _c in _OPEN9 if _c!=name): _p+=2
                    if _brand_of(x): _p+=3
                    return _p
                _prim=_OPEN9.get(name,[])
                def _prim_rank(x):
                    _x=x.lower()
                    return next((i for i,k in enumerate(_prim) if k in _x),len(_prim))
                t=min(cand,key=lambda x:((_prim_rank(x) if chap_opening else 0),_pen(x),_use.get(x,0),
                    sum(1 for y in recent if y[2]==_cluster(x)),
                    hashlib.md5((x+name).encode()).hexdigest()))
                _use[t]=_use.get(t,0)+1
                _br=_brand_of(t)
                if _br: _brand_n[_br]=_brand_n.get(_br,0)+1
                _log.append((round(tcur,1),t,_cluster(t),name,_is_fit(t,preferred,name)))
                if chap_opening: _chap_open.append(t); _chap_open_pairs.append((name,t))
                return t
    raise AssertionError(f"SEND_BACK no visual t={tcur} {name} pool={_base_n} used={len(_use)}")
for s,e,name in chap_bounds:
    if name=="Paid promotion": _plan.append((s,e,name,0,None)); continue
    titles=[x for x in vis["chapters"].get(str(name2idx.get(name,8)),[]) if x in img_path]
    tcur,k=s,0
    _scale=1.35 if name in ("What Became of the Places","The Flagship Closes, 2004") else 1.0
    while tcur<e-0.05:
        d=min((6.0,5.0,7.0,6.0,5.0,6.0)[k%6]*_scale,e-tcur)
        _plan.append((tcur,tcur+d,name,k,_pick(titles,tcur,name,k==0)))
        tcur+=d; k+=1
_maxrep=max(_use.values()) if _use else 0
_open=[x for x in _log if x[0]<75]; _cta=[x for x in _log if x[0]>=para_start[CTA_PARA]]
_cmax=max((sum(1 for y in _log if x[0]<=y[0]<x[0]+300 and y[2]==x[2]) for x in _log),default=0)
_banned_used=[x[1] for x in _log if _banned(x[1])]
_fitpct=round(100*sum(1 for x in _log if x[4])/max(len(_log),1),1)
_gaps=[b[0]-a[0] for t in _use for a,b in zip([x for x in _log if x[1]==t],[x for x in _log if x[1]==t][1:])]
_mingap=round(min(_gaps),1) if _gaps else None
print(f"visual gate pool_base {_base_n} used {len(_use)} shots {len(_log)} maxrepeat {_maxrep} mingap {_mingap} cluster5min {_cmax} opening {len(set(x[1] for x in _open))}/{len(_open)} chap_open {len(set(_chap_open))}/{len(_chap_open)} cta {len(set(x[1] for x in _cta))}/{len(_cta)} chapter_fit_pct {_fitpct} banned {_banned_used}",flush=True)
assert _fitpct>92, f"SEND_BACK ep54 predicted chapter_fit {_fitpct}<=92 pool_base {_base_n} pre-render abort"
_chfit={}
for _x in _log: _chfit.setdefault(_x[3],[]).append(_x[4])
_chfitpct={_c:round(100*sum(_v)/len(_v),1) for _c,_v in _chfit.items()}
assert all(_v>92 for _v in _chfitpct.values()), f"SEND_BACK ep54 per-chapter predicted fit {_chfitpct} pre-render abort"
print(f"ep54 predicted fit {_fitpct} per-chapter {_chfitpct}",flush=True)
assert _maxrep<=4 and (_mingap is None or _mingap>=600) and not _banned_used, f"SEND_BACK visual gate rep{_maxrep} mingap{_mingap} banned{_banned_used}"
assert len(set(_chap_open))==len(_chap_open)==15, f"SEND_BACK chapter-opening distinct {_chap_open_pairs}"
assert len(set(x[1] for x in _open))==len(_open)>=12, "SEND_BACK opening distinct"
_open60=[x for x in _log if x[0]<60]
assert _open60 and all(_curated(x[1],x[3]) for x in _open60), f"SEND_BACK opening60 allowlist {_open60}"
assert not any("logo" in x[1].lower() or _banned(x[1]) for x in _open60), f"SEND_BACK opening60 logo/profanity {_open60}"
_chap_open_log=[x for x in _log if x[1] in _chap_open]
print(f"ep54 allowlist opening60 {len(_open60)}/{len(_open60)} chap_open {len(_chap_open)}/15 titles={_chap_open}",flush=True)
# Ep54 gates: wrong-brand cap, defect blacklist, opening subject-true
assert all(_brand_n.get(b,0)<=2 for b,_ in _BRANDS), f"SEND_BACK ep54 brand cap {_brand_n}"
_C7BAN=("stair","elevator","escalator","ceiling","red ball","rock wall","climbing","parcel","lancome")
_c7bad=[x[1] for x in _log if any(k in x[1].lower() for k in _C7BAN)]
assert not _c7bad, f"SEND_BACK ep54 blacklist {_c7bad}"
assert all(_subject_ok(t) and _curated(t,c) for c,t in _chap_open_pairs), f"SEND_BACK ep54 chap-open subject {_chap_open_pairs}"
print(f"ep54 brand_counts {_brand_n} blacklist_used {len(_c7bad)} chap_open_subject {len(_chap_open_pairs)}/15 pairs={_chap_open_pairs}",flush=True)
assert len(set(x[1] for x in _cta))==len(_cta), "SEND_BACK cta distinct"
shot_files=[]; shot_n=0
for s,e,name,k,_t in _plan:
    d=e-s
    if name=="Paid promotion":
        seg="work/shots/infomercial.mp4"
        run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4",
             "-vf","scale=1920:1080:force_original_aspect_ratio=decrease,"
                   "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p,"
                   f"tpad=stop_mode=clone:stop_duration={max(d,0):.2f}",
             "-t",f"{d:.2f}","-an","-c:v","libx264","-preset","veryfast","-crf","20","-r","24",seg])
        shot_files.append(seg); continue
    px,py=PANS[(k+name2idx.get(name,8))%len(PANS)]
    cw=(1920,2048,1792,2176)[(k+name2idx.get(name,8))%4]; chh=cw*9//16
    vf=f"crop={cw}:{chh}:x='{px.format(d=d)}':y='{py.format(d=d)}',scale=1920:1080,format=yuv420p"
    if k==0:
        label=name.upper().replace("'","").replace(":","")
        vf+=(f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
             f":text='{label}':fontsize=54:fontcolor=white:borderw=3:bordercolor=black"
             f":box=1:boxcolor=black@0.45:boxborderw=18:x=64:y=56")
    seg=f"work/shots/s{shot_n:04d}.mp4"; shot_n+=1
    run(["ffmpeg","-y","-loglevel","error","-loop","1","-framerate","24",
         "-t",f"{d}","-i",img_path[_t],"-vf",vf,"-an","-c:v","libx264",
         "-preset","veryfast","-crf","20","-r","24",seg])
    shot_files.append(seg)
print(f"shots encoded {shot_n}",flush=True)

lst = "work/shots.txt"
open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in shot_files))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,
     "-c:v","libx264","-preset","veryfast","-crf","20","-r","24",
     "-video_track_timescale","24000","work/video-1080.mp4"])
vdur = dur("work/video-1080.mp4")
print(f"video1080 dur {vdur:.1f} vs timeline {total:.1f}", flush=True)
assert abs(vdur - total) <= 3.0, f"SEND_BACK duration video {vdur:.1f} vs timeline {total:.1f}"

run(["ffmpeg","-y","-loglevel","error","-i","work/video-1080.mp4",
     "-i","work/final-audio.wav","-filter_complex",
     "[0:v]ass=work/captions.ass,scale=3840:2160:flags=lanczos,format=yuv420p[v]",
     "-map","[v]","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","28",
     "-r","24","-c:a","aac","-b:a","192k","-ar","48000","-shortest",
     "-movflags","+faststart",f"{OUT}/final-ep54-4k.mp4"])
final = f"{OUT}/final-ep54-4k.mp4"
sha = hashlib.sha256(open(final,"rb").read()).hexdigest()
probe = json.loads(run(["ffprobe","-v","error","-show_format","-show_streams",
                        "-of","json",final]).stdout)
r = run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1:print_format=json",
         "-f","null","-"])
loud = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
# Bob Katz TP guard (2026-12-26): AAC encode overshoot pushed TP to -0.24 vs
# -0.9 gate. Ceiling now -2.0 loudnorm + oversampled limiter; this loop is
# the prevention gate: re-encode audio-only with exact cut if TP still hot.
for _tp_try in range(2):
    if float(loud["input_tp"]) <= -0.9: break
    _cut = -1.3 - float(loud["input_tp"])
    print(f"TP FIX cut {_cut:.2f}dB tp={loud['input_tp']}", flush=True)
    run(["ffmpeg","-y","-loglevel","error","-i",final,"-map","0:v","-map","0:a",
         "-c:v","copy","-af",f"volume={_cut:.2f}dB,aresample=192000,alimiter=limit=0.794:level=false:attack=5:release=50,aresample=48000",
         "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",final+".tpfix.mp4"])
    os.replace(final+".tpfix.mp4", final)
    sha = hashlib.sha256(open(final,"rb").read()).hexdigest()
    probe = json.loads(run(["ffprobe","-v","error","-show_format","-show_streams","-of","json",final]).stdout)
    r = run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1:print_format=json","-f","null","-"])
    loud = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
    print("TP FIXED", sha, loud, flush=True)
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
_pkg_path = f"{B}/ep54-upload-package.json" if os.path.exists(f"{B}/ep54-upload-package.json") else f"{B}/upload-package.json"
pkg = json.load(open(_pkg_path))
assert pkg.get("channel_id") == "UCqcJIG2GMOYmv3eYwItKdqQ", pkg.get("channel_id")
assert pkg.get("playlist_id") == "PLT41D7aO35xQ", pkg.get("playlist_id")
assert "Lazarus" in pkg.get("title", ""), pkg.get("title")
pkg["chapters"] = chap_str; pkg["privacy"] = "private"
pkg["publishAt"] = "2027-01-02T01:00:00Z"
pkg["paid_promotion"] = True; pkg["ai_disclosure"] = True
pkg["made_for_kids"] = False; pkg["blockers"] = []
pkg["cta_fix"] = "2026-12-29-ep54-cta-v1"
pkg["end_screen"] = {"required": True, "window": "final_20s",
 "elements": [{"type": "playlist", "playlist_id": "PLT41D7aO35xQ"},
              {"type": "subscribe"}],
 "status": "specified_not_applied_studio_required", "hold_if_missing": True}

# METADATA CURE modelled on Ep53 2026-12-28 (judge metadata/monetization/CTA
# SEND_BACK): canonical description+pin, chapters16 incl Paid promotion,
# Scorecard first, disclosure. No Lazarus book invented (none verified in
# PACKAGE.md), so no Amazon book line; Associates disclosure kept.
_DESC = "Closed for Business — the rise and fall of the chains America grew up with. Subscribe for a new case file every night at 8PM ET.\n\nFREE first — grab the free Collapse Scorecard (5 warning signs, score any company in about 10 minutes): https://muse.ai/s/closed-for-business-downloads-72291bc9-xrt6xz4xiq0haxt/utlcafssKw5vmgkbCZSSrz3cLYppmRRUojQmrkh8HK4\nJoin the free list for release notices: https://jasons-newsletter-d9a419.beehiiv.com/\n\nLazarus was Columbus for 154 years. Founded in 1851 in a one-room men's clothing shop, it became the city's living room, helped found Federated Department Stores in 1929 — Federated's first president was Fred Lazarus Jr. — and dominated central Ohio. Then, on March 6, 2005, the company Lazarus helped create retired its founding name and converted every store to Macy's. This is the full case file.\n\nCollapse Case Files, Volume Eleven ($29): https://buy.stripe.com/fZu7sM9NXgOkg9M0rbbMQ0l\nBoardroom Blunders checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05\nVolume Eleven + Checklist bundle ($39): https://buy.stripe.com/cNi3cw2lvbu0cXA2zjbMQ0m\n\nCollapse Watch — spot the next collapse before it happens:\nDead Company Walking: The 12 Warning Signs ($29): https://buy.stripe.com/bJebJ2d090Pmg9M8XHbMQ0F\nCollapse Watch Monthly Watchlist ($12/month): https://buy.stripe.com/14A6oIgcl0Pm2iW2zjbMQ0G\nCheck My Company scored report ($49): https://buy.stripe.com/9B6aEY8JTeGc5v87TDbMQ0H\nEducation and information from public facts only — not financial advice.\n\nDisclosure: this video contains paid promotion for our own digital products. As an Amazon Associate I earn from qualifying purchases.\n\nCHAPTERS\n{chapters}\n\nNEXT EPISODE: Value City — Columbus's off-price giant, 91 years from 1917 to its 2008 liquidation.\n\nPhoto and footage credits: Wikimedia Commons / Openverse / Internet Archive (CC BY / CC BY-SA / CC0 / public domain). Full per-asset credits in the production package.\n\nNewark AI Audits — Is AI recommending your competitors instead of you? Get found by AI search: https://justjay472026.github.io/newark-ai-audits/ — call 740-258-4752\n\nNew episodes every night at 8 o'clock (8PM ET).\nWatch the full Dead Retailers playlist: https://www.youtube.com/playlist?list=PLT41D7aO35xQ"
_PIN = "FREE first — grab the free Collapse Scorecard (5 warning signs, score any company in about 10 minutes): https://muse.ai/s/closed-for-business-downloads-72291bc9-xrt6xz4xiq0haxt/utlcafssKw5vmgkbCZSSrz3cLYppmRRUojQmrkh8HK4\nCollapse Case Files, Volume Eleven ($29): https://buy.stripe.com/fZu7sM9NXgOkg9M0rbbMQ0l\nBoardroom Blunders checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05\nVolume Eleven + Checklist bundle ($39): https://buy.stripe.com/cNi3cw2lvbu0cXA2zjbMQ0m\nCollapse Watch: Dead Company Walking guide ($29) https://buy.stripe.com/bJebJ2d090Pmg9M8XHbMQ0F · Monthly Watchlist ($12/month) https://buy.stripe.com/14A6oIgcl0Pm2iW2zjbMQ0G · Check My Company report ($49) https://buy.stripe.com/9B6aEY8JTeGc5v87TDbMQ0H\nDisclosure: paid promotion for our own digital products. As an Amazon Associate I earn from qualifying purchases.\nFull Dead Retailers playlist: https://www.youtube.com/playlist?list=PLT41D7aO35xQ\nAnd if you have any ideas for new episodes, please leave a comment."
def _cure_pkg(pkg, chapters):
    assert len(chapters) == 16 and any(c.endswith("Paid promotion") for c in chapters) and any("City Center" in c for c in chapters), chapters
    pkg["description"] = _DESC.format(chapters="\n".join(chapters))
    pkg["comment_text"] = _PIN; pkg["metadata_cure"] = "2026-12-29-ep54-v1"
    d = pkg["description"]
    assert d.index("Collapse Scorecard") < d.index("buy.stripe.com")
    assert d.count("buy.stripe.com") == 6 and pkg["comment_text"].count("buy.stripe.com") == 6
    for m in ("As an Amazon Associate I earn from qualifying purchases", "PLT41D7aO35xQ", "justjay472026.github.io/newark-ai-audits"):
        assert m in d and (m in pkg["comment_text"] or "newark" in m), m
    assert pkg["comment_text"].startswith("FREE first")
    assert pkg["privacy"] == "private" and pkg["publishAt"] == "2027-01-02T01:00:00Z"
    return pkg
_cure_pkg(pkg, chap_str)
pkg["visual_credits"] = vis_credits
json.dump(pkg, open(f"{OUT}/ep54-upload-package-with-infomercial.json", "w"), indent=1)
# Thumbnail transform modelled on Ep53 cure7: CFB black+gold bottom bar
# (channel + Lazarus series bigger, bottom-left), hook white bold on big
# square-corner backgrounds, no blur behind wording, <2MB JPG. Bundle
# thumbnail.jpg is the local 1280x720 flagship photo thumb (no owner/name
# tag in it, so Ep53 owner-clone/name-tag steps do not apply); if the
# coordinator instead encrypts an already-locked 1920x1080 thumb with a
# black bottom bar, it is passed through (re-saved <2MB only).
from PIL import ImageDraw as _IDraw, ImageFont as _IFont
def _ep54_thumbnail(src, dst):
    im = Image.open(src).convert("RGB"); W0, H0 = im.size
    _bottom = [im.getpixel((x, H0 - 5)) for x in range(0, W0, max(1, W0 // 32))]
    _black_frac = sum(1 for c in _bottom if sum(c) < 60) / max(len(_bottom), 1)
    if W0 >= 1920 and H0 >= 1080 and _black_frac > 0.8:
        im = im.resize((1920, 1080), Image.LANCZOS)
        for q in (90, 84, 78, 70):
            im.save(dst, quality=q)
            if os.path.getsize(dst) < 2_000_000: break
        assert os.path.getsize(dst) < 2_000_000, "SEND_BACK ep54 thumb >=2MB"
        print(f"ep54 thumbnail passthrough locked {W0}x{H0} bytes {os.path.getsize(dst)}", flush=True)
        return {"mode": "passthrough-locked", "bytes": os.path.getsize(dst),
                "hook": "as supplied", "bottom_bar": "as supplied black"}
    # cover-crop source photo to 1920x1080
    scale = max(1920 / W0, 1080 / H0)
    im = im.resize((int(W0 * scale) + 1, int(H0 * scale) + 1), Image.LANCZOS)
    x = (im.width - 1920) // 2; y = (im.height - 1080) // 2
    im = im.crop((x, y, x + 1920, y + 1080)); W, H = im.size
    d = _IDraw.Draw(im)
    _fp = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    def font(sz): return _IFont.truetype(_fp, max(10, int(sz)))
    def fit(text, maxw, sz):
        while sz > 20:
            f = font(sz)
            if d.textlength(text, font=f) <= maxw: return f
            sz -= 6
        return font(sz)
    # hook: 2 big square-corner blocks, white bold, top-left over sky/photo
    lines = [("154 YEARS.", (10, 10, 10)), ("(ERASED)", (190, 10, 10))]
    bx0, bx1 = 24, 1020; bh = 230; by = 24
    for text, bg in lines:
        d.rectangle([bx0, by, bx1, by + bh], fill=bg, outline=(212, 175, 55), width=6)
        f = fit(text, (bx1 - bx0) - 60, 215)
        tw = d.textlength(text, font=f); asc, desc = f.getmetrics()
        d.text((bx0 + ((bx1 - bx0) - tw) / 2, by + (bh - (asc + desc)) / 2), text, font=f,
               fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
        by += bh
    # CFB black+gold bottom bar, channel + series bigger bottom-left
    bar_y = 800
    d.rectangle([0, bar_y, W, H], fill=(0, 0, 0))
    d.rectangle([0, bar_y, W, bar_y + 10], fill=(212, 175, 55))
    d.text((32, bar_y + 28), "CLOSED FOR BUSINESS", font=fit("CLOSED FOR BUSINESS", 1000, 58), fill=(212, 175, 55))
    d.text((30, bar_y + 100), "Lazarus", font=fit("Lazarus", 1000, 118), fill=(255, 255, 255),
           stroke_width=2, stroke_fill=(0, 0, 0))
    _rt = "NEW EPISODES 8PM ET"; _rf = fit(_rt, 700, 44)
    d.text((W - 32 - d.textlength(_rt, font=_rf), bar_y + 150), _rt, font=_rf, fill=(212, 175, 55))
    assert im.getpixel((20, 1050)) == (0, 0, 0), "SEND_BACK ep54 bottom bar not black"
    assert im.size == (1920, 1080), f"SEND_BACK ep54 thumb size {im.size}"
    for q in (90, 84, 78, 70):
        im.save(dst, quality=q)
        if os.path.getsize(dst) < 2_000_000: break
    assert os.path.getsize(dst) < 2_000_000, "SEND_BACK ep54 thumb >=2MB"
    print(f"ep54 thumbnail gate size {os.path.getsize(dst)} hook white-on-square bottom black+gold", flush=True)
    return {"mode": "transform-local-photo", "bytes": os.path.getsize(dst),
            "hook": "154 YEARS. (ERASED) white bold square backgrounds",
            "bottom_bar": "black+gold CLOSED FOR BUSINESS / Lazarus"}
_thumb_src = f"{B}/ep54-thumbnail-final.jpg" if os.path.exists(f"{B}/ep54-thumbnail-final.jpg") else f"{B}/thumbnail.jpg"
_thumb_gate = _ep54_thumbnail(_thumb_src, f"{OUT}/ep54-thumbnail-final.jpg")
qc_out = {"sha256":sha,"duration_s":float(probe["format"]["duration"]),
          "size":os.path.getsize(final),"asr_pct":asr_pct,
          "loudnorm_input_i":loud["input_i"],"loudnorm_input_tp":loud["input_tp"],
          "chapters":chap_str,"infomercial_at_s":round(para_start[INF_PARA],2),
          "caption_cues":len(cues),"shots":shot_n,
          "visuals":len(img_path),"visuals_used":len(_use),"visual_max_repeat":_maxrep,
          "caption_overlaps":_ov,"caption_min_words":_minw,"caption_min_s":round(_mind,3),"caption_max_cps":round(_maxcps,2),
          "visual_credits":vis_credits,
          "tts_model":working[0][0] if working[0] else "cached",
          "tts_engine":(lambda es: es[0] if len(es)==1 else "+".join(es))(
              sorted({json.load(open(f"work/tts/p{pi+1:02d}c{ci}.wav.vf.json"))["engine"]
                      for pi,ci,_t in jobs})),
          "tts_voice":"Orus","tts_reuse_run_id":_reuse,"tts_revoice_count":_synth_calls[0],
          "cluster_max_5min":_cmax,"opening_distinct":len(set(x[1] for x in _open)),
          "opening_shots":len(_open),"cta_distinct":len(set(x[1] for x in _cta)),
          "cta_shots":len(_cta),"chapter_fit_pct":_fitpct,"banned_used":_banned_used,
          "visual_pool_base":_base_n,"min_repeat_gap_s":_mingap,
          "chapter_opening_distinct":len(set(_chap_open)),"chapter_opening_shots":len(_chap_open),
          "visual_manifest_seeded":_seeded,"ep54_brand_counts":dict(_brand_n),"ep54_blacklist_used":_c7bad,"ep54_chapter_opening_subject":len(_chap_open_pairs),"ep54_thumbnail_gate":_thumb_gate,"ep54_predicted_fit_pct":_fitpct,"ep54_per_chapter_fit_pct":_chfitpct,"ep54_chapter_openings":_chap_open_pairs,"ep54_opening60_allowlist":len(_open60),"ep54_opening60_titles":[x[1] for x in _open60],"ep54_chapter_opening_titles":_chap_open,"sourcing_cursor":_cursor,
          "sourcing_cooldowns":_cooldowns,"fetch_429_skips":_fetch_429[0],
          "shot_log":_log,
          "streams":[(s["codec_type"],s.get("width"),s.get("height"))
                     for s in probe["streams"]]}
json.dump(qc_out, open(f"{OUT}/qc.json","w"), indent=1)
print("QC", json.dumps(qc_out), flush=True)
assert abs(float(loud["input_i"]) + 14) <= 0.6 and float(loud["input_tp"]) <= -0.9
print("RENDER DONE", flush=True)
