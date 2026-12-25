#!/usr/bin/env python3
# === 4K UPLOAD GATE (owner 2026-12-13 22:46 EST) — wired the right way: exact 3840x2160/2160x3840 ffprobe-verified, non-4K direct-converts or HOLD, never bypass. Do not remove. ===
import os as _os4k, sys as _sys4k
_sys4k.path.insert(0, _os4k.path.expanduser('~/workspace/pipeline-core'))
try:
    import upload_4k_guard as _g4k; _g4k.install()
except Exception:
    if _os4k.path.isdir(_os4k.path.expanduser('~/workspace/pipeline-core')): raise
import json, os, subprocess, sys, re, hashlib
from datetime import datetime, timedelta, timezone

KEY = sys.argv[1]
CFG = {
 "truths1": dict(src="truths1.mp4", thumb="truths1.jpg", token_env="YT_TOKEN_U10MT_JSON", money=False,
   title="Astra Read the PIN? Truth vs the 75M-View Hype", thumb_score=92,
   first="Subscribe — Under 10 Minute Truths breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Seventy five million views"),(60,"What Astra actually is"),(105,"Claim one, the PIN"),(225,"Claim two, the shredded documents"),(345,"Lip reading and the hidden die"),(405,"The pattern"),(465,"The numbers"),(510,"Label everything")], est=522),
 "truths2": dict(src="truths2.mp4", thumb="truths2.jpg", token_env="YT_TOKEN_U10MT_JSON", money=False,
   title="It Read My Pen. The Astra Tests That Actually Held Up", thumb_score=93,
   first="Subscribe — Under 10 Minute Truths breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"The clip nobody argued about"),(50,"Handwriting from pen motion"),(160,"The car fault from sound"),(260,"Party tricks, real skills"),(360,"Strong pattern matcher, weak oracle"),(435,"The numbers"),(495,"What you actually do")], est=521),
 "money1": dict(src="money1.mp4", thumb="money1.jpg", token_env="YT_TOKEN_MONEY_JSON", money=True,
   title="11x Cheaper Than Claude? Astra's $4.40 Task, Tested", thumb_score=95,
   first="Subscribe — Under 10 Minute Money breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Eleven times cheaper"),(70,"Tested Terminal-Bench math"),(160,"API pricing and caching"),(260,"Claim vs tested experiments"),(380,"The move")], est=521),
 "money2": dict(src="money2.mp4", thumb="money2.jpg", token_env="YT_TOKEN_MONEY_JSON", money=True,
   title="Can Astra Read Your Bank PIN? Claim vs Tested", thumb_score=94,
   first="Subscribe — Under 10 Minute Money breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Can it read your PIN"),(70,"PIN claim vs tested"),(170,"Shredded docs and the CNN fail"),(280,"Privacy money rules"),(380,"Cheap tasks, real risk")], est=509),
}[KEY]

VERGE_URL="https://www.theverge.com/ai-artificial-intelligence/1058449/openai-gpt-astra-surveillance-machine"
CNN_URL="https://www.cnn.com/2026/12/23/business/video/chatgpt-astra-test-digvid?cid=external-feeds_iluminar_meta"
AMAZON_LINKS=["https://amzn.to/3Wm09UF","https://amzn.to/4ABhaJv","https://amzn.to/4AxZL49"]
# Truths in-video CTA: last-8s subscribe lower-third overlay (applied in patch
# chain below; Reginald pig-cta.mp4 is Money-lane branding, never on Truths).
TRUTHS_CTA_PLAN=dict(applied=True,route="last8s_lower_third_overlay",
  plan="Last 8s lower-third 'Subscribe — claim vs tested, every week' + end screen/pinned in Studio.")

def _split_punct(tok):
    m=re.match(r"^([^\w$]*\$?)(.*?)([^\w%]*)$",tok)
    return m.group(1),m.group(2),m.group(3)

def fix_words(words,key):
    """Context-guarded ASR caption corrections + spacing-token merges.
    Merges happen BEFORE cueing so decimals/%/hyphens can never split across
    cues; ASS and SRT are both built from these same fixed cues."""
    parts=[_split_punct(w[0]) for w in words]
    cores=[p[1].lower() for p in parts]
    drop=set(); repl={}
    def ctx(i,*seq): return cores[i:i+len(seq)]==list(seq)
    SIMPLE={"pesters":"testers","veek":"Big","haissa":"Astra","astrid":"Astra","astrut":"Astra",
            "clawed":"Claude","cashed":"cached","cashing":"caching","12345679":"123-45-6789"}
    for i,(pre,core,suf) in enumerate(parts):
        low=core.lower()
        if low in SIMPLE: repl[i]=pre+SIMPLE[low]+suf
        # viable->viral ONLY before claim; "viable business model" stays viable
        if ctx(i,"viable","claim"): repl[i]=pre+"viral"+suf
        if ctx(i,"that","claims","scared"): repl[i+1]="claim"
        if ctx(i,"first","astra","that","processes"): repl[i+1]="model"
        if ctx(i,"needed","video","pattern"): repl[i]=pre+"native"+suf
        if ctx(i,"unfolded","in","red"): repl[i+1]="and"; repl[i+2]="read"+parts[i+2][2]
        if ctx(i,"in","just","raw"): repl[i]="ingest"; drop.add(i+1)
        if ctx(i,"algorithm's","star","of","paragraphs"):
            repl[i]="algorithm"; repl[i+1]="starves"; drop.add(i+2)
        if key=="money1" and core=="440" and ("$" in pre or (i>0 and cores[i-1]=="by")):
            repl[i]=pre+"4.40"+suf
        if key=="money1" and core=="4400" and ("$" in pre or (i>0 and cores[i-1]=="costs")):
            repl[i]=pre+"4,400"+suf
    fixed=[(repl.get(i,w[0]),w[1],w[2]) for i,w in enumerate(words) if i not in drop]
    merged=[]
    for t,s,e in fixed:
        if merged and (re.match(r"^\.\d",t) or re.match(r"^,\d",t) or t=="%"
                       or re.match(r"^-[\w]",t) or merged[-1][0].endswith("-")):
            p=merged[-1]; merged[-1]=(p[0]+t,p[1],e)
        else: merged.append((t,s,e))
    return merged

def cue_text(cue):
    return re.sub(r"(\d) \.(\d)",r"\1.\2"," ".join(x[0] for x in cue)).replace("{","").replace("}","")

def build_srt(cues):
    def st2(t):
        h=int(t//3600);m=int(t%3600//60);s=t%60
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".",",")
    return "\n".join(f"{n}\n{st2(c[0][1])} --> {st2(max(c[-1][2],c[0][1]+0.3))}\n{cue_text(c)}\n"
                     for n,c in enumerate(cues,1))

# Real ASR phrase anchors (from artifacts2 transcripts), searched sequentially.
CHAPTER_ANCHORS={
 "truths1":[("Seventy five million views","75 million people"),("What Astra actually is","what OpenAI actually released"),
   ("Claim one, the PIN","The first claim is"),("Claim two, the shredded documents","shredded documents claim"),
   ("Lip reading and the hidden die","The claims escalate"),("The numbers","This chart shows"),
   ("The pattern","The rule here is consistent"),("Label everything","This flowchart represents")],
 "truths2":[("The clip nobody argued about","The clip nobody argued about"),("75 million views, claim vs tested","nine viral clips pulled"),
   ("Handwriting from pen motion","Start with the handwriting"),("The car fault from sound","car fault from sound"),
   ("Party tricks, real skills","Then we have the party tricks"),("Strong pattern matcher, weak oracle","strong pattern matcher"),
   ("The numbers","comparing the model scores"),("What you actually do","You evaluate these tools")],
 "money1":[("Eleven times cheaper","11 times cheaper"),("Tested Terminal-Bench math","This matrix shows"),
   ("API pricing and caching","token cost chart"),("Claim vs tested experiments","Take the shredded document video"),
   ("The move","Check the math before you check out")],
 "money2":[("Can it read your PIN","Can an AI read your bank pin"),("PIN claim vs tested","This probability tree"),
   ("Shredded docs and the CNN fail","shredded documents"),("Privacy money rules","So here is your move"),
   ("Test it yourself","Here is a simple test")],
}
def _norm(tok): return re.sub(r"[^a-z0-9]","",tok.lower())
def build_chapters(words,key,main_dur,money):
    """ASR-anchored chapters only. No scaled fallback, no silent drops:
    a missing/out-of-order anchor is SEND_BACK (raise), never unverified."""
    norm=[_norm(w[0]) for w in words]; proof=[]; start_idx=0; prev_t=-10
    for label,phrase in CHAPTER_ANCHORS[key]:
        seq=[_norm(x) for x in phrase.split()]; hit=None
        for seq_try in (seq,seq[1:],seq[-3:],seq[-2:]):
            if len(seq_try)<2: continue
            for lo in (start_idx,0):
                for i in range(lo,len(norm)-len(seq_try)+1):
                    if norm[i:i+len(seq_try)]==seq_try and words[i][1]<main_dur and (not proof or words[i][1]>prev_t+5):
                        hit=i; break
                if hit is not None: break
            if hit is not None: break
        if hit is None: raise AssertionError(f"chapter anchor not in ASR SEND_BACK: {key} {label!r} {phrase!r}")
        t=0 if not proof else int(words[hit][1])
        if proof and t-prev_t<10: raise AssertionError(f"chapter <10s after previous SEND_BACK: {key} {label} {t} prev {prev_t}")
        proof.append(dict(timestamp=f"{t//60:02d}:{t%60:02d}",seconds=t,label=label,
                          anchor_phrase=phrase,anchor_word_index=hit,anchor_word_time=words[hit][1]))
        start_idx=hit+len(seq); prev_t=t
    if money:
        t=int(main_dur+0.5)
        proof.append(dict(timestamp=f"{t//60:02d}:{t%60:02d}",seconds=t,label="Reginald",
                          anchor_phrase="pig-cta.mp4 concat offset",anchor_word_index=None,anchor_word_time=main_dur+0.5))
    return proof

def build_desc(first,chapters_text):
    return (first+"\n\nClaim vs tested: every viral Astra experiment labelled — what was claimed, "
      "what independent tests actually showed. Unverified claims are never presented as proven.\n\nChapters:\n"
      +chapters_text+"\n\nSources: The Verge replication tests "+VERGE_URL
      +"\nCNN shredded-document test "+CNN_URL
      +"\n\nAI-generated cinematic visuals (NotebookLM), synthetic media disclosed.\n\n#GPT63Astra #AstraTested #ClaimVsTested"
      +"\n\nRecommended in the description: "+" ".join(AMAZON_LINKS)
      +"\nAs an Amazon Associate, I earn from qualifying purchases through links in the description, at no extra cost to you.")

def run(cmd):
    print("+", " ".join(cmd[:8]), flush=True)
    subprocess.run(cmd, check=True)

def probe_dur(f):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))

def loudness(f):
    r = subprocess.run(["ffmpeg","-i",f,"-vn","-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
    j = json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
    return float(j["input_i"]), float(j["input_tp"])
def loudnorm_measured(f):
    r = subprocess.run(["ffmpeg","-i",f,"-vn","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
    return json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])

src = CFG["src"]; dur = probe_dur(src)
print(KEY, "src_dur", dur, flush=True)

# ASR word timestamps
from faster_whisper import WhisperModel
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ac","1","-ar","16000","asr.wav"],check=True)
model = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = model.transcribe("asr.wav", word_timestamps=True, language="en", vad_filter=True)
words = []
for s in segs:
    for w in (s.words or []):
        t = w.word.strip()
        if t: words.append((t, round(w.start,3), round(w.end,3)))
print("words", len(words), words[:5], words[-5:], flush=True)
assert len(words) > 400, "ASR too few words SEND_BACK"
if KEY=="money1":
    # cut incoherent banter leak: "Only in this context" .. before "That is a 20 times"
    txt=[w[0].lower().strip(".,?-") for w in words]
    def find_phrase(ph,start=0):
        p=ph.split()
        for i in range(start,len(txt)-len(p)):
            if txt[i:i+len(p)]==p: return i
        return None
    a=find_phrase("only in this context"); b=find_phrase("that is a 20 times")
    print("banter cut idx",a,b,flush=True)
    if a and b and b>a:
        t0,t1=words[a][1],words[b][1]
        run(["ffmpeg","-y","-loglevel","error","-i",src,"-filter_complex",
             f"[0:v]trim=0:{t0},setpts=PTS-STARTPTS[v0];[0:v]trim={t1},setpts=PTS-STARTPTS[v1];"
             f"[0:a]atrim=0:{t0},asetpts=PTS-STARTPTS[a0];[0:a]atrim={t1},asetpts=PTS-STARTPTS[a1];"
             "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]","-map","[v]","-map","[a]",
             "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","192k","money1-cut.mp4"])
        src="money1-cut.mp4"; dur=probe_dur(src)
        subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ac","1","-ar","16000","asr.wav"],check=True)
        segs,_=model.transcribe("asr.wav",word_timestamps=True,language="en",vad_filter=True)
        words=[]
        for sg in segs:
            for w in (sg.words or []):
                if w.word.strip(): words.append((w.word.strip(),round(w.start,3),round(w.end,3)))
        print("after cut dur",dur,"words",len(words),flush=True)
# ---- truths2 hook reorder (VISUAL-PATCH-SPEC #5 fallback): pen payoff first.
# A="The clip nobody argued about..That one held up." B="Within days..what
# actually worked." (date-first opening deleted; release fact = lower-third)
# C="We operate on a strict rule.." to end. Sentence-boundary joins only.
REORDER=None
def _phrase_time(words,phrase):
    norm=[_norm(w[0]) for w in words]; seq=[_norm(x) for x in phrase.split()]
    for i in range(len(norm)-len(seq)+1):
        if norm[i:i+len(seq)]==seq: return words[i][1],words[i+len(seq)-1][2]
    return None
if KEY=="truths2":
    a=_phrase_time(words,"The clip nobody argued about"); held=_phrase_time(words,"That one held up")
    b=_phrase_time(words,"Within days"); c=_phrase_time(words,"We operate on a strict rule")
    print("reorder anchors",a,held,b,c,flush=True)
    assert a and held and b and c and b[0]<a[0]<held[1]<c[0], "reorder anchors SEND_BACK"
    a0,a1=max(0,a[0]-0.15),held[1]+0.30; b0=max(0,b[0]-0.15); c0=c[0]-0.15
    segs=[(a0,a1),(b0,a0),(c0,dur)]
    fc="".join(f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS[a{i}];"
               for i,(s,e) in enumerate(segs))+"[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]"
    run(["ffmpeg","-y","-loglevel","error","-i",src,"-filter_complex",fc,"-map","[v]","-map","[a]",
         "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","192k","truths2-reorder.mp4"])
    REORDER=dict(segments=segs,lenA=a1-a0,lenB=a0-b0,shiftC=(a1-a0)+(a0-b0)-c0)
    src="truths2-reorder.mp4"; dur=probe_dur(src)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ac","1","-ar","16000","asr.wav"],check=True)
    segs2,_=model.transcribe("asr.wav",word_timestamps=True,language="en",vad_filter=True)
    words=[(w.word.strip(),round(w.start,3),round(w.end,3)) for sg in segs2 for w in (sg.words or []) if w.word.strip()]
    print("after reorder dur",dur,"words",len(words),"head"," ".join(w[0] for w in words[:14]),flush=True)
    assert "clip nobody argued" in " ".join(w[0].lower() for w in words[:14]), "hook reorder head SEND_BACK"

def map_orig(t):
    """Original truths2 time -> reordered time (identity for other keys)."""
    if not REORDER: return t
    (a0,a1),(b0,_),(c0,_)=REORDER["segments"]
    if a0<=t<a1: return t-a0
    if b0<=t<a0: return REORDER["lenA"]+(t-b0)
    if t>=c0: return t+REORDER["shiftC"]
    return None

# ---- Visual patches (VISUAL-PATCH-SPEC 1-8 + truths CTA), 1920x1080 stage
# before caption burn. Windows: spec sheet/anchor windows snapped outward to
# scene cuts detected on a 1fps extract of the source in the bundle.
def scene_cuts(f):
    r=subprocess.run(["ffmpeg","-i",f,"-vf","fps=1,scale=320:180,select='gt(scene,0.30)',showinfo",
                      "-f","null","-"],capture_output=True,text=True)
    return sorted(float(x) for x in re.findall(r"pts_time:([0-9.]+)",r.stderr))
CUTS=scene_cuts(src); print("scene_cuts_1fps",len(CUTS),CUTS,flush=True)
def snap_start(t):
    cand=[c for c in CUTS if t-8<=c<=t+2]
    return max(cand) if cand else max(0.0,t)
def snap_end(t):
    cand=[c for c in CUTS if t-2<=c<=t+8]
    return min(cand) if cand else t
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_patch_n=[0]
def card(x,y,w,h,lines,t0,t1,fill="0x0B0B10@0.97"):
    """lines: [(text,size,color,dy)] centered in an opaque card."""
    en=f"between(t,{t0:.2f},{t1:.2f})"
    out=[f"drawbox=x={x}:y={y}:w={w}:h={h}:color={fill}:t=fill:enable='{en}'",
         f"drawbox=x={x}:y={y}:w={w}:h=8:color=0xE02020@1:t=fill:enable='{en}'"]
    for text,size,color,dy in lines:
        _patch_n[0]+=1; tf=f"patch-text-{_patch_n[0]}.txt"; open(tf,"w").write(text)
        out.append(f"drawtext=fontfile={FONT}:textfile={tf}:expansion=none:fontsize={size}:"
                   f"fontcolor={color}:x={x}+({w}-text_w)/2:y={y+dy}:enable='{en}'")
    return out
PATCH_FILTERS=[]; PATCH_PROOF=[]; STILL_INPUTS=[]
def add_card(name,x,y,w,h,lines,t0,t1,snap=True):
    s,e=(snap_start(t0),snap_end(t1)) if snap else (t0,t1)
    PATCH_FILTERS.extend(card(x,y,w,h,lines,s,e))
    PATCH_PROOF.append(dict(name=name,window=[round(s,2),round(e,2)],spec_window=[t0,t1]))
    print("PATCH",name,round(s,2),round(e,2),flush=True)
def add_still(name,still_src,still_t,t0,t1,lines):
    """Full-frame still-substitute (slow pan) + lower-third card."""
    s,e=snap_start(t0),snap_end(t1); img=f"patch-still-{name}.jpg"
    run(["ffmpeg","-y","-loglevel","error","-ss",str(still_t),"-i",still_src,"-frames:v","1",
         "-vf","scale=1920:1080:flags=lanczos",img])
    idx=len(STILL_INPUTS)+1; STILL_INPUTS.append(img); span=max(e-s,1.0)
    PATCH_FILTERS.append((idx,f"scale=2112:1188:flags=lanczos,crop=1920:1080:"
                          f"x='(in_w-out_w)*min(max((t-{s:.2f})/{span:.2f},0),1)':y='(in_h-out_h)/2'"))
    PATCH_FILTERS.append(f"overlay=0:0:shortest=1:enable='between(t,{s:.2f},{e:.2f})'")
    PATCH_FILTERS.extend(card(240,800,1440,120,lines,s,e))
    PATCH_PROOF.append(dict(name=name,window=[round(s,2),round(e,2)],spec_window=[t0,t1],
                            still_from=still_src,still_t=still_t))
    print("PATCH_STILL",name,round(s,2),round(e,2),flush=True)

if KEY=="truths1":
    add_card("gauge_le5",460,90,1000,720,[("REPLICATION TEST: VISUAL PIN DECODING",36,"white",40),
        ("≤5%",190,"0xFF4040",150),("confidence — basically random",44,"white",420),
        ("(The Verge replication)",38,"0xCCCCCC",500)],58,92)
    add_card("flowchart",100,45,1720,880,[("AI CLAIM DIAGNOSTIC",66,"white",40),
        ("1. Who repeated it?",58,"white",180),("2. What changed?",58,"white",300),
        ("3. What happened?",58,"white",420),
        ("NO REPLICATION = ADVERTISEMENT FOR FEAR",50,"0xFF4040",580)],262,300)
if KEY=="truths2":
    lenA,lenB=REORDER["lenA"],REORDER["lenB"]
    add_card("counter_75m",170,380,720,360,[("75,000,000+ VIEWS",54,"white",80),
        ("9 clips",46,"0xFFD040",200)],lenA,lenA+lenB,snap=False)
    add_card("release_lower_third",60,830,760,100,[("GPT-6.3 Astra — released Dec 11",42,"white",26)],
        lenA+1,lenA+9,snap=False)
    # skeleton hand orig ~50-74: full card substitute (no clean pen still in bundle)
    add_card("pen_claim_card",240,180,1440,640,[("CLAIM",54,"0xFFD040",60),
        ("Read handwriting from pen motion alone",56,"white",170),
        ("TESTED",54,"0x40E080",330),
        ("6-for-6 short sentences, controlled setup",52,"white",440)],
        map_orig(50),map_orig(74))
    add_card("phone_75m",540,210,680,360,[("75M+ VIEWS",76,"white",120)],
        map_orig(155),map_orig(175))
    add_card("chart_exact",240,70,1440,800,[("Astra: High Performance, Low Cost",60,"white",40),
        ("Intelligence — Claude Fable 5.2: 64.8",52,"white",190),
        ("Intelligence — Astra GPT-6.3: 64.0",52,"0x40E080",280),
        ("Terminal-Bench — Claude Fable 5.2: 65.8%",52,"white",430),
        ("Terminal-Bench — Astra GPT-6.3: 67.3%",52,"0x40E080",520)],map_orig(200),map_orig(228))
    add_card("cost_exact",1060,110,820,320,[("$4.40 per task — Astra",46,"0x40E080",60),
        ("$49.98 per task — Claude",46,"white",170)],map_orig(230),map_orig(255))
if KEY=="money1":
    # Full-scene clean infographic (judge3: inset cards offset inside the
    # source blank outlines). Covers the whole matrix scene, scene-aligned
    # 12.6-29.9 (cuts at 13/30, matrix narration 13.2-29.5), caption zone
    # below y=920 left clear. Exact numbers only.
    # Staged build-in synced to narration (fresh judge: static 17.3s hold
    # dragged retention): title -> Astra row (18.8s) -> Claude row + math
    # (23.4s). Each stage full-scene, caption zone below y=920 clear.
    add_card("bench_stage1_title",0,0,1920,920,[("TERMINAL-BENCH: PERFORMANCE & COST",62,"white",70),
        ("tested numbers, real tasks",56,"0xCCCCCC",260)],12.6,18.8,snap=False)
    add_card("bench_stage2_astra",0,0,1920,920,[("TERMINAL-BENCH: PERFORMANCE & COST",62,"white",70),
        ("GPT-6.3 Astra",72,"0x40E080",210),("67.3%  —  $4.40 per task",96,"0x40E080",310)],
        18.8,23.4,snap=False)
    add_card("bench_stage3_full",0,0,1920,920,[("TERMINAL-BENCH: PERFORMANCE & COST",62,"white",70),
        ("GPT-6.3 Astra",72,"0x40E080",210),("67.3%  —  $4.40 per task",96,"0x40E080",310),
        ("Claude Fable 5.2",72,"white",480),("65.8%  —  $49.98 per task",96,"white",580),
        ("$49.98 / $4.40 = about 11x cheaper",64,"0xFFD040",750)],23.4,29.9,snap=False)
if KEY=="money2":
    add_still("opaque_bowl","truths1.mp4",195,172,208,
              [("CLAIM: die under an opaque bowl — TESTED: busted",44,"white",34)])
    add_card("scam_redact",0,330,1400,630,[("SCAM ALERT",76,"0xFF4040",80),
        ("never click",56,"white",230),("never enter your PIN",56,"white",330)],232,264,snap=False)
if not CFG["money"]:
    add_card("truths_cta_lower_third",330,815,1260,105,
        [("Subscribe — claim vs tested, every week",48,"white",26)],dur-8,dur-0.1,snap=False)

transcript = " ".join(w[0] for w in words)
open(f"{KEY}-transcript.txt","w").write(transcript)
json.dump(words, open(f"{KEY}-words.json","w"))

# Reginald CTA words (known lines, timing.json gaps) appended for money captions.
# money1 retention fix (judge3 89, CTA 18.6% of runtime): tighten tail at
# 1.22x video+audio together (lip-sync preserved, no CTA words cut, gaps
# shrink proportionally, no SFX). money2 retention already 91: untouched.
CTA_SPEED = 1.22 if KEY=="money1" else 1.0
cta_dur = 0.0
if CFG["money"]:
    cta_dur = probe_dur("pig-cta.mp4")/CTA_SPEED
    # transcribe CTA too for word-for-word captions
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i","pig-cta.mp4","-vn","-ac","1","-ar","16000","cta.wav"],check=True)
    segs,_ = model.transcribe("cta.wav", word_timestamps=True, language="en", vad_filter=True)
    off = dur + 0.5
    for s in segs:
        for w in (s.words or []):
            t=w.word.strip()
            if t: words.append((t, round(w.start/CTA_SPEED+off,3), round(w.end/CTA_SPEED+off,3)))
    print("words_with_cta", len(words), flush=True)

# ASS captions 1-line bottom60, max 42 chars / 7 words, populate as spoken
def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h}:{m:02d}:{s:05.2f}"
raw_word_count=len(words)
words=fix_words(words,KEY)
transcript=" ".join(w[0] for w in words)
open(f"{KEY}-transcript-fixed.txt","w").write(transcript)
print("caption_fix raw_words",raw_word_count,"fixed_words",len(words),flush=True)
cues=[]; cur=[]
for w in words:
    trial = cur+[w]
    if len(trial)>7 or len(" ".join(x[0] for x in trial))>42:
        if cur: cues.append(cur)
        cur=[w]
    else: cur=trial
    if w[0].endswith((".","?","!")) and len(cur)>=3:
        cues.append(cur); cur=[]
if cur: cues.append(cur)
ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","",
"[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,60,60,36,1","",
"[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for c in cues:
    ass.append(f"Dialogue: 0,{ts(c[0][1])},{ts(max(c[-1][2],c[0][1]+0.3))},Cap,,0,0,0,,{cue_text(c)}")
open(f"{KEY}.ass","w").write("\n".join(ass))
open(f"{KEY}.srt","w").write(build_srt(cues))  # SRT from same fixed cues as ASS, always emitted
print("cues", len(cues), flush=True)

# Build final: scale1920 -> visual patches -> burn captions -> scale3840;
# money concat CTA after 0.5s gap. Still inputs looped between src and CTA.
final = f"{KEY}-final.mp4"
loud = "loudnorm=I=-14:TP=-1.5:LRA=11"
inputs=["-i",src]
for img in STILL_INPUTS: inputs+=["-loop","1","-framerate","30","-t",str(dur+1),"-i",img]
cta_idx=1+len(STILL_INPUTS)
if CFG["money"]: inputs+=["-i","pig-cta.mp4"]
chain=["[0:v]scale=1920:1080:flags=lanczos[base]"]; cur="base"; n=0; last_still=None
for item in PATCH_FILTERS:
    if isinstance(item,tuple):
        idx,prep=item; last_still=idx; chain.append(f"[{idx}:v]{prep}[still{idx}]")
    elif item.startswith("overlay="):
        chain.append(f"[{cur}][still{last_still}]{item}[p{n}]"); cur=f"p{n}"; n+=1
    else:
        chain.append(f"[{cur}]{item}[p{n}]"); cur=f"p{n}"; n+=1
chain.append(f"[{cur}]subtitles={KEY}.ass,scale=3840:2160:flags=lanczos,fps=30,format=yuv420p[v0]")
if CFG["money"]:
    fc=";".join(chain+[f"[{cta_idx}:v]setpts=PTS/{CTA_SPEED},scale=3840:2160:flags=lanczos,fps=30,format=yuv420p[v1]",
          f"[0:a]aresample=48000,apad=pad_dur=0.5[a0];[{cta_idx}:a]aresample=48000,atempo={CTA_SPEED}[a1]",
          f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a];[a]{loud}[aout]"])
else:
    fc=";".join(chain)+f";[0:a]{loud}[aout]"; fc=fc.replace("[v0]","[v]",1)
run(["ffmpeg","-y","-loglevel","error"]+inputs+["-filter_complex",fc,
     "-map","[v]","-map","[aout]","-c:v","libx264","-preset","veryfast","-crf","20",
     "-c:a","aac","-b:a","192k","-movflags","+faststart",final])

wh=subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","csv=p=0",final]).decode().strip()
print("RES",wh,flush=True); assert wh=="3840,2160", f"not 4K {wh}"
fdur = probe_dur(final); lufs, tp = loudness(final)
print("FINAL", final, "dur", fdur, "LUFS", lufs, "TP", tp, flush=True)
if not (-14.5 <= lufs <= -13.5):
    m = loudnorm_measured(final)
    print("MEASURED", m, flush=True)
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
          f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    tmpf = f"{KEY}-gain.mp4"
    run(["ffmpeg","-y","-loglevel","error","-i",final,"-c:v","copy","-af",af,
         "-c:a","aac","-b:a","192k","-movflags","+faststart",tmpf])
    os.replace(tmpf, final)
    lufs, tp = loudness(final)
    print("AFTER2PASS LUFS", lufs, "TP", tp, flush=True)
assert fdur < 600, "over 10min SEND_BACK"
assert -15.0 <= lufs <= -13.0, f"LUFS {lufs} SEND_BACK"
# contact sheet + caption frame check
run(["ffmpeg","-y","-loglevel","error","-i",final,"-vf","fps=1/30,scale=480:270,tile=4x4","-frames:v","1",f"{KEY}-sheet.jpg"])
# patch proof: 1 frame at each patch midpoint, tiled
proof_frames=[]
for i,p in enumerate(PATCH_PROOF):
    mid=(p["window"][0]+p["window"][1])/2; pf=f"{KEY}-proof-{i}.jpg"
    run(["ffmpeg","-y","-loglevel","error","-ss",str(mid),"-i",final,"-frames:v","1",
         "-vf","scale=640:360",pf]); proof_frames.append(pf); p["proof_mid"]=round(mid,2)
if proof_frames:
    ins=[]
    for pf in proof_frames: ins+=["-i",pf]
    if len(proof_frames)==1:  # hstack requires >=2 inputs
        run(["ffmpeg","-y","-loglevel","error","-i",proof_frames[0],
             "-frames:v","1",f"{KEY}-patchproof.jpg"])
    else:
        fc="".join(f"[{i}:v]" for i in range(len(proof_frames)))+f"hstack=inputs={len(proof_frames)}[v]"
        run(["ffmpeg","-y","-loglevel","error"]+ins+["-filter_complex",fc,"-map","[v]",
             "-frames:v","1",f"{KEY}-patchproof.jpg"])
sha = hashlib.sha256(open(final,'rb').read()).hexdigest()

chapter_proof=build_chapters(words,KEY,dur,CFG["money"])
chapters="\n".join(f"{c['timestamp']} {c['label']}" for c in chapter_proof)
print("CHAPTERS",json.dumps(chapter_proof),flush=True)
desc=build_desc(CFG["first"],chapters)
tags = ["GPT-6.3 Astra","Astra tested","claim vs tested","OpenAI Astra","AI experiments tested","viral AI clips","PIN test","shredded documents","lip reading AI","AI audio video model","Terminal-Bench","AI cost per task", "Under 10 Minute Money" if CFG["money"] else "Under 10 Minute Truths"]

result = dict(chapters=chapters,chapter_proof=chapter_proof,description=desc,tags=tags,
              caption_files=dict(ass=f"{KEY}.ass",srt=f"{KEY}.srt",same_fixed_cues=True),
              cta_plan=(dict(applied=True,route="Reginald END concat") if CFG["money"] else TRUTHS_CTA_PLAN),
              patch_proof=PATCH_PROOF,scene_cuts_1fps=CUTS,reorder=REORDER,
              key=KEY,title=CFG["title"],thumb_score=CFG["thumb_score"],src_dur=dur,final_dur=fdur,
              cta_speed=CTA_SPEED,cta_dur=round(cta_dur,2),
              cta_share_pct=round(100*cta_dur/fdur,1) if cta_dur else 0,
              lufs=lufs,tp=tp,words=len(words),raw_words=raw_word_count,cues=len(cues),sha256=sha,transcript_head=transcript[:600])

# dedupe + upload PUBLIC IMMEDIATELY (news law 2026-12-25, no publishAt)
if os.environ.get("UPLOAD")!="1":
    result["upload"]="render_only_judge_first"
    json.dump(result,open(f"{KEY}-result.json","w"),indent=1)
    print("RENDER_ONLY",json.dumps(result),flush=True); sys.exit(0)
try:
    tok = json.loads(os.environ[CFG["token_env"]])
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(token=tok.get("token"), refresh_token=tok["refresh_token"], token_uri=tok["token_uri"],
                        client_id=tok["client_id"], client_secret=tok["client_secret"])
    yt = build("youtube","v3",credentials=creds)
    ch = yt.channels().list(part="snippet,contentDetails", mine=True).execute()["items"][0]
    result["channel_id"]=ch["id"]; result["channel"]=ch["snippet"]["title"]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    existing=None; page=None
    while True:
        r=yt.playlistItems().list(part="snippet",playlistId=uploads,maxResults=50,pageToken=page).execute()
        for i in r.get("items",[]):
            if i["snippet"]["title"].strip().lower()==CFG["title"].strip().lower():
                existing=i["snippet"]["resourceId"]["videoId"]
        page=r.get("nextPageToken")
        if not page or existing: break
    if existing:
        result["video_id"]=existing; result["deduped"]=True
        print("DEDUPE existing", existing, flush=True)
        # News law: deduped copy must be public, never left private/scheduled.
        cur=yt.videos().list(part="status",id=existing).execute()["items"][0]["status"]
        result["privacy_before"]=cur.get("privacyStatus")
        if cur.get("privacyStatus")!="public":
            yt.videos().update(part="status",body={"id":existing,"status":{
                "privacyStatus":"public","selfDeclaredMadeForKids":False,
                "containsSyntheticMedia":True}}).execute()
            result["privacy_flipped"]="public"
        result["privacyStatus"]="public"
    else:
        body={"snippet":{"title":CFG["title"],"description":desc,"tags":tags,"categoryId":"27"},
              "status":{"privacyStatus":"public","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
        media=MediaFileUpload(final,mimetype="video/mp4",resumable=True,chunksize=8*1024*1024)
        req=yt.videos().insert(part="snippet,status",body=body,media_body=media)
        resp=None
        while resp is None:
            st,resp=req.next_chunk()
            if st: print("upload",int(st.progress()*100),flush=True)
        vid=resp["id"]; result["video_id"]=vid; result["privacyStatus"]="public"; result["deduped"]=False
        print("UPLOADED PUBLIC",vid,flush=True)
        try:
            yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(CFG["thumb"],mimetype="image/jpeg")).execute()
            result["thumbnail"]="set"
        except Exception as e:
            result["thumbnail"]=f"FAIL {e}"[:300]
        # caption track upload: SRT already written from same fixed cues as ASS
        try:
            yt.captions().insert(part="snippet",body={"snippet":{"videoId":vid,"language":"en","name":"English","isDraft":False}},
                media_body=MediaFileUpload(f"{KEY}.srt",mimetype="application/octet-stream")).execute()
            result["caption_track"]="set"
        except Exception as e:
            result["caption_track"]=f"FAIL {e}"[:300]
except Exception as e:
    result["upload_error"]=str(e)[:400]
    json.dump(result,open(f"{KEY}-result.json","w"),indent=1)
    print("UPLOAD_PENDING",result["upload_error"],flush=True)
    sys.exit(3)
result["url"]="https://www.youtube.com/watch?v="+result["video_id"]
json.dump(result,open(f"{KEY}-result.json","w"),indent=1)
print("RESULT",json.dumps(result),flush=True)
