#!/usr/bin/env python3
"""ASTRA lane C render seat. Real credited footage per cue (yt-dlp search, muted,
credit overlay+manifest) fail-closed; TTS gemini-3.8 lite/flash Algenib (+Kore rabbit
host B) least-used rotation, probe fail-fast (quota proven exhausted 2026-12-24,
no hammering); captions whisper-aligned word-for-word; gaps 350/700ms NO SFX/music;
-14 LUFS two-pass. Automated QC only - independent judge >90 owed, never faked."""
import base64,difflib,hashlib,json,os,re,subprocess,sys,pathlib,time,urllib.request,wave
HERE=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from data import LANE,TITLE,FORMAT,BEATS  # BEATS: (query,kicker,headline,big,sub,[lines],voice)
def run(c,check=True):
 r=subprocess.run(c,capture_output=True,text=True)
 if check and r.returncode: raise RuntimeError(f"{c[0]} rc={r.returncode} {r.stderr[-600:]}")
 return r
def dur(p): return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(p)]).stdout)["format"]["duration"])
def loud(p):
 r=run(["ffmpeg","-hide_banner","-i",str(p),"-af","loudnorm=print_format=json","-f","null","-"],check=False)
 m=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',r.stderr,re.S);return json.loads(m[-1]) if m else {}
def verdict(v,extra):
 out={"lane":LANE,"title":TITLE,"verdict":v,**extra}
 (HERE/"qc.json").write_text(json.dumps(out,indent=1));print(json.dumps(out,indent=1),flush=True);return 0
KEYS=[]
for _ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines():
 if "=" in _ln and not _ln.strip().startswith("#"): KEYS.append(_ln.split("=",1)[1].strip().strip('"').strip("'"))
if os.environ.get("GEMINI_API_KEY"): KEYS.append(os.environ["GEMINI_API_KEY"])
KEYS=[k for k in dict.fromkeys(KEYS) if k]
MODELS=("gemini-3.8-flash-lite-tts","gemini-3.8-flash-tts")  # lite first: flash 429/402 all keys 2026-12-24
def tts_call(text,voice,key,model):
 body={"contents":[{"parts":[{"text":text}]}],
  "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":voice}}}}}
 req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
 resp=json.load(urllib.request.urlopen(req,timeout=240))
 return base64.b64decode(resp["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
def tts_probe():
 """1 call, rotating slot by lane; max 3 slots. Returns (ok,detail). No hammering."""
 if not KEYS: return False,"no GEMINI keys in env"
 start=(abs(hash(LANE))+int(os.environ.get("GITHUB_RUN_ID","0") or 0))%len(KEYS);errs=[]
 for i in range(min(3,len(KEYS))):
  try:
   model=MODELS[i%len(MODELS)]
   pcm=tts_call("Claim, or tested. Say which.","Kore",KEYS[(start+i)%len(KEYS)],model)
   if len(pcm)>4000: return True,f"probe ok slot+{i} {model}"
   errs.append("empty pcm")
  except Exception as e: errs.append(str(e)[:120])
  time.sleep(4)
 return False,"; ".join(errs)
def tts_chunk(text,voice,out,seed):
 last=None
 for model in MODELS:
  for a in range(min(4,len(KEYS))):
   try:
    pcm=tts_call(text,voice,KEYS[(seed+a)%len(KEYS)],model)
    with wave.open(str(out),"wb") as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(pcm)
    return model
   except Exception as e: last=e;print("TTS fail",model,a,str(e)[:120],flush=True);time.sleep(8)
 raise RuntimeError(f"tts failed {last}")
def source_footage():
 """Pre-sourced credited clips in bundle (footage-manifest.json + srcNN.mp4,
 frame-verified by footage seat 2026-12-24; runner yt-dlp was 0/28).
 Fail-closed: missing/short clip = missing cue, never generic substitute.
 yt-dlp search fallback only if no bundle manifest present."""
 mf=HERE/"footage-manifest.json"
 if mf.exists():
  pre=json.loads(mf.read_text());manifest=[];paths=[]
  for bi,beat in enumerate(BEATS):
   dest=HERE/f"src{bi:02d}.mp4";m=dict(pre[bi]) if bi<len(pre) else {"query":beat[0]}
   ok=dest.exists() and dest.stat().st_size>50000
   m.update({"beat":bi+1,"ok":bool(ok),"query":beat[0],"presourced":True})
   manifest.append(m);paths.append(dest if ok else None)
   print("footage presourced",bi+1,ok,m.get("id"),flush=True)
  (HERE/"sourced-manifest.json").write_text(json.dumps(manifest,indent=1))
  return paths,manifest
 manifest=[];paths=[]
 for bi,beat in enumerate(BEATS):
  q=beat[0];dest=HERE/f"src{bi:02d}.mp4";meta=None
  r=run(["yt-dlp","--no-playlist","--max-downloads","1","-f","bv*[height<=720][ext=mp4]/b[height<=720]/b",
   "--print-json","-o",str(HERE/f"src{bi:02d}.%(ext)s"),f"ytsearch3:{q}"],check=False)
  for ln in r.stdout.splitlines():
   try:
    j=json.loads(ln);meta={"id":j.get("id"),"title":j.get("title"),"uploader":j.get("uploader"),
     "url":j.get("webpage_url"),"query":q,"credit":f"Footage: {j.get('uploader')} via YouTube (fair use, muted)"};break
   except Exception: pass
  got=[p for p in HERE.glob(f"src{bi:02d}.*") if p.suffix in(".mp4",".webm",".mkv")]
  if got and got[0]!=dest: got[0].rename(dest)
  ok=dest.exists() and dest.stat().st_size>50000
  manifest.append({"beat":bi+1,"ok":bool(ok),**(meta or {"query":q,"ytdlp_rc":r.returncode,"ytdlp_err":r.stderr[-300:]})});paths.append(dest if ok else None)
  print("footage",bi+1,ok,q,flush=True)
 (HERE/"sourced-manifest.json").write_text(json.dumps(manifest,indent=1))
 return paths,manifest
def transcribe(p):
 from faster_whisper import WhisperModel
 m=WhisperModel("base",device="cpu",compute_type="int8")
 segs,_=m.transcribe(str(p),word_timestamps=True,vad_filter=True)
 return [dict(start=round(w.start,3),end=round(w.end,3),word=w.word.strip()) for s in segs for w in (s.words or [])]
def norm(w): return re.sub(r'[^a-z0-9]','',w.lower())
def align(lines,ww):
 sw,li=[],[]
 for i,ln in enumerate(lines):
  for w in ln.split(): sw.append(w);li.append(i)
 sm=difflib.SequenceMatcher(a=[norm(w) for w in sw],b=[norm(w["word"]) for w in ww],autojunk=False)
 times=[None]*len(sw)
 for tag,i1,i2,j1,j2 in sm.get_opcodes():
  if tag=="equal":
   for k in range(i2-i1): times[i1+k]=(ww[j1+k]["start"],ww[j1+k]["end"])
 known=[i for i,t in enumerate(times) if t]
 for i in range(len(times)):
  if times[i]: continue
  prev=max([k for k in known if k<i],default=None);nxt=min([k for k in known if k>i],default=None)
  if prev is not None and nxt is not None:
   f=(i-prev)/(nxt-prev);s=times[prev][1]+f*(times[nxt][0]-times[prev][1])
  elif prev is not None: s=times[prev][1]+0.3*(i-prev)
  else: s=max(0.0,times[nxt][0]-0.3*(nxt-i))
  times[i]=(round(s,3),round(s+0.28,3))
 words=[dict(word=sw[i],start=times[i][0],end=max(times[i][1],times[i][0]+0.12),line=li[i]) for i in range(len(sw))]
 return words,{"script_words":len(sw),"matched":len(known),"match_ratio":round(len(known)/max(len(sw),1),3)}
def ass_time(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
def make_ass(words,path,fs,playres,align_,marginv,maxchars):
 chunks,cur=[],[]
 for w in words:
  if cur and (len(" ".join(x["word"] for x in cur+[w]))>maxchars or w["end"]-cur[0]["start"]>3.4): chunks.append(cur);cur=[]
  cur.append(w)
 if cur: chunks.append(cur)
 L=["[Script Info]","ScriptType: v4.00+",f"PlayResX: {playres[0]}",f"PlayResY: {playres[1]}","[V4+ Styles]",
 "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV",
 f"Style: Cap,DejaVu Sans,{fs},&HFFFFFF,&H000000,&H80000000,1,1,3,1,{align_},60,60,{marginv}",
 "[Events]","Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
 for ch in chunks:
  for wi,w in enumerate(ch):
   end=ch[wi+1]['start'] if wi+1<len(ch) else max(ch[-1]['end'],ch[0]['start']+0.4)
   L.append(f"Dialogue: 0,{ass_time(w['start'])},{ass_time(max(end,w['start']+0.08))},Cap,,0,0,0,,{' '.join(x['word'] for x in ch[:wi+1])}")
 pathlib.Path(path).write_text("\n".join(L));return len(chunks)
from PIL import Image,ImageDraw,ImageFont
FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf";FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(sz,b=True):
 try: return ImageFont.truetype(FB if b else FR,sz)
 except Exception: return ImageFont.load_default()
def wrap(d,t,f,mw):
 lines,cur=[],""
 for w in t.split():
  x=(cur+" "+w).strip()
  if d.textlength(x,font=f)>mw and cur: lines.append(cur);cur=w
  else: cur=x
 if cur: lines.append(cur)
 return lines
def overlay(beat,credit,dest,W,H):
 _,kicker,headline,big,sub,_,_=beat
 im=Image.new("RGBA",(W,H),(0,0,0,0));d=ImageDraw.Draw(im)
 d.rounded_rectangle([48,40,48+d.textlength(kicker,font=font(36))+44,108],14,fill=(255,64,64,255))
 d.text((70,52),kicker,font=font(36),fill=(255,255,255))
 f=font(76 if W>H else 64);lines=wrap(d,headline,f,W-160)
 while len(lines)>2 and f.size>44: f=font(f.size-6);lines=wrap(d,headline,f,W-160)
 y=132
 for ln in lines: d.text((52,y),ln,font=f,fill=(255,255,255),stroke_width=5,stroke_fill=(0,0,0));y+=f.size+8
 d.rounded_rectangle([48,H-360,48+max(d.textlength(big,font=font(104)),d.textlength(sub,font=font(38)))+64,H-180],20,fill=(0,0,0,190),outline=(46,224,110),width=4)
 d.text((80,H-350),big,font=font(104),fill=(46,224,110),stroke_width=4,stroke_fill=(0,0,0))
 d.text((82,H-232),sub,font=font(38),fill=(255,196,64))
 d.text((W-40,44),credit,font=font(26,False),fill=(255,255,255),anchor="ra",stroke_width=3,stroke_fill=(0,0,0))
 im.save(dest)
def main():
 if LANE=="animated":
  return verdict("HOLD_OWNER_BEAT_SHEET_APPROVAL",{"blocker":"owner beat-sheet approval owed - dialogue not rendered by design"})
 paths,manifest=source_footage()
 missing=[m["beat"] for m in manifest if not m["ok"]]
 ok,detail=tts_probe();print("tts probe",ok,detail,flush=True)
 if missing or not ok:
  return verdict("SEND_BACK_PENDING_RENDER",{"footage_ok":f"{len(BEATS)-len(missing)}/{len(BEATS)}",
   "footage_missing_beats":missing,"tts_probe_ok":ok,"tts_detail":detail,
   "blockers":(["real credited footage FIT>90 missing beats "+str(missing)] if missing else [])+
   ([] if ok else ["Gemini TTS 3.8 quota exhausted (probe fail, max3 slots, no hammering) - retry post-reset least-used $0"]),
   "judge":"independent judge >90 EVERY part owed on final file","upload":"PUBLIC IMMEDIATELY after judge >90 every part; no private/12h/publishAt; links 0"})
 W,H=(1080,1920) if FORMAT=="short" else (1920,1080)
 lines=[];beat_of=[];voices=[]
 for bi,b in enumerate(BEATS):
  for s in b[5]: lines.append(s);beat_of.append(bi);voices.append(b[6])
 wavs=[];models=[]
 for i,ln in enumerate(lines):
  w=HERE/f"voice-{i:02d}.wav";models.append(tts_chunk(ln,voices[i],w,i+int(os.environ.get("GITHUB_RUN_ID","0") or 0)));wavs.append(w)
  print(f"tts {i+1}/{len(lines)} {dur(w):.1f}s",flush=True);time.sleep(5)
 inputs=[];filt=[]
 for i,w in enumerate(wavs):
  pad=0.70 if i<len(lines)-1 and beat_of[i+1]!=beat_of[i] else 0.35
  inputs+=["-i",str(w)];filt.append(f"[{i}:a]aresample=48000,apad=pad_dur={pad}[a{i}]")
 filt.append("".join(f"[a{i}]" for i in range(len(wavs)))+f"concat=n={len(wavs)}:v=0:a=1[voice]")
 voice=HERE/"voice.wav"
 run(["ffmpeg","-y","-v","error",*inputs,"-filter_complex",";".join(filt),"-map","[voice]","-c:a","pcm_s16le",str(voice)])
 vdur=dur(voice);words,ai=align(lines,transcribe(voice));print("align",ai,flush=True)
 starts=[]
 for li in range(len(lines)):
  lw=[w for w in words if w["line"]==li];starts.append(lw[0]["start"] if lw else (starts[-1]+5 if starts else 0))
 starts[0]=0.0
 for i in range(1,len(starts)): starts[i]=max(starts[i],starts[i-1]+1.5)
 beat_start=[None]*len(BEATS)
 for li,bi in enumerate(beat_of):
  if beat_start[bi] is None: beat_start[bi]=starts[li]
 beat_start[0]=0.0
 for i in range(1,len(BEATS)): beat_start[i]=max(beat_start[i],beat_start[i-1]+4)
 beat_dur=[(beat_start[i+1]-beat_start[i]) if i<len(BEATS)-1 else (vdur+0.4-beat_start[i]) for i in range(len(BEATS))]
 segs=[]
 for bi,beat in enumerate(BEATS):
  ov=HERE/f"ov{bi:02d}.png";overlay(beat,manifest[bi].get("credit",""),ov,W,H)
  n=max(2,round(beat_dur[bi]/3.4));sd=beat_dur[bi]/n;cd=dur(paths[bi])
  for si in range(n):
   seg=HERE/f"seg{bi:02d}-{si:02d}.mp4";off=(si*3.7+bi*1.3)%max(cd-sd-0.2,0.5)
   run(["ffmpeg","-y","-v","error","-ss",f"{off:.2f}","-i",str(paths[bi]),"-i",str(ov),"-filter_complex",
    f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,format=yuv420p[v0];[v0][1:v]overlay=0:0[v]",
    "-map","[v]","-t",f"{sd:.3f}","-an","-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",str(seg)])
   segs.append(seg)
 concat=HERE/"concat.txt";concat.write_text("".join(f"file '{s}'\n" for s in segs))
 if FORMAT=="short": ncap=make_ass(words,HERE/"cap.ass",110,(1080,1920),8,230,16)
 else: ncap=make_ass(words,HERE/"cap.ass",60,(1920,1080),2,48,44)
 joined=HERE/"joined.mp4"
 run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-i",str(voice),
  "-filter_complex",f"[0:v]ass={HERE/'cap.ass'}[v]","-map","[v]","-map","1:a",
  "-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k","-t",f"{vdur+0.4:.3f}",str(joined)])
 m1=loud(joined)
 ln=f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m1.get('input_i',-15)}:measured_TP={m1.get('input_tp',-1)}:measured_LRA={m1.get('input_lra',11)}:measured_thresh={m1.get('input_thresh',-25)}:offset={m1.get('target_offset',0)}:linear=true"
 final=HERE/"final.mp4"
 run(["ffmpeg","-y","-v","error","-i",str(joined),"-c:v","copy","-af",ln,"-c:a","aac","-b:a","192k","-movflags","+faststart",str(final)])
 fdur=dur(final);ld=loud(final)
 run(["ffmpeg","-y","-v","error","-i",str(final),"-vf",f"fps=24/{fdur:.1f},scale=320:180,tile=6x4","-frames:v","1",str(HERE/"contact.jpg")],check=False)
 bd=run(["ffmpeg","-hide_banner","-i",str(final),"-vf","blackdetect=d=2:pix_th=0.10","-an","-f","null","-"],check=False)
 blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",bd.stderr)
 return verdict("RENDERED_PENDING_JUDGE",{"duration_s":round(fdur,2),"sha256":hashlib.sha256(final.read_bytes()).hexdigest(),
  "bytes":final.stat().st_size,"tts_models":sorted(set(models)),"voices":sorted(set(voices)),
  "loudness":{"lufs":float(ld.get("input_i",0)),"tp":float(ld.get("input_tp",0))},
  "black_segments":blacks,"align":ai,"caption_chunks":ncap,"footage_ok":f"{len(BEATS)}/{len(BEATS)}",
  "gaps":"350ms phrase / 700ms beat, no SFX/music","judge":"independent fresh full-watch >90 EVERY part owed (exactly 90=SEND_BACK)",
  "upload":"PUBLIC IMMEDIATELY after judge >90 every part BEFORE upload; no private/12h/publishAt; Studio finish + Facebook promo after public; AI disclosure YES","privacy":"public"})
if __name__=="__main__": sys.exit(main())
