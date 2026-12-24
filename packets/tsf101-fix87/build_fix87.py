#!/usr/bin/env python3
"""Day101 SEND_BACK87 fix: preserve Algenib narration, tighten dead gaps to
350/700 spec, captions 1-line non-overlapping word-populate, full ending+tail,
curated bright exact-FIT Commons stills per cue, shrink+exact capped 4K, QC gates.
Inputs in cwd: narration_in.wav (535.1s), words.json (ASR timings of it), spoken.txt"""
import difflib, hashlib, json, os, re, subprocess, time, urllib.parse, urllib.request, urllib.error
import numpy as np

OUT = "out"; os.makedirs(OUT, exist_ok=True)
def run(cmd, **kw):
    print("+", " ".join(str(c)[:130] for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def probe(p):
    return json.loads(run(["ffprobe","-v","quiet","-print_format","json","-show_format","-show_streams",p]).stdout)
def loud(p):
    r = subprocess.run(["ffmpeg","-i",p,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
    return json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group(0))

script = open("spoken.txt").read().strip()
paras = [p.strip() for p in script.split("\n\n") if p.strip()]
words0 = json.load(open("words.json"))
assert words0[-1]["e"] > 534.5, words0[-1]

# ---------- paragraph-end ASR indices via alignment ----------
def norm(t): return re.findall(r"[a-z0-9']+", t.lower())
ref, para_end_ref = [], []
for p in paras:
    ref += norm(p); para_end_ref.append(len(ref) - 1)
hyp = []
for w in words0: hyp += norm(w["w"]) or [""]
sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
ref2hyp = {}
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        for k in range(i2 - i1): ref2hyp[i1 + k] = j1 + k
para_end_hyp = set()
for r in para_end_ref:
    for d in range(0, 6):
        if r - d in ref2hyp: para_end_hyp.add(ref2hyp[r - d]); break
print("para ends hyp", sorted(para_end_hyp), flush=True)

# ---------- tighten gaps >0.80 to 0.35 sentence / 0.70 paragraph ----------
cuts = []  # (cut_start, cut_end) in source time
for i in range(len(words0) - 1):
    gap = words0[i+1]["s"] - words0[i]["e"]
    if gap > 0.78:
        target = 0.70 if i in para_end_hyp else 0.35
        cs = words0[i]["e"] + target / 2
        ce = words0[i+1]["s"] - target / 2
        if ce > cs: cuts.append((cs, ce, round(gap,3), target, i))
print(f"cuts={len(cuts)} saved={sum(c[1]-c[0] for c in cuts):.2f}s", flush=True)
for c in cuts: print("cut", c, flush=True)

run(["ffmpeg","-y","-v","error","-i","narration_in.wav","-ar","48000","-ac","2","-f","f32le","narr_src.raw"])
src = np.fromfile("narr_src.raw", dtype=np.float32).reshape(-1, 2)
sr = 48000; src_dur = len(src) / sr
print(f"source narration {src_dur:.3f}s", flush=True)
assert src_dur > 534.9, src_dur
keep, prev = [], 0.0
for cs, ce, *_ in cuts:
    keep.append(src[int(prev*sr):int(cs*sr)]); prev = ce
keep.append(src[int(prev*sr):])
audio = np.concatenate(keep)
# 1.2s tail (fade last 0.4s of speech into it)
tail = np.zeros((int(1.2*sr), 2), dtype=np.float32)
audio = np.concatenate([audio, tail])
fade_n = int(0.4*sr)
audio[-len(tail)-fade_n:-len(tail)] *= np.linspace(1, 0.15, fade_n, dtype=np.float32)[:, None]
audio.astype(np.float32).tofile("narr_edit.raw")
run(["ffmpeg","-y","-v","error","-f","f32le","-ar","48000","-ac","2","-i","narr_edit.raw",
     "-c:a","pcm_s16le","narr_edit.wav"])
edit_dur = len(audio) / sr
def shift(t):
    return t - sum(min(ce, t) - cs for cs, ce, *_ in cuts if t > cs)
words = [{"w": w["w"], "s": round(shift(w["s"]),3), "e": round(shift(w["e"]),3)} for w in words0]
json.dump(words, open(f"{OUT}/words.json","w"))
gaps = [words[i+1]["s"]-words[i]["e"] for i in range(len(words)-1)]
print(f"edited {edit_dur:.3f}s last_word_end={words[-1]['e']} max_gap={max(gaps):.3f} gaps>0.8={sum(g>0.8 for g in gaps)}", flush=True)
assert max(gaps) <= 0.801 and edit_dur >= words[-1]["e"] + 1.0

# loudness: gain to -14.0, TP ceiling -1.6 pre-encode
m0 = loud("narr_edit.wav"); print("edit loud", m0["input_i"], m0["input_tp"], flush=True)
gain = min(-14.0 - float(m0["input_i"]), -1.6 - float(m0["input_tp"]))
run(["ffmpeg","-y","-v","error","-i","narr_edit.wav","-af",f"volume={gain:.2f}dB",
     "-ar","48000","-ac","2",f"{OUT}/narration.wav"])
m1 = loud(f"{OUT}/narration.wav"); print("final narration loud", m1["input_i"], m1["input_tp"], "gain", round(gain,2), flush=True)

# ---------- fresh ASR verify on edited narration ----------
from faster_whisper import WhisperModel
model = WhisperModel("small.en", device="cpu", compute_type="int8")
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/narration.wav","-ac","1","-ar","16000","-f","f32le","n16.raw"])
a16 = np.fromfile("n16.raw", dtype=np.float32)
segs, _ = model.transcribe(a16, word_timestamps=True, vad_filter=False)
aw = [{"w": w.word.strip(), "s": round(w.start,3), "e": round(w.end,3)} for s in segs for w in (s.words or [])]
hyp2 = norm(" ".join(w["w"] for w in aw))
sm2 = difflib.SequenceMatcher(a=ref, b=hyp2, autojunk=False)
err = sum(max(i2-i1, j2-j1) for tag,i1,i2,j1,j2 in sm2.get_opcodes() if tag != "equal")
wer = err / max(1, len(ref))
agaps = [aw[i+1]["s"]-aw[i]["e"] for i in range(len(aw)-1)]
json.dump({"ref_words":len(ref),"hyp_words":len(hyp2),"wer_approx":wer,
           "asr_last_word":aw[-1] if aw else None,"asr_max_gap":max(agaps) if agaps else None,
           "transcript":" ".join(w["w"] for w in aw)}, open(f"{OUT}/asr.json","w"), indent=1)
print(f"ASR words={len(aw)} WER~{wer:.3f} last={aw[-1]} max_gap={max(agaps):.3f}", flush=True)

# ---------- captions: 1 line bottom60, word-populate, ZERO overlap ----------
def ts(t):
    h=int(t//3600); mn=int(t%3600//60); s=t%60
    return f"{h}:{mn:02d}:{s:05.2f}"
groups, cur = [], []
for w in words:
    trial = cur + [w]
    if cur and (len(trial) > 6 or len(" ".join(x["w"] for x in trial)) > 40):
        groups.append(cur); cur = [w]
    else:
        cur = trial
    if w["w"].endswith((".", "?", "!")) and len(cur) >= 2:
        groups.append(cur); cur = []
if cur: groups.append(cur)
raw_events = []
for gi, g in enumerate(groups):
    for k, w in enumerate(g):
        raw_events.append([w["s"], w["e"], " ".join(x["w"] for x in g[:k+1]), k + 1 == len(g)])
# monotonic starts (ASR word timings can overlap); end = next start exactly
for i in range(1, len(raw_events)):
    raw_events[i][0] = max(raw_events[i][0], raw_events[i-1][0] + 0.04)
events = []
for i, (start, we, text, group_end) in enumerate(raw_events):
    nxt = raw_events[i+1][0] if i + 1 < len(raw_events) else edit_dur - 0.05
    end = min(we + 0.25, nxt - 0.02) if group_end else nxt
    end = min(max(end, start + 0.02), nxt)
    events.append((start, end, text))
overlaps = sum(1 for i in range(len(events)-1) if events[i][1] > events[i+1][0] + 0.001)
maxchars = max(len(e[2]) for e in events)
print(f"caption groups={len(groups)} events={len(events)} overlaps={overlaps} maxchars={maxchars}", flush=True)
assert overlaps == 0 and maxchars <= 40
ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","",
 "[V4+ Styles]",
 "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
 "Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,3,1,2,80,80,48,1","",
 "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for s,e,t in events:
    ass.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{t}")
open(f"{OUT}/captions.ass","w").write("\n".join(ass))

# ---------- curated exact-FIT pools ----------
UA = {"User-Agent":"TSF-Day101-fix87/1.0 (educational video; contact via github)"}
GLOBAL_REJECT = re.compile(r"wired magazine|brick church|treviso|walking down the aisle|fita archery|tennyson|deserted house|string lights|parking|satwiwa|hackathon|morocco|feather pen|mongolia|sunrises of rome|sunrise of rome|madonna|tagzania|panteon|walking the park|rajshahi|mackinac|mount of olives|cappadocia|yangshuo|tirupati|sanshan|le journal|journal des|escarmouche|loupiote|recherche cafe|two journals|portrait grav|cornaline|efes|casa de pilatos|pag \(|town of pag|guatemala|selfridges|stray dogs|fort wayne|kiffin|hitech|vijayawada|wangerooge|durgam|newspaper|gazette|spooner|longfellow|lamy|noodler|forest trail|endless summer|world trade center|vizianagaram|monteregie|valabu|dpla|diary of|edward bates|schneiderhahn|probstfield|duniway|zhang diary|fersen|morning landscape|three lamps|brastad|brofjorden|dz6|eastmont|cape town|olympic stadium|sattahip|baghdad|louisiana|mantis|piazza navona|wroclaw|spiekeroog|cartouche|nature journal|perno|equestrian|horse|mbarara|kabale|george town|corfu|brussels|anne frank|jerusalem|temple mount|rome, n|rome, georgia|obama|alexander i|fruit platter|archaeologist|barricade|juist|skiathos|seria|muir|lighthouse|dog walk|hunting area|misty|laptop|airplane window|airport|dublin|petersdom|6214039253|camera|cityhall|city hall|castle|judith|holofernes|presentation in the temple|markeaton|hunt \(|grumman|milestone|world map|satellite|landsat|diagram|chart|logo|icon|stamp|coin|medal|poster|book cover|plaque|museum label|barcode|packaging|product|pda|staples|appointment|construction log|security|surveillance|tablet|smartphone|foot|feet|torso|fragment|sign\b", re.I)
# pool: (queries, title must-match, min YAVG)
POOLS = {
 "marcus": (["Category:Marcus Aurelius","Marcus Aurelius statue Rome","Marcus Aurelius bust"], r"marcus|aurelius", 52),
 "colosseum": (["Category:Colosseum"], r"colosseum|colosseo", 58),
 "forum": (["Category:Roman Forum"], r"forum|foro|basilica|arch of|curia|temple of (saturn|castor|antoninus|divus|vesta)", 58),
 "pantheon": (["Category:Pantheon (Rome)"], r"pantheon", 55),
 "seneca": (["Category:Seneca the Younger","Seneca bust statue"], r"seneca", 45),
 "epictetus": (["Category:Epictetus","Epictetus statue"], r"epictetus", 45),
 "cicero": (["Category:Cicero","Cicero bust statue","Cicero portrait sculpture"], r"cicero", 45),
 "archery": (["Category:Archery","archer bow arrow target"], r"archer|archery|bow", 55),
 "rome_aerial": (["aerial view Rome Tiber","Rome aerial view"], r"rome|roma|tiber|tevere", 58),
 "rome_sunrise": (["Rome skyline sunrise","Rome sunrise"], r"rome|roma|vatican|st\.? peter", 52),
 "aerial_town": (["aerial view town streets","aerial view city streets"], r"aerial", 58),
 "aerial_farm": (["aerial view farmland fields","aerial farmland"], r"aerial|farm|field", 58),
 "journal": (["writing journal notebook","journal notebook writing","writing diary notebook","hand writing notebook desk","person writing journal","open notebook writing pen","writing notes notebook table","fountain pen writing paper","handwriting letter pen","writing letter wooden desk","pen writing paper closeup","writing journal morning","writing with pen notebook","notebook pen wooden desk","hand writing letter vintage","open journal pages pen","writing book desk lamp","person journaling cafe","writing diary fountain pen"], r"writing|journaling|notebook|diary|handwriting", 55),
 "candle_desk": (["candle writing desk","writing desk candlelight","old book candlelight study"], r"candle|writing|desk|study|book", 42),
 "manuscript": (["Meditations Marcus Aurelius manuscript","ancient latin manuscript book"], r"meditations|manuscript|marcus|latin", 48),
 "night_house": (["house window night light","quiet street night lamps"], r"night|window|house|street|lamp", 40),
 "stars": (["milky way night sky stars"], r"milky|night|star", 38),
 "walking": (["man walking morning street","walking path morning light"], r"walk|path|street|morning", 55),
}
# cue -> pool, hand-mapped to narration at that cue (88 cues)
CUE_POOL = [
 "marcus","colosseum","rome_aerial","marcus","rome_aerial","colosseum","aerial_town","marcus",      #0-7
 "forum","manuscript","aerial_farm","forum","marcus","aerial_town","aerial_town","rome_aerial",      #8-15
 "rome_aerial","marcus","forum","journal","manuscript","pantheon","epictetus","forum",               #16-23
 "rome_aerial","forum","rome_aerial","night_house","candle_desk","journal","night_house","stars",    #24-31
 "seneca","candle_desk","journal","journal","journal","journal","journal","journal",                 #32-39
 "journal","journal","journal","walking","epictetus","journal","journal","journal",                  #40-47
 "journal","journal","journal","rome_sunrise","journal","journal","archery","archery",               #48-55
 "archery","journal","archery","cicero","archery","archery","archery","archery",                     #56-63
 "archery","archery","marcus","forum","archery","archery","journal","journal",                       #64-71
 "journal","colosseum","journal","rome_sunrise","forum","archery","colosseum","forum",               #72-79
 "rome_aerial","colosseum","rome_aerial","forum","aerial_town","journal","rome_aerial","rome_sunrise"]#80-87
assert len(CUE_POOL) == 88
for _i,_p in {51:"archery",52:"journal",53:"journal",54:"journal",55:"journal",56:"journal",57:"archery",70:"journal",71:"journal",72:"rome_sunrise",74:"journal",84:"rome_aerial",85:"colosseum",87:"colosseum",6:"rome_aerial",13:"rome_aerial",14:"rome_aerial",9:"rome_aerial",10:"rome_aerial",43:"journal",7:"colosseum",24:"rome_aerial",26:"rome_aerial",30:"night_house",32:"candle_desk",49:"journal"}.items(): CUE_POOL[_i]=_p
# flagged cues must not reuse defect pools/titles (asserted again on credits)
FLAGGED = {9:"camera",17:"milestone",26:"map",41:"judith",44:"temple",46:"hunt",53:"grumman",61:"cityhall",62:"castle",71:"castle"}

def commons(q, limit=200):
    if q.startswith("Category:"):
        params = {"action":"query","format":"json","generator":"categorymembers","gcmtitle":q,
                  "gcmtype":"file","gcmlimit":str(limit),"prop":"imageinfo",
                  "iiprop":"url|size|extmetadata","iiurlwidth":"1920"}
    else:
        params = {"action":"query","format":"json","generator":"search","gsrsearch":f"filetype:bitmap {q}",
                  "gsrnamespace":"6","gsrlimit":"50","prop":"imageinfo",
                  "iiprop":"url|size|extmetadata","iiurlwidth":"1920"}
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    data = None
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r: data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                print("429", q, flush=True); time.sleep(25*(attempt+1)); continue
            raise
    time.sleep(2.0)
    out = []
    for page in (data.get("query") or {}).get("pages", {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value","")
        title = page.get("title","")
        if ii.get("width",0) < 1280 or not ii.get("thumburl"): continue
        if not re.search(r"\.(jpg|jpeg)$", title, re.I): continue
        if ii.get("height",0) and ii["width"]/max(1,ii["height"]) < 0.62: continue
        if GLOBAL_REJECT.search(title): continue
        if not re.search(r"CC|Public domain|PD", lic, re.I): continue
        artist = re.sub(r"<[^>]+>","",(meta.get("Artist") or {}).get("value","")).strip()[:120]
        out.append({"title":title,"url":ii["thumburl"],"license":lic,"artist":artist,
                    "query":q,"page":ii.get("descriptionurl",""),"w":ii["width"],"h":ii["height"]})
    return out

pool = {}
seed = []
try: seed = json.load(open("credits_seed.json"))
except Exception: pass
for name,(queries,must,miny) in POOLS.items():
    cands, seen = [], set()
    for q in queries:
        for round_ in range(3):
            try: got = commons(q)
            except Exception as e: print("pool fail",name,q,e,flush=True); got=[]
            raw_n = len(got)
            got = [c for c in got if re.search(must, c["title"], re.I)]
            if got or raw_n: break
            time.sleep(20)
        for c in got:
            if c["title"] not in seen: seen.add(c["title"]); cands.append(c)
    # deterministic varied order
    cands.sort(key=lambda c: hashlib.sha256(c["title"].encode()).hexdigest())
    if name in ("journal","candle_desk","manuscript"):
        cands.sort(key=lambda c: 1 if re.search(r"diary of|diary,|page \d|dpla", c["title"], re.I) else 0)
    for c in seed:
        if c.get("pool") == name and c["title"] not in seen and not GLOBAL_REJECT.search(c["title"]):
            seen.add(c["title"]); cands.append(c)
    pool[name] = cands
    need = CUE_POOL.count(name)
    print(f"pool {name}: {len(cands)} need {need}", flush=True)

N = 88
os.makedirs("assets", exist_ok=True)
used_titles, seen_sha, credits = set(), set(), []
seg_dur = edit_dur / N
for i in range(N):
    name = CUE_POOL[i]; _,_,miny = POOLS[name]
    FALLBACK = {"marcus":["colosseum","pantheon","forum"],"forum":["colosseum","pantheon","rome_aerial"],
      "colosseum":["forum","pantheon"],"pantheon":["forum","colosseum"],
      "archery":["journal","forum"],"rome_aerial":["colosseum","forum","rome_sunrise"],
      "rome_sunrise":["rome_aerial","colosseum"],"aerial_town":["rome_aerial","colosseum"],
      "candle_desk":["journal","night_house"],"cicero":["archery","forum"],"seneca":["candle_desk","journal"],
      "epictetus":["manuscript","journal"],"journal":["candle_desk","manuscript","walking"],
      "manuscript":["journal","forum"],"stars":["night_house","rome_sunrise"],
      "night_house":["candle_desk","stars"],"walking":["journal","rome_sunrise"],
      "pantheon":["forum","colosseum"],"aerial_farm":["rome_aerial","colosseum"]}
    cands = [c for c in pool[name] if c["title"] not in used_titles]
    got = None
    for relax in (0, 14, 26):
     if got: break
     trial = cands if relax == 0 else [c for fb in FALLBACK.get(name, []) for c in pool[fb] if c["title"] not in used_titles] + cands + ([c for pn in pool for c in pool[pn] if c["title"] not in used_titles] if relax == 26 else [])
     for c in trial:
         try:
             req = urllib.request.Request(c["url"], headers=UA)
             with urllib.request.urlopen(req, timeout=90) as r: blob = r.read()
         except Exception:
             used_titles.add(c["title"]); continue
         h = hashlib.sha256(blob).hexdigest()
         if h in seen_sha or len(blob) < 40000:
             used_titles.add(c["title"]); continue
         open("assets/tmp.jpg","wb").write(blob)
         lr = subprocess.run(["ffmpeg","-i","assets/tmp.jpg","-vf","signalstats,metadata=print:key=lavfi.signalstats.YAVG","-f","null","-"],capture_output=True,text=True)
         ym = re.search(r"YAVG=([0-9.]+)", lr.stderr)
         yavg = float(ym.group(1)) if ym else 0
         if yavg < miny - relax:
             used_titles.add(c["title"]); continue
         seen_sha.add(h); used_titles.add(c["title"])
         open(f"assets/{i:03d}.jpg","wb").write(blob)
         credits.append({**c,"cue":i,"t_start":round(i*seg_dur,2),"pool":name,"yavg":round(yavg,1),"sha256":h})
         got = c; break
    if not got: raise SystemExit(f"asset fail cue {i} pool {name} cands {len(cands)}")
    print(f"cue {i:02d} {name} YAVG={credits[-1]['yavg']} {got['title'][:90]}", flush=True)
assert len(seen_sha) == 88
for cue, bad in FLAGGED.items():
    assert bad not in credits[cue]["title"].lower(), (cue, credits[cue]["title"])
json.dump(credits, open(f"{OUT}/credits.json","w"), indent=1)
print(f"distinct {len(seen_sha)}/88 minYAVG={min(c['yavg'] for c in credits)}", flush=True)

# ---------- render: exact frame budget, no truncation ----------
fps = 30
total_frames = int(np.ceil(edit_dur * fps))
sent_ends=[w["e"] for w in words if w["w"].endswith((".","?","!"))]
bounds=[0.0]; target=edit_dur/N
for t in sent_ends:
    if len(bounds)<N:
        rem_t=(edit_dur-bounds[-1])/(N-len(bounds)+1)
        if t-bounds[-1]>=rem_t*0.72 and edit_dur-t>=(N-len(bounds))*2.8:
            bounds.append(t)
while len(bounds)<N: bounds.append(bounds[-1]+target)
bounds=bounds[:N]+[edit_dur]
_durs=[max(2.5,min(9.0,bounds[i+1]-bounds[i])) for i in range(N)]
frames_per=[int(round(d/sum(_durs)*total_frames)) for d in _durs]
frames_per[frames_per.index(max(frames_per))]+=total_frames-sum(frames_per)
print("cue_durs",[round(f/fps,2) for f in frames_per],flush=True)
print(f"total_frames={total_frames} dur={total_frames/fps:.3f} seg~{seg_dur:.3f}", flush=True)
os.makedirs("segs", exist_ok=True)
cue_start_frame = 0
for i in range(N):
    fr = frames_per[i]; sd = fr / fps
    zoom = "min(zoom+0.0006,1.10)" if i % 2 == 0 else "max(1.10-0.0006*on,1.0)"
    pan = f"(iw/zoom/2)+(on/{fr}-0.5)*60" if i % 3 == 0 else f"(iw/zoom/2)-(on/{fr}-0.5)*60" if i % 3 == 1 else "(iw/zoom/2)"
    vf = (f"split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
          f"gblur=sigma=26,eq=brightness=-0.10:saturation=0.85[bg];"
          f"[b]scale=1920:1080:force_original_aspect_ratio=decrease[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,scale=2133:1200,"
          f"zoompan=z='{zoom}':x='iw/2-{pan}':y='ih/2-(ih/zoom/2)':d={fr}:s=1920x1080:fps={fps},"
          f"eq=contrast=1.05:saturation=1.08:brightness=0.02,"
          f"fade=t=in:st=0:d=0.25,fade=t=out:st={sd-0.25:.2f}:d=0.25,format=yuv420p")
    run(["ffmpeg","-y","-v","error","-i",f"assets/{i:03d}.jpg","-vf",vf,
         "-frames:v",str(fr),"-c:v","libx264","-preset","ultrafast","-crf","21",f"segs/{i:03d}.mp4"])
    credits[i]["t_start"] = round(cue_start_frame/fps,2); cue_start_frame += fr
json.dump(credits, open(f"{OUT}/credits.json","w"), indent=1)
with open("vconcat.txt","w") as f:
    for i in range(N): f.write(f"file 'segs/{i:03d}.mp4'\n")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i","vconcat.txt","-c","copy","video_only.mp4"])
master = f"{OUT}/TSF_Day101_3DarkRules_1080p.mp4"
run(["ffmpeg","-y","-v","error","-i","video_only.mp4","-i",f"{OUT}/narration.wav",
     "-vf",f"ass={OUT}/captions.ass,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='Subscribe - workbook link in description':fontsize=44:fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=90:enable='gte(t,496)'","-map","0:v","-map","1:a",
     "-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","192k",
     "-movflags","+faststart",master])
# loudness trim loop on master (video copy)
for rnd in range(4):
    lm = loud(master); ii, tp = float(lm["input_i"]), float(lm["input_tp"])
    print("master loud", ii, tp, flush=True)
    if -14.5 <= ii <= -13.5 and tp <= -1.0: break
    g = min(-14.0-ii, -1.3-tp) if tp > -1.0 else -14.0-ii
    tmp = master + ".tmp.mp4"
    run(["ffmpeg","-y","-v","error","-i",master,"-map","0:v","-map","0:a","-c:v","copy",
         "-af",f"volume={g:.2f}dB","-c:a","aac","-b:a","192k","-movflags","+faststart",tmp])
    os.replace(tmp, master)
mdur = float(probe(master)["format"]["duration"])
print(f"master dur {mdur:.3f} last_word {words[-1]['e']} tail {mdur-words[-1]['e']:.2f}", flush=True)
assert mdur >= words[-1]["e"] + 0.8

shrunk = f"{OUT}/TSF_Day101_3DarkRules_1080p-shrunk.mp4"
run(["ffmpeg","-y","-v","error","-i",master,"-c:v","libx264","-preset","veryfast","-crf","28",
     "-c:a","aac","-b:a","160k",shrunk])
maxrate = int((90*8_000_000/mdur) - 192_000)
out4k = f"{OUT}/TSF_Day101_3DarkRules_4K.mp4"
run(["ffmpeg","-y","-v","error","-i",shrunk,"-vf","scale=3840:2160:flags=lanczos",
     "-c:v","libx264","-preset","veryfast","-crf","28","-maxrate",str(maxrate),
     "-bufsize",str(maxrate*2),"-c:a","aac","-b:a","192k",out4k])

# ---------- QC evidence: per-cue frame YAVG, contact sheets, chapters, description ----------
cue_yavg = []
for i in range(N):
    t = credits[i]["t_start"] + frames_per[i]/fps/2
    r = subprocess.run(["ffmpeg","-ss",f"{t:.2f}","-i",master,"-frames:v","1",
                        "-vf","signalstats,metadata=print:key=lavfi.signalstats.YAVG","-f","null","-"],
                       capture_output=True,text=True)
    ym = re.search(r"YAVG=([0-9.]+)", r.stderr)
    cue_yavg.append(round(float(ym.group(1)),1) if ym else None)
print("cue frame YAVG min", min(x for x in cue_yavg if x), cue_yavg, flush=True)
run(["ffmpeg","-y","-v","error","-i",master,"-vf",f"fps=36/{mdur:.0f},scale=320:180,tile=6x6",
     "-frames:v","1",f"{OUT}/contact36.jpg"])
# 88-cue contact: 8x11 tiles at cue mids via select
sel = "+".join(f"eq(n\\,{int((credits[i]['t_start']+frames_per[i]/fps/2)*fps)})" for i in range(N))
run(["ffmpeg","-y","-v","error","-i",master,"-vf",
     f"select='{sel}',scale=240:135,tile=8x11:margin=2:padding=2","-vsync","vfr","-frames:v","1",
     f"{OUT}/contact88.jpg"])
for t in [5,60,180,300,420,int(mdur-15)]:
    run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",master,"-frames:v","1",f"{OUT}/frame_{t}.jpg"])
# caption-overlap proof frame: densest caption moment
run(["ffmpeg","-y","-v","error","-ss","39.6","-i",master,"-frames:v","1",f"{OUT}/frame_caption.jpg"])
run(["ffmpeg","-y","-v","error","-ss",f"{mdur-0.5:.2f}","-i",master,"-frames:v","1",f"{OUT}/frame_last.jpg"])

def find_phrase(phrase):
    toks = norm(phrase)
    seq = [norm(w["w"])[0] if norm(w["w"]) else "" for w in words]
    for i in range(len(seq)-len(toks)+1):
        if seq[i:i+len(toks)] == toks: return words[i]["s"]
    return None
CHAPTERS = [("The Email That Steals Your Day","one bad email"),
 ("3 Drills, 1 Question","we will answer it with"),
 ("Drill 1: Look Down From Above","in meditations"),
 ("A Man Can Lose The Night","still lose the night"),
 ("Seneca's Evening Audit","seneca knew this loop"),
 ("Drill 2: Write 3 Lines","here is drill two"),
 ("Drill 3: Standards Without Scorekeeping","that leaves drill three"),
 ("Cicero's Archer","cicero gives the cleaner"),
 ("The 2 Columns","drill three has two columns"),
 ("See It At Its True Size","now bring all three drills")]
chapters = []
for title, phrase in CHAPTERS:
    t = find_phrase(phrase)
    assert t is not None, phrase
    chapters.append((t, title))
chapters[0] = (0.0, chapters[0][1])
def stamp(t): return f"{int(t//60)}:{int(t%60):02d}"
chapter_lines = [f"{stamp(t)} {title}" for t,title in chapters]
print("chapters", chapter_lines, flush=True)

credit_lines = []
for c in credits:
    title = re.sub(r"^File:","",c["title"]); title = re.sub(r"\.(jpg|jpeg|png)$","",title,flags=re.I)
    title = re.sub(r"\s+"," ",title).strip()
    if len(title) > 18: title = title[:18].rstrip()
    artist = re.sub(r"\s+"," ",c["artist"]).strip()
    if len(artist) > 11: artist = artist[:11].rstrip()
    credit_lines.append(f"{c['cue']+1}. {title} — {artist}, {c['license']}" if artist
                        else f"{c['cue']+1}. {title} — {c['license']}")
desc = ("Seneca ended the midnight replay with 3 questions, and Marcus Aurelius shrank every insult "
 "by zooming out. Subscribe to The Stoic Frame for daily Stoic discipline that holds under real pressure.\n\n"
 "Day 101. 3 drills in 1 session:\n"
 "1. The View from Above (Meditations 7.48, Discourses 1.14): zoom out until the problem is its true size.\n"
 "2. The Evening Audit (Seneca, On Anger 3.36; Enchiridion 16): close the day in 3 honest lines.\n"
 "3. Standards Without Scorekeeping (Cicero, De Finibus 3.22; Meditations 8.32): aim fully, release the wind.\n\n"
 "Get The Inner Citadel, the 90-Day Stoic Action Workbook:\n"
 "Starter ($4.99): https://buy.stripe.com/8x2cMY9Jd4YqgaO2fy73G0R\n"
 "Pro ($14.99): https://buy.stripe.com/aFa28k9JdaiK6AedYg73G0S\n"
 "VIP ($39.99): https://buy.stripe.com/6oU9AM1cHgH8f6K8DW73G0T\n\n"
 "Recommended Stoic editions (Amazon Associates, tag=sovereignco05-20):\n"
 "https://www.amazon.com/s?k=Marcus+Aurelius+Meditations+Hays&tag=sovereignco05-20\n\n"
 "Chapters:\n" + "\n".join(chapter_lines) + "\n\n"
 "Visual credits (Wikimedia Commons, 88 stills):\n" + "\n".join(credit_lines) + "\n\n"
 "#Stoicism #MarcusAurelius #Seneca #MensMentalHealth")
open(f"{OUT}/description.txt","w").write(desc)
print(f"description chars={len(desc)} credit_lines={len(credit_lines)}", flush=True)
assert len(credit_lines) == 88 and len(desc) <= 5000

qc = {"fix":"SEND_BACK87","script_words":len(script.split()),"source_narration_s":round(src_dur,3),
 "edited_s":round(edit_dur,3),"cuts":len(cuts),"saved_s":round(sum(c[1]-c[0] for c in cuts),2),
 "max_gap_after":round(max(gaps),3),"gaps_over_0_8_after":sum(g>0.8 for g in gaps),
 "asr_wer_approx":wer,"asr_last_word":aw[-1] if aw else None,"asr_max_gap":round(max(agaps),3) if agaps else None,
 "caption_groups":len(groups),"caption_events":len(events),"caption_overlaps":overlaps,"caption_max_chars":maxchars,
 "distinct_assets":len(seen_sha),"cues":N,"cue_pools":CUE_POOL,
 "flagged_cues":{str(k):credits[k]["title"] for k in FLAGGED},
 "source_yavg_min":min(c["yavg"] for c in credits),"cue_frame_yavg":cue_yavg,
 "cue_frame_yavg_min":min(x for x in cue_yavg if x),
 "chapters":chapter_lines,"description_chars":len(desc),"credit_lines":len(credit_lines),
 "gaps_ms":{"sentence":350,"paragraph":700,"sfx":0},
 "master":{"path":master,"sha256":sha(master),"bytes":os.path.getsize(master),
           "duration_s":mdur,"loudnorm":loud(master),"probe":probe(master)["streams"]},
 "shrunk":{"path":shrunk,"sha256":sha(shrunk),"bytes":os.path.getsize(shrunk),
           "duration_s":float(probe(shrunk)["format"]["duration"]),"loudnorm":loud(shrunk)},
 "out4k":{"path":out4k,"sha256":sha(out4k),"bytes":os.path.getsize(out4k),"maxrate_bps":maxrate,
          "duration_s":float(probe(out4k)["format"]["duration"]),"loudnorm":loud(out4k),
          "probe":probe(out4k)["streams"]}}
json.dump(qc, open(f"{OUT}/qc.json","w"), indent=1)
print(json.dumps({k:qc[k] for k in ("edited_s","cuts","max_gap_after","caption_overlaps",
  "distinct_assets","cue_frame_yavg_min","description_chars")}, indent=1), flush=True)
for k in ("master","shrunk","out4k"):
    print(k, qc[k]["sha256"], qc[k]["bytes"], qc[k]["duration_s"],
          qc[k]["loudnorm"]["input_i"], qc[k]["loudnorm"]["input_tp"], flush=True)
print("DONE_FIX87")
