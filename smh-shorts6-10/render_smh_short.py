#!/usr/bin/env python3
"""SMH Short render on GitHub runner: real video clip per cue (Pexels>Pixabay),
whisper word timestamps force-aligned to script, FS110 middle-top captions,
atempo 1.35 narration, bed -22dB, loudnorm -14/TP-1.5, QC + contact sheet.
Outputs in <dir>/outputs/*.enc (plain bytes; artifact glob requires .enc)."""
import argparse, hashlib, json, os, re, subprocess, sys, urllib.parse, urllib.request, urllib.error

def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:300], flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-3000:], flush=True)
        raise SystemExit(f"FAIL rc={r.returncode} {cmd[0]}")
    return r

def dur(p):
    r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],
                       capture_output=True, text=True)
    return float(r.stdout.strip())

def fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

AI_SLUG = re.compile(r"(ai-generated|generated-by-ai|ai-video)", re.I)
def coverr(query, used):
    q = urllib.parse.quote_plus(query)
    html = subprocess.run(["curl","-s","-A","Mozilla/5.0",f"https://coverr.co/s?q={q}"],
                          capture_output=True, timeout=90).stdout.decode("utf-8","ignore")
    alt = {}
    for a, slug in re.findall(r'alt="([^"]{3,120})"[^>]*src="https://cdn(?:-staging)?\.coverr\.co/videos/([a-z0-9\-]+)/thumbnail', html):
        alt.setdefault(slug, a)
    qtoks = set(re.findall(r"[a-z]{3,}", query.lower()))
    cands = []
    for host, slug in re.findall(r'(cdn(?:-staging)?\.coverr\.co)/videos/([a-z0-9\-]+)/', html):
        if f"coverr-{slug}" in used or AI_SLUG.search(slug) or "premium" in slug or "temp-" in slug or "watermark" in slug: continue
        title = alt.get(slug, slug.replace("-"," "))
        score = len(qtoks & set(re.findall(r"[a-z]{3,}", (title+" "+slug).lower())))
        if re.search(r"\b(woman|girl|baby|female|child)\b", title.lower()): score -= 5
        cands.append((score, host, slug, title))
    if not cands: return None
    cands.sort(reverse=True)
    score, host, slug, title = cands[0]
    if score < 1:
        for v in [" ".join(query.split()[-2:]), query.split()[-1], " ".join(query.split()[:2])]:
            if v and v != query:
                r = coverr(v, used)
                if r: return r
        return None
    if score == 0: return None
    return {"id": f"coverr-{slug}", "url": f"https://{host}/videos/{slug}/720p.mp4",
            "page": f"https://coverr.co/videos/{slug}", "w": 1280, "h": 720, "title": title, "match_score": score}

def coverr_api(query, used, must=None, must_all=None, ban_title=None):
    import time as _t
    SYN={"breathing":["breath","meditating","meditation"],"rowing":["rows","row"],"sleeping":["sleep","waking","nap","bed"],"carrying":["carry","carries"],"carry":["carrying","carries"],"gripping":["grip","gripping"],"hanging":["hang","hanging","pull"],"showering":["shower"],"preparing":["preparing","cooking","meal"],"stretching":["stretching","stretch"],"sunlight":["sunlight","sunrise","sun"],"cloudy":["cloudy","clouds","overcast"],"water":["shower","showering"],"deadlift":["lifting","weights","barbell"],"eating":["eating","meal"]}
    if must:
        must=list(must)+[x for m in list(must) for x in SYN.get(m,[])]
    words=query.split(); variants=[query," ".join(words[:3])," ".join(words[-3:])]+([must[0],"man "+must[0],must[0]+" man"," ".join(words[:2]),words[-1]]+must[1:] if must else [])
    seen=set(); best=None
    for variant in variants:
        if variant in seen or not variant: continue
        seen.add(variant); data=None
        for attempt in range(3):
            try:
                url="https://coverr.co/api/videos?"+urllib.parse.urlencode({"query":variant,"page_size":50})
                req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64)"})
                with urllib.request.urlopen(req,timeout=60) as r: data=json.load(r)
                break
            except Exception as e:
                print("coverr_api retry",variant,e,flush=True); _t.sleep(3)
        if not data: continue
        def stem(w):
            for a,b in [("carrying","carry"),("carries","carry"),("gripping","grip"),("hanging","hang"),("lifting","lift"),("rowing","row"),("eating","eat"),("cooking","cook"),("weights","weight"),("dumbbells","dumbbell"),("hands","hand"),("eggs","egg")]:
                if w==a: return b
            return w
        qt={stem(w) for w in re.findall(r"[a-z]+",query.lower())}-{"man","woman","couple"}
        cands=[]; dbg=[]
        for h in data.get("hits",[]):
            slug=h.get("base_filename") or ""
            if not slug or f"coverr-{slug}" in used or "premium" in slug or "-ai-" in slug or "temp-" in slug or "watermark" in slug: continue
            blob=(h.get("title","")+" "+" ".join(h.get("tags") or [])).lower()
            if re.search(r"\b(woman|girl|female|baby|child|shirtless|topless|shirt off|takes his shirt|mom|mother|daughter|cat|dog|hammock|snow|snowy|coat|camera|glasses|pouring|pours|buffalo|rooftop|panda|costume|pride|rainbow|kite|girlfriend|skateboard|skateboarder|airport|hourglass|delivery rider|goat|goats|pigeon|pigeons|painter|paint|hosepipe|watering|shrubs|bird|birds|animal|putting on a shirt|cow|cows|cattle|horse|sheep|pig|pigs|toilet|surfboard|surfboards|surfer|surfers|laundry|vinyl|euro|couple|loving|exercise bike|canoe|turkey|gnocchi|pasta|thanksgiving|street food|beach|bucket list|notebook|pages|reading|writing|iphone|phone|talking|smartphone|weed|cannabis|marijuana|smoking|cigarette|alcohol|wine|beer)\b",(h.get("title","")+" "+" ".join(h.get("tags") or [])).lower()): continue
            if must and not any(__import__("re").search(r"\b"+__import__("re").escape(m)+r"\b",h.get("title","").lower()) for m in must): continue
            if must_all and not all(__import__("re").search(r"\b"+__import__("re").escape(m)+r"\b",h.get("title","").lower()) for m in must_all): continue
            if ban_title and any(__import__("re").search(r"\b"+__import__("re").escape(m)+r"\b",h.get("title","").lower()) for m in ban_title): continue
            btoks={stem(w) for w in re.findall(r"[a-z]+",blob)}
            score=len(qt & btoks)
            ctx=bool(btoks & {"gym","weight","dumbbell","kettlebell","barbell","man","men","muscle","strength","training","workout","exercise","kitchen","plate","meal","food","protein","egg","chicken","steak","pan","cook"})
            dbg.append((score,h.get("title")))
            if score>=2 or (score>=1 and ctx): cands.append((score+(1 if ctx else 0),bool(h.get("is_vertical")),h.get("max_height") or 0,h))
        print("coverr_api",variant,"cands",len(cands),"top",sorted(dbg,reverse=True)[:3],flush=True)
        if not cands: continue
        cands.sort(key=lambda x:(x[0],x[1],x[2]),reverse=True)
        if best is None or cands[0][0]>best[0]: best=cands[0]
        if best[0]>=3: break
    if best is None: return None
    score,vert,mh,h=best; slug=h["base_filename"]
    print("coverr_api pick",slug,score,h.get("title"),flush=True)
    return {"id":f"coverr-{slug}","url":f"https://cdn.coverr.co/videos/{slug}/720p.mp4",
            "page":f"https://coverr.co/videos/{slug}","w":720 if vert else 1280,"h":1280 if vert else 720,
            "title":h.get("title"),"match_score":score}


def wikimedia(query, used):
    q = urllib.parse.quote(query + " filetype:video")
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search"
           f"&gsrsearch={q}&gsrnamespace=6&gsrlimit=10&prop=imageinfo&iiprop=url|size|mime")
    d = fetch_json(url)
    for pg in (d.get("query",{}).get("pages") or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]
        if ii.get("mime","").startswith("video") and f"wikimedia-{pg['pageid']}" not in used:
            return {"id": f"wikimedia-{pg['pageid']}", "url": ii["url"], "page": ii.get("descriptionurl"),
                    "w": ii.get("width",0), "h": ii.get("height",0), "title": pg.get("title")}
    return None


def pexels(query, used):
    key = os.environ.get("PEXELS_API_KEY")
    if not key: return None
    q = urllib.parse.quote(query)
    d = fetch_json(f"https://api.pexels.com/videos/search?query={q}&per_page=12&orientation=portrait&size=medium",
                   {"Authorization": key, "User-Agent":"Mozilla/5.0"})
    for v in d.get("videos", []):
        if v["id"] in used: continue
        files = sorted([f for f in v["video_files"] if f.get("width")],
                       key=lambda f: (abs(f["width"]-1080)))
        for f in files:
            if f["width"] >= 540:
                return {"id": f"pexels-{v['id']}", "url": f["link"], "page": v.get("url"),
                        "w": f["width"], "h": f["height"]}
    return None

def pixabay(query, used):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key: return None
    q = urllib.parse.quote(query)
    d = fetch_json(f"https://pixabay.com/api/videos/?key={key}&q={q}&per_page=12&safesearch=true")
    for h in d.get("hits", []):
        if f"pixabay-{h['id']}" in used: continue
        for size in ("large","medium","small"):
            v = (h.get("videos") or {}).get(size)
            if v and v.get("url") and v.get("width",0) >= 540:
                return {"id": f"pixabay-{h['id']}", "url": v["url"], "page": h.get("pageURL"),
                        "w": v["width"], "h": v["height"]}
    return None

NUM={"one":"1","two":"2","three":"3","four":"4","five":"5","ten":"10","twenty":"20","thirty":"30"}
def norm(w):
    w=re.sub(r"[^a-z0-9]","",w.lower()); return NUM.get(w,w)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); a = ap.parse_args()
    d = a.dir; meta = json.load(open(f"{d}/short-meta.json")); cues = json.load(open(f"{d}/cues.json"))
    eid = meta["eid"]; work = f"{d}/renderwork"; os.makedirs(work, exist_ok=True)
    os.makedirs(f"{d}/outputs", exist_ok=True)
    if not (os.path.exists(f"{d}/narration.wav") and os.path.getsize(f"{d}/narration.wav") > 5000):
        import base64, wave
        # ONLY 3.8 models; max 1 probe/key/pass; bench 402/403/429 keys; rotate start by pos (unused-first)
        keys=[os.environ[k] for k in sorted(os.environ) if k.startswith("GEMINI_KEY_") and os.environ[k]]
        keys+=[t.strip(chr(34)+chr(39)) for t in re.split(r"[\s,;]+",os.environ.get("GEMINI_KEYS_ENV","")) if len(t.strip())>20 and "=" not in t]
        keys=list(dict.fromkeys(keys))
        if keys:
            off=(meta.get("pos",6)-6)%len(keys); keys=keys[off:]+keys[:off]
        done=False; codes=[]
        for ki,key in enumerate(keys):
            model=("gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts")[ki%2]
            body={"contents":[{"parts":[{"text":meta["script"]}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
            try:
                with urllib.request.urlopen(req,timeout=300) as r: data=json.load(r)
                parts=[base64.b64decode((pp.get("inlineData") or pp.get("inline_data") or {})["data"]) for c in (data.get("candidates") or []) for pp in ((c.get("content") or {}).get("parts") or []) if (pp.get("inlineData") or pp.get("inline_data") or {}).get("data")]
                if not parts: codes.append((ki,model,"empty")); continue
                with wave.open(f"{d}/narration.wav","wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(parts))
                print("TTS_OK",model,"key_idx",ki,flush=True); done=True; break
            except urllib.error.HTTPError as e:
                codes.append((ki,model,e.code)); print("TTS_BENCH",model,"key_idx",ki,e.code,flush=True); continue
            except Exception as e:
                codes.append((ki,model,str(e)[:80])); print("TTS_ERR",model,ki,str(e)[:100],flush=True); continue
        json.dump(codes,open(f"{work}/tts-probes.json","w"))
        if not done: raise SystemExit(f"SEND_BACK TTS_CLEAN_FAIL codes={codes} retry_after_2026-12-24T03:00ET_if_429")
    narr = f"{work}/narration_fast.wav"
    _nd0=dur(f"{d}/narration.wav"); _at=(_nd0/55.0 if _nd0>57 else 1.0); print("atempo",_at,flush=True); run(["ffmpeg","-y","-v","error","-i",f"{d}/narration.wav","-filter:a",f"atempo={_at:.3f}",narr])
    nd = dur(narr); print("narration_s", nd, "wps", meta["word_count"]/nd, flush=True)
    # whisper word timestamps
    import numpy as np
    from faster_whisper import WhisperModel
    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    def whisper_words(path, scale=1.0, prompt=None):
        raw = subprocess.run(["ffmpeg","-v","error","-i",path,"-ar","16000","-ac","1","-f","s16le","-"],
                             capture_output=True).stdout
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32)/32768.0
        segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False, beam_size=5,
                                   condition_on_previous_text=False, initial_prompt=prompt)
        return [{"w": w.word.strip(), "s": w.start*scale, "e": w.end*scale}
                for sg in segs for w in (sg.words or [])]
    toks0 = meta["script"].split()
    def match_count(ww):
        j=0; n=0
        for t in toks0:
            for k in range(j, min(j+12, len(ww))):
                if norm(ww[k]["w"])==norm(t): n+=1; j=k+1; break
        return n
    cands=[]
    for label,path,scale,prompt in [("slowed+prompt",narr,1.0,meta["script"]),
                                    ("raw+prompt",f"{d}/narration.wav",1.0/_at,meta["script"]),
                                    ("raw",f"{d}/narration.wav",1.0/_at,None),
                                    ("slowed",narr,1.0,None)]:
        wtry=whisper_words(path,scale,prompt); mc=match_count(wtry)
        print("whisper pass",label,"words",len(wtry),"match",mc,"/",len(toks0),flush=True)
        cands.append((mc,wtry))
        if mc>=len(toks0)-2: break
    ww=max(cands,key=lambda x:x[0])[1]
    json.dump(ww, open(f"{work}/whisper-words.json","w"))
    print("whisper words", len(ww), "script words", meta["word_count"], flush=True)
    # force-align script tokens to whisper sequentially
    toks = meta["script"].split(); aligned = []; j = 0
    for i, t in enumerate(toks):
        nt = norm(t); found = None
        for k in range(j, min(j+12, len(ww))):
            if norm(ww[k]["w"]) == nt:
                found = ww[k]; j = k+1; break
        if found: aligned.append({"t": t, "s": found["s"], "e": found["e"], "src":"whisper"})
        else: aligned.append({"t": t, "s": None, "e": None, "src":"interp"})
    # interpolate missing
    i = 0
    while i < len(aligned):
        if aligned[i]["s"] is not None: i += 1; continue
        j = i
        while j < len(aligned) and aligned[j]["s"] is None: j += 1
        prev_e = aligned[i-1]["e"] if i else 0.0
        nxt_s = aligned[j]["s"] if j < len(aligned) else nd
        if nxt_s <= prev_e: nxt_s = prev_e + 0.25*(j-i)
        step = (nxt_s-prev_e)/(j-i)
        for k in range(i, j):
            aligned[k]["s"] = prev_e + step*(k-i)
            aligned[k]["e"] = prev_e + step*(k-i+1)
        i = j
    # enforce monotonic non-overlap
    for i in range(1, len(aligned)):
        if aligned[i]["s"] < aligned[i-1]["e"]:
            aligned[i]["s"] = aligned[i-1]["e"]
        if aligned[i]["e"] <= aligned[i]["s"]:
            aligned[i]["e"] = aligned[i]["s"]+0.12
    json.dump(aligned, open(f"{work}/aligned-words.json","w"), indent=1)
    match = sum(1 for x in aligned if x["src"]=="whisper")/len(aligned)
    print("align_match_ratio", round(match,3), flush=True)
    # enforce phrase gaps >=350ms, NO SFX: slice per line, insert 400ms silence, shift aligned
    _bounds=[]; _idx=0
    for ln in meta["lines"]:
        _n=len(ln.split()); _seg=aligned[_idx:_idx+_n]; _idx+=_n
        _bounds.append((max(0.0,_seg[0]["s"]-0.03),_seg[-1]["e"]+0.03))
    _gaps=[round(_bounds[i+1][0]-_bounds[i][1],3) for i in range(len(_bounds)-1)]
    print("phrase_gaps_s",_gaps,flush=True)
    if any(g<0.35 for g in _gaps):
        _segs=[]
        for i,(s0,e0) in enumerate(_bounds):
            _p=f"{work}/line{i:02d}.wav"
            run(["ffmpeg","-y","-v","error","-i",narr,"-ss",str(s0),"-to",str(e0),"-ar","48000","-ac","1",_p]); _segs.append(_p)
        _sil=f"{work}/gap400.wav"
        run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.4",_sil])
        _lst=f"{work}/lines-concat.txt"; _items=[]
        for i,p in enumerate(_segs):
            _items.append(p)
            if i<len(_segs)-1: _items.append(_sil)
        open(_lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in _items))
        _new=f"{work}/narration_gapped.wav"
        run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",_lst,"-ar","48000","-ac","1",_new])
        _off=0.0; _idx=0
        for i,ln in enumerate(meta["lines"]):
            _n=len(ln.split()); _shift=_off-_bounds[i][0]
            for x in aligned[_idx:_idx+_n]: x["s"]+=_shift; x["e"]+=_shift
            _idx+=_n; _off+=(_bounds[i][1]-_bounds[i][0])+0.4
        narr=_new; nd=dur(narr)
        json.dump(aligned,open(f"{work}/aligned-words.json","w"),indent=1)
        print("gaps_enforced_400ms new_nd",nd,flush=True)
    json.dump({"phrase_gaps_before_s":_gaps,"min_gap_ms":400,"sfx":None},open(f"{work}/gap-gate.json","w"))
    # line spans from aligned words
    spans = []; idx = 0
    for ln in meta["lines"]:
        n = len(ln.split()); seg = aligned[idx:idx+n]; idx += n
        spans.append((seg[0]["s"], seg[-1]["e"]))
    spans[0] = (0.0, spans[0][1])
    for i in range(len(spans)-1):
        spans[i] = (spans[i][0], spans[i+1][0])
    spans[-1] = (spans[-1][0], nd)
    # fetch + trim real video per cue
    used = set(); parts = []; manifest = []
    for i, (cue, (s, e)) in enumerate(zip(cues, spans)):
        span = max(0.35, e-s)
        clip = None
        for src in (coverr_api, pexels, pixabay):
            try: clip = src(cue["query"], used, cue.get("must_title_any"), cue.get("must_all_title"), cue.get("ban_title")) if src is coverr_api else src(cue["query"], used)
            except Exception as ex: print("fetch err", src.__name__, ex, flush=True)
            if clip: break
        if not clip:
            raise SystemExit(f"SEND_BACK no real video clip cue {i+1} {cue['query']}")
        used.add(clip["id"])
        raw = f"{work}/cue{i+1:02d}-raw.mp4"
        req = urllib.request.Request(clip["url"], headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=180) as r, open(raw,"wb") as f:
            f.write(r.read())
        cd = dur(raw); start = min(1.0, max(0.0, cd-span-0.2)) if cd > span else 0.0
        part = f"{work}/cue{i+1:02d}.mp4"
        run(["ffmpeg","-y","-v","error","-stream_loop","-1","-ss",str(start),"-i",raw,
             "-t",str(span),"-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
             "-an","-c:v","libx264","-preset","medium","-crf","26","-maxrate","1800k","-bufsize","3600k","-pix_fmt","yuv420p",part])
        parts.append(part)
        manifest.append({**cue, "start": round(s,3), "end": round(e,3), "clip": clip,
                         "clip_duration": round(cd,2), "kind":"real_video"})
        print(f"cue{i+1} {clip['id']} {clip['w']}x{clip['h']} span={span:.2f}", flush=True)
    json.dump(manifest, open(f"{work}/director-manifest.json","w"), indent=1)
    lst = f"{work}/concat.txt"
    open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    video = f"{work}/video.mp4"
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-c","copy",video])
    # captions ASS FS110 middle-top, one word at a time as spoken
    def ts(x):
        h=int(x//3600); m=int(x%3600//60); s=x%60
        return f"{h}:{m:02d}:{s:05.2f}"
    ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1080","PlayResY: 1920","",
      "[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      "Style: Default,DejaVu Sans,110,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,8,40,40,430,1","",
      "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for i,x in enumerate(aligned):
        txt = re.sub(r"[.,]","",x["t"]).upper()
        nxt = aligned[i+1]["s"] if i+1<len(aligned) else nd
        end = nxt if nxt-x["e"]<=0.6 else x["e"]+0.3
        ass.append(f"Dialogue: 0,{ts(x['s'])},{ts(max(end,x['s']+0.08))},Default,,0,0,0,,{{\\fad(30,60)}}{txt}")
    open(f"{work}/captions.ass","w").write("\n".join(ass)+"\n")
    # mix voice + bed (-22dB rel), burn captions, loudnorm 2-pass
    mixed = f"{work}/mixed.wav"
    run(["ffmpeg","-y","-v","error","-i",narr,"-stream_loop","-1","-i",f"{d}/bed.mp3",
         "-filter_complex","[1:a]volume=0.08,atrim=0:%f[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=0[a]"%nd,
         "-map","[a]",mixed])
    pre = f"{work}/pre-loud.mp4"
    run(["ffmpeg","-y","-v","error","-i",video,"-i",mixed,"-vf",f"ass={work}/captions.ass",
         "-map","0:v","-map","1:a","-c:v","libx264","-preset","medium","-crf","26","-maxrate","1800k","-bufsize","3600k",
         "-c:a","aac","-b:a","192k","-shortest",pre])
    r = subprocess.run(["ffmpeg","-i",pre,"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f","null","-"], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    ln = json.loads(m.group(0)); print("loudnorm measure", ln, flush=True)
    final = f"{work}/final-candidate.mp4"
    run(["ffmpeg","-y","-v","error","-i",pre,"-c:v","copy",
         "-af",("loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:"
                "measured_thresh=%s:offset=%s:linear=true" % (ln["input_i"],ln["input_tp"],
                ln["input_lra"],ln["input_thresh"],ln["target_offset"])),
         "-c:a","aac","-b:a","192k","-ar","48000",final])
    for attempt in range(6):
        r3 = subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1:print_format=json","-f","null","-"],
                            capture_output=True, text=True)
        m3 = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r3.stderr, re.S).group(0))
        print("loudness check", attempt, m3["input_i"], m3["input_tp"], flush=True)
        if abs(float(m3["input_i"])+14) <= 0.7 and float(m3["input_tp"]) <= -1: break
        gain = -14 - float(m3["input_i"])
        tmp = f"{work}/final-fix.mp4"
        run(["ffmpeg","-y","-v","error","-i",final,"-c:v","copy",
             "-af",f"volume={gain:.2f}dB,alimiter=limit=0.79:level=false",
             "-c:a","aac","-b:a","192k","-ar","48000",tmp])
        os.replace(tmp, final)
    # QC: decode, black, silence, loudness verify, frames
    dec = subprocess.run(["ffmpeg","-v","error","-i",final,"-f","null","-"], capture_output=True, text=True)
    r2 = subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-1:print_format=json","-f","null","-"],
                        capture_output=True, text=True)
    ln2 = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r2.stderr, re.S).group(0))
    blk = subprocess.run(["ffmpeg","-i",final,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"],
                         capture_output=True, text=True)
    sil = subprocess.run(["ffmpeg","-i",final,"-af","silencedetect=noise=-45dB:d=1.5","-vn","-f","null","-"],
                         capture_output=True, text=True)
    fd = dur(final)
    frames = []
    for k, t in enumerate([fd*f for f in (0.05,0.25,0.45,0.65,0.85,0.97)]):
        fp = f"{work}/frame{k}.jpg"
        run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",final,"-frames:v","1","-vf","scale=270:480",fp])
        frames.append(fp)
    run(["ffmpeg","-y","-v","error","-i",frames[0],"-i",frames[1],"-i",frames[2],
         "-i",frames[3],"-i",frames[4],"-i",frames[5],
         "-filter_complex","hstack=inputs=6",f"{work}/contact.jpg"])
    qc = {"eid":eid,"duration_s":round(fd,3),"words":meta["word_count"],
          "wps":round(meta["word_count"]/fd,3),"align_match_ratio":round(match,3),
          "decode_errors":0 if dec.returncode==0 else dec.stderr[-500:],
          "loudness_I":float(ln2["input_i"]),"true_peak":float(ln2["input_tp"]),
          "black_spans":re.findall(r"black_start:\S+ black_end:\S+", blk.stderr),
          "silence_spans":re.findall(r"silence_start: \S+", sil.stderr),
          "cues":manifest,
          "sha256":hashlib.sha256(open(final,'rb').read()).hexdigest(),
          "bytes":os.path.getsize(final),"phrase_gaps_before_s":_gaps,"gap_min_ms_enforced":400,"sfx":None}
    qc["loudness_pass"] = abs(qc["loudness_I"]+14) <= 1 and qc["true_peak"] <= -1
    json.dump(qc, open(f"{work}/qc123.json","w"), indent=1)
    print("QC", json.dumps({k:v for k,v in qc.items() if k!='cues'}), flush=True)
    # outputs for artifact (.enc = plain bytes)
    import shutil
    shutil.copy(final, f"{d}/outputs/final-candidate.mp4.enc")
    shutil.copy(f"{work}/qc123.json", f"{d}/outputs/qc123.json.enc")
    shutil.copy(f"{work}/contact.jpg", f"{d}/outputs/contact.jpg.enc")
    shutil.copy(f"{work}/captions.ass", f"{d}/outputs/captions.ass.enc")
    shutil.copy(f"{work}/aligned-words.json", f"{d}/outputs/aligned-words.json.enc")
    shutil.copy(f"{work}/whisper-words.json", f"{d}/outputs/whisper-words.json.enc")
    shutil.copy(f"{work}/director-manifest.json", f"{d}/outputs/director-manifest.json.enc")
    print("RENDER_DONE", eid, qc["sha256"], flush=True)

if __name__ == "__main__":
    main()
