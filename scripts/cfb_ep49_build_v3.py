#!/usr/bin/env python3
"""Ep49 Horne's GitHub build v2: Orus voice, whisper QC w/ re-TTS of weak paras,
word-populate captions FS60, keyword-matched stills, infomercial splice,
loudnorm -14 LUFS, 4K final, QC json. Bundle/ decrypted by workflow."""
import base64, difflib, hashlib, json, os, re, shutil, subprocess, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
os.makedirs("work/audio",exist_ok=True); os.makedirs("work/assets",exist_ok=True)
os.makedirs("work/seg",exist_ok=True); os.makedirs("out",exist_ok=True)
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: print("FAIL",cmd[:3],r.stderr[-700:],flush=True); raise SystemExit(1)
    return r
def probe(p): return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",p]).stdout)["format"]["duration"])
script=json.load(open("work/audio-local/script.json")) if os.path.exists("work/audio-local/script.json") else json.load(open("bundle/script.json")); paras=script["paras"]; PLUG=script["plug_para"]-1
INF=81.506; VOICE="Orus"
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview"]
def pool():
    ks=[l.split("=",1)[1].strip().strip("\"'") for l in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in l and not l.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS=pool(); print("keys",len(KEYS),"voice",VOICE,flush=True)
working=None
def tts(text,out):
    global working
    body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
      "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":VOICE}}}}}
    order=[(m,k) for m in MODELS for k in range(len(KEYS))]
    if working: order=[working]+[o for o in order if o!=working]
    for model,ki in order:
        try:
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEYS[ki]})
            r=json.load(urllib.request.urlopen(req,timeout=240))
            raw=base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            if raw[:4]==b"RIFF": open(out,"wb").write(raw)
            else:
                with wave.open(out,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(raw)
            working=(model,ki); return model
        except Exception as e: print("tts fail",model,ki,getattr(e,"code",str(e)[:40]),flush=True)
    raise SystemExit("SEND_BACK tts pool exhausted")
para_files={}
for i,p in enumerate(paras):
    if i==PLUG: continue
    local=f"work/audio-local/para{i+1:02d}.mp3"
    if os.path.exists(local):
        out=f"work/audio/para{i+1:02d}.wav"
        run(["ffmpeg","-y","-loglevel","error","-i",local,"-ar","24000","-ac","1",out])
        print(i+1,"local-Orus",len(p.split()),flush=True); para_files[i]=out
    else:
        out=f"work/audio/para{i+1:02d}.wav"; print(i+1,tts(p,out),len(p.split()),flush=True); para_files[i]=out
# ---- whisper adjudication ----
from faster_whisper import WhisperModel
wm=WhisperModel("medium",device="cpu",compute_type="int8")
NUM={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000}
EQ={"horns":"horne","hornes":"horne","horne's":"horne","kaufmans":"kaufmann","kaufmann's":"kaufmann","macy's":"macy","macys":"macy",
"dillard's":"dillard","honour":"honor","honours":"honor","favourite":"favorite","centre":"center","theatre":"theater","organised":"organized",
"realised":"realized","civilised":"civilized","judgement":"judgment","storeys":"stories","storey":"story","oclock":"oclock","o'clock":"oclock",
"their":"there","they're":"there","its":"it","it's":"it","to":"to","too":"to","two":"2","for":"for","four":"4","ate":"8","eight":"8",
"christening":"christening","monongahela":"monongahela","allegheny":"allegheny","stanwix":"stanwix","federated":"federated","lazarus":"lazarus"}
def stem(t):
    for suf in ("ing","edly","ed","es","s"):
        if len(t)>4 and t.endswith(suf): return t[:-len(suf)]
    return t
def norm(text):
    toks=re.findall(r"[a-z0-9']+",text.lower().replace("’","'")); out=[]; i=0
    while i<len(toks):
        if toks[i] in NUM:
            val=cur=0; j=i
            while j<len(toks) and toks[j] in NUM:
                v=NUM[toks[j]]
                if v==100: cur=(cur or 1)*100
                elif v==1000: val+=(cur or 1)*1000; cur=0
                else: cur+=v
                j+=1
            out.append(str(val+cur)); i=j
        else:
            t=EQ.get(toks[i],toks[i].strip("'")); out.append(stem(t)); i+=1
    return [t for t in out if t]
def transcribe(path):
    import numpy as np
    with wave.open(path) as w:
        audio=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768.0
    segs,_=wm.transcribe(audio,word_timestamps=True,language="en",beam_size=1)
    return [{"w":w.word.strip(),"s":w.start,"e":w.end} for s in segs for w in (s.words or [])]
def ratio_of(p,heard): return difflib.SequenceMatcher(a=norm(p),b=norm(" ".join(h["w"] for h in heard)),autojunk=False).ratio()
heard_map={}
for i,p in enumerate(paras):
    if i==PLUG: continue
    h=transcribe(para_files[i]); r=ratio_of(p,h); heard_map[i]=(h,r)
    print(f"whisper para{i+1:02d} {r:.4f}",flush=True)
    _a,_b=norm(p),norm(" ".join(x["w"] for x in h))
    for _t,_i1,_i2,_j1,_j2 in difflib.SequenceMatcher(a=_a,b=_b,autojunk=False).get_opcodes():
        if _t!="equal": print("  DIFF",_a[_i1:_i2],"->",_b[_j1:_j2],flush=True)
    if r<0.94 and KEYS:  # re-voice weak para once, keep better take
        alt=para_files[i]+".alt.wav"; tts(p,alt); h2=transcribe(alt); r2=ratio_of(p,h2)
        print(f"  re-tts para{i+1:02d} {r2:.4f} (was {r:.4f})",flush=True)
        if r2>r: os.replace(alt,para_files[i]); heard_map[i]=(h2,r2)
        else: os.remove(alt)
tokens=[]; para_start={}; offset=0.0; tot=tw=0; faults=[]
for i,p in enumerate(paras):
    if i==PLUG: para_start[i]=offset; offset+=INF; continue
    heard,r=heard_map[i]; tot+=r*len(p.split()); tw+=len(p.split())
    if r<0.93: faults.append({"para":i+1,"ratio":round(r,4)})
    st=p.split(); a=[re.sub(r"[^a-z0-9']","",t.lower()) for t in st]
    b=[re.sub(r"[^a-z0-9']","",h["w"].lower()) for h in heard]
    times=[None]*len(a)
    for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
        if tag=="equal":
            for k in range(i2-i1): times[i1+k]=(heard[j1+k]["s"],heard[j1+k]["e"])
    dur=probe(para_files[i]); last=(0.0,0.0)
    for k in range(len(a)):
        if times[k]: last=times[k]
        else:
            nxt=next((times[j] for j in range(k+1,len(a)) if times[j]),(dur,dur))
            times[k]=(last[1],max(last[1]+0.05,nxt[0]))
    para_start[i]=offset
    for tok,(s,e) in zip(st,times): tokens.append({"w":tok,"s":round(offset+s,3),"e":round(offset+e,3),"para":i})
    offset+=dur
match=tot/tw; plug_s=para_start[PLUG]; final_dur=offset
print(f"MATCH {match:.4f} faults={faults} plug={plug_s:.1f} dur={final_dur:.1f}",flush=True)
if match<0.97: print("SEND_BACK whisper <0.97"); raise SystemExit(2)
# ---- captions ----
def group(toks):
    # PREVENTION GATE 2026-12-24: 551/1021 cues overlapped, 684 >38 chars (2-line wrap).
    lines=[]; cur=[]
    for t in toks:
        if cur and len(" ".join([x["w"] for x in cur]+[t["w"]]))>34: lines.append(cur); cur=[]
        cur.append(t)
        if t["w"].endswith((".","?","!")): lines.append(cur); cur=[]
    if cur: lines.append(cur)
    return lines
cues=[]
for ln in group([t for t in tokens if t["para"]<PLUG]): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
for blk in re.split(r"\n\n+",open("bundle/infomercial-captions.srt").read().strip()):
    ls=blk.splitlines(); m=re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)",ls[1]); g=[int(x) for x in m.groups()]
    cues.append((plug_s+g[0]*3600+g[1]*60+g[2]+g[3]/1000,plug_s+g[4]*3600+g[5]*60+g[6]+g[7]/1000," ".join(ls[2:]),None))
for ln in group([t for t in tokens if t["para"]>PLUG]): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
cues.sort(key=lambda c:c[0])
cues=[(s,min(e,cues[i+1][0]-0.02) if i+1<len(cues) else e,txt,toks) for i,(s,e,txt,toks) in enumerate(cues)]
assert all(cues[i+1][0]>=cues[i][1] for i in range(len(cues)-1)), "CAPTION OVERLAP GATE"
assert all(len(c[2])<=52 for c in cues)
def srt_t(t): ms=int(round(t*1000)); return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
def ass_t(t): cs=int(round(t*100)); return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
with open("out/ep49-captions-with-infomercial.srt","w") as f:
    for i,(s,e,txt,_) in enumerate(cues,1): f.write(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n{txt}\n\n")
with open("work/captions.ass","w") as f:
    f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,2,40,40,24,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for s,e,txt,toks in cues:
        if toks:
            for k in range(len(toks)):
                en=min(toks[k+1]["s"],e) if k+1<len(toks) else e
                f.write(f"Dialogue: 0,{ass_t(toks[k]['s'])},{ass_t(max(en,toks[k]['s']+0.04))},Default,,0,0,0,,{' '.join(x['w'] for x in toks[:k+1])}\n")
# ---- package ----
CH=[("Cold Open",1),("The Clerk Who Bought a Store",4),("A City Indoors",6),("Horne's Against Kaufmann's",9),
("The Best Place to Shop After All",11),("The Ground Moves",15),("A Division of Somebody Else",16),
("One Owner, Two Rivals",18),("The Deal That Wasn't",20),("What Loyalty Is Worth",22),("Federated",24),
("The Name Comes Down",26),("The Verdict",28),("What Horne's Proved",29),("The Tree Still Lights",30)]
def fmt(t): t=int(round(t)); return f"{t//60}:{t%60:02d}" if t<3600 else f"{t//3600}:{t//60%60:02d}:{t%60:02d}"
chapters=sorted([(para_start[p-1],n) for n,p in CH]+[(plug_s,"Paid promotion")])
ch_str=[f"{fmt(t)} {n}" for t,n in chapters]
pkg=json.load(open("bundle/package-template.json"))
desc=pkg.pop("description_template").replace("{CHAPTERS}","\n".join(ch_str))
if "subscribe" not in desc[:300].lower():
    desc="Closed for Business: a new collapse case file every night at 8. Subscribe so you never miss one.\n\n"+desc
links=("\n\nFREE Collapse Scorecard: https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk"
 "\nCollapse Case Files Vol. 10 ($29): https://buy.stripe.com/dRmeVee4d2Xu2iWgq9bMQ0j"
 "\nBoardroom Blunders Checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05"
 "\nVol. 10 Bundle ($39): https://buy.stripe.com/5kQ14o2lvfKgf5I4HrbMQ0k"
 "\nBook: Horne's: The Best Place to Shop After All by Letitia Stuart Savage (Amazon Associates tag sovereignco05-20; as an Amazon Associate we earn from qualifying purchases).")
if "buy.stripe.com/dRmeVee4d2Xu2iWgq9bMQ0j" not in desc: desc+=links
pkg.update(description=desc,chapters=ch_str,publishAt="2026-12-28T01:00:00Z",privacy="private",
  playlist_id="PLT41D7aO35xQ",ai_disclosure=True,made_for_kids=False,paid_promotion=True,voice=VOICE)
pkg["end_screen"]={"required":True,"window":"final_20s","elements":[{"type":"playlist","playlist_id":"PLT41D7aO35xQ"},{"type":"subscribe"}],"status":"studio_required"}
json.dump(pkg,open("out/ep49-upload-package-with-infomercial.json","w"),indent=1)
print(pkg["title"],pkg["publishAt"],flush=True); print("\n".join(ch_str),flush=True)
# ---- assets + shotplan ----
assets=json.load(open("bundle/assets.json"))
def fetch(a):
    out=f"work/assets/a{assets.index(a):02d}.jpg"
    try:
        req=urllib.request.Request(a["url"],headers={"User-Agent":"cfb-ep49/2.0"})
        open(out,"wb").write(urllib.request.urlopen(req,timeout=60).read())
        run(["ffmpeg","-y","-loglevel","error","-i",out,"-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080","-frames:v","1","-update","1","-q:v","3",out+".p.jpg"])
        os.replace(out+".p.jpg",out); return out
    except Exception as e: print("asset fail",a.get("title"),e,flush=True); return None
with ThreadPoolExecutor(8) as ex: paths=list(ex.map(fetch,assets))
pool_assets=[(a,p) for a,p in zip(assets,paths) if p]
print("assets",len(pool_assets),"/",len(assets),flush=True); assert len(pool_assets)>=25
sentences=[]
for i,p in enumerate(paras):
    if i==PLUG: continue
    cur=[]
    for t in [t for t in tokens if t["para"]==i]:
        cur.append(t)
        if t["w"].endswith((".","?","!")) and cur[-1]["e"]-cur[0]["s"]>=3.4: sentences.append(cur); cur=[]
    if cur: sentences.append(cur)
shots=[]
for cur in sentences:
    while cur and cur[-1]["e"]-cur[0]["s"]>7.0:
        k=max(3,int(len(cur)*5.0/(cur[-1]["e"]-cur[0]["s"]))); shots.append(cur[:k]); cur=cur[k:]
    if cur: shots.append(cur)
plan=[]; recent=[]
def pick(text):
    words=set(re.findall(r"[a-z']+",text.lower())); best=None; bs=-1
    for idx,(a,p) in enumerate(pool_assets):
        sc=len(words & set(a["tags"].split()))*3+len(words & set(re.findall(r"[a-z']+",a["title"].lower())))
        if idx in recent[-25:]: sc-=15
        if idx in recent[-8:]: sc-=25
        if re.search(r"fallingwater|ahn |medical|hospital",a["title"].lower()): sc-=100
        if sc>bs: bs=sc; best=idx
    recent.append(best); return best,bs
cursor=0.0
for cur in shots:
    s,e=cur[0]["s"],cur[-1]["e"]
    if s>cursor+0.01:
        idx,sc=pick(" ".join(x["w"] for x in cur)); plan.append((cursor,s,idx,sc,"gap"))
    idx,sc=pick(" ".join(x["w"] for x in cur)); plan.append((s,e,idx,sc," ".join(x["w"] for x in cur)[:80])); cursor=e
if cursor<final_dur-0.05:
    idx,sc=pick(paras[-1]); plan.append((cursor,final_dur,idx,sc,"tail"))
json.dump([{"s":round(s,2),"e":round(e,2),"asset":pool_assets[i][0]["title"],"score":sc,"cue":cue} for s,e,i,sc,cue in plan],open("work/shotplan.json","w"),indent=1)
print("shots",len(plan),flush=True)
FPS=30
def render_seg(n):
    s,e,idx,sc,cue=plan[n]; frames=max(1,round((e-s)*FPS))
    z="min(1.12,1+0.12*on/%d)"%frames if n%2==0 else "max(1.0,1.12-0.12*on/%d)"%frames
    vf=f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},setsar=1"
    run(["ffmpeg","-y","-loglevel","error","-threads","1","-i",pool_assets[idx][1],"-vf",vf,"-frames:v",str(frames),
         "-c:v","libx264","-crf","28","-preset","ultrafast","-pix_fmt","yuv420p",f"work/seg/shot{n:04d}.mp4"])
pre=[n for n,(s,e,i,sc,c) in enumerate(plan) if e<=plug_s+0.01]
post=[n for n,(s,e,i,sc,c) in enumerate(plan) if s>=plug_s+INF-0.01]
with ThreadPoolExecutor(4) as ex: list(ex.map(render_seg,pre+post))
def concat(paths,out):
    lst=out+".txt"; open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in paths))
    run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-c","copy",out])
concat([f"work/seg/shot{n:04d}.mp4" for n in pre],"work/video-pre.mp4")
concat([f"work/seg/shot{n:04d}.mp4" for n in post],"work/video-post.mp4")
run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4","-vf","scale=1920:1080,fps=30,setsar=1",
     "-c:v","libx264","-crf","20","-preset","ultrafast","-pix_fmt","yuv420p","-an","work/video-inf.mp4"])
concat(["work/video-pre.mp4","work/video-inf.mp4","work/video-post.mp4"],"work/video-full.mp4")
# ---- audio ----
uni=[]
for i in range(len(paras)):
    src="work/infomercial.mp4" if i==PLUG else para_files[i]
    u=f"work/audio/uni{i+1:02d}.wav"
    run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ar","48000","-ac","2","-c:a","pcm_s16le",u]); uni.append(u)
lst="work/audio-concat.txt"
open(lst,"w").write("".join(f"file '{os.path.abspath(u)}'\n" for u in uni))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-vn","-ar","48000","-ac","2","-c:a","pcm_s16le","work/narration-full.wav"])
ndur=probe("work/narration-full.wav")
print(f"audio dur {ndur:.2f} expected {final_dur:.2f}",flush=True)
assert abs(ndur-final_dur)<3, "AUDIO DUR MISMATCH"
run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",f"sine=frequency=130.81:duration={ndur}",
     "-f","lavfi","-i",f"sine=frequency=196.00:duration={ndur}","-f","lavfi","-i",f"sine=frequency=261.63:duration={ndur}",
     "-filter_complex","[0][1][2]amix=inputs=3,volume=0.012,lowpass=f=600,afade=t=in:d=3,afade=t=out:st=%d:d=4[bed]"%max(0,int(ndur)-4),
     "-map","[bed]","-ar","48000","-ac","2","work/bed.wav"])
run(["ffmpeg","-y","-loglevel","error","-i","work/narration-full.wav","-i","work/bed.wav",
     "-filter_complex","[0][1]amix=inputs=2:duration=first:normalize=0[mix]","-map","[mix]","-ar","48000","-ac","2","work/mix.wav"])
r=run(["ffmpeg","-i","work/mix.wav","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
meas=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
ln=(f"loudnorm=I=-14:TP=-1:LRA=9:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}"
    f":measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true,alimiter=limit=0.891")
run(["ffmpeg","-y","-loglevel","error","-i","work/video-full.mp4","-i","work/mix.wav","-vf","subtitles=work/captions.ass",
     "-af",ln,"-c:v","libx264","-crf","23","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-t",str(final_dur),"work/final-1080.mp4"])
run(["ffmpeg","-y","-loglevel","error","-i","work/final-1080.mp4","-vf","scale=3840:2160:flags=lanczos",
     "-c:v","libx264","-crf","30","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","copy","out/final-ep49-4k.mp4"])
if os.path.exists("assets/ep49-thumb-v2.jpg"): shutil.copy("assets/ep49-thumb-v2.jpg","out/ep49-hornes-thumbnail-final.jpg")
# ---- QC ----
fdur=probe("out/final-ep49-4k.mp4")
r=run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
fm=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","silencedetect=noise=-45dB:d=2.5","-f","null","-"],capture_output=True,text=True)
sil=re.findall(r"silence_start: ([\d.]+)",r.stderr)
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-vf","blackdetect=d=1.0:pix_th=0.05","-an","-f","null","-"],capture_output=True,text=True)
blacks=re.findall(r"black_start:([\d.]+)",r.stderr)
sha=hashlib.sha256(open("out/final-ep49-4k.mp4","rb").read()).hexdigest()
run(["ffmpeg","-y","-loglevel","error","-i","out/final-ep49-4k.mp4","-vf",f"fps=24/{fdur},scale=480:270,tile=6x4","-frames:v","1","-q:v","4","out/contact-sheet.jpg"])
qc={"duration_s":round(fdur,2),"expected_s":round(final_dur,2),"lufs":float(fm["input_i"]),"true_peak":float(fm["input_tp"]),
 "whisper_match":round(match,4),"whisper_faults":faults,"silences_gt2.5s":sil,"black_segments":blacks,
 "shots":len(plan),"assets_ok":len(pool_assets),"plug_at_s":round(plug_s,2),"chapters":ch_str,
 "caption_cues":len(cues),"sha256":sha,"bytes":os.path.getsize("out/final-ep49-4k.mp4"),"voice":VOICE,
 "publishAt":pkg["publishAt"],"title":pkg["title"]}
qc["qc_pass"]=bool(abs(fdur-final_dur)<3 and -14.6<=qc["lufs"]<=-13.4 and qc["true_peak"]<=-1.0 and match>=0.97 and not blacks)
json.dump(qc,open("out/qc.json","w"),indent=1); print(json.dumps(qc,indent=1),flush=True)
open("out/final-4k.sha256","w").write(sha+"  final-ep49-4k.mp4\n")
print("BUILD DONE",qc["qc_pass"],flush=True)
