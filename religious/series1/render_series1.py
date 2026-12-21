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
def footage(query0, out, need):
    words=query0.split()
    for query in [query0," ".join(words[:3])," ".join(words[:2]),words[0],words[-1],"city aerial","sunrise sky","people city street"]:
        r=_footage_try(query,out,need)
        if r: r["query_full"]=query0; return r
    raise SystemExit(f"SEND_BACK no real footage FIT for query: {query0}")
def _footage_try(query, out, need):
    key=os.environ.get("PEXELS_API_KEY","")
    if key:
        u="https://api.pexels.com/videos/search?"+urllib.parse.urlencode({"query":query,"per_page":8,"orientation":"landscape"})
        try:
            r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"Authorization":key}),timeout=60))
            for v in r.get("videos",[]):
                files=sorted([f for f in v["video_files"] if f.get("width",0)>=1280],key=lambda f:f["width"])
                if files:
                    urllib.request.urlretrieve(files[0]["link"],out)
                    return {"source":"Pexels","id":v["id"],"url":v["url"],"query":query}
        except Exception as e: print("pexels fail",query,e)
    key=os.environ.get("PIXABAY_API_KEY","")
    if key:
        u="https://pixabay.com/api/videos/?"+urllib.parse.urlencode({"key":key,"q":query,"per_page":8})
        try:
            r=json.load(urllib.request.urlopen(u,timeout=60))
            for h in r.get("hits",[]):
                v=h["videos"].get("large") or h["videos"].get("medium")
                if v: urllib.request.urlretrieve(v["url"],out); return {"source":"Pixabay","id":h["id"],"url":h["pageURL"],"query":query}
        except Exception as e: print("pixabay fail",query,e)
    # Wikimedia Commons real video (no key)
    try:
        u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":f"filetype:video {query}","gsrnamespace":6,"gsrlimit":10,"prop":"imageinfo","iiprop":"url|size|mime","iiurlwidth":1280,"format":"json"})
        req=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"})
        r=json.load(urllib.request.urlopen(req,timeout=60))
        for pg in (r.get("query",{}).get("pages",{}) or {}).values():
            ii=(pg.get("imageinfo") or [{}])[0]
            if ii.get("mime","").startswith("video") and 200000 < ii.get("size",0) < 40000000:
                urllib.request.urlretrieve(ii["url"],out)
                return {"source":"Wikimedia Commons","title":pg.get("title"),"url":ii.get("descriptionurl"),"query":query}
    except Exception as e: print("commons fail",query,e)
    # archive.org real video (no key)
    try:
        u="https://archive.org/advancedsearch.php?"+urllib.parse.urlencode({"q":f"({query}) AND mediatype:movies","fl[]":"identifier","rows":5,"output":"json"})
        r=json.load(urllib.request.urlopen(u,timeout=60))
        for doc in r["response"]["docs"]:
            meta=json.load(urllib.request.urlopen(f"https://archive.org/metadata/{doc['identifier']}",timeout=60))
            for f in meta.get("files",[]):
                if f["name"].lower().endswith(".mp4") and 200000 < int(f.get("size",0)) < 40000000:
                    urllib.request.urlretrieve(f"https://archive.org/download/{doc['identifier']}/{urllib.parse.quote(f['name'])}",out)
                    return {"source":"archive.org","id":doc["identifier"],"file":f["name"],"query":query}
    except Exception as e: print("archive fail",query,e)
    return None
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
for i,(tag,text,query) in enumerate(scenes):
    wav=f"{OUT}/v{i:02d}.wav"; model,d=chunk_audio[i]
    raw=f"{OUT}/f{i:02d}.mp4"; src=footage(query,raw,d)
    clip=f"{OUT}/c{i:02d}.mp4"
    run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",raw,"-i",wav,"-t",f"{d:.2f}",
         "-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
         "-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k","-shortest",clip])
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
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/joined.mp4","-f","lavfi","-i",f"sine=frequency=110:duration={t:.1f}",
     "-filter_complex",f"[1:a]volume=0.012,afade=t=in:d=2,afade=t=out:st={max(t-3,0):.1f}:d=3[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-14:TP=-1:LRA=11[a];[0:v]ass={OUT}/captions.ass[v]",
     "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",f"{OUT}/final.mp4"])
# 4K upscale pre-upload
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/final.mp4","-vf","scale=3840:2160:flags=lanczos","-c:v","libx264","-preset","ultrafast","-crf","22","-c:a","copy",f"{OUT}/final-4k.mp4"])
final=f"{OUT}/final-4k.mp4"; manifest["duration"]=round(dur(final),2)
manifest["sha256"]=hashlib.sha256(open(final,"rb").read()).hexdigest()
# loudness proof
p=subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); manifest["loudnorm"]=json.loads(m.group(0)) if m else {}
# whisper word-diff
try:
    from faster_whisper import WhisperModel
    segs,_=WhisperModel("tiny",device="cpu",compute_type="int8").transcribe(final)
    heard=" ".join(s.text for s in segs)
    norm=lambda s: re.findall(r"[a-z0-9']+",s.lower())
    want=norm(" ".join(s[1] for s in scenes)); got=norm(heard)
    import difflib; sm=difflib.SequenceMatcher(None,want,got)
    manifest["whisper"]={"want":len(want),"got":len(got),"ratio":round(sm.ratio(),4)}
    open(f"{OUT}/whisper.txt","w").write(heard)
except Exception as e: manifest["whisper"]={"error":str(e)[:200]}
# contact sheet full-watch evidence
run(["ffmpeg","-y","-v","error","-i",final,"-vf",f"fps=1/{max(int(t//24),5)},scale=480:270,tile=6x4","-frames:v","1",f"{OUT}/contact.jpg"])
json.dump(manifest,open(f"{OUT}/manifest.json","w"),indent=1)
print(json.dumps({k:manifest[k] for k in ("episode","duration","words","sha256","loudnorm","whisper")},indent=1))
