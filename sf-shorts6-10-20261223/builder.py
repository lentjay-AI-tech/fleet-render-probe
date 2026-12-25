#!/usr/bin/env python3
"""SF Shorts 6-10 GitHub render. Per SID: fetch real clip/cue (Openverse->Commons,
keyword FIT gate, license recorded), Gemini TTS Algenib ONLY
gemini-3.8-flash-tts / gemini-3.8-flash-lite-tts, key bench on 402/403,
429 = max 1 probe/model/key/pass; flash 429 rotates to lite same key (rotate-now 2026-12-25), whisper word timing,
>=350ms silence gaps at cue boundaries, NO SFX, FS110 middle-top captions,
loudnorm -14 LUFS, QC evidence + contact sheet. Exit 3 = quota, retry cron."""
import base64, json, os, re, subprocess, sys, urllib.request, urllib.parse, urllib.error, wave, hashlib, zipfile
SID = sys.argv[1]
ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "packages", SID)
meta = json.load(open(os.path.join(D, "short-meta.json")))
man = json.load(open(os.path.join(D, "director-manifest.json")))
UA = {"User-Agent": "MusePipeline/1.0 (video production asset fetch)"}
def run(cmd):
    print("+", " ".join(str(c) for c in cmd)[:260], flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-1500:], r.stderr[-2500:], flush=True)
        raise SystemExit(f"SEND_BACK rc={r.returncode} {cmd[0]}")
    return r
def dur(p):
    v=run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).stdout.strip()
    if v and v!="N/A": return float(v)
    v=run(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=duration","-of","csv=p=0",p]).stdout.strip()
    if v and v!="N/A": return float(v)
    # wav fallback: frames/rate
    import wave as _w
    with _w.open(p) as w: return w.getnframes()/w.getframerate()
def sha(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()
def getj(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
STOP=set("the a an and or of to in on for with at by from your when that are you not".split())
def toks(s): return set(w for w in re.findall(r"[a-z]{3,}", (s or "").lower()) if w not in STOP)
BAD=re.compile(r"night|house|liberty|gift shop|angel|golden|map|diagram|chart|logo|screenshot|flag|poster|illustration|drawing|icon|cigarette|anime|cartoon|animated|animation|pixar|cgi|3d render|rendered|character design|video game|gameplay",re.I)
# ---------- fetch real clips: Coverr + Mixkit keyless (proven routes) ----------
import time, gzip
BROWSER_UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
def fetch_text(url):
    req=urllib.request.Request(url,headers={"User-Agent":BROWSER_UA,"Accept-Encoding":"gzip"})
    try:
        with urllib.request.urlopen(req,timeout=45) as r:
            raw=r.read()
            if "gzip" in str(r.headers.get("Content-Encoding","")):
                try: raw=gzip.decompress(raw)
                except Exception: pass
            return r.status, raw.decode("utf-8","ignore")
    except Exception as e:
        print("fetch_text fail",url[:80],str(e)[:80],flush=True); return 0,""
def stem(w): return w[:-1] if len(w)>3 and w.endswith("s") else w
def stoks(s): return set(stem(w) for w in toks(s))
AI_SLUG=re.compile(r"(^user-ai-generation-|ai-generated|ai-generation)")
def coverr_cands(query):
    st,html=fetch_text("https://coverr.co/s?q="+urllib.parse.quote_plus(query))
    out=[]; seen=set(); alt={}
    for a,slug in re.findall(r'alt="([^"]{3,120})"[^>]*src="https://cdn(?:-staging)?\.coverr\.co/videos/([a-z0-9\-]+)/thumbnail',html):
        alt.setdefault(slug,a)
    for host,slug in re.findall(r'(cdn(?:-staging)?\.coverr\.co)/videos/([a-z0-9\-]+)/',html):
        if slug in seen or AI_SLUG.search(slug): continue
        seen.add(slug); title=alt.get(slug) or slug.replace("-"," ")
        out.append({"url":f"https://{host}/videos/{slug}/720p.mp4","title":title+" "+slug.replace("-"," "),
                    "src":f"https://coverr.co/videos/{slug}","license":"Coverr License","provider":"coverr"})
    return out
def mixkit_cands(query):
    slugq=re.sub(r"[^a-z0-9]+","-",query.lower()).strip("-")
    st,html=fetch_text(f"https://mixkit.co/free-stock-video/{slugq}/")
    lic={}
    for name,notice in re.findall(r'"name":"([^"]+)","copyrightNotice":"([^"]+)"',html):
        lic[name.strip().lower()]=notice
    out=[]; seen=set()
    for slug,vid in re.findall(r'href="/free-stock-video/([a-z0-9\-]+)-(\d+)/"',html):
        if vid in seen: continue
        seen.add(vid); title=slug.replace("-"," ")
        notice=lic.get(title.lower())
        out.append({"url":f"https://assets.mixkit.co/videos/{vid}/{vid}-720.mp4","title":title,
                    "src":f"https://mixkit.co/free-stock-video/{slug}-{vid}/",
                    "license":notice or "unknown_check_clip_page","provider":"mixkit"})
    return out

def commons_cands(query):
    p={"action":"query","generator":"search","gsrnamespace":6,"gsrsearch":query+" filetype:video","gsrlimit":20,"prop":"imageinfo","iiprop":"url|size|mime|extmetadata","format":"json"}
    try: d=getj("https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(p))
    except Exception as e: print("commons fail",str(e)[:80],flush=True); return []
    out=[]
    for page in (d.get("query",{}).get("pages",{}) or {}).values():
        for info in page.get("imageinfo",[]) or []:
            title=page.get("title","")
            if not info.get("mime","").startswith("video/"): continue
            if not (50000<info.get("size",0)<30000000): continue
            lic=""
            try: lic=info["extmetadata"]["LicenseShortName"]["value"]
            except Exception: pass
            if not re.search(r"public domain|cc0|cc by(?!-nc|-nd|-sa)",lic,re.I): continue
            out.append({"url":info["url"],"title":title,"src":info.get("descriptionurl") or info["url"],
                        "license":lic,"provider":"wikimedia-commons"})
    return out
def mixkit_free(cand):
    if cand["provider"]!="mixkit": return True
    if "restricted" in cand["license"].lower(): return False
    if "free" in cand["license"].lower(): return True
    st,html=fetch_text(cand["src"])
    m=re.search(r'data-license="video(Free|Restricted)"',html)
    if m: cand["license"]="Mixkit "+m.group(1)+" License"; return m.group(1)=="Free"
    if "Mixkit Restricted License" in html: return False
    if "Mixkit Free License" in html: cand["license"]="Mixkit Free License"; return True
    return False
clipdir=os.path.join(D,"clips"); os.makedirs(clipdir,exist_ok=True)
used=set()
for c in man:
    target=os.path.join(clipdir,f"cue{c['cue']:02d}.mp4")
    if os.path.exists(target) and os.path.getsize(target)>50000:
        used.add(sha(target)); continue
    words=c["query"].split()
    variants=[" ".join(words), " ".join(words[-3:]), " ".join(words[:3]), " ".join(words[-2:])]
    if c.get("alt_query"):
        aw=c["alt_query"].split(); variants=[c["alt_query"], " ".join(aw[-2:])]+variants
    variants=list(dict.fromkeys(v for v in variants if len(v.split())>=2))
    variants += [words[-1]] + ([c["alt_query"].split()[-1]] if c.get("alt_query") else [])
    want=stoks(c["query"]+" "+c.get("alt_query","")); cands=[]
    for v in variants:
        for fn in (coverr_cands, mixkit_cands, commons_cands):
            try: found=fn(v)
            except Exception as e: print(fn.__name__,"fail",str(e)[:80],flush=True); found=[]
            for cand in found:
                if BAD.search(cand["title"]) or "premium" in cand["title"].lower(): continue
                if ("smartphone" in cand["title"].lower() or " phone" in cand["title"].lower()) and "phone" not in (c["query"]+c.get("alt_query","")): continue
                kw=sorted(stoks(cand["title"])&want)
                cand=dict(cand); cand["kw"]=kw; cand["score"]=len(kw)
                CONCRETE={"timer","statue","checklist","journal","phone","smartphone","notebook","calendar","hourglass","clock","desk","window","chair","bed","coffee","sunrise","laptop","paper","pen","door","gate","book","money","list","lamp","writing","typing","scrolling","sleeping","reading","waiting","thinking"}
                if cand["score"]>=2 or (cand["score"]>=1 and set(cand["kw"]) & CONCRETE): cands.append(cand)
            time.sleep(1.0)
        if any(x["score"]>=3 for x in cands): break
    by={}
    for x in cands: by.setdefault(x["url"],x)
    cands=sorted(by.values(),key=lambda x:(-x["score"], 0 if "free" in x["license"].lower() else 1))
    print(f"CUE {c['cue']} query={c['query']!r} FIT cands={len(cands)}",flush=True)
    done=False
    for cand in cands[:8]:
        if not mixkit_free(cand):
            print(f"CUE {c['cue']} mixkit license not Free, skip",flush=True); continue
        tmp=target+".dl"
        try:
            req=urllib.request.Request(cand["url"],headers={"User-Agent":BROWSER_UA})
            n=0
            with urllib.request.urlopen(req,timeout=120) as r,open(tmp,"wb") as f:
                while True:
                    chunk=r.read(65536)
                    if not chunk: break
                    n+=len(chunk)
                    if n>40000000: raise ValueError("too big")
                    f.write(chunk)
            if n<50000: raise ValueError("too small")
            run(["ffmpeg","-v","error","-y","-i",tmp,"-an","-c:v","libx264","-preset","veryfast","-crf","24",target])
            s=sha(target)
            if s in used: os.remove(target); continue
            used.add(s)
            c.update(asset_path=f"clips/cue{c['cue']:02d}.mp4",sha256=s,source_url=cand["src"],license=cand["license"],
                     match_verdict="FIT",match_keywords=cand["kw"],source_title=cand["title"],provider=cand["provider"],
                     status="fetched_render_frame_on_contact_sheet")
            print(f"CUE {c['cue']} FIT {cand['kw']} {cand['provider']} {cand['title'][:80]}",flush=True)
            done=True; break
        except SystemExit: raise
        except Exception as e:
            print(f"CUE {c['cue']} cand fail {str(e)[:100]}",flush=True)
            for pth in (tmp,target):
                if os.path.exists(pth): os.remove(pth)
        finally:
            if os.path.exists(tmp): os.remove(tmp)
    if not done:
        json.dump(man,open(os.path.join(D,"director-manifest.render.json"),"w"),indent=1)
        raise SystemExit(f"SEND_BACK NO_FIT_CLIP cue{c['cue']} query={c['query']}")
json.dump(man,open(os.path.join(D,"director-manifest.render.json"),"w"),indent=1)
# ---------- TTS + ASR gate (auto-fix 2026-12-24) ----------
# Root cause run 51542741987: SF-SHORT7/9/10 TTS_OK then ASR ratio ~0.000
# hard-failed with no retry on another key; positional zip ratio also
# collapses on any word insert/split. Fix: alignment ratio (difflib),
# whisper-head diagnostic, and on ASR fail regenerate on the NEXT key
# (failed-audio key excluded; 402/403 benched; 429 max 1 probe/key/pass).
import difflib
os.makedirs(os.path.join(D,"audio"),exist_ok=True)
wav=os.path.join(D,"audio",f"{SID}-01.wav")
spoken=meta["script"].split()
def norm(w): return re.sub(r"[^a-z0-9]","",w.lower())
keys=[]
for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines():
    if "=" in ln and not ln.strip().startswith("#"):
        keys.append(ln.split("=",1)[1].strip().strip('"').strip("'"))
keys += [os.environ[k] for k in sorted(os.environ) if (k.startswith("GEMINI_API_KEY") or k.startswith("GEMINI_KEY_")) and os.environ[k]]
keys=[k for k in dict.fromkeys(keys) if k]
print(f"TTS keys available: {len(keys)} models=gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts voice=Algenib",flush=True)
models=("gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts")
from faster_whisper import WhisperModel
import numpy as np
_wmodel=WhisperModel("base",device="cpu",compute_type="int8")
def transcribe(p):
    with wave.open(p) as w:
        pcm=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768.0; sr=w.getframerate()
    if sr!=16000:
        pcm=np.interp(np.linspace(0,len(pcm),int(len(pcm)*16000/sr)),np.arange(len(pcm)),pcm).astype(np.float32)
    segments,_=_wmodel.transcribe(pcm,word_timestamps=True,language="en")
    return [{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)} for seg in segments for w in (seg.words or [])]
benched=set(); probed=set(); quota=0; ratio=0.0; wwords=[]; ndur=0.0; asr_ok=False; any_tts=False
# Pre-supplied web-TTS voice (AI Studio, Algenib): voice/<SID>.wav in repo skips API TTS, ASR gate still applies
_presup=os.path.join(ROOT,"voice",f"{SID}.wav")
if os.path.exists(_presup) and os.path.getsize(_presup)>50000:
    import shutil; shutil.copy(_presup,wav); any_tts=True
    ndur=dur(wav); print(f"PRESUPPLIED_VOICE {ndur:.2f}s bytes={os.path.getsize(wav)}",flush=True)
    wwords=transcribe(wav)
    ratio=difflib.SequenceMatcher(None,[norm(a) for a in spoken],[norm(b["w"]) for b in wwords]).ratio()
    print(f"WHISPER presupplied words={len(wwords)} spoken={len(spoken)} ratio={ratio:.3f}",flush=True)
    asr_ok=ratio>=0.85
for attempt in range(0 if asr_ok else 6):
    if os.path.exists(wav): os.remove(wav)
    done=False
    for ki,key in enumerate(keys):
        if ki in benched or ki in probed: continue
        for model in models:
            probed.add(ki)
            body={"contents":[{"parts":[{"text":meta["script"]}]}],
                  "generationConfig":{"responseModalities":["AUDIO"],
                  "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
            try:
                with urllib.request.urlopen(req,timeout=300) as r: data=json.load(r)
                parts=[base64.b64decode((p.get("inlineData") or p.get("inline_data") or {})["data"])
                       for cand in (data.get("candidates") or []) for p in ((cand.get("content") or {}).get("parts") or [])
                       if (p.get("inlineData") or p.get("inline_data") or {}).get("data")]
                if not parts: raise ValueError("no audio part")
                with wave.open(wav,"wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(parts))
                print(f"TTS_OK attempt={attempt} key#{ki} {model} bytes={os.path.getsize(wav)}",flush=True); done=True; any_tts=True; break
            except urllib.error.HTTPError as e:
                print(f"TTS key#{ki} {model} HTTP {e.code}",flush=True)
                if e.code in (402,403): benched.add(ki)
                if e.code==429:
                    quota+=1
                    if model==models[0]: continue  # rotate flash->lite, 1 probe/model/key/pass
                break
            except Exception as e:
                print(f"TTS key#{ki} {model} ERR {str(e)[:120]}",flush=True); break
        if done: break
    if not done: break
    ndur=dur(wav); print(f"NARRATION {ndur:.2f}s words={meta['word_count']}",flush=True)
    wwords=transcribe(wav)
    ratio=difflib.SequenceMatcher(None,[norm(a) for a in spoken],[norm(b["w"]) for b in wwords]).ratio()
    print(f"WHISPER attempt={attempt} words={len(wwords)} spoken={len(spoken)} ratio={ratio:.3f} head={' '.join(b['w'] for b in wwords[:25])}",flush=True)
    if ratio>=0.85: asr_ok=True; break
    print(f"ASR_FAIL attempt={attempt} ratio={ratio:.3f} regenerating on next key",flush=True)
if not asr_ok:
    if not any_tts:
        print(f"TTS_QUOTA_OR_BENCH quota429={quota} benched402_403={len(benched)} keys={len(keys)}",flush=True)
        sys.exit(3)
    raise SystemExit(f"SEND_BACK ASR ratio {ratio:.3f} <0.85 after retries")
timings=[]
for i,tok in enumerate(spoken):
    s,e=(wwords[i]["s"],wwords[i]["e"]) if i<len(wwords) else (ndur*i/len(spoken),ndur*(i+1)/len(spoken))
    timings.append([tok,s,max(e,s+0.16)])
# cue boundaries + insert >=350ms gaps by splitting narration
bounds=[0.0]; idx=0
for c in man[:-1]:
    idx+=len(c["line"].split()); bounds.append(timings[min(idx,len(timings)-1)][1])
bounds.append(ndur)
GAP=0.35
segdir=os.path.join(D,"segments"); os.makedirs(segdir,exist_ok=True)
# shifted caption timings
shifted=[]; wi=0
for ci,c in enumerate(man):
    off=ci*GAP
    for _ in c["line"].split():
        tok,s,e=timings[wi]; shifted.append((tok,s+off,e+off)); wi+=1
total=ndur+GAP*(len(man)-1)
def ass_t(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
ass=os.path.join(D,"captions110.ass")
with open(ass,"w") as f:
    f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
      "Style: Default,Arial,110,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,0,5,20,20,0,1\n\n"
      "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for tok,s,e in shifted:
        txt=re.sub(r"[^A-Za-z0-9'%.]","",tok).upper()
        if txt: f.write(f"Dialogue: 0,{ass_t(s)},{ass_t(e)},Default,,0,0,0,,{{\\pos(540,820)\\fad(30,60)}}{txt}\n")
json.dump({"words":[{"w":t,"s":round(s,3),"e":round(e,3)} for t,s,e in shifted],"ratio":ratio,"gap_ms":350,"sfx":False},
          open(os.path.join(D,"captions.words.json"),"w"),indent=1)
# audio segments with silence gaps, video segments matching
aud_parts=[]; segfiles=[]
for ci,c in enumerate(man):
    s,e=bounds[ci],bounds[ci+1]; d=max(e-s,0.8)+(GAP if ci<len(man)-1 else 0)
    ap=os.path.join(segdir,f"aud{ci+1:02d}.wav")
    if ci<len(man)-1:
        run(["ffmpeg","-v","error","-y","-i",wav,
             "-f","lavfi","-t",str(GAP),"-i","anullsrc=r=24000:cl=mono",
             "-filter_complex",f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a0];[a0][1:a]concat=n=2:v=0:a=1[a]","-map","[a]","-c:a","pcm_s16le","-ar","24000",ap])
    else:
        run(["ffmpeg","-v","error","-y","-i",wav,"-af",f"atrim=start={s}:end={e},asetpts=PTS-STARTPTS","-c:a","pcm_s16le","-ar","24000",ap])
    aud_parts.append(ap)
    clip=os.path.join(clipdir,f"cue{c['cue']:02d}.mp4"); cd=dur(clip)
    start=1.0 if cd>d+2 else 0.0
    seg=os.path.join(segdir,f"seg{c['cue']:02d}.mp4")
    run(["ffmpeg","-v","error","-y","-stream_loop","-1","-ss",str(start),"-i",clip,"-t",str(round(d,3)),
         "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p,setpts=PTS-STARTPTS","-video_track_timescale","30",
         "-an","-c:v","libx264","-preset","fast","-crf","23",seg])
    segfiles.append(seg); print(f"CUE {c['cue']} {s:.2f}-{e:.2f} +gap350ms {c.get('source_title','')[:60]}",flush=True)
silent=os.path.join(D,"silent.mp4")
_in=[]; 
for p in segfiles: _in+=["-i",p]
_fc="".join(f"[{i}:v]scale=1080:1920,fps=30,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}];" for i in range(len(segfiles)))+"".join(f"[v{i}]" for i in range(len(segfiles)))+f"concat=n={len(segfiles)}:v=1:a=0,fps=30,format=yuv420p[v]"
print("SEG_DURS_PRE",[round(dur(p),2) for p in segfiles],flush=True)
run(["ffmpeg","-v","error","-y"]+_in+["-filter_complex",_fc,"-map","[v]","-an","-c:v","libx264","-preset","fast","-crf","23",silent])
print("SEG_DURS_PRE",[round(dur(p),2) for p in segfiles],flush=True)
print("SILENT_DUR",dur(silent),"SEG_DURS",[round(dur(p),2) for p in segfiles],flush=True)
gapped=os.path.join(D,"narration-gapped.wav")
_ain=[]
for p in aud_parts: _ain+=["-i",p]
_afc="".join(f"[{i}:a]aresample=48000,asetpts=PTS-STARTPTS[a{i}];" for i in range(len(aud_parts)))+"".join(f"[a{i}]" for i in range(len(aud_parts)))+f"concat=n={len(aud_parts)}:v=0:a=1[a]"
run(["ffmpeg","-v","error","-y"]+_ain+["-filter_complex",_afc,"-map","[a]","-c:a","pcm_s16le","-ar","48000",gapped])
print("GAPPED_DUR",dur(gapped),"AUD_DURS",[round(dur(p),2) for p in aud_parts],flush=True)
gdur=dur(gapped)
bed=os.path.join(ROOT,"event-departure.mp3"); mixed=os.path.join(D,"mixed.wav")
if os.path.exists(bed):
    run(["ffmpeg","-v","error","-y","-i",gapped,"-stream_loop","-1","-i",bed,"-filter_complex",
         f"[1:a]atrim=0:{gdur:.3f},volume=0.10[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=0[a]",
         "-map","[a]","-ar","48000",mixed])
else:
    run(["ffmpeg","-v","error","-y","-i",gapped,"-ar","48000",mixed])
r=subprocess.run(["ffmpeg","-i",mixed,"-af","loudnorm=I=-14:TP=-2:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
m=re.search(r"\{\s*\"input_i\".*?\}",r.stderr,re.S); meas=json.loads(m.group(0)) if m else {}
ln=(f"loudnorm=I=-14:TP=-2:LRA=11:measured_I={meas.get('input_i',-14)}:measured_TP={meas.get('input_tp',-1)}"
    f":measured_LRA={meas.get('input_lra',11)}:measured_thresh={meas.get('input_thresh',-24)}:offset={meas.get('target_offset',0)}:linear=true")
final=os.path.join(D,"final-candidate.mp4")
run(["ffmpeg","-v","error","-y","-i",silent,"-i",mixed,"-vf",f"ass={ass}","-af",ln,
     "-map","0:v","-map","1:a","-t",str(round(gdur,3)),"-c:v","libx264","-preset","fast","-crf","23",
     "-c:a","aac","-b:a","192k","-movflags","+faststart",final])
for attempt in range(6):
    r0=subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-2:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
    m0=json.loads(re.search(r"\{\s*\"input_i\".*?\}",r0.stderr,re.S).group(0))
    li,tp0=float(m0["input_i"]),float(m0["input_tp"]); print("loudcheck",attempt,li,tp0,flush=True)
    if -14.7<=li<=-13.3 and tp0<=-1.05: break
    tmpf=os.path.join(D,"final-fix.mp4")
    run(["ffmpeg","-v","error","-y","-i",final,"-c:v","copy","-af",f"volume={-14.0-li:.2f}dB,alimiter=limit=0.85:level=false","-c:a","aac","-b:a","192k",tmpf])
    os.replace(tmpf,final)
fdur=dur(final)
r=subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=I=-14:TP=-2:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
fm=json.loads(re.search(r"\{\s*\"input_i\".*?\}",r.stderr,re.S).group(0))
loud={"integrated_lufs":float(fm["input_i"]),"true_peak_dbtp":float(fm["input_tp"]),"target_lufs":-14,"tolerance":1,"tp_max":-1}
loud["pass"]=abs(loud["integrated_lufs"]+14)<=1 and loud["true_peak_dbtp"]<=-1
loud["verdict"]="PASS" if loud["pass"] else "SEND_BACK"
json.dump(loud,open(os.path.join(D,"loudness-gate.json"),"w"),indent=1)
frames=[]
for i in range(10):
    fr=os.path.join(D,f"qcframe{i}.jpg"); t=fdur*(i+0.5)/10
    run(["ffmpeg","-v","error","-y","-ss",str(round(t,2)),"-i",final,"-frames:v","1","-vf","scale=270:480,format=yuvj420p",fr])
    frames.append(fr)
run(["ffmpeg","-v","error","-y","-i","|".join(frames),"-filter_complex","hstack=inputs=10","-frames:v","1",os.path.join(D,"contact-sheet.jpg")]) if False else None
# contact sheet via PIL-free ffmpeg tile
inputs=[]; 
for fr in frames: inputs+=["-i",fr]
run(["ffmpeg","-v","error","-y"]+inputs+["-filter_complex","hstack=inputs=10","-frames:v","1",os.path.join(D,"contact-sheet.jpg")])
dec=subprocess.run(["ffmpeg","-v","error","-i",final,"-f","null","-"],capture_output=True,text=True)
visual={"pass":dec.returncode==0 and 20<fdur<60 and fdur>=ndur-0.5,"duration":fdur,"decode_errors":0 if dec.returncode==0 else 1,
 "width":1080,"height":1920,"frames":10,"whisper_ratio":ratio,"gap_ms":350,"sfx_between_transitions":False,
 "sha256":sha(final),"bytes":os.path.getsize(final)}
json.dump(visual,open(os.path.join(D,"visual-qc.json"),"w"),indent=1)
print("FINAL",json.dumps({"duration":fdur,"loudness":loud,"visual_pass":visual["pass"],"sha256":visual["sha256"]}),flush=True)
outdir=os.path.join(ROOT,"outputs"); os.makedirs(outdir,exist_ok=True)
zp=os.path.join(outdir,f"{SID}-outputs.zip")
with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
    for p in [final,ass,os.path.join(D,"captions.words.json"),os.path.join(D,"loudness-gate.json"),
              os.path.join(D,"visual-qc.json"),os.path.join(D,"contact-sheet.jpg"),
              os.path.join(D,"director-manifest.render.json"),wav]+frames:
        if os.path.exists(p): z.write(p,os.path.basename(p))
print(f"OUTPUTS_ZIP {zp} {os.path.getsize(zp)}",flush=True)
if not (loud["pass"] and visual["pass"]): raise SystemExit("SEND_BACK QC gate fail (outputs kept)")
print("SF_RENDER_DONE",SID,flush=True)
