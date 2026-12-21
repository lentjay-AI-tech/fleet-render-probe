#!/usr/bin/env python3
"""Series1 render on GitHub public lane: Algenib TTS (key pool rotate), Pexels real footage,
captions 1-line bottom size60, -14 LUFS, whisper word-diff QC, contact sheet."""
import socket; socket.setdefaulttimeout(90)
import base64, hashlib, json, os, re, subprocess, sys, urllib.request, urllib.parse, wave
EP = sys.argv[1]; OUT = f"out/{EP}"; os.makedirs(OUT, exist_ok=True)
data = json.load(open("religious/series1/episodes.json"))[EP]
def run(cmd): print("+", " ".join(cmd[:6]), flush=True); subprocess.run(cmd, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))
def pool():
    ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]; ks+=[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview","gemini-3.1-flash-preview-tts"]
KEYS=pool(); _wk=os.environ.get("GEMINI_API_KEY",""); KEYS=([_wk]+[k for k in KEYS if k!=_wk]) if _wk in KEYS else KEYS; _wm=os.environ.get("TTS_WORKING_MODEL",""); MODELS=([_wm]+[m for m in MODELS if m!=_wm]) if _wm in MODELS else MODELS; print(f"tts working-first model={_wm or MODELS[0]}"); print(f"tts pool keys={len(KEYS)} (values not logged)")
WORKING=[]
def tts(text, out):
    body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
      "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
    errs=[]
    order=[(m,k) for m in MODELS for k in range(len(KEYS))]
    if WORKING: order=[WORKING[0]]+[o for o in order if o!=WORKING[0]]
    for model,ki in order:
        key=KEYS[ki]
        if True:
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
            try:
                r=json.load(urllib.request.urlopen(req,timeout=180))
                part=r["candidates"][0]["content"]["parts"][0]["inlineData"]; raw=base64.b64decode(part["data"])
                mime=part.get("mimeType","")
                if "wav" in mime or raw[:4]==b"RIFF": open(out,"wb").write(raw)
                else:
                    with wave.open(out,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(raw)
                print(f"tts ok model={model} keyslot={ki}"); WORKING[:]=[(model,ki)]; return model
            except Exception as e:
                code=getattr(e,"code",str(e)[:40]); errs.append(f"{model}/{ki}:{code}"); print("tts fail",errs[-1])
    raise SystemExit(f"SEND_BACK TTS pool exhausted: {errs}")
UA={"User-Agent":"WrittenInScripture/1.0 (justjay472026@gmail.com) python-urllib"}
USED=set()
STOP=set("the a an of in on at to and or with from by for".split())
JUNK=("album","playlist","tik tok","tiktok","cookies","recipe","backward","full album","music video","anthem","schoolyard","colic","shaytanic","tentacles")
def terms(q): return [w for w in re.findall(r"[a-z0-9]+",q.lower()) if w not in STOP and len(w)>2]
def score(q,title,desc=""):
    t=terms(q); tt=set(terms(title)); dd=set(terms(desc))
    if any(j in title.lower() for j in JUNK): return -1,0,len(t)
    hit=sum(1 for w in t if w in tt); hitd=sum(1 for w in t if w in dd)
    return hit*3+hitd, hit, len(t)
def _get(u,timeout=60):
    return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=timeout)
def candidates(query0):
    """Scored real candidates: Commons video, archive.org video, Commons photo. No generic fallback."""
    out=[]; t=terms(query0)
    for query in [query0," ".join(t[:3])," ".join(t[:2])]:
        if not query: continue
        # Wikimedia Commons video
        try:
            u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","list":"search","srsearch":f"filetype:video {query}","srnamespace":6,"srlimit":15,"format":"json"})
            r=json.load(_get(u)); titles=[x["title"] for x in r.get("query",{}).get("search",[])]
            u2="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":"|".join(titles),"prop":"imageinfo","iiprop":"url|size|mime","format":"json"})
            r2=json.load(_get(u2)) if titles else {}
            for pg in (r2.get("query",{}).get("pages",{}) or {}).values():
                ii=(pg.get("imageinfo") or [{}])[0]; title=pg.get("title","")
                sc,hit,n=score(query0,title)
                if ii.get("mime","").startswith("video") and 200000 < ii.get("size",0) < 60000000 and hit>=2 and sc>=6:
                    fn=title[5:] if title.startswith("File:") else title
                    dl="https://commons.wikimedia.org/wiki/Special:FilePath/"+urllib.parse.quote(fn)+"?width=1280"
                    out.append({"source":"Wikimedia Commons","title":title,"url":ii.get("descriptionurl"),"dl":dl,"query":query,"score":sc,"hit":hit,"key":"commons:"+title})
        except Exception as e: print("commons fail",query,e)
        # archive.org, relevance + title/desc scoring
        try:
            u="https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":f"({query}) AND mediatype:movies","fl[]":["identifier","title","description"],"rows":20,"output":"json"})
            r=json.load(_get(u))
            for doc in r["response"]["docs"]:
                title=str(doc.get("title","")); desc=str(doc.get("description",""))
                sc,hit,n=score(query0,title,desc)
                if hit>=2 and sc>=6 and not doc["identifier"].startswith("youtube-"):
                    out.append({"source":"archive.org","id":doc["identifier"],"title":title,"query":query,"score":sc,"hit":hit,"key":"archive:"+doc["identifier"]})
        except Exception as e: print("archive fail",query,e)
        if out: break
    if not out:
        # Exact real photo (Commons) with Ken Burns beats mismatch video
        for query in [query0," ".join(t[:3])," ".join(t[:2])]:
            try:
                u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","list":"search","srsearch":f"filetype:bitmap {query}","srnamespace":6,"srlimit":15,"format":"json"})
                r=json.load(_get(u)); titles=[x["title"] for x in r.get("query",{}).get("search",[])]
                u2="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":"|".join(titles),"prop":"imageinfo","iiprop":"url|size|mime","iiurlwidth":1920,"format":"json"})
                r2=json.load(_get(u2)) if titles else {}
                for pg in (r2.get("query",{}).get("pages",{}) or {}).values():
                    ii=(pg.get("imageinfo") or [{}])[0]; title=pg.get("title","")
                    sc,hit,n=score(query0,title)
                    if ii.get("mime","").startswith("image") and ii.get("thumburl") and hit>=2 and sc>=6:
                        out.append({"source":"Wikimedia Commons photo","title":title,"url":ii.get("descriptionurl"),"dl":ii["thumburl"],"query":query,"score":sc,"hit":hit,"key":"photo:"+title,"photo":True})
            except Exception as e: print("commons photo fail",query,e)
            if out: break
    out.sort(key=lambda c:(-c["score"],c.get("photo",False)))
    seen=set(); uniq=[]
    for c in out:
        if c["key"] in seen or c["key"] in USED: continue
        seen.add(c["key"]); uniq.append(c)
    return uniq
def download(c,out):
    if c["source"]=="archive.org":
        meta=json.load(_get(f"https://archive.org/metadata/{c['id']}"))
        files=[f for f in meta.get("files",[]) if f["name"].lower().endswith((".mp4",".webm",".ogv")) and 200000 < int(f.get("size",0) or 0) < 40000000]
        if not files: return False
        files.sort(key=lambda f:int(f.get("size",0)))
        f=files[len(files)//2]
        urllib.request.urlretrieve(f"https://archive.org/download/{c['id']}/{urllib.parse.quote(f['name'])}",out)
        c["file"]=f["name"]
    else:
        urls=[c["dl"]]
        if c.get("photo"): urls=[c["dl"].replace("/640px-","/1920px-"),c["dl"]]
        elif "?width=1280" in c["dl"]: urls.append(c["dl"].split("?")[0])
        for u in urls:
            try:
                req=urllib.request.Request(u,headers=UA)
                with urllib.request.urlopen(req,timeout=120) as r, open(out,"wb") as fh:
                    while True:
                        b=r.read(1<<20)
                        if not b: break
                        fh.write(b)
                        if fh.tell()>60000000: break
                if os.path.getsize(out)>50000: return True
            except Exception as e: print("download fallback",u[:80],e)
        return False
    return os.path.getsize(out)>50000
def black_ratio(clip):
    p=subprocess.run(["ffmpeg","-i",clip,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"],capture_output=True,text=True)
    tot=sum(float(x) for x in re.findall(r"black_duration:([0-9.]+)",p.stderr))
    return tot/max(dur(clip),0.1)
scenes=data["scenes"]; manifest={"episode":EP,"title":data["title"],"scenes":[],"words":0}
# captions ASS: 1 line bottom size60 word-for-word (chunked <=7 words, timed by scene audio)
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","[V4+ Styles]",
 "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV",
 "Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H00000000,&H64000000,1,1,3,1,2,80,80,60",
 "Style: Tag,DejaVu Sans,44,&H0000FFFF,&H00000000,&H64000000,1,1,3,1,7,60,60,50","[Events]",
 "Format: Layer,Start,End,Style,Text"]
def ts(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
clips=[]; t=0.0
# TTS in 6-scene chunks (quota: 1 working key/model; per-scene calls exhaust it)
chunk_audio={}
for ci in range(0,len(scenes),6):
    grp=scenes[ci:ci+6]; cw=f"{OUT}/chunk{ci:02d}.wav"
    model="cached-Algenib" if os.path.exists(cw) and os.path.getsize(cw)>1000 else tts(" ".join(g[1] for g in grp),cw); print(f"narration chunk{ci:02d} {model}"); cd=dur(cw)
    tot=sum(len(g[1].split()) for g in grp); off=0.0
    for j,g in enumerate(grp):
        sd=cd*len(g[1].split())/tot; sw=f"{OUT}/v{ci+j:02d}.wav"
        run(["ffmpeg","-y","-v","error","-ss",f"{off:.2f}","-i",cw,"-t",f"{sd:.2f}",sw])
        chunk_audio[ci+j]=(model,sd); off+=sd
OVERRIDES={}
try: OVERRIDES=json.load(open("religious/series1/sources.json")).get(EP,{})
except Exception: pass
for i,(tag,text,query) in enumerate(scenes):
    wav=f"{OUT}/v{i:02d}.wav"; model,d=chunk_audio[i]
    clip=f"{OUT}/c{i:02d}.mp4"; src=None
    cands=[]
    if str(i) in OVERRIDES: cands=[OVERRIDES[str(i)]]
    cands+=candidates(query)
    for ci,c in enumerate(cands[:6]):
        if c["key"] in USED and str(i) not in OVERRIDES: continue
        raw=f"{OUT}/f{i:02d}.{'jpg' if c.get('photo') else 'mp4'}"
        try:
            if not download(c,raw): print(f"scene {i} cand{ci} download fail {c.get('title','')[:60]}"); continue
        except Exception as e: print(f"scene {i} cand{ci} download err {e}"); continue
        if c.get("photo"):
            frames=int(d*30)
            vf=f"scale=2400:1350:force_original_aspect_ratio=increase,crop=2400:1350,zoompan=z='min(1+0.0006*on,1.18)':d={frames}:s=1920x1080:fps=30,format=yuv420p"
            cmd=["ffmpeg","-y","-v","error","-loop","1","-i",raw,"-i",wav,"-t",f"{d:.2f}","-vf",vf,"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",clip]
        else:
            cmd=["ffmpeg","-y","-v","error","-stream_loop","-1","-i",raw,"-i",wav,"-t",f"{d:.2f}",
             "-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
             "-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",clip]
        try: run(cmd)
        except Exception as e: print(f"scene {i} cand{ci} render err {e}"); continue
        br=black_ratio(clip); c=dict(c); c["black_ratio"]=round(br,3); c.pop("dl",None)
        print(f"scene {i} cand{ci} black={br:.2f} {c['source']} {str(c.get('title',''))[:70]}")
        if br>0.45: continue
        src=c; USED.add(c["key"]); break
    if src is None: raise SystemExit(f"SEND_BACK FIT no exact real candidate scene {i} query={query} cands={len(cands)}")
    words=text.split(); manifest["words"]+=len(words)
    chunks=[" ".join(words[j:j+7]) for j in range(0,len(words),7)]; ct=t
    for ch in chunks:
        cd=d*len(ch.split())/len(words)
        ass.append(f"Dialogue: 0,{ts(ct)},{ts(ct+cd)},Cap,{ch}"); ct+=cd
    ass.append(f"Dialogue: 1,{ts(t)},{ts(t+min(d,4))},Tag,{tag}  |  Written in Scripture")
    manifest["scenes"].append({"i":i,"tag":tag,"query":query,"src":src,"dur":round(d,2),"model":model,"words":len(words)})
    clips.append(clip); t+=d; print(f"scene {i} dur={d:.1f} total={t:.1f}")
open(f"{OUT}/captions.ass","w").write("\n".join(ass))
open(f"{OUT}/concat.txt","w").write("".join(f"file '{os.path.basename(c)}'\n" for c in clips))
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{OUT}/concat.txt","-c","copy",f"{OUT}/joined.mp4"])
# music bed: low sine pad generated, -22dB under voice via sidechain-free mix + loudnorm -14
mix=f"[1:a]volume=0.012,afade=t=in:d=2,afade=t=out:st={max(t-3,0):.1f}:d=3[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=0"
p1=subprocess.run(["ffmpeg","-i",f"{OUT}/joined.mp4","-f","lavfi","-i",f"sine=frequency=110:duration={t:.1f}","-filter_complex",mix+",loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json[a]","-map","[a]","-f","null","-"],capture_output=True,text=True)
mm=re.search(r'\{\s*"input_i".*?\}',p1.stderr,re.S); meas=json.loads(mm.group(0)) if mm else {}
print("loudnorm measure",meas)
ln=f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas.get('input_i','-20')}:measured_TP={meas.get('input_tp','-3')}:measured_LRA={meas.get('input_lra','11')}:measured_thresh={meas.get('input_thresh','-30')}:offset={meas.get('target_offset','0')}:linear=true,alimiter=limit=0.708:level=false"
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/joined.mp4","-f","lavfi","-i",f"sine=frequency=110:duration={t:.1f}",
     "-filter_complex",mix+f",{ln}[a];[0:v]ass={OUT}/captions.ass[v]",
     "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",f"{OUT}/final.mp4"])
# iterative loudness correction: gain + true-peak limiter until -14+-1 / TP<=-1
for attempt in range(4):
    p=subprocess.run(["ffmpeg","-i",f"{OUT}/final.mp4","-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
    m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); cur=json.loads(m.group(0)) if m else {}
    ci=float(cur.get("input_i","-14")); ctp=float(cur.get("input_tp","-1"))
    print(f"audio attempt{attempt} I={ci} TP={ctp}")
    if abs(ci+14)<=0.7 and ctp<=-1.1: break
    gain=max(min(-14-ci,6),-6)
    run(["ffmpeg","-y","-v","error","-i",f"{OUT}/final.mp4","-map","0:v","-map","0:a",
         "-af",f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.68:attack=1:release=50:level=false,aresample=48000",
         "-c:v","copy","-c:a","aac","-b:a","192k",f"{OUT}/final-fix.mp4"])
    os.replace(f"{OUT}/final-fix.mp4",f"{OUT}/final.mp4")
# 4K upscale pre-upload
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/final.mp4","-vf","scale=3840:2160:flags=lanczos","-c:v","libx264","-preset","veryfast","-crf","26","-c:a","copy",f"{OUT}/final-4k.mp4"])
final=f"{OUT}/final-4k.mp4"; manifest["duration"]=round(dur(final),2)
manifest["sha256"]=hashlib.sha256(open(final,"rb").read()).hexdigest()
# loudness proof
p=subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); manifest["loudnorm"]=json.loads(m.group(0)) if m else {}
# whisper word-diff
try:
    from faster_whisper import WhisperModel
    md=f"{OUT}/whisper-tiny"; os.makedirs(md,exist_ok=True)
    for fn in ["config.json","model.bin","tokenizer.json","vocabulary.txt"]:
        if not os.path.exists(f"{md}/{fn}"):
            urllib.request.urlretrieve(f"https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/{fn}",f"{md}/{fn}")
    try:
        segs,_=WhisperModel(md,device="cpu",compute_type="int8").transcribe(final)
        heard=" ".join(s.text for s in segs)
    except Exception as e:
        print("faster-whisper fail, openai-whisper fallback",repr(e))
        import whisper as _w
        heard=_w.load_model("tiny").transcribe(final)["text"]
    norm=lambda s: re.findall(r"[a-z0-9']+",s.lower())
    want=norm(" ".join(s[1] for s in scenes)); got=norm(heard)
    import difflib; sm=difflib.SequenceMatcher(None,want,got)
    manifest["whisper"]={"want":len(want),"got":len(got),"ratio":round(sm.ratio(),4)}
    open(f"{OUT}/whisper.txt","w").write(heard)
except Exception as e:
    import traceback; traceback.print_exc(); manifest["whisper"]={"error":str(e)[:200]}
# contact sheet full-watch evidence
run(["ffmpeg","-y","-v","error","-i",final,"-vf",f"fps=1/{max(int(t//24),5)},scale=480:270,tile=6x4","-frames:v","1",f"{OUT}/contact.jpg"])
json.dump(manifest,open(f"{OUT}/manifest.json","w"),indent=1)
print(json.dumps({k:manifest[k] for k in ("episode","duration","words","sha256","loudnorm","whisper")},indent=1))

ln2=manifest.get("loudnorm",{}); wh=manifest.get("whisper",{})
qc={"lufs_ok":abs(float(ln2.get("input_i","-99"))+14)<=1,"tp_ok":float(ln2.get("input_tp","99"))<=-1,
    "whisper_ok":wh.get("ratio",0)>=0.90,"duration_ok":abs(manifest["duration"]-t)<=2,
    "distinct_sources":len({sc["src"]["key"] for sc in manifest["scenes"]}),"scenes":len(scenes)}
qc["pass"]=qc["lufs_ok"] and qc["tp_ok"] and qc["whisper_ok"] and qc["duration_ok"] and qc["distinct_sources"]==len(scenes)
manifest["qc"]=qc; json.dump(manifest,open(f"{OUT}/manifest.json","w"),indent=1)
print("QC",json.dumps(qc))
if not qc["pass"]: raise SystemExit(f"SEND_BACK QC {qc}")
