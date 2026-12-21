#!/usr/bin/env python3
"""Series3 render GitHub public lane: Algenib chunked TTS rotate+backoff, real footage dedupe,
overlay+tag, captions 1-line bottom size60, -14 LUFS, whisper QC, contact, hash, 4K."""
import base64,hashlib,json,os,re,subprocess,sys,time,urllib.request,urllib.parse,wave
EP=sys.argv[1]; OUT=f"out/{EP}"; os.makedirs(OUT,exist_ok=True)
data=json.load(open("religious/series3/episodes.json"))[EP]
def run(cmd): print("+"," ".join(cmd[:6]),flush=True); subprocess.run(cmd,check=True)
def dur(f):
 try: return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))
 except Exception:
  if f.endswith(".wav"):
   w=wave.open(f); return w.getnframes()/w.getframerate()
  p=subprocess.run(["ffmpeg","-i",f],capture_output=True,text=True); m=re.search(r"Duration: (\d+):(\d+):([\d.]+)",p.stderr); return int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3))
def pool():
 ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
 ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]; ks+=[os.environ.get("GEMINI_API_KEY","")]
 return [k for k in dict.fromkeys(ks) if k]
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview","gemini-3.1-flash-preview-tts"]
KEYS=pool(); _wk=os.environ.get("GEMINI_API_KEY",""); KEYS=([_wk]+[k for k in KEYS if k!=_wk]) if _wk in KEYS else KEYS; _wm=os.environ.get("TTS_WORKING_MODEL",""); MODELS=([_wm]+[m for m in MODELS if m!=_wm]) if _wm in MODELS else MODELS; print(f"tts working-first model={_wm or MODELS[0]}"); print(f"tts pool keys={len(KEYS)} pexels={bool(os.environ.get(chr(80)+'EXELS_API_KEY'))} pixabay={bool(os.environ.get('PIXABAY_API_KEY'))} values not logged",flush=True); WORKING=[]
def tts_once(text,out):
 body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
 order=[(m,k) for m in MODELS for k in range(len(KEYS))]
 if WORKING: order=[WORKING[0]]+[o for o in order if o!=WORKING[0]]
 errs=[]
 for model,ki in order:
  req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEYS[ki]})
  try:
   r=json.load(urllib.request.urlopen(req,timeout=180)); part=r["candidates"][0]["content"]["parts"][0]["inlineData"]; raw=base64.b64decode(part["data"])
   if "wav" in part.get("mimeType","") or raw[:4]==b"RIFF": open(out,"wb").write(raw)
   else:
    with wave.open(out,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(raw)
   print(f"tts ok {model} slot={ki}",flush=True); WORKING[:]=[(model,ki)]; return model
  except Exception as e: errs.append(f"{model}/{ki}:{getattr(e,'code',str(e)[:40])}")
 print("tts pool fail",errs,flush=True); return None
def tts(text,out):
 for attempt,wait in enumerate([0,60,120,240,300,300,300,300]):
  if wait: print(f"tts backoff {wait}s attempt{attempt}",flush=True); time.sleep(wait)
  m=tts_once(text,out)
  if m: return m
 raise SystemExit("SEND_BACK TTS pool exhausted after backoff")
UA={"User-Agent":"WrittenInScripturePipeline/1.0 (educational video; github lentjay-AI-tech)","Accept":"application/json"}
def fetch_json(url,headers=None):
 for wait in [0,15,30,60,90]:
  if wait: time.sleep(wait)
  try:
   r=json.load(urllib.request.urlopen(urllib.request.Request(url,headers=headers or UA),timeout=60))
   if isinstance(r,dict) and (r.get("error") or {}).get("code")=="cirrussearch-too-busy-error":
    print("commons search busy retry",flush=True); continue
   return r
  except Exception as e:
   if getattr(e,"code",0) not in (403,429): raise
   print("fetch retry",getattr(e,"code",e),url[:70],flush=True)
 raise RuntimeError("fetch rate limited "+url[:70])
def fetch_file(url,out):
 req=urllib.request.Request(url,headers={"User-Agent":UA["User-Agent"]})
 with urllib.request.urlopen(req,timeout=180) as r, open(out,"wb") as f:
  while True:
   b=r.read(1<<20)
   if not b: break
   f.write(b)
 if os.path.getsize(out)<20000: raise RuntimeError("download too small "+url[:80])
STOP={"person","people","close","up","light","night","morning","dark","turning","beside","blurred","thinking","peaceful","stressed"}
def fit_score(q0,title):
 qw=[w for w in re.findall(r"[a-z]+",q0.lower()) if w not in STOP]
 tw=set(re.findall(r"[a-z]+",(title or "").lower()))
 return sum(1 for w in qw if w in tw or (len(w)>4 and any(t.startswith(w[:5]) for t in tw))),len(qw)
OV_FAIL=[0]
used=set()
ALTS={"calculator bills desk stressed":["calculator money","paying bills calculator","calculator finance desk"],"nativity manger straw stable":["nativity scene christmas","manger nativity","christmas nativity scene"],"shepherd sheep night field":["shepherd sheep field","sheep night field"],"hand waving checkout store":["contactless payment hand","checkout payment hand"],"train station commuters sweden":["stockholm train station commuters","train station commuters"],"microchip circuit board close":["microchip circuit board","computer chip circuit"],"old manuscript text candle":["old manuscript candle","ancient manuscript text"],"coins hand ancient":["ancient coins hand","old coins hand"],"person typing phone chat":["person typing smartphone","hands typing phone"],"smartphone notifications close up":["smartphone notifications","phone notification screen"],"video call family smiling phone":["video call family","family video call phone"],"truck driver night road lights":["truck night road","truck driver cab night"],"grain wheat harvest field":["wheat harvest field","grain field harvest"],"oil jar pouring kitchen":["pouring oil jar","olive oil pouring"],"writing list notebook pen":["writing notebook pen","hand writing list"],"highway traffic night city":["highway traffic night","city traffic night"],"coins hands giving":["giving coins hands","coins in hand"],"person putting credit card wallet":["credit card wallet hand","wallet credit card"],"stock chart screen graph":["stock chart graph screen","stock market chart"],"man standing mountain wind":["man mountain summit wind","man standing mountain"],"person hand terminal thinking":["hand payment terminal","contactless payment terminal hand"],"open bible hand payment blurred":["open bible hand","bible and hand"]}
def footage(q0,out):
 words=q0.split()
 for q in dict.fromkeys([q0]+ALTS.get(q0,[])+[" ".join(words[:3])," ".join(words[-3:])," ".join(words[:2])]):
  r=_try(q,out,q0)
  if r: r["query_full"]=q0; return r
 raise SystemExit(f"SEND_BACK no real footage FIT {q0}")
def _try(query,out,q0=None):
 q0=q0 or query
 time.sleep(2)
 key=os.environ.get("PEXELS_API_KEY","")
 if key:
  try:
   u="https://api.pexels.com/videos/search?"+urllib.parse.urlencode({"query":query,"per_page":15,"orientation":"landscape"})
   r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"Authorization":key}),timeout=60))
   for v in r.get("videos",[]):
    if ("px",v["id"]) in used: continue
    files=sorted([f for f in v["video_files"] if f.get("width",0)>=1280],key=lambda f:f["width"])
    if files: sc,_=fit_score(q0,v.get("url",""))
    if sc<1: continue
    used.add(("px",v["id"])); fetch_file(files[0]["link"],out); return {"source":"Pexels","id":v["id"],"url":v["url"],"query":query,"fit":sc}
  except Exception as e: print("pexels fail",query,e,flush=True)
 key=os.environ.get("PIXABAY_API_KEY","")
 if key:
  try:
   u="https://pixabay.com/api/videos/?"+urllib.parse.urlencode({"key":key,"q":query,"per_page":15})
   r=json.load(urllib.request.urlopen(u,timeout=60))
   for h in r.get("hits",[]):
    if ("pb",h["id"]) in used: continue
    v=h["videos"].get("large") or h["videos"].get("medium")
    if v and v.get("width",0)>=1280: sc,_=fit_score(q0,h.get("tags","")+" "+h.get("pageURL",""))
    if sc<1: continue
    used.add(("pb",h["id"])); fetch_file(v["url"],out); return {"source":"Pixabay","id":h["id"],"url":h["pageURL"],"query":query,"fit":sc}
  except Exception as e: print("pixabay fail",query,e,flush=True)
 try:
  u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":f"filetype:video {query}","gsrnamespace":6,"gsrlimit":20,"prop":"imageinfo","iiprop":"url|size|mime","iiurlwidth":1280,"format":"json"})
  r=fetch_json(u,{"User-Agent":"WrittenInScripturePipeline/1.0 (educational video; github lentjay-AI-tech)","Accept":"application/json"})
  cands=sorted((r.get("query",{}).get("pages",{}) or {}).values(),key=lambda pg:-fit_score(q0,pg.get("title",""))[0])
  for pg in cands:
   ii=(pg.get("imageinfo") or [{}])[0]; sc,nw=fit_score(q0,pg.get("title",""))
   if sc<min(3,nw): continue
   if ii.get("mime","").startswith("video") and 200000 < ii.get("size",0) < 120000000 and ("wm",pg.get("pageid")) not in used:
    used.add(("wm",pg.get("pageid"))); fetch_file(ii["url"],out); return {"source":"Wikimedia Commons","title":pg.get("title"),"url":ii.get("descriptionurl"),"query":query,"fit":sc}
 except Exception as e: print("commons fail",query,e,flush=True)
 try:
  u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":f"filetype:bitmap {query}","gsrnamespace":6,"gsrlimit":25,"prop":"imageinfo","iiprop":"url|size|mime","iiurlwidth":1920,"format":"json"})
  r=fetch_json(u,{"User-Agent":"WrittenInScripturePipeline/1.0 (educational video; github lentjay-AI-tech)"})
  cands=sorted((r.get("query",{}).get("pages",{}) or {}).values(),key=lambda pg:-fit_score(q0,pg.get("title",""))[0])
  for pg in cands:
   ii=(pg.get("imageinfo") or [{}])[0]; sc,nw=fit_score(q0,pg.get("title",""))
   if sc<min(2,nw): continue
   if ii.get("mime","").startswith("image") and (ii.get("width") or 0)>=1200 and (ii.get("width") or 0)>(ii.get("height") or 1)*1.25 and ("wmp",pg.get("pageid")) not in used:
    used.add(("wmp",pg.get("pageid"))); fetch_file(ii.get("thumburl") or ii["url"],out+".jpg"); return {"source":"Wikimedia Commons photo","title":pg.get("title"),"url":ii.get("descriptionurl"),"query":query,"photo":out+".jpg","fit":sc}
 except Exception as e: print("commons photo fail",query,e,flush=True)
 if OV_FAIL[0]>=3: return None
 try:
  u="https://api.openverse.org/v1/images/?"+urllib.parse.urlencode({"q":query,"license_type":"all","size":"large","per_page":20})
  r=fetch_json(u,{"User-Agent":"WrittenInScripturePipeline/1.0 (educational video; github lentjay-AI-tech)","Accept":"application/json"})
  for im in sorted(r.get("results",[]),key=lambda im:-fit_score(q0,(im.get("title") or "")+" "+(im.get("foreign_landing_url") or ""))[0]):
   if ("ov",im["id"]) in used or (im.get("width") or 0)<1200 or (im.get("height") or 0)<600: continue
   if (im.get("width") or 0)<(im.get("height") or 1)*1.3: continue
   sc,nw=fit_score(q0,(im.get("title") or "")+" "+(im.get("foreign_landing_url") or ""))
   if sc<min(2,nw): continue
   used.add(("ov",im["id"])); fetch_file(im["url"],out+".jpg"); return {"source":"Openverse photo","id":im["id"],"url":im.get("foreign_landing_url"),"query":query,"photo":out+".jpg","fit":sc}
 except Exception as e: OV_FAIL[0]+=1; print("openverse fail",query,e,"ov_fail",OV_FAIL[0],flush=True)
 return None
scenes=data["scenes"]; manifest={"episode":EP,"title":data["title"],"sources":data["sources"],"scenes":[],"words":0}
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","[V4+ Styles]",
 "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV",
 "Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H00000000,&H64000000,1,1,3,1,2,80,80,60",
 "Style: Tag,DejaVu Sans,44,&H0000FFFF,&H00000000,&H64000000,1,1,3,1,7,60,60,50",
 "Style: Ov,DejaVu Sans,52,&H00FFFFFF,&H00000000,&H64000000,1,1,3,1,8,60,60,110","[Events]","Format: Layer,Start,End,Style,Text"]
def ts(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
# chunked TTS 6 scenes/call = 4 calls
chunk_audio={}
for ci in range(0,len(scenes),6):
 grp=scenes[ci:ci+6]; cw=f"{OUT}/chunk{ci:02d}.wav"; model="cached-Algenib" if os.path.exists(cw) and os.path.getsize(cw)>1000 else tts(" ".join(g[1] for g in grp),cw); print(f"narration chunk{ci:02d} {model}",flush=True); cd=dur(cw)
 tot=sum(len(g[1].split()) for g in grp); off=0.0
 for j,g in enumerate(grp):
  sd=cd*len(g[1].split())/tot; sw=f"{OUT}/v{ci+j:02d}.wav"
  run(["ffmpeg","-y","-v","error","-ss",f"{off:.2f}","-i",cw,"-t",f"{sd:.2f}",sw]); chunk_audio[ci+j]=(model,sd); off+=sd
clips=[]; t=0.0
for i,(tag,text,query,overlay,sfx) in enumerate(scenes):
 wav=f"{OUT}/v{i:02d}.wav"; model,d=chunk_audio[i]; raw=f"{OUT}/f{i:02d}.mp4"; src=footage(query,raw); clip=f"{OUT}/c{i:02d}.mp4"
 if src.get("photo"):
  run(["ffmpeg","-y","-v","error","-loop","1","-i",src["photo"],"-i",wav,"-t",f"{d:.2f}","-vf",f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='min(zoom+0.0006,1.10)':d={int(d*30)}:s=1920x1080:fps=30,format=yuv420p","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k","-shortest",clip])
 else:
  run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",raw,"-i",wav,"-t",f"{d:.2f}","-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k","-shortest",clip])
 words=text.split(); manifest["words"]+=len(words); chunks=[" ".join(words[j:j+7]) for j in range(0,len(words),7)]; ct=t
 for ch in chunks:
  cd=d*len(ch.split())/len(words); ass.append(f"Dialogue: 0,{ts(ct)},{ts(ct+cd)},Cap,{ch}"); ct+=cd
 ass.append(f"Dialogue: 1,{ts(t)},{ts(t+min(d,5))},Tag,{tag}  |  Written in Scripture")
 ass.append(f"Dialogue: 1,{ts(t)},{ts(t+min(d,6))},Ov,{overlay}")
 manifest["scenes"].append({"i":i,"tag":tag,"query":query,"src":src,"dur":round(d,2),"model":model,"words":len(words),"sfx":sfx,"overlay":overlay})
 clips.append(clip); t+=d; print(f"scene {i} dur={d:.1f} total={t:.1f} {src}",flush=True)
# end hold 20s reuse last footage silent + overlay via ass
end=f"{OUT}/cend.mp4"; end_src=None
try:
 end_src=footage("open bible sunrise hills",f"{OUT}/fend.mp4")
except SystemExit: end_src=None
manifest["end_src"]=end_src
if end_src and end_src.get("photo"):
 run(["ffmpeg","-y","-v","error","-loop","1","-i",end_src["photo"],"-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","20","-vf",f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='min(zoom+0.0006,1.10)':d=600:s=1920x1080:fps=30,format=yuv420p","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-shortest",end])
else:
 run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",(f"{OUT}/fend.mp4" if end_src else clips[-1]),"-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","20","-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-shortest",end])
ass.append(f"Dialogue: 1,{ts(t)},{ts(t+20)},Ov,NEXT EPISODE - SUBSCRIBE")
clips.append(end); total=t+20
open(f"{OUT}/captions.ass","w").write("\n".join(ass))
open(f"{OUT}/concat.txt","w").write("".join(f"file '{os.path.basename(c)}'\n" for c in clips))
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{OUT}/concat.txt","-c","copy",f"{OUT}/joined.mp4"])
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/joined.mp4","-f","lavfi","-i",f"sine=frequency=110:duration={total:.1f}","-filter_complex",f"[1:a]volume=0.012,afade=t=in:d=2,afade=t=out:st={max(total-3,0):.1f}:d=3[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-14:TP=-1:LRA=11[a];[0:v]ass={OUT}/captions.ass[v]","-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",f"{OUT}/final.mp4"])
# loudness correction to -14 LUFS TP<=-1
for _ in range(2):
 p=subprocess.run(["ffmpeg","-i",f"{OUT}/final.mp4","-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
 m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); ln=json.loads(m.group(0)) if m else {}
 gain=-14.0-float(ln.get("input_i",-14)); print("loudnorm pass",ln.get("input_i"),ln.get("input_tp"),"gain",round(gain,2),flush=True)
 if abs(gain)<0.3 and float(ln.get("input_tp",0))<=-1.1: break
 run(["ffmpeg","-y","-v","error","-i",f"{OUT}/final.mp4","-c:v","copy","-af",f"volume={gain:.2f}dB,alimiter=limit=0.84","-c:a","aac","-b:a","192k",f"{OUT}/final-fix.mp4"]); os.replace(f"{OUT}/final-fix.mp4",f"{OUT}/final.mp4")
run(["ffmpeg","-y","-v","error","-i",f"{OUT}/final.mp4","-vf","scale=3840:2160:flags=lanczos","-c:v","libx264","-preset","veryfast","-crf","20","-c:a","copy",f"{OUT}/final-4k.mp4"])
final=f"{OUT}/final-4k.mp4"; manifest["duration"]=round(dur(final),2); manifest["sha256"]=hashlib.sha256(open(final,"rb").read()).hexdigest()
p=subprocess.run(["ffmpeg","-i",final,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); manifest["loudnorm"]=json.loads(m.group(0)) if m else {}
try:
 from faster_whisper import WhisperModel
 segs,_=WhisperModel("tiny",device="cpu",compute_type="int8").transcribe(f"{OUT}/final.mp4")
 heard=" ".join(s.text for s in segs); norm=lambda s: re.findall(r"[a-z0-9']+",s.lower())
 want=norm(" ".join(s[1] for s in scenes)); got=norm(heard)
 import difflib; manifest["whisper"]={"want":len(want),"got":len(got),"ratio":round(difflib.SequenceMatcher(None,want,got).ratio(),4)}
 open(f"{OUT}/whisper.txt","w").write(heard)
except Exception as e: manifest["whisper"]={"error":str(e)[:200]}
run(["ffmpeg","-y","-v","error","-i",final,"-vf",f"fps=1/{max(int(total//24),5)},scale=480:270,tile=6x4","-frames:v","1",f"{OUT}/contact.jpg"])
ln=manifest.get("loudnorm") or {}; wh=manifest.get("whisper") or {}
qc={"lufs_ok":bool(ln) and -15.0<=float(ln.get("input_i",-99))<=-13.0,"tp_ok":bool(ln) and float(ln.get("input_tp",99))<=-1.0,"whisper_ok":wh.get("ratio",0)>=0.90,"distinct":len(used),"scenes":len(scenes),"photo_scenes":sum(1 for x in manifest["scenes"] if x["src"].get("photo"))}
manifest["qc"]=qc
json.dump(manifest,open(f"{OUT}/manifest.json","w"),indent=1)
print(json.dumps({k:manifest[k] for k in ("episode","duration","words","sha256","loudnorm","whisper","qc")},indent=1))
if not (qc["lufs_ok"] and qc["tp_ok"] and qc["whisper_ok"]): print("SEND_BACK QC gate",qc,flush=True); sys.exit(3)
