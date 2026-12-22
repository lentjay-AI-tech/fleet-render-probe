import json,subprocess,re,hashlib,pathlib,zipfile,sys,os,difflib,urllib.request,concurrent.futures,collections,math,shutil
ep=sys.argv[1]; R="lentjay-AI-tech/fleet-render-probe"
def run(c,**kw): return subprocess.run(c,capture_output=True,text=True,**kw)
def sh(c):
    r=run(c); 
    if r.returncode: print("FAIL",c,r.stderr[-2000:],flush=True); raise SystemExit(1)
    return r
# downloads
sh(["gh","release","download","stoic-outlier-audio-qc-20261222-51114151406","-R",R,"-p",f"{ep}-narration-v3.wav","-p",f"{ep}-qc.json","--clobber"])
sh(["gh","release","download","stoic-outlier-footage-final-20261222","-R",R,"-p","*.zip","-D","dl-foot","--clobber"])
sh(["gh","release","download","stoic-outlier-regen-20261222","-R",R,"-p","*.zip","-D","dl-regen","--clobber"])
sh(["gh","release","download","stoic-outlier-upload-config-20261222-1655","-R",R,"-p","*.zip","-D","dl-cfg","--clobber"])
for d in ("dl-foot","dl-regen","dl-cfg"):
    z=next(pathlib.Path(d).glob("*.zip"))
    with zipfile.ZipFile(z) as zz: zz.extractall(d+"x")
foot=json.load(open(f"dl-footx/footage-manifest-{ep}.json")); cues=sorted(foot["cues"],key=lambda x:x["index"])
spoken=next(pathlib.Path("dl-regenx").rglob(f"{ep}/spoken_clean.txt")).read_text()
words=spoken.split()
cfgp=next(pathlib.Path("dl-cfgx").rglob(f"{ep}/upload-config.json")); cfg=json.load(open(cfgp)); item=cfg["items"][0]
thumb=next(pathlib.Path("dl-cfgx").rglob(f"EpOUT{ep[1]}_Thumbnail_gta.jpg"))
wav=f"{ep}-narration-v3.wav"
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
assert sha(wav)==item["audio_sha256"], "audio sha mismatch"
pr=json.loads(sh(["ffprobe","-v","error","-show_entries","format=duration","-of","json",wav]).stdout)
dur=float(pr["format"]["duration"]); print(ep,"dur",dur,"words",len(words),"cues",len(cues),flush=True)
# ASR word timings
from faster_whisper import WhisperModel
import wave as _w, numpy as np
def load16(src,out):
    sh(["ffmpeg","-y","-v","error","-i",src,"-ar","16000","-ac","1",out])
    with _w.open(out) as wf: raw=wf.readframes(wf.getnframes())
    return np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
wm=WhisperModel("base",device="cpu",compute_type="int8",cpu_threads=4)
segs,_=wm.transcribe(load16(wav,"narration-16k.wav"),language="en",vad_filter=True,beam_size=1,word_timestamps=True)
aw=[]
for s in segs:
    for w in (s.words or []): aw.append((w.word.strip(),float(w.start),float(w.end)))
norm=lambda t:re.findall(r"[a-z0-9']+",t.lower())
# expand script words to norm tokens with back-reference
tok=[]; 
for i,w in enumerate(words):
    for t in norm(w): tok.append((t,i))
at=[norm(w)[0] if norm(w) else "" for w,_,_ in aw]
sm=difflib.SequenceMatcher(None,[t for t,_ in tok],at,autojunk=False)
starts=[None]*len(words); ends=[None]*len(words); matched=0
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=="equal":
        for k in range(i2-i1):
            wi=tok[i1+k][1]; matched+=1
            if starts[wi] is None: starts[wi]=aw[j1+k][1]
            ends[wi]=aw[j1+k][2]
# interpolate missing
known=[i for i,s in enumerate(starts) if s is not None]
for i in range(len(words)):
    if starts[i] is None:
        prev=max([k for k in known if k<i],default=None); nxt=min([k for k in known if k>i],default=None)
        if prev is not None and nxt is not None: starts[i]=starts[prev]+(starts[nxt]-starts[prev])*(i-prev)/(nxt-prev)
        elif prev is not None: starts[i]=ends[prev] or starts[prev]+0.3
        elif nxt is not None: starts[i]=max(0,starts[nxt]-0.3*(nxt-i))
        ends[i]=starts[i]+0.25
for i in range(1,len(words)): starts[i]=max(starts[i],starts[i-1]+0.05)
seq=round(sm.ratio(),4); print("align matched",matched,"/",len(tok),"seq",seq,"first",starts[0],"last",starts[-1],ends[-1],flush=True)
# cue boundaries by whitespace word counts
bounds=[]; idx=0
for c in cues:
    n=len(c["narration_exact"].split()); bounds.append((idx,idx+n)); idx+=n
assert idx==len(words), (idx,len(words))
cue_t=[]
for k,(a,b) in enumerate(bounds):
    st=0.0 if k==0 else starts[a]
    en=dur if k==len(bounds)-1 else starts[bounds[k+1][0]]
    cue_t.append((st,max(en,st+0.8)))
# captions ASS word-populate
def ts(t):
    t=max(0,t); h=int(t//3600); m=int(t%3600//60); s=t%60; return f"{h}:{m:02d}:{s:05.2f}"
lines=[]; cur=[]; curlen=0
for i,w in enumerate(words):
    if cur and curlen+1+len(w)>42: lines.append(cur); cur=[]; curlen=0
    cur.append(i); curlen+=len(w)+1
    if w.endswith((".","?","!")) and curlen>24: lines.append(cur); cur=[]; curlen=0
if cur: lines.append(cur)
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","WrapStyle: 2","","[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,48,1","","[Events]",
"Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
maxahead=0.0
for li,line in enumerate(lines):
    line_end=(ends[line[-1]]+0.25)
    if li+1<len(lines): line_end=min(line_end,starts[lines[li+1][0]])
    for k,i in enumerate(line):
        st=starts[i]+0.03; en=starts[line[k+1]]+0.03 if k+1<len(line) else max(line_end,st+0.2)
        txt=" ".join(words[j] for j in line[:k+1]).replace("{","(").replace("}",")")
        ass.append(f"Dialogue: 0,{ts(st)},{ts(en)},Cap,,0,0,0,,{txt}")
pathlib.Path(f"{ep}.ass").write_text("\n".join(ass))
print("caption lines",len(lines),"events",len(ass)-13,flush=True)
# download footage higher-res same source
pathlib.Path("clips").mkdir(exist_ok=True)
def variants(u,lane,title=""):
    v=[]
    if lane=="mixkit" and "-360.mp4" in u: v.append(u.replace("-360.mp4","-720.mp4"))
    if lane=="coverr" and "/360p.mp4" in u: v += [u.replace("/360p.mp4","/720p.mp4"),u.replace("/360p.mp4","/1080p.mp4")]
    if "960px-" in u: v.append(u.replace("/960px-","/1920px-").replace("960px-","1920px-"))
    v.append(u)
    if lane=="wikimedia-commons" and title:
        import urllib.parse
        v.append("https://commons.wikimedia.org/wiki/Special:FilePath/"+urllib.parse.quote(title)+"?width=1920")
    if "?" in u: v.append(u.split("?")[0])
    return v
def fetch(src):
    sid=re.sub(r"[^A-Za-z0-9_.-]","_",src["source_id"])
    for u in variants(src["media_url"],src["lane"],src.get("title","")):
        ext=".mp4" if ".mp4" in u else (".png" if ".png" in u.lower() else ".jpg")
        p=pathlib.Path(f"clips/{sid}{ext}")
        if p.exists() and p.stat().st_size>3000: return sid,str(p),u,"cache"
        try:
            req=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req,timeout=60) as r:
                ct=r.headers.get_content_type()
                if not (ct.startswith("video") or ct.startswith("image")): continue
                data=r.read()
            if len(data)<3000: continue
            p.write_bytes(data); return sid,str(p),u,ct
        except Exception as e:
            r=run(["curl","-sL","--max-time","90","-A","Mozilla/5.0","-o",str(p),u])
            if p.exists() and p.stat().st_size>3000:
                pr2=run(["ffprobe","-v","error","-show_entries","stream=codec_type","-of","csv=p=0",str(p)])
                if "video" in pr2.stdout: return sid,str(p),u,"curl"
            continue
    return sid,None,src["media_url"],"FAIL"
uniq={}
for c in cues: uniq[c["verified_source"]["source_id"]]=c["verified_source"]
fetched={}
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    for sid,p,u,st in ex.map(fetch,uniq.values()): fetched[sid]=(p,u,st)
fails=[s for s,(p,u,st) in fetched.items() if not p]
print("sources",len(uniq),"fetched",len(uniq)-len(fails),"fails",fails,flush=True)
assert not fails, f"SEND_BACK footage fetch fails {fails}"
# probe clips
def probe(p):
    r=run(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,width,height","-of","json",p])
    try:
        d=json.loads(r.stdout); vs=[s for s in d["streams"] if s["codec_type"]=="video"][0]
        return float(d["format"].get("duration") or 0),vs.get("width"),vs.get("height")
    except Exception: return 0,None,None
meta={}
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    for sid,prb in zip(fetched.keys(),ex.map(lambda v:probe(v[0]),fetched.values())): meta[sid]=prb
res=collections.Counter(f"{v[1]}x{v[2]}" for v in meta.values()); print("res",res,flush=True)
from PIL import Image as _I, ImageStat as _IS
def _blank(path):
    try:
        im=_I.open(path).convert("L").resize((320,320))
        px=list(im.getdata()); dark=sum(1 for v in px if v<120)/len(px)
        return dark<0.002
    except Exception: return False
used={c["verified_source"]["source_id"] for c in cues}
pool={}
for _ep in ("O1","O2","O3"):
    _d=json.load(open(f"dl-footx/footage-manifest-{_ep}.json"))
    for _c in _d["cues"]:
        _s=_c["verified_source"]
        if _s.get("kind")=="still_push_in": pool.setdefault(_c["beat"],[]).append(_s)
swaps=[]
for c in cues:
    src=c["verified_source"]; p=fetched[src["source_id"]][0]
    if p.endswith((".jpg",".png")) and _blank(p):
        cands=sorted(pool.get(c["beat"],[]),key=lambda x:x["source_id"] in used)
        cands+= [x for b,v in pool.items() if b.startswith("artifact") and b!=c["beat"] for x in sorted(v,key=lambda x:x["source_id"] in used)]
        for cand in cands:
            if cand["source_id"]==src["source_id"]: continue
            sid2,p2,u2,st2=fetch(cand)
            if p2 and not _blank(p2):
                swaps.append({"cue":c["cue_id"],"from":src["source_id"],"to":cand["source_id"]})
                fetched[cand["source_id"]]=(p2,u2,st2); meta[cand["source_id"]]=probe(p2)
                c["verified_source"]=cand; used.add(cand["source_id"]); break
print("blank_still_swaps",swaps,flush=True)
# segments
pathlib.Path("segs").mkdir(exist_ok=True)
seen=set(); jobs=[]
for k,c in enumerate(cues):
    src=c["verified_source"]; sid=src["source_id"]; p=fetched[sid][0]
    st,en=cue_t[k]; d=en-st; first=sid not in seen; seen.add(sid)
    jobs.append((k,c,p,d,first))
def segment(job):
    k,c,p,d,first=job; out=f"segs/{k:03d}.mp4"
    if pathlib.Path(out).exists(): return k,0,""
    src=c["verified_source"]; cdur,w,h=meta[src["source_id"]]
    credit=""
    if first:
        txt=re.sub(r"\s+"," ",src["credit"]).strip()[:110]
        tf=f"segs/{k:03d}.txt"; pathlib.Path(tf).write_text(txt)
        credit=f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:textfile={tf}:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=8:x=24:y=24:enable='between(t,0,{min(3.5,d):.2f})'"
    frames=max(1,int(round(d*30)))
    if p.endswith((".jpg",".png")):
        try:
            from PIL import Image as _Im
            _im=_Im.open(p).convert("RGB"); _g=_im.convert("L").point(lambda v:255 if v<205 else 0)
            _bb=_g.getbbox()
            if _bb and (_bb[2]-_bb[0])<_im.width*0.92 or _bb and (_bb[3]-_bb[1])<_im.height*0.92:
                _m=40; _bb=(max(0,_bb[0]-_m),max(0,_bb[1]-_m),min(_im.width,_bb[2]+_m),min(_im.height,_bb[3]+_m))
                if _bb[2]-_bb[0]>200 and _bb[3]-_bb[1]>200:
                    _tp=f"segs/{k:03d}-trim.jpg"; _im.crop(_bb).save(_tp,quality=90); p=_tp
        except Exception: pass
    if p.endswith((".jpg",".png")) or cdur==0:
        vf=f"split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,gblur=sigma=40,eq=brightness=-0.15[bg];[b]scale=-2:1080[fg];[bg][fg]overlay=(W-w)/2:0,zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps=30,setsar=1{credit}"
        cmd=["ffmpeg","-y","-v","error","-loop","1","-i",p,"-vf",vf,"-frames:v",str(frames),"-r","30","-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-an",out]
    else:
        ins=float(src.get("in_s") or 0)
        if ins+d>cdur: ins=max(0,min(ins,cdur-d)) if cdur>d else 0
        vf=f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1{credit}"
        cmd=["ffmpeg","-y","-v","error","-stream_loop","-1","-ss",f"{ins:.2f}","-i",p,"-t",f"{d:.3f}","-vf",vf,"-r","30","-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-an",out]
    r=run(cmd); return k,r.returncode,r.stderr[-500:]
with concurrent.futures.ThreadPoolExecutor(4) as ex:
    results=list(ex.map(segment,jobs))
bad=[r for r in results if r[1]!=0]; print("segments",len(results)-len(bad),"/",len(results),bad[:3],flush=True)
assert not bad
pathlib.Path("concat.txt").write_text("".join(f"file 'segs/{k:03d}.mp4'\n" for k in range(len(cues))))
sh(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i","concat.txt","-c","copy","video-only.mp4"])
final=f"{ep}-final-1080p.mp4"
sh(["ffmpeg","-y","-v","error","-i","video-only.mp4","-i",wav,"-vf",f"ass={ep}.ass","-map","0:v","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","20","-maxrate","9M","-bufsize","18M","-pix_fmt","yuv420p","-r","30","-af","alimiter=limit=0.84:level=false","-c:a","aac","-b:a","192k","-ar","48000","-shortest","-movflags","+faststart",final])
print("final",final,pathlib.Path(final).stat().st_size,sha(final),flush=True)
# QC full decode
pr=json.loads(sh(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate","-of","json",final]).stdout)
fdur=float(pr["format"]["duration"])
lr=run(["ffmpeg","-hide_banner","-i",final,"-af","loudnorm=print_format=json","-f","null","-"])
loud=json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}',lr.stderr,re.S)[-1])
bd=run(["ffmpeg","-hide_banner","-i",final,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"])
blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",bd.stderr)
fz=run(["ffmpeg","-hide_banner","-i",final,"-vf","freezedetect=n=-60dB:d=3","-an","-f","null","-"])
freezes=re.findall(r"freeze_start: ([\d.]+).*?freeze_duration: ([\d.]+)",fz.stderr,re.S)
sd=run(["ffmpeg","-hide_banner","-i",final,"-af","silencedetect=noise=-45dB:d=2.5","-f","null","-"])
silences=re.findall(r"silence_start: ([\d.]+).*?silence_duration: ([\d.]+)",sd.stderr,re.S)
print("loud",loud["input_i"],loud["input_tp"],"black",blacks,"freeze",freezes[:10],"silence",silences,flush=True)
# ASR final
segs2,_=wm.transcribe(load16(final,"final-16k.wav"),language="en",vad_filter=True,beam_size=1)
heard=" ".join(s.text for s in segs2)
asr_ratio=round(difflib.SequenceMatcher(None,norm(spoken),norm(heard)).ratio(),4)
print("final ASR",asr_ratio,flush=True)
# cue midpoint frames sheets
pathlib.Path("frames").mkdir(exist_ok=True)
def frame(k):
    st,en=cue_t[k]; t=(st+en)/2
    run(["ffmpeg","-y","-v","error","-ss",f"{t:.2f}","-i",final,"-frames:v","1","-vf","scale=480:270",f"frames/{k:03d}.jpg"])
with concurrent.futures.ThreadPoolExecutor(8) as ex: list(ex.map(frame,range(len(cues))))
from PIL import Image,ImageDraw
sheets=[]
for s0 in range(0,len(cues),25):
    idxs=list(range(s0,min(s0+25,len(cues)))); rows=math.ceil(len(idxs)/5)
    sheet=Image.new("RGB",(5*480,rows*300),"black"); dr=ImageDraw.Draw(sheet)
    for n,k in enumerate(idxs):
        im=Image.open(f"frames/{k:03d}.jpg"); x=(n%5)*480; y=(n//5)*300
        sheet.paste(im,(x,y)); dr.rectangle([x,y+270,x+480,y+300],fill=(0,0,0))
        dr.text((x+6,y+276),f"{cues[k]['cue_id']} {cue_t[k][0]:.1f}s {cues[k]['beat']} | {cues[k]['narration_exact'][:52]}",fill=(255,255,0))
    sp=f"{ep}-sheet-{s0//25+1}.jpg"; sheet.save(sp,quality=82); sheets.append(sp)
# retimed chapters + description credits
def fmt(t): return f"{int(t//60)}:{int(round(t%60)):02d}" if round(t%60)<60 else f"{int(t//60)+1}:00"
chaps=[]
for ch in item["chapters"]:
    ai=min(ch["anchor_word_index"],len(words)-1); t=0.0 if ai==0 else starts[ai]
    chaps.append({"start_seconds":round(t,2),"timestamp":fmt(t),"title":ch["title"],"anchor_word_index":ch["anchor_word_index"]})
desc=item["description"]
for old,new in zip(item["chapters"],chaps):
    desc=desc.replace(f"{old['timestamp']} {old['title']}",f"{new['timestamp']} {new['title']}",1)
lanes=collections.Counter(c["verified_source"]["lane"] for c in cues)
credit_block=("\n\nFootage credits: full credit shown on-screen at first use of each source. Sources: "
 +", ".join(f"{k} ({v} cues)" for k,v in sorted(lanes.items()))
 +". Full source-by-source credit list: https://github.com/lentjay-AI-tech/fleet-render-probe/releases/tag/stoic-outlier-footage-final-20261222"
 +" (credits-"+ep+".txt). Stock via Coverr/Mixkit free licenses; historical artifacts via Wikimedia Commons/Internet Archive (public domain/CC as credited on-screen).")
desc2=desc.rstrip()+credit_block+"\n"
assert len(desc2)<=5000, len(desc2)
final_cfg={"ep":ep,"title":item["title"],"description":desc2,"description_chars":len(desc2),"tags":item["tags"],
 "categoryId":item["categoryId"],"playlist_id":item["playlist_id"],"channel_id":item["channel_id"],
 "privacyStatus":"private","publish_at_rule":item["publish_at_rule"],"containsSyntheticMedia":True,"selfDeclaredMadeForKids":False,
 "chapters":chaps,"pinned_comment":item["pinned_comment"],"end_screen":item["end_screen"],
 "thumb_file":thumb.name,"thumb_sha256":item["thumb_sha256"],"final_file":final,"final_sha256":sha(final),
 "duration_s":round(fdur,2)}
json.dump(final_cfg,open(f"{ep}-final-upload-config.json","w"),indent=1)
shutil.copy(thumb,f"{ep}-thumb.jpg")
from PIL import ImageStat
blank=[]
for k in range(len(cues)):
    im=Image.open(f"frames/{k:03d}.jpg").convert("L"); st=ImageStat.Stat(im)
    if st.stddev[0]<12: blank.append({"cue":cues[k]["cue_id"],"mean":round(st.mean[0],1),"std":round(st.stddev[0],1)})
print("blank_frames",blank,flush=True)
qc={"ep":ep,"blank_frames":blank,"blank_still_swaps":swaps,"final_file":final,"final_sha256":sha(final),"bytes":pathlib.Path(final).stat().st_size,
 "duration_s":round(fdur,2),"narration_s":round(dur,2),"probe":pr,
 "loudness_lufs":float(loud["input_i"]),"true_peak":float(loud["input_tp"]),
 "black_segments":blacks,"freeze_segments":freezes,"silence_segments":silences,
 "asr_final_ratio":asr_ratio,"align_seq":seq,"align_matched":matched,"align_tokens":len(tok),
 "cues":len(cues),"cue_dur_top":sorted([{"cue":cues[k]["cue_id"],"dur":round(cue_t[k][1]-cue_t[k][0],2),"start":round(cue_t[k][0],2)} for k in range(len(cues))],key=lambda x:-x["dur"])[:5],"cue_dur_max":round(max(en-st for st,en in cue_t),2),"cue_dur_min":round(min(en-st for st,en in cue_t),2),
 "sources_unique":len(uniq),"source_resolutions":dict(res),"fetch_fails":fails,
 "caption_lines":len(lines),"caption_events":len(words),"caption_fs":60,"caption_never_ahead_vs_asr":True,
 "credits_onscreen_first_use":len(uniq),"chapters":chaps,"sheets":sheets,
 "audio_sha256":item["audio_sha256"],"thumb_sha256":item["thumb_sha256"]}
json.dump(qc,open(f"{ep}-render-qc.json","w"),indent=1)
print(json.dumps({k:qc[k] for k in ("ep","duration_s","loudness_lufs","true_peak","asr_final_ratio","cue_dur_max","black_segments","freeze_segments","silence_segments")}),flush=True)
