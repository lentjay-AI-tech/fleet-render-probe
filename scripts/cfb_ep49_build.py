#!/usr/bin/env python3
"""CFB Ep49 Horne's full build GitHub-side: Algenib TTS, whisper QC/captions,
frame-fit stills render, infomercial splice (plug para21 replaced), loudnorm,
4K, QC + contact sheet. Bundle decrypted by workflow into bundle/."""
import base64, difflib, hashlib, json, os, re, subprocess, sys, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
W="work"; os.makedirs(f"{W}/audio",exist_ok=True); os.makedirs(f"{W}/assets",exist_ok=True)
os.makedirs(f"{W}/seg",exist_ok=True); os.makedirs("out",exist_ok=True)
def run(cmd,**kw): 
    r=subprocess.run(cmd,capture_output=True,text=True,**kw)
    if r.returncode!=0: print("FAIL",cmd[:4],r.stderr[-800:],flush=True); raise SystemExit(1)
    return r
def probe(p): return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",p]).stdout)["format"]["duration"])
script=json.load(open("bundle/script.json")); paras=script["paras"]; PLUG=script["plug_para"]-1
assert "Wednesday" not in " ".join(paras) and "Saturday" not in " ".join(paras)
INF_DUR=81.506
# ---------- TTS Algenib (Gemini pool, rotate) ----------
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview"]
def pool():
    ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS=pool(); print(f"tts pool keys={len(KEYS)}",flush=True)
working=None
def tts(text,out):
    global working
    body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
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
        except Exception as e: print(f"tts fail {model}/{ki}:{getattr(e,'code',str(e)[:40])}",flush=True)
    raise SystemExit("SEND_BACK tts pool exhausted")
para_files={}
for i,p in enumerate(paras):
    if i==PLUG: continue
    pre=f"bundle/audio/para{i+1:02d}.mp3"
    if os.path.exists(pre) and os.path.getsize(pre)>10000:
        para_files[i]=pre; print(f"para{i+1:02d} bundle-audio {probe(pre):.1f}s words={len(p.split())}",flush=True); continue
    out=f"{W}/audio/para{i+1:02d}.wav"; m=tts(p,out); para_files[i]=out
    print(f"para{i+1:02d} ok {m} {probe(out):.1f}s words={len(p.split())}",flush=True)
# ---------- whisper timings + adjudicated match ----------
from faster_whisper import WhisperModel
wm=WhisperModel("small",device="cpu",compute_type="int8")
NUM={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000}
def norm_words(text):
    toks=re.findall(r"[a-z0-9']+",text.lower().replace("’","'"))
    out=[]; i=0
    while i<len(toks):
        if toks[i] in NUM:  # collapse number phrase
            val=0; cur=0; j=i
            while j<len(toks) and toks[j] in NUM:
                v=NUM[toks[j]]
                if v==100: cur=(cur or 1)*100
                elif v==1000: val+=(cur or 1)*1000; cur=0
                else: cur+=v
                j+=1
            out.append(str(val+cur)); i=j
        else: out.append(toks[i].strip("'")); i+=1
    eq={"horns":"horne's","hornes":"horne's","kaufmans":"kaufmann's","kaufmanns":"kaufmann's","macys":"macy's","dillards":"dillard's","stanwix":"stanwix","monongahela":"monongahela","allegheny":"allegheny","federated":"federated","lazarus":"lazarus","o'clock":"oclock","oclock":"oclock"}
    return [eq.get(t,t) for t in out if t]
tokens=[]; para_start={}; offset=0.0; total_match=0; total_words=0; faults=[]
for i,p in enumerate(paras):
    if i==PLUG:
        para_start[i]=offset; offset+=INF_DUR; continue
    segs,info=wm.transcribe(para_files[i],word_timestamps=True,language="en")
    heard=[]
    for s in segs:
        for w in (s.words or []): heard.append({"w":w.word.strip(),"s":w.start,"e":w.end})
    script_toks=p.split()
    sm=difflib.SequenceMatcher(a=norm_words(p),b=norm_words(" ".join(h["w"] for h in heard)),autojunk=False)
    ratio=sm.ratio(); total_match+=ratio*len(script_toks); total_words+=len(script_toks)
    print(f"whisper para{i+1:02d} ratio={ratio:.4f} heard={len(heard)} script={len(script_toks)}",flush=True)
    if ratio<0.93: faults.append({"para":i+1,"ratio":round(ratio,4)})
    # align script tokens to heard times by sequence match on raw norm
    a=[re.sub(r"[^a-z0-9']","",t.lower()) for t in script_toks]
    b=[re.sub(r"[^a-z0-9']","",h["w"].lower()) for h in heard]
    sm2=difflib.SequenceMatcher(a=a,b=b,autojunk=False); times=[None]*len(a)
    for tag,i1,i2,j1,j2 in sm2.get_opcodes():
        if tag=="equal":
            for k in range(i2-i1): times[i1+k]=(heard[j1+k]["s"],heard[j1+k]["e"])
    dur=probe(para_files[i]); last=(0.0,0.0)
    for k in range(len(a)):
        if times[k]: last=times[k]
        else:
            nxt=next((times[j] for j in range(k+1,len(a)) if times[j]),(dur,dur))
            times[k]=(last[1],max(last[1]+0.05,nxt[0]))
    para_start[i]=offset
    for tok,(s,e) in zip(script_toks,times): tokens.append({"w":tok,"s":round(offset+s,3),"e":round(offset+e,3),"para":i})
    offset+=dur
match=total_match/total_words
print(f"WHISPER adjudicated match={match:.4f} faults={faults}",flush=True)
json.dump({"match":match,"faults":faults,"para_start":para_start,"tokens":len(tokens)},open(f"{W}/whisper-qc.json","w"),indent=1)
if match<0.97: print("SEND_BACK whisper <0.97"); raise SystemExit(2)
plug_s=para_start[PLUG]; final_dur=offset
print(f"plug at {plug_s:.2f}s final_dur {final_dur:.2f}s",flush=True)
# ---------- captions ----------
def group(toks):
    lines=[]; cur=[]
    for t in toks:
        cur.append(t)
        if len(" ".join(x["w"] for x in cur))>=38 or t["w"].endswith((".","?","!")): lines.append(cur); cur=[]
    if cur: lines.append(cur)
    return lines
pre=[t for t in tokens if t["para"]<PLUG]; post=[t for t in tokens if t["para"]>PLUG]
inf_cues=[]
for blk in re.split(r"\n\n+",open("bundle/infomercial-captions.srt").read().strip()):
    ls=blk.splitlines(); m=re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)",ls[1]); g=[int(x) for x in m.groups()]
    inf_cues.append((plug_s+g[0]*3600+g[1]*60+g[2]+g[3]/1000,plug_s+g[4]*3600+g[5]*60+g[6]+g[7]/1000," ".join(ls[2:])))
cues=[]
for ln in group(pre): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
for s,e,txt in inf_cues: cues.append((s,e,txt,None))
for ln in group(post): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
cues.sort(key=lambda c:c[0])
def srt_t(t): ms=int(round(t*1000)); return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
def ass_t(t): cs=int(round(t*100)); return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
with open("out/ep49-captions-with-infomercial.srt","w") as f:
    for i,(s,e,txt,_) in enumerate(cues,1): f.write(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n{txt}\n\n")
with open(f"{W}/captions-size60.ass","w") as f:
    f.write("[Script Info]\nTitle: ep49 captions word-for-word size60\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,2,40,40,24,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for s,e,txt,toks in cues:
        if toks:
            for k in range(len(toks)):
                st=toks[k]["s"]; en=toks[k+1]["s"] if k+1<len(toks) else e
                if en<=st: en=st+0.04
                f.write(f"Dialogue: 0,{ass_t(st)},{ass_t(en)},Default,,0,0,0,,{' '.join(x['w'] for x in toks[:k+1])}\n")
        # infomercial captions already burned in its segment: no ASS cue (no double-burn)
# ---------- chapters + package ----------
CH=[("Cold Open",1),("The Clerk Who Bought a Store",4),("A City Indoors",6),("Horne's Against Kaufmann's",9),
("The Best Place to Shop After All",11),("The Ground Moves",15),("A Division of Somebody Else",16),
("One Owner, Two Rivals",18),("The Deal That Wasn't",20),("What Loyalty Is Worth",22),("Federated",24),
("The Name Comes Down",26),("The Verdict",28),("What Horne's Proved",29),("The Tree Still Lights",30)]
def fmt(t): t=int(round(t)); return f"{t//60}:{t%60:02d}" if t<3600 else f"{t//3600}:{t//60%60:02d}:{t%60:02d}"
chapters=sorted([(para_start[p-1],n) for n,p in CH]+[(plug_s,"Paid promotion")])
ch_str=[f"{fmt(t)} {n}" for t,n in chapters]
pkg=json.load(open("bundle/package-template.json"))
pkg["description"]=pkg.pop("description_template").replace("{CHAPTERS}","\n".join(ch_str))
pkg["chapters"]=ch_str; pkg["infomercial"]={"file":"cfb-infomercial-caption-fixed-2026-12-19.mp4","sha256":"305e9884b6a604321b54c5a5e8bcb9943b39fed75b1459afed573006d3fd1890","duration_s":INF_DUR,"splice_at_s":round(plug_s,3),"replaces":"spoken mid-video plug para21"}
pkg["end_screen"]={"required":True,"window":"final_20s","elements":[{"type":"playlist","playlist_id":"PLT41D7aO35xQ","playlist_name":"Dead Retailers"},{"type":"subscribe"}],"status":"specified_not_applied_studio_required"}
json.dump(pkg,open("out/ep49-upload-package-with-infomercial.json","w"),indent=1)
print("\n".join(ch_str),flush=True)
# ---------- assets ----------
assets=json.load(open("bundle/assets.json"))
def fetch(a):
    out=f"{W}/assets/a{assets.index(a):02d}.jpg"
    if os.path.exists(out): return out
    try:
        req=urllib.request.Request(a["url"],headers={"User-Agent":"cfb-ep49/1.0"})
        open(out,"wb").write(urllib.request.urlopen(req,timeout=60).read())
        run(["ffmpeg","-y","-loglevel","error","-i",out,"-vf","scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440","-frames:v","1","-update","1","-q:v","3",out+".prep.jpg"])
        os.replace(out+".prep.jpg",out); return out
    except Exception as e: print("asset fail",a["title"],e,flush=True); return None
with ThreadPoolExecutor(8) as ex: paths=list(ex.map(fetch,assets))
pool_assets=[(a,p) for a,p in zip(assets,paths) if p]
print(f"assets ok {len(pool_assets)}/{len(assets)}",flush=True)
assert len(pool_assets)>=25
# ---------- shotplan: sentence cues, keyword frame-fit ----------
sentences=[]
for i,p in enumerate(paras):
    if i==PLUG: continue
    pt=[t for t in tokens if t["para"]==i]
    cur=[]
    for t in pt:
        cur.append(t)
        if t["w"].endswith((".","?","!")) and cur[-1]["e"]-cur[0]["s"]>=2.6:
            sentences.append(cur); cur=[]
    if cur: sentences.append(cur)
# merge short, split long into <=5.5s chunks by words
shots=[]
for cur in sentences:
    while cur and cur[-1]["e"]-cur[0]["s"]>5.5:
        k=max(3,int(len(cur)*5.0/(cur[-1]["e"]-cur[0]["s"])))
        shots.append(cur[:k]); cur=cur[k:]
    if cur: shots.append(cur)
# fill gaps so shots tile [0,plug_s) and [plug_s+INF,final)
plan=[]; recent=[]
def pick(text):
    words=set(re.findall(r"[a-z']+",text.lower()))
    best=None; bestscore=-1
    for idx,(a,p) in enumerate(pool_assets):
        score=len(words & set(a["tags"].split()))*3 + len(words & set(re.findall(r"[a-z']+",a["title"].lower())))
        if idx in recent[-6:]: score-=4
        if score>bestscore: bestscore=score; best=idx
    recent.append(best); return best,bestscore
cursor=0.0
for cur in shots:
    s,e=cur[0]["s"],cur[-1]["e"]
    if s>cursor+0.01:  # gap shot with same asset as next
        idx,sc=pick(" ".join(x["w"] for x in cur)); plan.append((cursor,s,idx,sc,"gap"))
    idx,sc=pick(" ".join(x["w"] for x in cur)); plan.append((s,e,idx,sc," ".join(x["w"] for x in cur)[:80])); cursor=e
if cursor<final_dur-0.05:
    idx,sc=pick(paras[-1]); plan.append((cursor,final_dur,idx,sc,"tail"))
json.dump([{"s":round(s,2),"e":round(e,2),"asset":pool_assets[i][0]["title"],"score":sc,"cue":cue} for s,e,i,sc,cue in plan],open(f"{W}/shotplan.json","w"),indent=1)
print(f"shots {len(plan)} avg_dur {final_dur/len(plan):.2f}s",flush=True)
# ---------- render segments (episode only; infomercial inserted as segment) ----------
FPS=30
def render_seg(n):
    s,e,idx,sc,cue=plan[n]; out=f"{W}/seg/shot{n:04d}.mp4"; dur=e-s; frames=max(1,round(dur*FPS))
    if plug_s-0.01 < s < plug_s+INF_DUR-0.01: return None  # inside infomercial window (no shots there by construction)
    z="min(1.12,1+0.12*on/%d)"%frames if n%2==0 else "max(1.0,1.12-0.12*on/%d)"%frames
    vf=f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},setsar=1"
    run(["ffmpeg","-y","-loglevel","error","-threads","2","-i",pool_assets[idx][1],"-vf",vf,"-frames:v",str(frames),"-c:v","libx264","-crf","28","-preset","superfast","-pix_fmt","yuv420p",out])
    return out
pre_plan=[n for n,(s,e,i,sc,c) in enumerate(plan) if e<=plug_s+0.01]
post_plan=[n for n,(s,e,i,sc,c) in enumerate(plan) if s>=plug_s+INF_DUR-0.01]
print(f"pre shots {len(pre_plan)} post shots {len(post_plan)}",flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(render_seg,pre_plan+post_plan))
def concat(paths,out):
    lst=out+".txt"; open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in paths))
    run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-c","copy",out])
concat([f"{W}/seg/shot{n:04d}.mp4" for n in pre_plan],f"{W}/video-pre.mp4")
concat([f"{W}/seg/shot{n:04d}.mp4" for n in post_plan],f"{W}/video-post.mp4")
# infomercial normalized segment
run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4","-vf","scale=1920:1080,fps=30,setsar=1","-c:v","libx264","-crf","20","-preset","superfast","-pix_fmt","yuv420p","-an",f"{W}/video-inf.mp4"])
concat([f"{W}/video-pre.mp4",f"{W}/video-inf.mp4",f"{W}/video-post.mp4"],f"{W}/video-full.mp4")
# ---------- audio: narration paras + infomercial audio + quiet pad bed, loudnorm ----------
order=[i for i in range(len(paras))]
concat_audio=[]
for i in order:
    if i==PLUG: concat_audio.append("work/infomercial.mp4")
    else: concat_audio.append(para_files[i])
lst=f"{W}/audio-concat.txt"; open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in concat_audio))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-vn","-ar","48000","-ac","2",f"{W}/narration-full.wav"])
ndur=probe(f"{W}/narration-full.wav"); print(f"audio dur {ndur:.2f} vs final {final_dur:.2f}",flush=True)
# pad bed: soft chord, very low
run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",f"sine=frequency=130.81:duration={ndur}","-f","lavfi","-i",f"sine=frequency=196.00:duration={ndur}","-f","lavfi","-i",f"sine=frequency=261.63:duration={ndur}",
     "-filter_complex","[0][1][2]amix=inputs=3,volume=0.012,lowpass=f=600,afade=t=in:d=3,afade=t=out:st=%d:d=4[bed]"%max(0,int(ndur)-4),"-map","[bed]","-ar","48000","-ac","2",f"{W}/bed.wav"])
run(["ffmpeg","-y","-loglevel","error","-i",f"{W}/narration-full.wav","-i",f"{W}/bed.wav","-filter_complex","[0][1]amix=inputs=2:duration=first:normalize=0[mix]","-map","[mix]","-ar","48000","-ac","2",f"{W}/mix.wav"])
# loudnorm 2-pass
r=run(["ffmpeg","-i",f"{W}/mix.wav","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
meas=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
print("loudnorm meas",meas,flush=True)
ln=f"loudnorm=I=-14:TP=-1:LRA=9:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true,alimiter=limit=0.891"
# ---------- final mux 1080 with burned captions, then 4K ----------
run(["ffmpeg","-y","-loglevel","error","-i",f"{W}/video-full.mp4","-i",f"{W}/mix.wav","-vf",f"subtitles={W}/captions-size60.ass","-af",ln,"-c:v","libx264","-crf","23","-preset","medium","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-shortest",f"{W}/final-1080.mp4"])
run(["ffmpeg","-y","-loglevel","error","-i",f"{W}/final-1080.mp4","-vf","scale=3840:2160:flags=lanczos","-c:v","libx264","-crf","28","-preset","medium","-pix_fmt","yuv420p","-c:a","copy","out/final-ep49-4k.mp4"])
# ---------- QC ----------
fdur=probe("out/final-ep49-4k.mp4")
r=run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
fm=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","silencedetect=noise=-45dB:d=2.5","-f","null","-"],capture_output=True,text=True)
silences=re.findall(r"silence_start: ([\d.]+)",r.stderr)
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-vf","blackdetect=d=1.0:pix_th=0.05","-an","-f","null","-"],capture_output=True,text=True)
blacks=re.findall(r"black_start:([\d.]+)",r.stderr)
sha=hashlib.sha256(open("out/final-ep49-4k.mp4","rb").read()).hexdigest()
# contact sheet 24 frames
run(["ffmpeg","-y","-loglevel","error","-i","out/final-ep49-4k.mp4","-vf",f"fps=24/{fdur},scale=480:270,tile=6x4","-frames:v","1","-q:v","4","out/contact-sheet.jpg"])
qc={"duration_s":round(fdur,2),"expected_s":round(final_dur,2),"lufs":float(fm["input_i"]),"true_peak":float(fm["input_tp"]),
 "whisper_match":round(match,4),"whisper_faults":faults,"silences_gt2.5s":silences,"black_segments":blacks,
 "shots":len(plan),"assets_ok":len(pool_assets),"plug_at_s":round(plug_s,2),"chapters":ch_str,
 "caption_cues":len(cues),"sha256":sha,"bytes":os.path.getsize("out/final-ep49-4k.mp4"),"voice":"Algenib"}
qc["qc_pass"]=bool(abs(fdur-final_dur)<3 and -15<=qc["lufs"]<=-13 and qc["true_peak"]<=-1.0 and match>=0.97 and not blacks)
json.dump(qc,open("out/qc.json","w"),indent=1); print(json.dumps(qc,indent=1),flush=True)
open("out/final-4k.sha256","w").write(sha+"  final-ep49-4k.mp4\n")
print("BUILD DONE qc_pass=",qc["qc_pass"],flush=True)
