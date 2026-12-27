#!/usr/bin/env python3
"""THE ALEXA WIRE next-20261227-0100 v3 render ONLY (Robert Rodriguez).
VISUAL-CURE-v3 140/140 FIT>90 retimed to timing-v3 (572.359s); audio mix-v3-aac
STREAM COPY. 3840x2160, FULL-FRAME asset every segment, host small PiP (caller
nameplate+waveform PiP, host smaller), ticker top 5 colors, captions 120@3840
(=60@1080) 1-line bottom populate-as-spoken text_v3, fair-use 19 clips muted
bottom-16% crop (source-caption removal) + credit, docs/console = REAL page
captures with keyword-matched official line highlighted (HOLD if no match),
data graphic 12/140 filled first frame, no static panel/empty boxes."""
import json, os, subprocess, math, hashlib, shutil, random, re
from collections import defaultdict
from PIL import Image, ImageDraw, ImageFont

B = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(B, "work"); os.makedirs(W, exist_ok=True); os.makedirs(os.path.join(B,"frames"), exist_ok=True)
def run(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode: print(r.stdout[-1500:]); print(r.stderr[-2500:]); raise SystemExit(r.returncode)
    return r

cure = json.load(open(os.path.join(B,"VISUAL-CURE-v3.json")))
tim = json.load(open(os.path.join(B,"timing-v3.json")))
segline = {int(k):v for k,v in json.load(open(os.path.join(B,"segline.json"))).items()}
lines = tim["timing"]; TOTAL = tim["total_secs"]
assert len(cure["segments"])==140 and all(s["fit"]>90 for s in cure["segments"])
by_line = {l["i"]:l for l in lines}
groups = defaultdict(list)
for s in cure["segments"]:
    if segline[s["segment"]] is not None: groups[segline[s["segment"]]].append(s)
segs=[]
for s in cure["segments"]:
    li = segline[s["segment"]]
    if li is None: st=0.0
    else:
        ln=by_line[li]; g=groups[li]
        if len(g)==1: st=ln["start"]
        else:
            old0,old1=g[0]["start_s"],g[-1]["end_s"]
            st=ln["start"]+((s["start_s"]-old0)/max(old1-old0,0.01))*ln["dur"]
    segs.append({**s,"v3_start":round(st,3),"line":li})
segs.sort(key=lambda s:s["segment"])
for k,s in enumerate(segs):
    s["v3_end"]=segs[k+1]["v3_start"] if k+1<len(segs) else TOTAL
    assert s["v3_end"]>s["v3_start"], s["segment"]
json.dump(segs, open(os.path.join(B,"segments-v3.json"),"w"), indent=1)
print("segments",len(segs),"span",segs[0]["v3_start"],segs[-1]["v3_end"])

# ---- captions ASS (text_v3, populate-as-spoken) + ticker 5 colors ----
def ts(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 3840","PlayResY: 2160","WrapStyle: 2","",
"[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: Cap,DejaVu Sans,120,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,240,240,100,1",
"Style: Ticker,DejaVu Sans,76,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,8,0,0,44,1",
"","[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
cap_events=cap_words=0
for x in lines:
    words=x["text_v3"].replace("—"," ").split(); cap_words+=len(words)
    chunks,cur=[],[]
    for wd in words:
        if len(" ".join(cur+[wd]))>36 and cur: chunks.append(cur); cur=[wd]
        else: cur.append(wd)
    if cur: chunks.append(cur)
    done=0
    for ch in chunks:
        for k in range(1,len(ch)+1):
            s=x["start"]+x["dur"]*(done+k-1)/len(words); e=x["start"]+x["dur"]*(done+k)/len(words)
            ass.append(f"Dialogue: 0,{ts(s)},{ts(max(e,s+0.05))},Cap,,0,0,0,,{' '.join(ch[:k])}"); cap_events+=1
        done+=len(ch)
tickers=["THE ALEXA WIRE  •  BREAKING AI NEWS","ONE PROMPT, LIVE APP?  •  CLAIM vs FINE PRINT",
 "DOCS SAY: PERSONAL PRO / ULTRA","CALLERS: MARCUS THE BUILDER  •  DANA THE SKEPTIC",
 "THE ALEXA WIRE  •  EVERY HOUR ON THE HOUR"]
COLORS=["&H003C3CFF&","&H003CC8FF&","&H0064DC50&","&H00FFC83C&","&H00DC50C8&"]
tt=ti=0
while tt<TOTAL:
    ass.append(f"Dialogue: 1,{ts(tt)},{ts(min(tt+6,TOTAL))},Ticker,,0,0,0,,{{\\c{COLORS[ti%5]}}}● LIVE   {tickers[ti%5]}")
    tt+=6; ti+=1
open(os.path.join(B,"captions-v3.ass"),"w").write("\n".join(ass))
print("caption events",cap_events,"words",cap_words,"ticker",ti,"colors 5")

# ---- docs captures + exact-line (topic) matching ----
SLUG={"https://antigravity.google/docs/apps":"apps",
 "https://antigravity.google/docs/remote-agents":"remote-agents",
 "https://one.google.com/about/google-ai-plans/":"plans",
 "https://firebase.google.com/docs/firestore":"firestore",
 "https://firebase.google.com/docs/auth":"auth"}
docs={}
for slug in SLUG.values():
    meta=json.load(open(os.path.join(B,"docs",slug+".json")))
    img=Image.open(os.path.join(B,"docs",slug+".png")).convert("RGB")
    docs[slug]=(meta,img); print("docs",slug,img.size,"blocks",len(meta["blocks"]))
TOPICS=[
 (r"pro|ultra|personal|qualif|eligib|free|plus|work|school|paywall|all users|headline|costume|trailer|account",
  ["personal","Pro","Ultra","eligible","plan","account"]),
 (r"ten|10|cap|starter|no card|plenty",
  ["10","ten","Starter","no-cost","apps"]),
 (r"region|scale|zero|instance|node|python|\bgo\b|bank|limit",
  ["region","scale","zero","instance","Node","Python","Go","limit"]),
 (r"firestore|rules|data|sign-in|locks|customer|names|money amounts",
  ["Firestore","rules","security","data","sign-in","authentication"]),
 (r"remote|local|machine|setup is local",
  ["Remote Agents","remote","cloud","agent"]),
 (r"booking|invoice|feedback|trip|examples|portal|builder|planner",
  ["app","build","deploy","example","tool"]),
 (r"deploy|cloud run|live|url|https|link|ship|hosting|server|pipeline|chat|prompt|app",
  ["deploy","Cloud Run","live","app","URL","cloud.run","host"]),
]
def topic_terms(seg):
    sp=seg["spoken"].lower()
    for pat,terms in TOPICS:
        if re.search(pat,sp): return terms
    sec=by_line[seg["line"]]["section"] if seg["line"] is not None else 0
    return [["deploy","app"],["deploy","app"],["Cloud Run","deploy"],["limit","region"],
            ["app","deploy"],["Pro","Ultra","personal"],["Pro","Ultra"],["deploy","app"]][sec]
def match_block(seg, slug):
    meta,_=docs[slug]; terms=topic_terms(seg)
    best=None
    for b in meta["blocks"]:
        t=b["text"]; score=sum(3 if term.lower() in t.lower() else 0 for term in terms)
        # prefer concise lines containing terms, penalize nav-like short fragments
        if score and len(t)>=25: score+=1
        if best is None or score>best[0]: best=(score,b)
    return best, terms
match_report=[]; hold=[]
for s in segs:
    a=s["asset"]
    if a["type"] in ("docs_console_recording","host_pip_over_docs_recording"):
        slug=SLUG[a["asset"]]; (score,blk),terms=match_block(s,slug)
        s["_slug"]=slug; s["_block"]=blk; s["_score"]=score
        match_report.append({"segment":s["segment"],"url":a["asset"],"terms":terms,
                             "score":score,"matched_line":blk["text"][:220]})
        if score<=0: hold.append(s["segment"])
print("docs matched",len(match_report)-len(hold),"/",len(match_report),"HOLD",hold)
json.dump({"matched":len(match_report)-len(hold),"total":len(match_report),"hold":hold,
           "report":match_report}, open(os.path.join(B,"docs-match-v3.json"),"w"), indent=1)
assert not hold, f"HOLD segments no exact docs line: {hold}"

# ---- frames ----
FD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"; FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(sz,bold=True): return ImageFont.truetype(FD if bold else FR,sz)
def cover(img,w,h,ox=0.5,oy=0.5):
    img=img.convert("RGB"); sc=max(w/img.width,h/img.height)
    img=img.resize((int(img.width*sc)+1,int(img.height*sc)+1))
    x=int((img.width-w)*ox); y=int((img.height-h)*oy); return img.crop((x,y,x+w,y+h))
AS=os.path.join(B,"assets")
host=Image.open(os.path.join(AS,"host-alexa.jpg"))
docs_cover=Image.open(os.path.join(AS,"docs-cover.webp")); news_cover=Image.open(os.path.join(AS,"news-cover.webp"))
NAMES={"ALEXA":"ALEXA — HOST","MARCUS":"MARCUS — CALLER 1 · THE BUILDER",
       "DANA":"DANA — CALLER 2 · THE SKEPTIC","INTRO":"ALEXA — HOST"}
def fit_font(dr,text,maxw,start=44):
    sz=start
    while sz>14 and dr.textlength(text,font=font(sz))>maxw: sz-=2
    return font(sz)
def docs_frame(seg,variant,nvar):
    meta,img=docs[seg["_slug"]]; blk=seg["_block"]
    # scroll-recording crop: 1920x1080 window moving toward/around matched line
    target_y=max(0,min(blk["y"]-420,img.height-1080)) if img.height>1080 else 0
    start_y=max(0,target_y-260)
    y=int(start_y+(target_y-start_y)*(variant+1)/nvar) if img.height>1080 else 0
    if img.width!=1920:
        sc=1920/img.width; img2=img.resize((1920,int(img.height*sc))); 
        bx,by,bw,bh=blk["x"]*sc,blk["y"]*sc,blk["w"]*sc,blk["h"]*sc
        y=int(y*sc); y=max(0,min(y,img2.height-1080)) if img2.height>1080 else 0
    else:
        img2=img; bx,by,bw,bh=blk["x"],blk["y"],blk["w"],blk["h"]
    frame=Image.new("RGB",(1920,1080),(245,247,250))
    crop=img2.crop((0,y,1920,min(y+1080,img2.height)))
    frame.paste(crop,(0,0))
    dr=ImageDraw.Draw(frame,"RGBA")
    hy=by-y
    if 84<hy<1000:
        dr.rounded_rectangle([max(8,bx-10),hy-8,min(1912,bx+bw+10),hy+bh+8],10,
                             fill=(255,220,60,70),outline=(255,170,0),width=6)
        cx,cy=min(1860,bx+bw+26),hy+bh//2  # cursor
        dr.polygon([(cx,cy),(cx+34,cy+44),(cx+14,cy+46),(cx+22,cy+70),(cx+8,cy+76),(cx,cy+52)],
                   fill=(20,20,30),outline=(255,255,255))
    return frame
GTILES={
 "claim":("THE CLAIM",[("ONE CHAT","1",(30,160,220)),("LIVE APP","✓",(30,180,90)),("REAL URL","↗",(240,180,30)),
   ("ANYBODY OPENS IT","●",(170,80,220)),("DOCS CHECK","?",(200,50,50)),("PRO ONLY?","!",(240,180,30))]),
 "scorecard":("VERDICT — CLAIM vs TESTED",[("ONE PROMPT SHIPS","✓",(30,180,90)),("LIVE URL","✓",(30,180,90)),
   ("ALL USERS?","✗",(200,50,50)),("PERSONAL PRO/ULTRA","✓",(240,180,30)),("10 APPS · NO CARD","10",(30,160,220)),
   ("READ THE RULES","!",(170,80,220))]),
 "cta":("STAY ON THE WIRE",[("LIKE","★",(240,180,30)),("SUBSCRIBE","▶",(200,50,50)),("SHARE","↗",(30,160,220)),
   ("LINKS BELOW","↓",(30,180,90)),("NEXT HOUR","◎",(170,80,220)),("THE ALEXA WIRE","●",(240,180,30))]),
}
def graphic_frame(seg,variant,nvar):
    key="claim" if seg["segment"]<100 else ("scorecard" if seg["segment"]<130 else "cta")
    title,tiles=GTILES[key]
    img=Image.new("RGB",(1920,1080),(10,16,38)); dr=ImageDraw.Draw(img,"RGBA")
    for i in range(0,1920,64): dr.line([(i,1080),(i+540,0)],fill=(0,110,150,44),width=26)
    dr.text((960,190),title,font=fit_font(dr,title,1700,84),fill=(255,210,60),anchor="mm")
    tw,th=440,300
    for i,(label,icon,col) in enumerate(tiles):  # ALL filled at first frame
        cx=430+(i%3)*(tw+24); cy=300+(i//3)*(th+30)
        hl=(i==variant%len(tiles))
        dr.rounded_rectangle([cx,cy,cx+tw,cy+th],26,fill=(34,48,92) if hl else (22,32,64),
                             outline=(255,210,60) if hl else col,width=8 if hl else 5)
        dr.ellipse([cx+tw//2-62,cy+34,cx+tw//2+62,cy+158],fill=col)
        dr.text((cx+tw//2,cy+96),icon,font=font(62),fill=(10,10,20),anchor="mm")
        dr.text((cx+tw//2,cy+228),label,font=fit_font(dr,label,tw-36,44),fill=(255,255,255),anchor="mm")
    return img
def overlay_pip(img,seg,variant):
    dr=ImageDraw.Draw(img,"RGBA"); sp=seg["speaker"]
    if sp in ("MARCUS","DANA"):
        # caller nameplate+waveform PiP bottom-left, host PiP smaller above
        img.paste(cover(host,220,220,oy=0.2),(28,392)); dr=ImageDraw.Draw(img,"RGBA")
        dr.rectangle([28,392,248,612],outline=(255,210,60),width=5)
        dr.rounded_rectangle([28,640,628,950],20,fill=(8,10,22,238),outline=(60,220,140),width=5)
        dr.ellipse([56,676,176,796],fill=(200,40,60),outline=(255,255,255),width=5)
        dr.text((116,736),sp[0],font=font(72),fill=(255,255,255),anchor="mm")
        r=random.Random(seg["segment"]*10+variant)
        for i in range(22):
            h=r.randint(26,150); x=210+i*18
            dr.rounded_rectangle([x,736-h//2,x+10,736+h//2],5,fill=(60,220,140))
        nm=NAMES[sp]; dr.text((328,892),nm,font=fit_font(dr,nm,560,40),fill=(255,255,255),anchor="mm")
    else:
        img.paste(cover(host,340,340,oy=0.2),(28,560)); dr=ImageDraw.Draw(img,"RGBA")
        dr.rectangle([28,560,368,900],outline=(255,210,60),width=6)
        dr.rectangle([28,848,368,900],fill=(0,0,0,230))
        dr.text((198,874),NAMES.get(sp,"ALEXA — HOST"),font=fit_font(dr,NAMES.get(sp,"ALEXA — HOST"),320,34),
                fill=(255,255,255),anchor="mm")
    credit=seg["asset"].get("credit","")[:110]
    dr.rectangle([760,902,1905,950],fill=(0,0,0,205))
    dr.text((1892,926),credit,font=fit_font(dr,credit,1120,27),fill=(220,230,255),anchor="rm")
    dr.rectangle([0,0,1920,84],fill=(5,5,12,255))  # ticker bar
    return img
def make_frame(seg,variant,nvar,force_docs=False):
    a=seg["asset"]; typ=a["type"]
    if force_docs or typ in ("docs_console_recording","host_pip_over_docs_recording"):
        if "_slug" not in seg:  # fair-use sub-beat after clip: apps page, topic line
            seg2={**seg,"_slug":"apps"}; (sc,blk),_=match_block(seg,"apps"); seg2["_block"]=blk
            img=docs_frame(seg2,variant,nvar)
        else: img=docs_frame(seg,variant,nvar)
    elif typ in ("docs_still_pan","news_still_pan"):
        src=(docs_cover if typ=="docs_still_pan" else news_cover).convert("RGB")
        img=cover(src,1920,1080).point(lambda p:int(p*0.35))  # dim backdrop, no text crop
        fg=src.copy(); fg.thumbnail((1760,920))
        img.paste(fg,((1920-fg.width)//2+variant*8,(1080-fg.height)//2))
    elif typ=="data_graphic":
        img=graphic_frame(seg,variant,nvar)
    elif typ=="fair_use_clip":
        img=Image.new("RGB",(1920,1080),(10,12,24))  # clip overlaid full-frame in ffmpeg
    else: raise SystemExit("unknown type "+typ)
    return overlay_pip(img,seg,variant)

# ---- subclips 1080p30 exact frames; fair-use clip then docs sub-beat ----
clip_list=[]; total_frames=0; fair_shown=0.0
for seg in segs:
    f0=round(seg["v3_start"]*30); f1=round(seg["v3_end"]*30)
    nfr=max(f1-f0,2); d=nfr/30; nvar=max(1,math.ceil(d/2.6))
    bounds=[round(i*nfr/nvar) for i in range(nvar+1)]
    a=seg["asset"]; clip_s=float(a.get("clip_s",0)) if a["type"]=="fair_use_clip" else 0
    for v in range(nvar):
        nf=bounds[v+1]-bounds[v]
        if nf<=0: continue
        sub=nf/30; t0=bounds[v]/30
        cp=os.path.join(W,f"c{seg['segment']:03d}_{v}.mp4")
        use_clip = a["type"]=="fair_use_clip" and t0 < clip_s
        if use_clip:
            shown=min(sub,clip_s-t0); fair_shown+=shown
            fp=os.path.join(W,f"f{seg['segment']:03d}_{v}.png")
            # transparent-ish overlay frame: PiP/credit/ticker only via colorkey-safe approach:
            # build frame with magenta bg, key it out over clip
            fr=make_frame(seg,v,nvar); fr.paste(Image.new("RGB",(1920,1080),(255,0,255)),(0,0))
            fr=overlay_pip(fr,seg,v); fr.save(fp)
            clip=os.path.join(AS,"clips",f"clip{seg['segment']:03d}.mp4")
            assert os.path.exists(clip),clip
            run("ffmpeg","-y","-v","error","-ss",str(t0),"-i",clip,"-loop","1","-t",str(sub),"-i",fp,
                "-filter_complex",
                "[0:v]crop=iw:ih*0.84:0:0,scale=1920:1080:force_original_aspect_ratio=increase,"
                "crop=1920:1080,setsar=1,fps=30[bg];[1:v]colorkey=0xFF00FF:0.35:0.08,setsar=1[ov];"
                "[bg][ov]overlay=0:0,format=yuv420p[v]",
                "-map","[v]","-r","30","-frames:v",str(nf),
                "-c:v","libx264","-preset","superfast","-crf","17","-an",cp)
        else:
            fp=os.path.join(W,f"f{seg['segment']:03d}_{v}.jpg")
            make_frame(seg,v,nvar,force_docs=(a["type"]=="fair_use_clip")).save(fp,quality=90)
            run("ffmpeg","-y","-v","error","-loop","1","-t",str(sub+0.1),"-i",fp,"-vf",
                f"scale=1944:1094,crop=1920:1080:x='12+12*sin(t/{max(sub,0.5):.2f}*3.14159)':y=7,format=yuv420p",
                "-r","30","-frames:v",str(nf),"-c:v","libx264","-preset","superfast","-crf","17","-an",cp)
        clip_list.append(cp); total_frames+=nf
    if seg["segment"] in (0,2,5,17,30,51,80,97,111,119,135,139):
        src=os.path.join(W,f"f{seg['segment']:03d}_0.jpg")
        if os.path.exists(src): shutil.copy(src,os.path.join(B,"frames",f"seg{seg['segment']:03d}.jpg"))
    if seg["segment"]%20==0: print("seg",seg["segment"],"subclips",len(clip_list),flush=True)
print("subclips",len(clip_list),"frames",total_frames,"dur",total_frames/30,"fair_shown_s",round(fair_shown,2))
with open(os.path.join(W,"vconcat.txt"),"w") as f:
    for c in clip_list: f.write(f"file '{c}'\n")
run("ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",os.path.join(W,"vconcat.txt"),
    "-c","copy",os.path.join(W,"video1080.mp4"))

# ---- final 4K + ASS burn + AAC stream copy ----
final=os.path.join(B,"final-v3-3840x2160.mp4")
run("ffmpeg","-y","-v","error","-i",os.path.join(W,"video1080.mp4"),"-i",os.path.join(B,"mix-v3-aac.m4a"),
    "-filter_complex",f"[0:v]scale=3840:2160:flags=lanczos,ass={os.path.join(B,'captions-v3.ass')},format=yuv420p[v]",
    "-map","[v]","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","20","-r","30",
    "-c:a","copy","-movflags","+faststart",final)
def streamhash(path):
    r=run("ffmpeg","-v","error","-i",path,"-map","0:a","-c","copy","-f","streamhash","-hash","sha256","-")
    return r.stdout.strip()
probe=json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",final).stdout)
sha=hashlib.sha256(open(final,"rb").read()).hexdigest()
qc={"sha256":sha,"bytes":os.path.getsize(final),"duration_s":float(probe["format"]["duration"]),
 "streams":[{k:s.get(k) for k in ("codec_type","codec_name","width","height","r_frame_rate","sample_rate","channels","nb_frames")} for s in probe["streams"]],
 "segments":140,"subclips":len(clip_list),"frames":total_frames,
 "caption_events":cap_events,"caption_words":cap_words,"ticker_events":ti,"ticker_colors":5,
 "audio":"stream-copy mix-v3-aac.m4a (supplied -14.2 LUFS TP -1.7; no re-encode/gain)",
 "audio_streamhash_final":streamhash(final),"audio_streamhash_source":streamhash(os.path.join(B,"mix-v3-aac.m4a")),
 "fair_use_clips":19,"fair_use_shown_s":round(fair_shown,2),
 "docs_matched":f"{len(match_report)-len(hold)}/{len(match_report)}","docs_hold":hold,
 "data_graphic":"12/140","chapters_v3":"0:00/0:31/0:59/1:55/2:54/5:10/7:36/9:02"}
json.dump(qc,open(os.path.join(B,"render-qc-v3.json"),"w"),indent=1)
print(json.dumps(qc,indent=1))
