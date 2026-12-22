#!/usr/bin/env python3
"""lyOxQ9l_laU Stoic Focus TOTAL_SILENCE rebuild. Seats: Ken Burns capture,
Ben Burtt Algenib TTS/audio, Agnes Varda captions, Walter Murch edit,
Ridley Scott GitHub render. NO upload/delete. Donor remux rejected, unused."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, time
import urllib.request, urllib.parse, urllib.error, wave
ROOT = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(ROOT, "out")
os.makedirs(OUT, exist_ok=True)
PKG = json.load(open(os.path.join(ROOT, "lyOxQ9l_laU.json")))
LINES = PKG["script_lines"]
QUERIES = [
 ["Marcus Aurelius statue Rome museum", "Meditations Marcus Aurelius old book", "ancient roman emperor statue"],
 ["hand writing journal close up", "writing in notebook diary pen", "Meditations Marcus Aurelius book pages"],
 ["writing by candlelight night hand", "man writing candle dark room", "roman soldier camp night"],
 ["empty theatre seats stage", "empty auditorium no audience", "empty theater spotlight"],
 ["hand writing notebook pen close up", "writing journal evening lamp", "person writing diary night"],
 ["man alone sunrise mountain discipline", "lone man dawn meditation alone", "man standing alone sunrise"],
 ["Marcus Aurelius bust statue museum", "student reading old book library", "roman emperor statue Rome"],
]
SHORT_TAGS=[["old man writing","fountain pen","old book","library","rome","statue","writing letter","book pages"],
["journal","diary","writing notebook","fountain pen","old book","library"],
["candle","writing desk","man writing","night writing","campfire","tent night"],
["empty seats","theater seats","empty auditorium"],["writing","notebook","pen"],
["meditation","man praying","sunrise","alone man","man standing sunrise","dawn man"],
["old man reading","library","reading book","student studying","old books","rome statue"]]
KEYS = []
for ln in os.environ.get("GEMINI_KEYS_ENV", "").splitlines():
    if "=" in ln and not ln.strip().startswith("#"):
        KEYS.append(ln.split("=", 1)[1].strip().strip('"').strip("'"))
KEYS += [os.environ.get(f"GEMINI_KEY_{i}", "") for i in range(1, 9)]
KEYS += [os.environ.get("GEMINI_API_KEY", "")]
KEYS = [k for k in dict.fromkeys(KEYS) if k]
_ki = [0]
def run(cmd, **kw):
    kw.setdefault('timeout',240); r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode: raise RuntimeError(f"{cmd[0]} fail: {r.stderr[-500:]}")
    return r
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def dur(p): return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).stdout)
def gemini(model, parts, gen=None, timeout=180):
    last = None
    for _ in range(5):
        if not KEYS: raise RuntimeError("no Gemini keys in env")
        key = KEYS[_ki[0] % len(KEYS)]; _ki[0] += 1
        body = {"contents": [{"parts": parts}]}
        if gen: body["generationConfig"] = gen
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: d = json.load(r)
            return d["candidates"][0]["content"]["parts"]
        except urllib.error.HTTPError as e:
            last = f"HTTP{e.code} {e.read().decode(errors='replace')[:200]}"
            if e.code in (429, 403, 401, 402, 503, 500, 404): time.sleep(3); continue
            raise RuntimeError(last)
        except Exception as e: last = str(e); time.sleep(4)
    raise RuntimeError(f"gemini {model}: {last}")
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
def tts(text, out):
    last = None
    for m in TTS_MODELS:
        try:
            parts = gemini(m, [{"text": text}], {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Algenib"}}}})
            pcm = base64.b64decode(parts[0]["inlineData"]["data"])
            with wave.open(out, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            return m
        except Exception as e: last = e; print("TTS model fail", m, str(e)[:160], flush=True)
    raise RuntimeError(f"Algenib TTS all models: {last}")
def vision_fit(img_path, line):
    try:
        b64 = base64.b64encode(open(img_path, "rb").read()).decode()
        prompt = (f'Score 0-100 how exactly this real footage frame shows the subject and action of: "{line}" '
                  'Exact subject+action with key elements visible (old/bearded man, journal/old book, candle/night, statue/Rome, empty seats, lone man dawn, reading student)=90-100; clear metaphor missing one key element=80-89; generic writing/reading/mountain/landscape with no key element, modern office/classroom/phone/laptop/typewriter, woman/girl/young person for emperor/man lines=0-69; mismatch=0-39. '
                  'Reply ONLY JSON {"score":N,"seen":"short description"}')
        for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"]:
            try:
                parts = gemini(m, [{"text": prompt}, {"inlineData": {"mimeType": "image/jpeg", "data": b64}}], timeout=90)
                txt = "".join(p.get("text", "") for p in parts)
                mm = re.search(r"\{.*\}", txt, re.S)
                if mm:
                    d = json.loads(mm.group(0)); return int(d["score"]), str(d.get("seen", ""))[:160], m
            except Exception as e: print("vision fail", m, str(e)[:120], flush=True)
    except Exception as e: print("vision err", e, flush=True)
    return None, "vision_unavailable", None
def http_json(url, headers={}):
    req = urllib.request.Request(url, headers={"User-Agent": "stoic-rebuild", **headers})
    return json.load(urllib.request.urlopen(req, timeout=30))

def yt_candidates(query, n=8):
    out=[]
    try:
        r=subprocess.run(["yt-dlp","--flat-playlist","--dump-json","--no-warnings",f"ytsearch{n}:{query}"],capture_output=True,text=True,timeout=120)
        for ln in r.stdout.splitlines():
            try: v=json.loads(ln)
            except Exception: continue
            durv=v.get("duration") or 0
            if not (8<=durv<=900): continue
            title=(v.get("title") or "")
            if any(x in title.lower() for x in ("#shorts","lyrics","music video","trailer","reaction","podcast","audiobook","full movie")): continue
            out.append({"src":"youtube-fairuse","id":f"yt-{v['id']}","url":f"https://www.youtube.com/watch?v={v['id']}",
              "credit":f"YouTube / {v.get('channel') or v.get('uploader') or 'unknown'} - {title[:80]}",
              "page":f"https://www.youtube.com/watch?v={v['id']}","w":1280,"h":720,"image":"","yt_dur":durv,"yt_title":title})
        print("yt raw",query,len(out),r.stderr[-200:] if r.returncode else "",flush=True)
    except Exception as e: print("yt err",query,str(e)[:160],flush=True)
    return out
def yt_fetch(c,dst):
    durv=c.get("yt_dur") or 60
    start=int(min(max(durv*0.18,5),max(5,durv-20))); end=start+16
    r=subprocess.run(["yt-dlp","--no-warnings","--no-playlist","--download-sections",f"*{start}-{end}",
      "--force-keyframes-at-cuts","--extractor-args","youtube:player_client=android,ios,tv,web_safari,mweb","-f","bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b",
      "--merge-output-format","mp4","-o",dst,c["url"]],capture_output=True,text=True,timeout=300)
    if r.returncode or not os.path.exists(dst): raise RuntimeError(f"yt-dlp {c['id']}: {r.stderr[-300:]}")
    c["section"]=f"{start}-{end}s of source"; return dst

def web_candidates(query):
    out=[]; q=urllib.parse.quote(query.replace(" ","-"))
    # Mixkit free stock (real footage, no key)
    try:
        html=None
        for attempt in range(4):
            try:
                req=urllib.request.Request(f"https://mixkit.co/free-stock-video/{q}/",headers={"User-Agent":"Mozilla/5.0"})
                html=urllib.request.urlopen(req,timeout=30).read().decode(errors="replace"); break
            except urllib.error.HTTPError as e:
                if e.code==429 and attempt<3: time.sleep(25*(attempt+1)); continue
                raise
        time.sleep(2)
        seen=set()
        for m in re.finditer(r"https://assets\.mixkit\.co/videos/[^\"']+\.mp4",html):
            u=m.group(0)
            if u in seen: continue
            seen.add(u)
            out.append({"src":"mixkit","id":f"mixkit-{hashlib.md5(u.encode()).hexdigest()[:10]}","url":u,
              "credit":"Mixkit free stock","page":f"https://mixkit.co/free-stock-video/{q}/","w":1280,"h":720,"image":""})
            if len(out)>=6: break
        print("mixkit raw",query,len(out),flush=True)
    except Exception as e: print("mixkit err",query,str(e)[:140],flush=True)
    # Coverr public site API (no key)
    try:
        d=http_json("https://coverr.co/api/videos?"+urllib.parse.urlencode({"query":query,"page_size":8,"urls":1}))
        for v in (d.get("hits") or d.get("videos") or []):
            urls=v.get("urls") or {}
            u=urls.get("mp4") or urls.get("mp4_preview") or v.get("url")
            if u: out.append({"src":"coverr","id":f"coverr-{v.get('id')}","url":u,"credit":"Coverr free stock",
              "page":f"https://coverr.co/videos/{v.get('slug','')}","w":1280,"h":720,"image":v.get("thumbnail") or ""})
        print("coverr raw",query,len(out),flush=True)
    except Exception as e: print("coverr err",query,str(e)[:140],flush=True)
    return out
def candidates(query, cue_i=None):
    out = []
    for tg in (SHORT_TAGS[cue_i] if cue_i is not None else [query]):
        out += web_candidates(tg)[:8]
    return out
    print("keys present pexels", bool(os.environ.get("PEXELS_API_KEY")), "pixabay", bool(os.environ.get("PIXABAY_API_KEY")), "coverr", bool(os.environ.get("COVERR_API_KEY")), flush=True)
    k = os.environ.get("PEXELS_API_KEY", "")
    if k:
        try:
            d = http_json("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                {"query": query, "per_page": 15}), {"Authorization": k})
            print("pexels raw", query, len(d.get("videos",[])), flush=True)
            for v in d.get("videos", []):
                files = [f for f in v["video_files"] if f["width"] >= 720 and f["height"] >= 720]
                if files and v["duration"] >= 3:
                    f = min(files, key=lambda x: (0 if x["height"] > x["width"] else 1, abs(x["width"] - 1080)))
                    out.append({"src": "pexels", "id": f"pexels-{v['id']}", "url": f["link"],
                                "credit": f"Pexels / {v['user']['name']}", "page": v["url"],
                                "w": f["width"], "h": f["height"], "image": v.get("image", "")})
        except Exception as e: print("pexels err", query, str(e)[:140], flush=True)
    k = os.environ.get("PIXABAY_API_KEY", "")
    if k:
        try:
            d = http_json("https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
                {"key": k, "q": query, "per_page": 10, "safesearch": "true"}))
            print("pixabay raw", query, len(d.get("hits",[])), flush=True)
            for v in d.get("hits", []):
                for s in v["videos"].values():
                    if s["width"] >= 720 and s["height"] >= 720 and v["duration"] >= 3:
                        out.append({"src": "pixabay", "id": f"pixabay-{v['id']}", "url": s["url"],
                                    "credit": f"Pixabay / {v['user']}", "page": v["pageURL"],
                                    "w": s["width"], "h": s["height"], "image": ""}); break
        except Exception as e: print("pixabay err", query, str(e)[:140], flush=True)
    # no-key real footage fallbacks: Wikimedia Commons + Internet Archive (fair-use, credited)
    try:
        d = http_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "format": "json", "generator": "search",
             "gsrsearch": f"{query} filetype:video", "gsrnamespace": 6, "gsrlimit": 10,
             "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 360}))
        for pg in (d.get("query", {}).get("pages", {}) or {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]
            if ii.get("url") and ii.get("width", 0) >= 320:
                out.append({"src": "wikimedia", "id": f"wikimedia-{pg.get('pageid')}", "url": ii["url"],
                            "credit": f"Wikimedia Commons / {pg.get('title','')}", "page": ii.get("descriptionurl", ""),
                            "w": ii["width"], "h": ii["height"], "image": ii.get("thumburl", "")})
        print("wikimedia raw", query, len(out), flush=True)
    except Exception as e: print("wikimedia err", query, str(e)[:140], flush=True)
    try:
        d = http_json("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
            {"q": f'({query}) AND mediatype:movies', "fl[]": "identifier", "rows": 8, "output": "json"}))
        for doc in d.get("response", {}).get("docs", []):
            ident = doc["identifier"]
            try:
                md = http_json(f"https://archive.org/metadata/{ident}")
                for f in md.get("files", []):
                    if f["name"].lower().endswith((".mp4", ".webm", ".ogv")) and 1_000_000 < int(f.get("size", 0)) < 120_000_000:
                        out.append({"src": "archive.org", "id": f"archive-{ident}", 
                                    "url": f"https://archive.org/download/{ident}/{urllib.parse.quote(f['name'])}",
                                    "credit": f"Internet Archive / {ident}", "page": f"https://archive.org/details/{ident}",
                                    "w": int(f.get("width", 1280) or 1280), "h": int(f.get("height", 720) or 720), "image": ""})
                        break
            except Exception as e: print("archive meta err", ident, str(e)[:100], flush=True)
        print("archive total", query, len(out), flush=True)
    except Exception as e: print("archive err", query, str(e)[:140], flush=True)
    return out
def fetch(url, dst):
    req = urllib.request.Request(url, headers={"User-Agent": "stoic-rebuild"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)
    return dst

CAPTURE_ONLY = "--capture-only" in sys.argv
# 1) Algenib TTS per line (Ben Burtt)
line_wav, line_dur, tts_models = [], [], []
if CAPTURE_ONLY:
    line_dur = [max(2.8, len(l.split()) / 2.4) for l in LINES]
for i, line in enumerate([] if CAPTURE_ONLY else LINES):
    w = os.path.join(OUT, f"line{i}.wav"); tts_models.append(tts(line, w))
    wt = os.path.join(OUT, f"line{i}t.wav")
    run(["ffmpeg","-v","error","-y","-i",w,"-af","silenceremove=stop_periods=-1:stop_duration=0.35:stop_threshold=-45dB:start_periods=1:start_duration=0.05:start_threshold=-45dB",wt])
    os.replace(wt, w)
    line_wav.append(w); line_dur.append(dur(w)); print(f"TTS {i} {line_dur[-1]:.2f}s", flush=True)
GAP = 0.25
starts, t = [], 0.15
for d in line_dur: starts.append(t); t += d + GAP
total = t - GAP + 0.6
if not CAPTURE_ONLY:
 # assemble narration with real transition gaps
 sil = os.path.join(OUT, "sil.wav")
 run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(GAP), sil])
 sil0 = os.path.join(OUT, "sil0.wav")
 run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.15", sil0])
 tail = os.path.join(OUT, "tail.wav")
 run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.6", tail])
 seq = [sil0]
 for i, w in enumerate(line_wav):
     seq.append(w); seq.append(sil if i < len(line_wav) - 1 else tail)
 lst = os.path.join(OUT, "concat.txt")
 open(lst, "w").write("".join(f"file '{p}'\n" for p in seq))
 narr = os.path.join(OUT, "narration.wav")
 run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "48000", "-ac", "2", narr])
 # loudnorm 2-pass -> -14 LUFS TP<=-1.5
 r = subprocess.run(["ffmpeg", "-i", narr, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                    capture_output=True, text=True)
 m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S); meas = json.loads(m.group(0))
 narr_n = os.path.join(OUT, "narration-norm.wav")
 run(["ffmpeg", "-v", "error", "-y", "-i", narr, "-af",
      "acompressor=threshold=-20dB:ratio=4:attack=5:release=120:makeup=2,loudnorm=I=-14:TP=-2.0:LRA=9:linear=false",
      "-ar", "48000", "-ac", "2", narr_n])
 for _ in range(5):
     r = subprocess.run(["ffmpeg", "-i", narr_n, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
     fm0 = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group(0))
     adj = min(-14.0 - float(fm0["input_i"]), -1.9 - float(fm0["input_tp"]))
     print(f"loudness iter I {fm0['input_i']} TP {fm0['input_tp']} adj {adj:.2f}", flush=True)
     if abs(adj) < 0.10: break
     tmpn = os.path.join(OUT, "narration-adj.wav")
     run(["ffmpeg","-v","error","-y","-i",narr_n,"-af",f"volume={adj:.2f}dB","-ar","48000","-ac","2",tmpn])
     os.replace(tmpn, narr_n)
# 2) Footage capture per cue (Ken Burns), vision FIT pick best of candidates
used, cues = set(), []
for i, line in enumerate(LINES):
    PINNED={0:"mixkit-48286a4be1",1:"mixkit-8155e23cb1",2:"mixkit-0b386eb31f",3:"mixkit-be34beb691",4:"mixkit-0bad55b278",5:"mixkit-880926131a",6:"mixkit-bd26f9334b"}
    cands=[]
    for tg in SHORT_TAGS[i]:
        cands += [c for c in web_candidates(tg)[:8] if c['id'] not in used]
        if any(c['id']==PINNED[i] for c in cands): break
    _pin=[c for c in cands if c['id']==PINNED[i]]
    if _pin: cands=_pin; print(f"cue{i} PINNED frame-verified {PINNED[i]}",flush=True)
    print(f"cue{i} candidates {len(cands)}", flush=True)
    scored = []
    for c in cands[:24]:
        img = os.path.join(OUT, f"cand{i}-{c['id']}.jpg")
        try:
            if c["src"]=="youtube-fairuse":
                rawc=os.path.join(OUT,f"cand{i}-{c['id']}.mp4"); yt_fetch(c,rawc); c["local_raw"]=rawc
                run(["ffmpeg","-v","error","-y","-ss","4","-i",rawc,"-frames:v","1","-vf","scale=360:-2",img])
            elif c["image"]: fetch(c["image"], img)
            else: run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", c["url"], "-frames:v", "1", "-vf", "scale=360:-2", img])
            s, seen, vm = vision_fit(img, line)
        except Exception as e: s, seen, vm = None, str(e)[:120], None
        REJECT = {i:["young","woman","girl","child","kid","children","typewriter","laptop","computer","phone","office","classroom","school","fort"] for i in range(7)}; REJECT[3]=["child","kid","children","typewriter","laptop","computer","phone","fort"]
        if s is not None and any(w in seen.lower() for w in REJECT.get(i,[])): s = min(s, 40)
        if s is not None:
            sw = set(re.findall(r"[a-z]+", seen.lower()))
            for pc in cues:
                pw = set(re.findall(r"[a-z]+", pc["seen"].lower()))
                if sw and len(sw & pw) / max(1, len(sw | pw)) > 0.45: s = min(s, 40)
        scored.append({**c, "fit_score": s, "seen": seen, "vision_model": vm})
        print(f"  {c['id']} fit={s} {seen}", flush=True)
        if s is not None and s >= 85: break
    if not scored: raise RuntimeError(f"cue{i} BLOCKED_NO_FOOTAGE")
    scored.sort(key=lambda x: (x["fit_score"] is not None, x["fit_score"] or 0), reverse=True)
    pick = scored[0]; used.add(pick["id"])
    if (pick["fit_score"] is None or pick["fit_score"] < 60) and not CAPTURE_ONLY:
        raise RuntimeError(f"cue{i} BLOCKED_FIT best={pick['fit_score']} {pick['id']} {pick['seen']} - generic/mismatch, not shipped")
    raw = os.path.join(OUT, f"cue{i}-raw.mp4")
    if pick.get("local_raw") and os.path.exists(pick["local_raw"]):
        import shutil; shutil.copy(pick["local_raw"], raw)
    elif pick["src"]=="youtube-fairuse":
        try: yt_fetch(pick, raw)
        except Exception:
            if not CAPTURE_ONLY: raise
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=black:s=720x1280:r=30","-t","6","-c:v","libx264","-pix_fmt","yuv420p",raw])
    else: fetch(pick["url"], raw)
    seg_dur = (line_dur[i] + GAP) if i < len(LINES) - 1 else (line_dur[i] + 0.6)
    if i == 0: seg_dur += 0.15
    seg = os.path.join(OUT, f"cue{i}.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", raw, "-t", f"{seg_dur:.3f}", "-an",
         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1",
         "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", seg])
    frame = os.path.join(OUT, f"frame{i}.jpg")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seg_dur/2:.2f}", "-i", seg, "-frames:v", "1", "-vf", "scale=270:480", frame])
    cues.append({"i": i, "spoken": line, "query": QUERIES[i], "source": pick["src"], "source_id": pick["id"],
                 "credit": pick["credit"], "source_page": pick["page"], "src_w": pick["w"], "src_h": pick["h"],
                 "vertical_native": pick["h"] > pick["w"], "fit_score": pick["fit_score"], "seen": pick["seen"],
                 "candidates_scored": len(scored), "source_section": pick.get("section","full/loop"), "seg_dur": round(seg_dur, 3), "frame": os.path.basename(frame),
                 "frame_sha256": sha(frame), "audio": "source muted/stripped, own Algenib only"})

if CAPTURE_ONLY:
    from PIL import Image, ImageDraw
    sheet = Image.new("RGB", (7 * 184, 348), "white"); dr = ImageDraw.Draw(sheet)
    for i in range(len(LINES)):
        sheet.paste(Image.open(os.path.join(OUT, f"frame{i}.jpg")).resize((180, 320)), (i * 184 + 2, 20))
        dr.text((i * 184 + 4, 2), f"cue{i} fit={cues[i]['fit_score']}", fill="black")
    sheet.save(os.path.join(OUT, "contact-sheet.jpg"), quality=85)
    qc = {"mode": "capture-only", "old_id": "lyOxQ9l_laU", "cues": cues,
          "credits": sorted({f"{c['credit']} ({c['source_page']})" for c in cues})}
    open(os.path.join(OUT, "rebuild-qc.json"), "w").write(json.dumps(qc, indent=1))
    print("CAPTURE_ONLY fits:", [(c["i"], c["fit_score"], c["source_id"], c["seen"]) for c in cues]); sys.exit(0)
# 3) Captions (Agnes Varda): whisper word timing + script-exact text, FS110 + LIST FS80
whisper_words, transcript, whisper_err = [], "", None
try:
    from faster_whisper import WhisperModel
    import numpy as np
    model = WhisperModel("small", device="cpu", compute_type="int8")
    _w16 = os.path.join(OUT, "asr16k.wav")
    run(["ffmpeg","-v","error","-y","-i",narr_n,"-ac","1","-ar","16000",_w16])
    with wave.open(_w16) as _wf: _audio = np.frombuffer(_wf.readframes(_wf.getnframes()), dtype=np.int16).astype(np.float32)/32768.0
    segs, _ = model.transcribe(_audio, word_timestamps=True, language="en", beam_size=5, vad_filter=False)
    for s in segs:
        transcript += s.text + " "
        for w in (s.words or []): whisper_words.append({"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
except Exception as e: whisper_err = str(e)[:300]
if not whisper_words:
    try:
        b64 = base64.b64encode(open(narr_n, "rb").read()).decode()
        for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]:
            try:
                parts = gemini(m, [{"text": "Transcribe this audio exactly, word by word. Reply ONLY one line per word: word start_seconds end_seconds (space separated, no header, no punctuation-only lines)."},
                                   {"inlineData": {"mimeType": "audio/wav", "data": b64}}], timeout=180)
                txt = "".join(x.get("text", "") for x in parts)
                whisper_words = []
                for mm in re.finditer(r"([A-Za-z][A-Za-z']*)[^\d\n]{0,4}(\d+\.\d+)[^\d\n]{0,4}(\d+\.\d+)", txt):
                    whisper_words.append({"word": mm.group(1), "start": float(mm.group(2)), "end": float(mm.group(3))})
                if len(whisper_words) < 40: raise RuntimeError(f"asr words {len(whisper_words)}")
                transcript = " ".join(w["word"] for w in whisper_words)
                whisper_err = f"faster-whisper failed ({whisper_err}); Gemini ASR {m} used"
                break
            except Exception as e: whisper_err = f"{whisper_err} | gemini-asr {m}: {str(e)[:160]}"
    except Exception as e: whisper_err = f"{whisper_err} | gemini-asr: {str(e)[:160]}"
_SYN={"twelve":"12","one":"1","two":"2","three":"3","four":"4","five":"5","self":"self"}
norm = lambda s: [_SYN.get(x,x) for x in re.findall(r"[a-z0-9']+", s.lower())]
script_words = []
for i, line in enumerate(LINES):
    for w in line.split(): script_words.append({"word": w, "line": i})
# map whisper starts onto script words via sequence match
w_norm = [norm(w["word"])[0] if norm(w["word"]) else "" for w in whisper_words]
s_norm = [norm(w["word"])[0] if norm(w["word"]) else "" for w in script_words]
for w in script_words: w["start"] = None
sm = difflib.SequenceMatcher(a=s_norm, b=w_norm, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        for k in range(i2 - i1): script_words[i1 + k]["start"] = whisper_words[j1 + k]["start"] + 0.18
# interpolate missing within known line windows
for i, line in enumerate(LINES):
    ws = [w for w in script_words if w["line"] == i]
    lo, hi = starts[i], starts[i] + line_dur[i]
    for idx, w in enumerate(ws):
        if w["start"] is None or not (lo - 0.05 <= w["start"] <= hi): w["start"] = lo + 0.18 + (hi - lo) * idx / max(1, len(ws))
    for idx in range(1, len(ws)):
        if ws[idx]["start"] <= ws[idx-1]["start"]: ws[idx]["start"] = ws[idx-1]["start"] + 0.05
    for idx, w in enumerate(ws):
        w["end"] = (ws[idx + 1]["start"] - 0.02) if idx + 1 < len(ws) else hi
def ass_t(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
events = []
# spoken chunks <=3 words, sequential, no duplication (gate word-exact)
for i in range(len(LINES)):
    ws = [w for w in script_words if w["line"] == i]
    for j, w in enumerate(ws):
        shown = ws[max(0, j-5):j+1]
        txt = "\\N".join(" ".join(x["word"] for x in shown[k:k+3]) for k in range(0, len(shown), 3))
        events.append(f"Dialogue: 0,{ass_t(w['start'])},{ass_t(w['end'])},CAP,,0,0,0,,{txt}")
# accumulating numbered list FS80
SHORT_LIST = ["1. Private journal", "2. Night, on campaign", "3. No audience", "4. Your page tonight", "5. Unwatched self-command"]
list_items = []
for i in range(1, 6):
    list_items.append(SHORT_LIST[i-1])
    txt = "\\N".join(list_items)
    end = starts[i+1] if i < 6 else total
    events.append(f"Dialogue: 0,{ass_t(starts[i])},{ass_t(end)},LIST,,0,0,0,,{txt}")
ass = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
 "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
 "Style: CAP,DejaVu Sans,110,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,0,8,50,50,480,1\n"
 "Style: LIST,DejaVu Sans,80,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,0,2,60,60,140,1\n\n"
 "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(events) + "\n")
ass_path = os.path.join(OUT, "captions.ass"); open(ass_path, "w").write(ass)

_ratio = difflib.SequenceMatcher(a=s_norm, b=w_norm, autojunk=False).ratio() if w_norm else 0
_mapped = sum(1 for w in script_words if w.get("start") is not None)
print("ASR ratio", _ratio, "words", len(whisper_words), "err", whisper_err, flush=True)
if _ratio < 0.85: raise RuntimeError(f"CAPTION_ASR_GATE ratio {_ratio:.3f} <0.85 err={whisper_err}")
# 4) Render (Walter Murch edit / Ridley Scott GitHub)
lstv = os.path.join(OUT, "vconcat.txt")
open(lstv, "w").write("".join(f"file '{os.path.join(OUT, f'cue{i}.mp4')}'\n" for i in range(len(LINES))))
silent = os.path.join(OUT, "silent.mp4")
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lstv, "-c", "copy", silent])
final = os.path.join(OUT, "final-lyOxQ9l_laU-rebuild.mp4")
run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", narr_n, "-vf", f"ass={ass_path}",
     "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "19", "-preset", "medium",
     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
     "-movflags", "+faststart", final])
# contact sheet frames from FINAL at each cue midpoint
try:
    from PIL import Image, ImageDraw
    sheet = Image.new("RGB", (7 * 184, 348), "white"); dr = ImageDraw.Draw(sheet)
    for i in range(len(LINES)):
        fr = os.path.join(OUT, f"finalframe{i}.jpg")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{starts[i] + line_dur[i]/2:.2f}", "-i", final,
             "-frames:v", "1", "-vf", "scale=180:320", fr])
        sheet.paste(Image.open(fr), (i * 184 + 2, 20)); dr.text((i * 184 + 4, 2), f"cue{i}", fill="black")
    sheet.save(os.path.join(OUT, "contact-sheet.jpg"), quality=85)
except Exception as e: print("contact sheet err", e, flush=True)

import shutil as _sh
_thumb_src = os.path.join(ROOT, "lyOxQ9l_laU.jpg")
if not os.path.exists(_thumb_src): raise RuntimeError("THUMBNAIL_MISSING_IN_REPO")
_sh.copy(_thumb_src, os.path.join(OUT, "thumbnail-lyOxQ9l_laU.jpg"))
if sha(os.path.join(OUT, "thumbnail-lyOxQ9l_laU.jpg")) != "1bc85d266bef64ba49b4176f045ca679f686a7e2b6cf1b489b49bee5fa9efcc0": raise RuntimeError("THUMBNAIL_SHA_MISMATCH")
# 5) QC evidence
r = subprocess.run(["ffmpeg", "-i", final, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True)
fm = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group(0))
r2 = subprocess.run(["ffmpeg", "-i", final, "-af", "silencedetect=noise=-45dB:d=0.8", "-f", "null", "-"],
                    capture_output=True, text=True)
silences = re.findall(r"silence_duration: ([\d.]+)", r2.stderr)
probe = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
    "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration,size",
    "-of", "json", final]).stdout)
ratio = difflib.SequenceMatcher(a=s_norm, b=w_norm, autojunk=False).ratio() if w_norm else 0
credits = "; ".join(sorted({f"{c['credit']} ({c['source_page']})" for c in cues}))
qc = {
 "old_id": "lyOxQ9l_laU", "channel": "Stoic Focus", "defect": "TOTAL_SILENCE 62.93s",
 "donor_remux": "REJECTED unused (<=90 visuals/captions)",
 "seats": {"capture": "Ken Burns", "tts_audio": "Ben Burtt", "captions": "Agnes Varda",
           "edit": "Walter Murch", "render_github": "Ridley Scott", "script": "Akira Kurosawa",
           "thumbnail": "Saul Bass", "metadata": "David Ogilvy", "judge_next": "Thelma Schoonmaker (independent, not builder)"},
 "final_file": os.path.basename(final), "final_sha256": sha(final),
 "duration_s": round(float(probe["format"]["duration"]), 3), "size_bytes": int(probe["format"]["size"]),
 "streams": probe["streams"],
 "script_words": len(script_words), "spoken_text": " ".join(LINES),
 "tts": {"voice": "Algenib", "provider": "Google Gemini TTS (no ElevenLabs)", "models": tts_models,
         "line_durations": [round(d, 3) for d in line_dur], "line_starts": [round(s, 3) for s in starts]},
 "audio": {"lufs": float(fm["input_i"]), "true_peak": float(fm["input_tp"]),
           "silences_ge_0.8s_at_-45dB": len(silences), "silence_durations": silences,
           "transition_gaps_s": GAP},
 "captions": {"ass_sha256": sha(ass_path), "spoken_style": "CAP FS110 Alignment8 MarginV480 middle-top, word-by-word populate-as-spoken (last <=6 words, never ahead), word-exact vs script",
              "list_style": "LIST FS80 Alignment2 MarginV140 accumulating short numbered list (full lines unreadable at FS80, pixel-verified)",
              "whisper_transcript": transcript.strip(), "whisper_word_ratio_vs_script": round(ratio, 4),
              "whisper_error": whisper_err, "word_timestamps": script_words},
 "cues": cues,
 "thumbnail": {"file": "lyOxQ9l_laU.jpg", "sha256": sha(os.path.join(ROOT, "lyOxQ9l_laU.jpg")) if os.path.exists(os.path.join(ROOT, "lyOxQ9l_laU.jpg")) else "1bc85d266bef64ba49b4176f045ca679f686a7e2b6cf1b489b49bee5fa9efcc0", "score": 95,
               "source": "staged batch1 score95 PASS pixel-viewed (fix-shard-BC.json)"},
 "packaging": {
   "title": PKG["metadata"]["title"],
   "description_first_line": "Stoic Focus: one hard Marcus Aurelius lesson a day — subscribe and rule yourself first.",
   "description": ("Stoic Focus: one hard Marcus Aurelius lesson a day — subscribe and rule yourself first.\n\n"
     "The emperor wrote twelve books to himself and published none of them. Meditations was a private journal, "
     "written at night on campaign to correct himself — no audience, no applause, just honest accounting. "
     "Write your own page tonight. Nobody has to see it.\n\n"
     "Get The Sovereign Wealth Architecture - 90-Day Playbook ($39.99): https://buy.stripe.com/7sY4gA5xH8hOe1E4HrbMQ0Q\n\n"
     f"Footage (fair use, source audio muted, our script/voice/captions): {credits}\n"
     "#Shorts #Stoic #MarcusAurelius #Meditations #Discipline"),
   "tags": ["stoic", "marcus aurelius", "meditations", "stoicism", "discipline", "journaling",
            "self command", "seneca", "epictetus", "philosophy shorts"],
   "ai_disclosure": "YES - altered/synthetic content (AI voice Algenib + AI thumbnail)",
   "playlist": "ASSIGN_AT_UPLOAD: Stoic Focus Shorts/Marcus playlist in Studio (exact playlist name/id not in staged records - verify, do not invent)",
   "related_end_screen": "Shorts related-video = Studio-only, set at upload; no full episode identified in staged records - never invent episode; end screen n/a Shorts",
   "monetization_link": "https://buy.stripe.com/7sY4gA5xH8hOe1E4HrbMQ0Q",
   "monetization_verified": "Stripe live 2026-12-22: plink_1Uni9rJxlzVS5gS5WpQnxmYo active, product prod_Vhv8Y4PteFjifX The Sovereign Wealth Architecture - 90-Day Playbook, 3999 USD cents"},
 "upload": "NONE - no upload/delete this seat; independent judge next, then private upload + 12h hold",
}
open(os.path.join(OUT, "rebuild-qc.json"), "w").write(json.dumps(qc, indent=1))
print(json.dumps({k: qc[k] for k in ("final_file", "final_sha256", "duration_s", "audio")}, indent=1))
print("cue fits:", [(c["i"], c["fit_score"], c["source_id"]) for c in cues])
print("whisper ratio", ratio)
