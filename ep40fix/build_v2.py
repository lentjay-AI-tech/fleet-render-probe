#!/usr/bin/env python3
# CFB Ep40 fix v2 seats: Walter Murch editing / Ken Burns footage / Agnes Varda captions / Saul Bass thumbnail
import subprocess, os, sys, json, re, math, random, difflib, hashlib
from concurrent.futures import ThreadPoolExecutor
import requests
B=os.getcwd(); random.seed(40)
def run(a,check=True):
    r=subprocess.run(a,capture_output=True,text=True)
    if check and r.returncode: print("FAIL",a[:8],r.stderr[-800:],flush=True); sys.exit(1)
    return r
def dur(p):
    return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",p]).stdout)["format"]["duration"])
START=0.5; TAIL=10.0
nar_dur=dur("ep40-narration.mp3"); TOTAL=START+nar_dur+TAIL
print("narration",nar_dur,"total",TOTAL,flush=True)
# ---------- Agnes Varda captions: exact script tokens, whisper-aligned ----------
script=open("narration.txt").read().strip()
paras=[p.strip().replace("\n"," ") for p in script.split("\n\n") if p.strip()]
words=[]  # display words with para idx
for pi,p in enumerate(paras):
    for w in p.split(): words.append((w,pi))
def norm(w): return re.sub(r"[^a-z0-9']","",w.lower())
script_norm=[norm(w) for w,_ in words]
print("display words",len(words),"tokens",sum(1 for x in script_norm if x),flush=True)
from faster_whisper import WhisperModel
m=WhisperModel("base",device="cpu",compute_type="int8")
segs,_=m.transcribe("ep40-narration.mp3",word_timestamps=True)
asr=[]
for s in segs:
    for w in (s.words or []): asr.append((norm(w.word),w.start,w.end))
asr=[a for a in asr if a[0]]
print("asr words",len(asr),flush=True)
sm=difflib.SequenceMatcher(a=[x for x in script_norm],b=[a[0] for a in asr],autojunk=False)
times=[None]*len(words)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=="equal":
        for k in range(i2-i1): times[i1+k]=(asr[j1+k][1],asr[j1+k][2])
# interpolate unmatched proportionally between anchors
anchors=[(i,t) for i,t in enumerate(times) if t]
assert len(anchors)>len(words)*0.7, len(anchors)
for i in range(len(words)):
    if times[i]: continue
    prev=max([a for a in anchors if a[0]<i],default=None); nxt=min([a for a in anchors if a[0]>i],default=None)
    if prev and nxt:
        f=(i-prev[0])/(nxt[0]-prev[0]); t=prev[1][1]+f*(nxt[1][0]-prev[1][1]); times[i]=(t,t+0.2)
    elif prev: times[i]=(prev[1][1]+0.2*(i-prev[0]),prev[1][1]+0.2*(i-prev[0]+1))
    else: times[i]=(max(0,nxt[1][0]-0.2*(nxt[0]-i)),nxt[1][0])
for i in range(1,len(times)):
    if times[i][0]<times[i-1][0]: times[i]=(times[i-1][0]+0.01,max(times[i][1],times[i-1][0]+0.05))
ratio=sm.ratio(); print("asr ratio",ratio,flush=True)
# lines max 7 words / 44 chars, break sentence
lines=[]; cur=[]
for i,(w,pi) in enumerate(words):
    cur.append(i)
    if len(cur)>=7 or len(" ".join(words[j][0] for j in cur))>44 or re.search(r"[.!?,;:]$",w) and len(cur)>=4 or re.search(r"[.!?]$",w):
        lines.append(cur); cur=[]
if cur: lines.append(cur)
def ts_srt(t):
    t=max(0,t); h=int(t//3600); mi=int((t%3600)//60); s=t%60
    return f"{h:02d}:{mi:02d}:{int(s):02d},{int((s-int(s))*1000):03d}"
def ts_ass(t):
    t=max(0,t); h=int(t//3600); mi=int((t%3600)//60); s=t%60
    return f"{h}:{mi:02d}:{int(s):02d}.{int((s-int(s))*100):02d}"
with open("ep40-captions-fixed.srt","w") as f:
    for n,ln in enumerate(lines,1):
        f.write(f"{n}\n{ts_srt(START+times[ln[0]][0])} --> {ts_srt(START+times[ln[-1]][1]+0.15)}\n"+" ".join(words[j][0] for j in ln)+"\n\n")
srt_tokens=len(re.findall(r"[a-z0-9']+",open("ep40-captions-fixed.srt").read().lower().split("\n\n")[0])) if False else None
# count only caption text lines
txt=[]
for block in open("ep40-captions-fixed.srt").read().strip().split("\n\n"):
    txt.append(" ".join(block.split("\n")[2:]))
srt_tokens=len(re.findall(r"[a-z0-9']+"," ".join(txt).lower()))
print("SRT tokens",srt_tokens,flush=True); assert srt_tokens==6325, srt_tokens
with open("ep40-captions-fixed.ass","w") as f:
    f.write("[Script Info]\nTitle: ep40 fixed captions FS60 populate-as-spoken\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2,1,2,40,40,36,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for ln in lines:
        end=START+times[ln[-1]][1]+0.15
        for k,j in enumerate(ln):
            st=START+times[j][0]; en=START+times[ln[k+1]][0] if k+1<len(ln) else end
            if en<=st: en=st+0.05
            f.write(f"Dialogue: 0,{ts_ass(st)},{ts_ass(en)},Default,,0,0,0,,"+" ".join(words[x][0] for x in ln[:k+1])+"\n")
# para start times for chapters
para_start=[]
for pi in range(len(paras)):
    idx=[i for i,(w,p) in enumerate(words) if p==pi][0]; para_start.append(START+times[idx][0])
# ---------- Ken Burns footage pool: real footage + real photos ----------
os.makedirs("footage",exist_ok=True); os.makedirs("pool",exist_ok=True)
ARCH=[("youtube-ViecxaGYs84","linens liquidation sale store closing going out business commercial"),
("sl.082108.mall.fortune_576x324_dl","shopping mall retail slowdown stores sales economy"),
("youtube-KWGMeli5rTU","retail bankruptcy store closing liquidation chain"),
("youtube-kCG1dBqx4O8","store closing last day retail liquidation shelves"),
("the-mall-by-killerb3756","shopping mall retail stores interior")]
SEARCH=[("foreclosure housing crisis news","foreclosure housing crisis mortgage homes"),
("christmas shopping mall retail","christmas shopping holiday mall sale"),
("Retail Archaeology store closing","retail store closing empty shelves liquidation"),
("Kmart store closing tour","store closing empty shelves liquidation retail"),
("Sears store closing liquidation","store closing liquidation empty retail"),
("Bed Bath Beyond store closing","bed bath rival store closing shelves"),
("empty store closing retail","empty store closed retail liquidation")]
hdr0={"User-Agent":"CFB-pipeline/1.0"}
def archive_download(ident,tags):
    try:
        meta=requests.get(f"https://archive.org/metadata/{ident}",headers=hdr0,timeout=30).json()
        cands=[]
        for f in meta.get("files",[]):
            name=f.get("name",""); size=int(f.get("size",0) or 0)
            if name.lower().endswith((".mp4",".m4v",".mov")) and 300000<size<220000000:
                cands.append((size,name))
        if not cands: print("archive no mp4",ident,flush=True); return None
        cands.sort(); size,name=cands[0]
        out=f"footage/{re.sub(r'[^A-Za-z0-9]+','-',ident)[:50]}.mp4"
        if not os.path.exists(out):
            with requests.get(f"https://archive.org/download/{ident}/{name}",headers=hdr0,timeout=300,stream=True) as resp:
                resp.raise_for_status()
                with open(out,"wb") as fh:
                    for chunk in resp.iter_content(1<<20): fh.write(chunk)
        print("archive ok",ident,os.path.getsize(out),flush=True)
        return (ident,out,tags,dur(out))
    except Exception as e:
        print("archive fail",ident,e,flush=True); return None
foot_files=[]
for ident,tags in ARCH:
    x=archive_download(ident,tags)
    if x: foot_files.append(x)
for q,tags in SEARCH:
    try:
        r=requests.get("https://archive.org/advancedsearch.php",params={"q":q+" AND mediatype:movies","fl[]":["identifier","title"],"rows":8,"output":"json"},headers=hdr0,timeout=30).json()
        got=0
        for doc in r["response"]["docs"]:
            if got>=1: break
            x=archive_download(doc["identifier"],tags)
            if x and x[3]>20: foot_files.append(x); got+=1
    except Exception as e: print("archive search fail",q,e,flush=True)
# Commons real video: 1950s suburbia
try:
    out="footage/IntheSub1957.webm"
    if not os.path.exists(out):
        with requests.get("https://upload.wikimedia.org/wikipedia/commons/transcoded/8/8f/IntheSub1957.webm/IntheSub1957.webm.480p.vp9.webm",headers=hdr0,timeout=300,stream=True) as resp:
            if resp.status_code==200:
                with open(out,"wb") as fh:
                    for chunk in resp.iter_content(1<<20): fh.write(chunk)
    if os.path.exists(out) and os.path.getsize(out)>300000:
        foot_files.append(("IntheSub1957",out,"suburban houses homes neighborhood subdivision history",dur(out)))
except Exception as e: print("commons vid fail",e,flush=True)
print("footage sources",[(v,round(d)) for v,_,_,d in foot_files],flush=True)
assert len(foot_files)>=4, foot_files
# windows 8s stride, skip head/tail, dark-check sampled later per segment
windows=[]
for vid,path,tags,d in foot_files:
    if vid in ('youtube-AJL2PAKPjp4','america10thepromisefulfilledandthepromisebrokenreel2','youtube-bKRloQtbV1w'): continue
    t=max(4.0,d*0.15)
    while t+8<d*0.85:
        windows.append({"kind":"foot","src":path,"vid":vid,"in":t,"tags":tags}); t+=9.0
random.shuffle(windows)
print("footage windows",len(windows),flush=True)
# images: tier1 + commons queries
IMG_TAGS={"towels-shelf":"towels shelf bedding store","bedding-display":"bedding sheets bed store","bedroom-made-bed":"bed bedroom sheets home","curtains-display":"curtains window home","wedding-registry":"wedding registry china gifts","coupon-mailer":"coupon discount sale mailer","shopping-mall":"shopping mall stores retail","suburban-houses":"suburban houses homes subdivision","house-construction":"house construction building homes","foreclosure-sign":"foreclosure sign house crisis","bank-building":"bank debt money finance","boardroom":"boardroom executives meeting buyout","courthouse":"courthouse bankruptcy court filing","christmas-shopping":"christmas shopping holiday sale","empty-store":"empty store closed shelves liquidation","dark-storefront":"closed storefront dark empty","liquidation-sale":"liquidation sale going out business discount","warehouse-shelves":"warehouse shelves inventory stock","cash-register":"cash register checkout sales","new-jersey-main-street":"new jersey street town clifton","wall-street":"wall street finance investors","strip-mall-aerial":"strip mall aerial stores parking","department-store-1970s":"department store history 1970s retail","rival-store":"rival store competition bed bath","store-aisle-thinning":"store aisle shelves thinning empty","help-wanted-sign":"jobs employees workers help wanted","empty-office":"empty office closed jobs"}
images=[]
for slug,tags in IMG_TAGS.items():
    p=f"tier1-commons/{slug}.jpg"
    if os.path.exists(p): images.append({"kind":"img","src":p,"tags":tags,"name":slug})
QUERIES=[("Linens 'n Things store closing","linens store closing liquidation"),("bath towels store shelf","towels shelf store"),("bedding store display","bedding sheets store display"),("curtains shop","curtains window shop"),("wedding china registry","wedding china registry"),("shopping mall interior","shopping mall retail stores"),("suburban houses aerial","suburban houses homes"),("house construction framing","house construction building"),("foreclosure sign house","foreclosure house crisis"),("bank building columns","bank finance debt"),("boardroom meeting table","boardroom executives meeting"),("courthouse building","courthouse bankruptcy court"),("christmas shopping mall","christmas shopping holiday"),("empty store shelves","empty store shelves closed"),("warehouse shelves boxes","warehouse inventory shelves"),("cash register checkout","cash register checkout sales"),("strip mall parking lot","strip mall stores parking"),("department store interior","department store retail history"),("going out of business sign","liquidation sale closing sign"),("New Jersey main street","new jersey town street")]
hdr={"User-Agent":"CFB-pipeline/1.0 (documentary research)"}
for q,tags in QUERIES:
    try:
        r=requests.get("https://commons.wikimedia.org/w/api.php",params={"action":"query","format":"json","generator":"search","gsrsearch":q+" filetype:bitmap","gsrnamespace":6,"gsrlimit":6,"prop":"imageinfo","iiprop":"url|size","iiurlwidth":1920},headers=hdr,timeout=30).json()
        n=0
        for p in r.get("query",{}).get("pages",{}).values():
            ii=p.get("imageinfo",[{}])[0]
            if ii.get("width",0)<1000: continue
            url=ii.get("thumburl") or ii.get("url"); name=re.sub(r"[^a-z0-9]+","-",p["title"].lower())[:60]
            dest=f"pool/{name}.jpg"
            if not os.path.exists(dest):
                d=requests.get(url,headers=hdr,timeout=60)
                if d.status_code==200 and len(d.content)>30000: open(dest,"wb").write(d.content)
            if os.path.exists(dest): images.append({"kind":"img","src":dest,"tags":tags,"name":name}); n+=1
            if n>=2: break
    except Exception as e: print("commons fail",q,e,flush=True)
for q,tags in QUERIES:
    try:
        r=requests.get("https://api.openverse.org/v1/images/",params={"q":q,"page_size":5,"size":"large","filter_dead":"false"},headers=hdr,timeout=30).json()
        n=0
        for res in r.get("results",[]):
            url=res.get("url"); 
            if not url or res.get("width",0)<1000: continue
            name="ov-"+re.sub(r"[^a-z0-9]+","-",res.get("title","img").lower())[:50]
            dest=f"pool/{name}.jpg"
            if not os.path.exists(dest):
                dd=requests.get(url,headers=hdr,timeout=60)
                if dd.status_code==200 and len(dd.content)>30000: open(dest,"wb").write(dd.content)
            if os.path.exists(dest): images.append({"kind":"img","src":dest,"tags":tags,"name":name}); n+=1
            if n>=3: break
    except Exception as e: print("openverse fail",q,e,flush=True)
print("images",len(images),flush=True)
# ---------- Walter Murch editing: cue shots <=7s, keyword fit, no cards ----------
CH_GROUPS=[(0,0),(1,2),(3,3),(4,4),(5,5),(6,7),(8,9),(10,10),(11,12),(13,13),(14,15),(16,16),(17,17),(18,19),(20,21),(22,23),(24,26),(27,28)]
CH_TITLES=["Born From Bankruptcy","Merchant Craft and Melville","The Superstore Rescue","Going Public","Inside the Category Killer","The Rival and the Coupon War","Standing Still Is Bait","The Buyout","New Owners, New Theory","A Derivative of Housing","One Pause in the Case File","The Unwind","Chapter 11 and the Liquidation","No Time Left","The Human Arithmetic and the Afterlife","Postscript, Creditors and Verdict","End CTA and Next Time","Closed for Business"]
# shots from lines grouped 4.5-7s
shots=[]; cur=[]; cur_start=0.0
for ln in lines:
    if not cur: cur_start=START+times[ln[0]][0]
    cur+=ln
    end=START+times[ln[-1]][1]
    if end-cur_start>=4.5 or re.search(r"[.!?]$",words[ln[-1]][0]) and end-cur_start>=3.5:
        shots.append((cur_start,end,cur)); cur=[]
if cur: shots.append((cur_start,START+times[cur[-1]][1],cur))
# normalize contiguous from 0 to TOTAL
norm_shots=[]
for i,(a,b,idx) in enumerate(shots):
    a2=0.0 if i==0 else norm_shots[-1][1]
    b2=shots[i+1][0] if i+1<len(shots) else START+nar_dur
    if b2-a2>7.5:  # split long
        mid=(a2+b2)/2; norm_shots.append((a2,mid,idx)); norm_shots.append((mid,b2,idx))
    else: norm_shots.append((a2,b2,idx))
norm_shots.append((START+nar_dur,TOTAL,[]))  # end screen over real empty-store visual
print("shots",len(norm_shots),flush=True)
STOP=set("the a an and or of to in was were it its that this with for on as at by from had has have been but not".split())
def score(cue,tags):
    cw=set(norm(w) for w in cue.split())-STOP; tw=set(tags.split())
    return len(cw&tw)
used_win=set(); recent_img=[]; assignments=[]; src_count={}
for si,(a,b,idx) in enumerate(norm_shots):
    cue=" ".join(words[j][0] for j in idx) if idx else "empty store closed subscribe next episode"
    bf=None; bf_sc=-1; bi=None; bi_sc=-1
    for wi,w in enumerate(windows):
        if wi in used_win or src_count.get(w['vid'],0)>=(8 if 'Kmart' in w['vid'] else 25): continue
        sc=score(cue,w["tags"])*3+(2 if "linens" in w["tags"] else 0)
        if sc>bf_sc: bf_sc=sc; bf=(wi,w)
    for im in images:
        if im["name"] in recent_img[-20:] or recent_img.count(im["name"])>=8: continue
        sc=score(cue,im["tags"])*3
        if sc>bi_sc: bi_sc=sc; bi=im
    if si<3:
        cand=[(wi,w) for wi,w in enumerate(windows) if w['vid']=='youtube-ViecxaGYs84' and wi not in used_win]
        if cand: bf=cand[0]; bf_sc=99
    if bf and bf_sc>=3 and bf_sc>=bi_sc-3:
        used_win.add(bf[0]); src_count[bf[1]['vid']]=src_count.get(bf[1]['vid'],0)+1; assignments.append(bf[1]); recent_img.append("")
    elif bi:
        assignments.append(bi); recent_img.append(bi.get('name',''))
    else:
        assignments.append(images[si%len(images)]); recent_img.append("")
foot_dur=sum(b-a for (a,b,_),x in zip(norm_shots,assignments) if x["kind"]=="foot")
print("footage duration share",round(foot_dur/TOTAL,3),flush=True)
json.dump([{"start":a,"end":b,"cue":" ".join(words[j][0] for j in idx)[:160],"visual":x.get("vid") or x.get("name"),"kind":x["kind"]} for (a,b,idx),x in zip(norm_shots,assignments)],open("shot-assignments.json","w"),indent=1)
# chapter overlay map: shot containing para start of each group
overlays={}
for ci,(pa,pb) in enumerate(CH_GROUPS):
    t=para_start[pa]
    for si,(a,b,_) in enumerate(norm_shots):
        if a<=t<b: overlays[si]=CH_TITLES[ci]; break
os.makedirs("segments",exist_ok=True)
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def esc(t): return t.replace(":","\\:").replace("'","\\u2019").replace(",","\\,")
def seg(si):
    a,b,idx=norm_shots[si]; x=assignments[si]; d=b-a; out=f"segments/shot{si:03d}.mp4"
    texts=[]
    if si==0 or a<6.0:
        texts.append(f"drawtext=fontfile={FONT}:text='(EMPTY BY NEW YEAR)':fontsize=64:fontcolor=white:borderw=3:bordercolor=black:box=1:boxcolor=red@0.92:boxborderw=18:x=48:y=48")
    if si in overlays and si!=0:
        texts.append(f"drawtext=fontfile={FONT}:text='{esc(overlays[si].upper())}':fontsize=44:fontcolor=white:borderw=2:bordercolor=black:box=1:boxcolor=black@0.62:boxborderw=14:x=48:y=48")
    if si==len(norm_shots)-1:
        texts.append(f"drawtext=fontfile={FONT}:text='SUBSCRIBE - NEW CASE FILES WED + SAT 8PM ET':fontsize=52:fontcolor=white:borderw=3:bordercolor=black:box=1:boxcolor=red@0.92:boxborderw=16:x=(w-text_w)/2:y=h-220")
        texts.append(f"drawtext=fontfile={FONT}:text='NEXT - AMES':fontsize=64:fontcolor=white:borderw=3:bordercolor=black:box=1:boxcolor=black@0.65:boxborderw=16:x=(w-text_w)/2:y=90")
    vf_extra=(","+",".join(texts)) if texts else ""
    if x["kind"]=="foot":
        vf=f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1,eq=brightness=0.06:saturation=1.08{vf_extra}"
        args=["ffmpeg","-y","-loglevel","error","-threads","2","-ss",str(x["in"]),"-i",x["src"],"-t",str(d),"-vf",vf,"-an","-c:v","libx264","-crf","21","-preset","veryfast","-pix_fmt","yuv420p","-video_track_timescale","30000",out]
    else:
        frames=max(1,round(d*30)); direction=si%4
        z=f"min(1.14,1+0.14*on/{frames})" if direction%2==0 else f"max(1.0,1.14-0.14*on/{frames})"
        vf=f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps=30,setsar=1,eq=saturation=1.06{vf_extra}"
        args=["ffmpeg","-y","-loglevel","error","-threads","2","-i",x["src"],"-vf",f"scale=2133:1200:force_original_aspect_ratio=increase,crop=2133:1200,{vf}","-frames:v",str(frames),"-an","-c:v","libx264","-crf","21","-preset","veryfast","-pix_fmt","yuv420p","-video_track_timescale","30000",out]
    r=subprocess.run(args,capture_output=True,text=True)
    if r.returncode: return (si,r.stderr[-500:])
    return (si,None)
with ThreadPoolExecutor(max_workers=4) as ex: res=list(ex.map(seg,range(len(norm_shots))))
bad=[r for r in res if r[1]]; print("segments bad",bad[:5],flush=True); assert not bad
open("concat.txt","w").write("".join(f"file '{B}/segments/shot{i:03d}.mp4'\n" for i in range(len(norm_shots))))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i","concat.txt","-c","copy","track.mp4"])
print("track",dur("track.mp4"),flush=True)
# audio: narration + low music bed, loudnorm -14
music=sorted([f"music/{f}" for f in os.listdir("music")])
open("music.txt","w").write("".join(f"file '{B}/{m}'\n" for m in music*4))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i","music.txt","-t",str(TOTAL),"-af","volume=0.055,afade=t=out:st="+str(TOTAL-4)+":d=4","-c:a","aac","-b:a","128k","bed.m4a"])
run(["ffmpeg","-y","-loglevel","error","-i","track.mp4","-i","ep40-narration.mp3","-i","bed.m4a","-filter_complex",
 f"[0:v]subtitles={B}/ep40-captions-fixed.ass[vout];[1:a]aresample=48000,adelay={int(START*1000)}:all=1,apad=whole_dur={TOTAL:.3f}[narr];[2:a]aresample=48000,apad=whole_dur={TOTAL:.3f}[bed];[narr][bed]amix=inputs=2:duration=first:dropout_transition=0[aout]",
 "-map","[vout]","-map","[aout]","-c:v","libx264","-crf","24","-preset","superfast","-maxrate","5000k","-bufsize","10000k","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t",f"{TOTAL:.3f}","mix.mp4"])
def loud(p):
    r=subprocess.run(["ffmpeg","-i",p,"-af","loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
    return json.loads(re.search(r"\{\s*\"input_i\".*?\}",r.stderr,re.S).group(0))
cur="mix.mp4"
for it in range(3):
    L=loud(cur); print("loud",it,L,flush=True); gain=-14.0-float(L["input_i"])
    if abs(gain)<0.15 and float(L["input_tp"])<=-1.0: break
    out=f"fixed{it}.mp4"
    run(["ffmpeg","-y","-loglevel","error","-i",cur,"-map","0:v","-map","0:a","-c:v","copy","-af",f"volume={gain:.2f}dB,alimiter=limit=0.708:attack=5:release=50:level=false,aresample=48000","-c:a","aac","-b:a","192k","-ar","48000","-ac","2","-movflags","+faststart",out]); cur=out
os.rename(cur,"EP40-FIXED-V2.mp4")
# ---------- Saul Bass thumbnail: bottom-LEFT, headline != title ----------
from PIL import Image, ImageDraw, ImageFont, ImageFilter
bg="pool/linens-durham.jpg"
try:
    resp=requests.get("https://commons.wikimedia.org/wiki/Special:FilePath/2008-11-22%20Linens%20%27n%20Things%20store%20closing%20in%20Durham.jpg?width=1920",headers={"User-Agent":"CFB-pipeline/1.0"},timeout=60)
    if resp.status_code==200 and len(resp.content)>30000: open(bg,"wb").write(resp.content)
    else: bg="tier1-commons/dark-storefront.jpg"
except Exception: bg="tier1-commons/dark-storefront.jpg"
im=Image.open(bg).convert("RGB"); im=im.resize((1920,int(1920*im.height/im.width)))
if im.height<1080: im=im.resize((int(1080*im.width/im.height),1080))
im=im.crop(((im.width-1920)//2,(im.height-1080)//2,(im.width-1920)//2+1920,(im.height-1080)//2+1080))
# owner right side from bundle thumbnail (GTA composition, owner right)
own=Image.open("thumbnail.jpg").convert("RGB"); ow,oh=own.size
crop=own.crop((int(ow*0.55),int(oh*0.08),ow,int(oh*0.92))).resize((820,980))
mask=Image.new("L",crop.size,0); md=ImageDraw.Draw(mask); md.rounded_rectangle([0,0,crop.width,crop.height],60,fill=255); mask=mask.filter(ImageFilter.GaussianBlur(6))
im.paste(crop,(1080,70),mask)
d=ImageDraw.Draw(im)
def text_box(x,y,text,size,fill,box):
    f=ImageFont.truetype(FONT,size); bb=d.textbbox((0,0),text,font=f); w,h=bb[2]-bb[0],bb[3]-bb[1]
    d.rectangle([x,y,x+w+36,y+h+30],fill=box); d.text((x+18-bb[0],y+15-bb[1]),text,font=f,fill=fill); return y+h+30
y=text_box(40,40,"(EMPTY BY NEW YEAR)",92,"white",(200,0,0))
y=text_box(40,y+18,"BRUTAL DEBT",92,"yellow",(0,0,0))
# bottom-LEFT law: left-aligned bar, never centered, clear of timestamp (bottom-right)
f=ImageFont.truetype(FONT,54); label="CLOSED FOR BUSINESS: DEAD RETAILERS"; bb=d.textbbox((0,0),label,font=f)
d.rectangle([0,1080-104,bb[2]+56,1080],fill=(200,0,0)); d.text((28,1080-88),label,font=f,fill="white")
im.save("thumbnail-fixed.jpg",quality=92)
print("thumb bg",bg,"bottom-left x=0",flush=True)
# ---------- packaging: description law + own SEO chapters ----------
pkg=json.load(open("upload-package.json"))
title="Linens 'n Things: The Buyout That Emptied 600 Stores"
chap=[]
SEO=["Linens 'n Things Liquidation: 600 Stores Empty by New Year","Born From Bankruptcy: Eugene Kalkin and Clifton, New Jersey","Merchant Craft, Melville and the Superstore Rescue","Going Public: Linens 'n Things Stock and Growth","Inside the Category Killer: How the Superstore Worked","Bed Bath & Beyond Rivalry and the Coupon War","Standing Still Is Bait: Sales Stall Before the Buyout","Apollo Buyout: $1.3 Billion of Borrowed Money","New Owners, New Theory: Private Equity Takes Control","A Derivative of Housing: Debt Priced for a Boom","Collapse Watch: Free Scorecard and Case Files","The Unwind: Interest Bills and Falling Sales","Chapter 11 Bankruptcy and Liquidation in 2008","No Time Left: Final Christmas and Store Closings","17,000 Jobs: The Human Arithmetic of Liquidation","Postscript: Creditors, Verdict and What the File Proves","Next Case File: Ames Department Stores","Closed for Business: Subscribe for New Case Files"]
for ci,(pa,pb) in enumerate(CH_GROUPS):
    t=int(para_start[pa]); chap.append(f"{t//60}:{t%60:02d} {SEO[ci]}")
credits=", ".join(sorted(set(x["vid"] for x in assignments if x["kind"]=="foot")))
desc=("Closed for Business tells the full case file on dead retailers, bankrupt chains and the debt deals that killed them - subscribe for new case files Wednesdays and Saturdays at 8 PM ET.\n\n"
+pkg["description"].split("\n\n",1)[1].split("CHAPTERS")[0]
+"CHAPTERS\n"+"\n".join(chap)
+f"\n\nFootage credits (fair use, clipped to narration cues, our script and audio): youtube.com/watch?v= plus {credits}. Photographs via Wikimedia Commons / Openverse (CC BY / CC BY-SA / CC0 / public domain).\n"
+"\nNEXT EPISODE: Ames - the small-town discount king that survived one bankruptcy, learned nothing, and bought itself to death.\n"
+"\nNewark AI Audits - Is AI recommending your competitors instead of you? Get found by AI search: https://justjay472026.github.io/newark-ai-audits/ - call 740-258-4752")
pkg.update({"title":title,"description":desc,"thumbnail_file":"thumbnail-fixed.jpg","captions_file":"ep40-captions-fixed.srt","privacy":"private"})
pkg.pop("publishAt",None)
pkg["tags"]=pkg["tags"]+["linens n things documentary","apollo management buyout","private equity bankruptcy","retail liquidation 2008","bed bath and beyond history"]
json.dump(pkg,open("upload-package-fixed.json","w"),indent=1)
# ---------- verify ----------
F="EP40-FIXED-V2.mp4"; h=hashlib.sha256(open(F,"rb").read()).hexdigest()
r=subprocess.run(["ffmpeg","-i",F,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"],capture_output=True,text=True)
black=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",r.stderr)
r2=subprocess.run(["ffmpeg","-i",F,"-af","silencedetect=noise=-45dB:d=0.8","-f","null","-"],capture_output=True,text=True)
sil=re.findall(r"silence_(start|end): ([\d.]+)",r2.stderr)
os.makedirs("frames",exist_ok=True)
for t in [1,3,10,30,60,300,700,1100,1500,1900,2200,TOTAL-5]:
    subprocess.run(["ffmpeg","-y","-loglevel","error","-ss",str(t),"-i",F,"-frames:v","1","-q:v","3",f"frames/f{int(t)}.jpg"])
# contact sheet every 120s
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",F,"-vf","fps=1/120,scale=320:180,tile=5x4","-frames:v","1","-q:v","3","frames/contact.jpg"])
out={"sha256":h,"duration":dur(F),"loudnorm":loud(F),"black_segments":black,"silence_events":sil,"srt_tokens":srt_tokens,"script_tokens":6325,"asr_ratio":ratio,"footage_share":round(foot_dur/TOTAL,3),"shots":len(norm_shots),"footage_sources":[v for v,_,_,_ in foot_files],"title":title}
json.dump(out,open("verify-fixed.json","w"),indent=1); print(json.dumps(out,indent=1),flush=True)
