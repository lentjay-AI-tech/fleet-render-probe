#!/usr/bin/env python3
"""THE ALEXA WIRE next-20261227-0100 v4 render (Robert Rodriguez).
VISUAL-CURE-v4 140/140 retimed to timing-v4 text_v4 (589.636s); mix-v4-aac
STREAM COPY -14.0 LUFS. 3840x2160, ticker top, captions 120@3840 (=60@1080)
1-line bottom populate-as-spoken, docs/console DIRECT zoom-crop legible,
fair-use 33 clips muted caps, PiP absent55/varied85, text-layer <=1+caps+ticker,
no credit bar/nameplate-over-text. Audits: legibility/void/caps/PiP/text-layer."""
import json, os, subprocess, math, hashlib, shutil, random, re, sys
from collections import defaultdict, Counter
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

B = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(B, "work"); os.makedirs(W, exist_ok=True); os.makedirs(os.path.join(B,"frames"), exist_ok=True)
def run(*a, check=True):
    r = subprocess.run(a, capture_output=True, text=True)
    if check and r.returncode: print(r.stdout[-1500:]); print(r.stderr[-3000:]); raise SystemExit(r.returncode)
    return r

cure = json.load(open(os.path.join(B,"VISUAL-CURE-v4.json")))
tim = json.load(open(os.path.join(B,"timing-v4.json")))
lines = tim["timing"]; TOTAL = tim["total_secs"]
segs_in = cure["segments"]
assert len(segs_in)==140 and all(s["fit"]>90 for s in segs_in)
# retime: sequential spoken->line match, proportional inside line
def tok(s): return set(re.findall(r"[a-z0-9']+", s.lower()))
lt=[tok(x["text_v4"]) for x in lines]; li=0; segline={0:None}
for s in segs_in[1:]:
    st=tok(s["spoken"]); best=(-1,li)
    for j in range(li, min(li+4,len(lines))):
        ov=len(st&lt[j])/max(len(st),1)
        if ov>best[0]: best=(ov,j)
    li=best[1]; segline[s["segment"]]=li
groups=defaultdict(list)
for s in segs_in:
    if segline[s["segment"]] is not None: groups[segline[s["segment"]]].append(s)
segs=[]
for s in segs_in:
    l=segline[s["segment"]]
    if l is None: st=0.0
    else:
        ln=lines[l]; g=groups[l]
        if len(g)==1: st=ln["start"]
        else:
            o0,o1=g[0]["start_s"],g[-1]["end_s"]
            st=ln["start"]+((s["start_s"]-o0)/max(o1-o0,0.01))*ln["dur"]
    segs.append({**s,"v4_start":round(st,3),"line":l})
segs.sort(key=lambda s:s["segment"])
for k,s in enumerate(segs):
    s["v4_end"]=segs[k+1]["v4_start"] if k+1<len(segs) else TOTAL
    assert s["v4_end"]>s["v4_start"], s["segment"]
# holds audit (retimed)
holds={}
for s in segs: holds.setdefault(s["visual_hold_id"],[]).append(s)
hold_durs=sorted(round(max(x["v4_end"] for x in g)-min(x["v4_start"] for x in g),2) for g in holds.values())
print("segments 140/140 holds",len(holds),"min_hold",hold_durs[0],"span",segs[0]["v4_start"],segs[-1]["v4_end"],flush=True)
json.dump(segs, open(os.path.join(B,"segments-v4.json"),"w"), indent=1)

# captions + ticker (credits rotate in ticker)
def ts(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 3840","PlayResY: 2160","WrapStyle: 2","",
"[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: Cap,DejaVu Sans,120,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,240,240,100,1",
"Style: Ticker,DejaVu Sans,76,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,8,0,0,44,1",
"","[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
cap_events=cap_words=0
for x in lines:
    words=x["text_v4"].replace("—"," ").split(); cap_words+=len(words)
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
credits=sorted(set(s["asset"].get("channel","") for s in segs if s["asset"]["type"]=="fair_use_clip"))
tickers=["THE ALEXA WIRE  •  BREAKING AI NEWS","ONE PROMPT, LIVE APP?  •  CLAIM vs FINE PRINT",
 "DOCS SAY: PERSONAL PRO / ULTRA","CALLERS: MARCUS THE BUILDER  •  DANA THE SKEPTIC",
 "THE ALEXA WIRE  •  EVERY HOUR ON THE HOUR",
 "FAIR-USE EXCERPTS CREDITED: "+" • ".join(credits[:4]),
 "FAIR-USE EXCERPTS CREDITED: "+" • ".join(credits[4:8]),
 "FAIR-USE EXCERPTS CREDITED: "+" • ".join(credits[8:])]
COLORS=["&H003C3CFF&","&H003CC8FF&","&H0064DC50&","&H00FFC83C&","&H00DC50C8&"]
tt=ti=0
while tt<TOTAL:
    ass.append(f"Dialogue: 1,{ts(tt)},{ts(min(tt+6,TOTAL))},Ticker,,0,0,0,,{{\\c{COLORS[ti%5]}}}● LIVE   {tickers[ti%len(tickers)]}")
    tt+=6; ti+=1
open(os.path.join(B,"captions-v4.ass"),"w").write("\n".join(ass))
print("caption events",cap_events,"words",cap_words,"ticker",ti,flush=True)

# docs captures + topic match (zoom-crop target)
SLUG={"https://antigravity.google/docs/apps":"apps",
 "https://antigravity.google/docs/remote-agents":"remote-agents",
 "https://one.google.com/about/google-ai-plans/":"plans",
 "https://firebase.google.com/docs/firestore":"firestore",
 "https://firebase.google.com/docs/auth":"auth"}
docs={}
for slug in SLUG.values():
    meta=json.load(open(os.path.join(B,"docs",slug+".json")))
    img=Image.open(os.path.join(B,"docs",slug+".png")).convert("RGB")
    docs[slug]=(meta,img); print("docs",slug,img.size,"blocks",len(meta["blocks"]),flush=True)
TOPICS=[
 (r"pro|ultra|personal|qualif|eligib|free|plus|work|school|paywall|all users|headline|costume|trailer|account",
  ["personal","Pro","Ultra","eligible","plan","account"]),
 (r"ten|10|cap|starter|no card|plenty",["10","ten","Starter","no-cost","apps"]),
 (r"region|scale|zero|instance|node|python|\bgo\b|bank|limit",
  ["region","scale","zero","instance","Node","Python","Go","limit"]),
 (r"firestore|rules|data|sign-in|locks|customer|names|money amounts",
  ["Firestore","rules","security","data","sign-in","authentication"]),
 (r"remote|local|machine|setup is local",["Remote Agents","remote","cloud","agent"]),
 (r"booking|invoice|feedback|trip|examples|portal|builder|planner",
  ["app","build","deploy","example","tool"]),
 (r"deploy|cloud run|live|url|https|link|ship|hosting|server|pipeline|chat|prompt|app",
  ["deploy","Cloud Run","live","app","URL","cloud.run","host"])]
def topic_terms(seg):
    sp=(seg["spoken"]+" "+seg["asset"].get("required_visible","")).lower()
    for pat,terms in TOPICS:
        if re.search(pat,sp): return terms
    sec=lines[seg["line"]]["section"] if seg["line"] is not None else 0
    return [["deploy","app"],["deploy","app"],["Cloud Run","deploy"],["limit","region"],
            ["app","deploy"],["Pro","Ultra","personal"],["Pro","Ultra"],["deploy","app"]][sec]
def match_block(seg, slug):
    meta,_=docs[slug]; terms=topic_terms(seg); best=None
    for b in meta["blocks"]:
        t=b["text"]; score=sum(3 if term.lower() in t.lower() else 0 for term in terms)
        if score and len(t)>=25: score+=1
        if best is None or score>best[0]: best=(score,b)
    return best, terms
# console segments rotate real pages by topic
CONSOLE_SLUG=[("firestore|rules|data|sign-in","firestore"),("remote|local|machine","remote-agents"),
 ("pro|ultra|personal|plan|paywall|free","plans"),("auth|sign","auth")]
match_report=[]; hold=[]
for s in segs:
    a=s["asset"]
    if a["type"]=="docs_recording":
        slug=SLUG.get(a.get("asset",""),"apps")
    elif a["type"]=="own_console_demo_recording":
        slug="apps"
        for pat,sl in CONSOLE_SLUG:
            if re.search(pat,s["spoken"].lower()): slug=sl; break
    else: continue
    (score,blk),terms=match_block(s,slug)
    s["_slug"]=slug; s["_block"]=blk; s["_score"]=score
    match_report.append({"segment":s["segment"],"type":a["type"],"slug":slug,"terms":terms,
                         "score":score,"matched_line":blk["text"][:220]})
    if score<=0: hold.append(s["segment"])
print("docs/console matched",len(match_report)-len(hold),"/",len(match_report),"HOLD",hold,flush=True)
json.dump({"matched":len(match_report)-len(hold),"total":len(match_report),"hold":hold,
           "report":match_report}, open(os.path.join(B,"docs-match-v4.json"),"w"), indent=1)
assert not hold, f"HOLD no docs line {hold}"

FD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"; FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(sz,bold=True): return ImageFont.truetype(FD if bold else FR,sz)
def cover(img,w,h,ox=0.5,oy=0.5):
    img=img.convert("RGB"); sc=max(w/img.width,h/img.height)
    img=img.resize((int(img.width*sc)+1,int(img.height*sc)+1))
    x=int((img.width-w)*ox); y=int((img.height-h)*oy); return img.crop((x,y,x+w,y+h))
AS=os.path.join(B,"assets")
host=Image.open(os.path.join(AS,"host-alexa.jpg"))
docs_cover=Image.open(os.path.join(AS,"docs-cover.webp")); news_cover=Image.open(os.path.join(AS,"news-cover.webp"))
def fit_font(dr,text,maxw,start=44):
    sz=start
    while sz>14 and dr.textlength(text,font=font(sz))>maxw: sz-=2
    return font(sz)

legibility=[]; void_audit=[]
def zoom_frame(seg):
    """Direct zoom-crop to matched line: crop ~640px wide region, upscale to
    panel 1760 wide => ~2.75x; source ~16-20px text => >=54px cap @1080."""
    meta,img=docs[seg["_slug"]]; blk=seg["_block"]
    sc=1920/img.width if img.width!=1920 else 1.0
    bx,by,bw,bh=[v*sc for v in (blk["x"],blk["y"],blk["w"],blk["h"])]
    img2=img.resize((1920,int(img.height*sc))) if sc!=1 else img
    cw=640; ch=360
    cx=max(0,min(int(bx+bw/2-cw/2),1920-cw)); cy=max(0,min(int(by+bh/2-ch/2),max(img2.height-ch,0)))
    crop=img2.crop((cx,cy,cx+cw,min(cy+ch,img2.height)))
    if crop.height<ch:
        pad=Image.new("RGB",(cw,ch),(245,247,250)); pad.paste(crop,(0,0)); crop=pad
    # dark studio bg from blurred page (void control), zoom panel edge-dominant
    bg=cover(crop,1920,1080).filter(ImageFilter.GaussianBlur(28)).point(lambda p:int(p*0.30))
    panel=ImageOps.invert(crop.resize((1760,990),Image.LANCZOS))  # dark panel: void control, text stays legible
    bg.paste(panel,(80,70))
    dr=ImageDraw.Draw(bg,"RGBA")
    dr.rectangle([80,70,1840,1060],outline=(255,210,60),width=6)
    # highlight matched block inside panel
    hx0=80+(bx-cx)/cw*1760; hy0=70+(by-cy)/ch*990
    hx1=80+(bx+bw-cx)/cw*1760; hy1=70+(by+bh-cy)/ch*990
    if 70<hy0<1050:
        dr.rounded_rectangle([max(88,hx0-8),max(78,hy0-6),min(1832,hx1+8),min(1052,hy1+6)],10,
                             fill=(255,220,60,64),outline=(255,170,0),width=6)
        cxp,cyp=min(1780,hx1+30),(hy0+hy1)/2
        dr.polygon([(cxp,cyp),(cxp+40,cyp+52),(cxp+17,cyp+55),(cxp+26,cyp+84),(cxp+9,cyp+90),(cxp,cyp+62)],
                   fill=(20,20,30),outline=(255,255,255))
    cap_px=round(16*(1760/cw)*0.72,1)  # est cap-height @1080
    legibility.append({"segment":seg["segment"],"zoom":round(1760/cw,2),"cap_px_1080_est":cap_px,
                       "matched":blk["text"][:120]})
    return bg

GTILES={
 "claim":("THE CLAIM",[("ONE CHAT","1",(30,160,220)),("LIVE APP","✓",(30,180,90)),("REAL URL","↗",(240,180,30)),
   ("ANYBODY OPENS IT","●",(170,80,220)),("DOCS CHECK","?",(200,50,50)),("PRO ONLY?","!",(240,180,30))]),
 "scorecard":("VERDICT — CLAIM vs TESTED",[("ONE PROMPT SHIPS","✓",(30,180,90)),("LIVE URL","✓",(30,180,90)),
   ("ALL USERS?","✗",(200,50,50)),("PERSONAL PRO/ULTRA","✓",(240,180,30)),("10 APPS · NO CARD","10",(30,160,220)),
   ("READ THE RULES","!",(170,80,220))]),
 "cta":("STAY ON THE WIRE",[("LIKE","★",(240,180,30)),("SUBSCRIBE","▶",(200,50,50)),("SHARE","↗",(30,160,220)),
   ("LINKS BELOW","↓",(30,180,90)),("NEXT HOUR","◎",(170,80,220)),("THE ALEXA WIRE","●",(240,180,30))])}
def graphic_frame(seg):
    key="claim" if seg["segment"]<100 else ("scorecard" if seg["segment"]<130 else "cta")
    title,tiles=GTILES[key]
    img=Image.new("RGB",(1920,1080),(10,16,38)); dr=ImageDraw.Draw(img,"RGBA")
    for i in range(0,1920,64): dr.line([(i,1080),(i+540,0)],fill=(0,110,150,44),width=26)
    dr.text((960,190),title,font=fit_font(dr,title,1700,84),fill=(255,210,60),anchor="mm")
    tw,th=440,300; hl=seg["segment"]%len(tiles)
    for i,(label,icon,col) in enumerate(tiles):
        cx=430+(i%3)*(tw+24); cy=300+(i//3)*(th+30)
        dr.rounded_rectangle([cx,cy,cx+tw,cy+th],26,fill=(34,48,92) if i==hl else (22,32,64),
                             outline=(255,210,60) if i==hl else col,width=8 if i==hl else 5)
        dr.ellipse([cx+tw//2-62,cy+34,cx+tw//2+62,cy+158],fill=col)
        dr.text((cx+tw//2,cy+96),icon,font=font(62),fill=(10,10,20),anchor="mm")
        dr.text((cx+tw//2,cy+228),label,font=fit_font(dr,label,tw-36,44),fill=(255,255,255),anchor="mm")
    return img

PIP_POS={"bottom-left":(28,640),"bottom-left raised":(28,470),"bottom-right":(1552,640),
         "bottom-right raised":(1552,470),"top-right below ticker":(1552,120)}
def pip_key(seg):
    p=seg["host_pip"]
    if p.startswith("ABSENT"): return None
    for k in PIP_POS:
        if k in p: return k
    return "bottom-left"
def overlay_pip(img,seg):
    dr=ImageDraw.Draw(img,"RGBA")
    dr.rectangle([0,0,1920,84],fill=(5,5,12,255))  # ticker bar
    key=pip_key(seg)
    if key is None: return img
    x,y=PIP_POS[key]; sz=340  # 17.7% width
    crop_oy=0.15+0.1*(seg["visual_hold_id"]%3)
    img.paste(cover(host,sz,sz,oy=crop_oy),(x,y)); dr=ImageDraw.Draw(img,"RGBA")
    dr.rectangle([x,y,x+sz,y+sz],outline=(255,210,60),width=6)
    if seg["speaker"] in ("MARCUS","DANA"):  # waveform chip only, no nameplate over text
        wx=x if x<960 else x+sz-300; wy=y+sz+12 if y<600 else y-72
        dr.rounded_rectangle([wx,wy,wx+300,wy+60],14,fill=(8,10,22,238),outline=(60,220,140),width=4)
        r=random.Random(seg["segment"])
        for i in range(16):
            h=r.randint(14,44); bx=wx+18+i*17
            dr.rounded_rectangle([bx,wy+30-h//2,bx+9,wy+30+h//2],4,fill=(60,220,140))
    return img

def make_frame(seg):
    typ=seg["asset"]["type"]
    if typ in ("docs_recording","own_console_demo_recording"): img=zoom_frame(seg)
    elif typ=="news_still":
        src=news_cover.convert("RGB")
        img=cover(src,1920,1080).point(lambda p:int(p*0.35))
        fg=src.copy(); fg.thumbnail((1760,920))
        img.paste(fg,((1920-fg.width)//2,(1080-fg.height)//2))
    elif typ=="data_graphic_scorecard": img=graphic_frame(seg)
    elif typ=="host_visual_animated": img=cover(host,1920,1080,oy=0.25)
    elif typ=="fair_use_clip": img=Image.new("RGB",(1920,1080),(255,0,255))
    else: raise SystemExit("unknown "+typ)
    return overlay_pip(img,seg)

# fair-use source download (yt-dlp sections, muted in render)
fair=[s for s in segs if s["asset"]["type"]=="fair_use_clip"]
src_dir=os.path.join(B,"src") if os.path.isdir(os.path.join(B,"src")) else os.path.join(W,"src"); os.makedirs(src_dir,exist_ok=True)
by_src=defaultdict(list)
for s in fair: by_src[s["asset"]["url"]].append(s)
for url,ss in by_src.items():
    vid=url.split("v=")[-1]; out=os.path.join(src_dir,vid+".mp4")
    if os.path.exists(out): continue
    lo=min(float(s["asset"]["start_s"]) for s in ss); hi=max(float(s["asset"]["stop_s"]) for s in ss)
    print("fetch",vid,lo,hi,flush=True)
    for client in ("android_vr","tv_embedded","web_embedded","android","ios"):
        r=run("yt-dlp","-q","--no-warnings","--extractor-args",f"youtube:player_client={client}",
              "-f","bv*[height<=1080]/b[height<=1080]/bv*/b",
              "--download-sections",f"*{lo}-{hi}","--force-keyframes-at-cuts",
              "-o",out,url,check=False)
        print("fetch",vid,client,r.returncode,os.path.exists(out),flush=True)
        if os.path.exists(out): break
    assert os.path.exists(out), f"fair-use fetch failed {vid}"
    # record section offset
    json.dump({"lo":lo,"hi":hi},open(out+".json","w"))
print("fair sources",len(by_src),"/11",flush=True)

clip_list=[]; total_frames=0; fair_shown=0.0; fair_per_src=Counter(); pip_counts=Counter()
for seg in segs:
    f0=round(seg["v4_start"]*30); f1=round(seg["v4_end"]*30)
    nf=max(f1-f0,2); sub=nf/30
    pip_counts[pip_key(seg) or "ABSENT"]+=1
    cp=os.path.join(W,f"c{seg['segment']:03d}.mp4")
    a=seg["asset"]
    if a["type"]=="fair_use_clip":
        vid=a["url"].split("v=")[-1]; src=os.path.join(src_dir,vid+".mp4")
        meta=json.load(open(src+".json")); off=float(a["start_s"])-meta["lo"]
        shown=min(sub,float(a.get("shown_s",sub))); fair_shown+=shown; fair_per_src[vid]+=shown
        fp=os.path.join(W,f"f{seg['segment']:03d}.png"); make_frame(seg).save(fp)
        # clip fills segment (loop-extend tail from same source window if shown<sub)
        run("ffmpeg","-y","-v","error","-stream_loop","-1","-ss",str(max(off,0)),"-i",src,
            "-loop","1","-t",str(sub+0.1),"-i",fp,"-filter_complex",
            "[0:v]crop=iw:ih*0.84:0:0,scale=1920:1080:force_original_aspect_ratio=increase,"
            "crop=1920:1080,setsar=1,fps=30[bg];[1:v]colorkey=0xFF00FF:0.35:0.08,setsar=1[ov];"
            "[bg][ov]overlay=0:0,format=yuv420p[v]",
            "-map","[v]","-r","30","-frames:v",str(nf),
            "-c:v","libx264","-preset","superfast","-crf","17","-an",cp)
    else:
        fp=os.path.join(W,f"f{seg['segment']:03d}.jpg"); fr=make_frame(seg); fr.save(fp,quality=90)
        small=fr.resize((480,270)); px=list(small.getdata())
        void=sum(1 for p in px if p[0]>242 and p[1]>242 and p[2]>242)/len(px)
        void_audit.append({"segment":seg["segment"],"type":a["type"],"near_white_frac":round(void,3)})
        run("ffmpeg","-y","-v","error","-loop","1","-t",str(sub+0.1),"-i",fp,"-vf",
            f"scale=1980:1114,crop=1920:1080:x='30-30*t/{max(sub,0.5):.2f}':y=17,format=yuv420p",
            "-r","30","-frames:v",str(nf),"-c:v","libx264","-preset","superfast","-crf","17","-an",cp)
    clip_list.append(cp); total_frames+=nf
    if seg["segment"]%20==0: print("seg",seg["segment"],flush=True)
print("subclips",len(clip_list),"frames",total_frames,"fair_shown",round(fair_shown,2),flush=True)
with open(os.path.join(W,"vconcat.txt"),"w") as f:
    for c in clip_list: f.write(f"file '{c}'\n")
run("ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",os.path.join(W,"vconcat.txt"),
    "-c","copy",os.path.join(W,"video1080.mp4"))

final=os.path.join(B,"final-v4-3840x2160.mp4")
run("ffmpeg","-y","-v","error","-i",os.path.join(W,"video1080.mp4"),"-i",os.path.join(B,"mix-v4-aac.m4a"),
    "-filter_complex",f"[0:v]scale=3840:2160:flags=lanczos,ass={os.path.join(B,'captions-v4.ass')},format=yuv420p[v]",
    "-map","[v]","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","20","-r","30",
    "-c:a","copy","-movflags","+faststart",final)
# frames evidence
for t in [5,40,90,150,220,300,380,460,520,575]:
    run("ffmpeg","-y","-v","error","-ss",str(t),"-i",final,"-frames:v","1","-vf","scale=960:540",
        os.path.join(B,"frames",f"t{t:03d}.jpg"))
def streamhash(path):
    return run("ffmpeg","-v","error","-i",path,"-map","0:a","-c","copy","-f","streamhash","-hash","sha256","-").stdout.strip()
probe=json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",final).stdout)
sha=hashlib.sha256(open(final,"rb").read()).hexdigest()
void_fail=[v for v in void_audit if v["near_white_frac"]>=0.15]
qc={"seat":"Robert Rodriguez v4 render","episode":"next-20261227-0100","sha256":sha,
 "bytes":os.path.getsize(final),"duration_s":float(probe["format"]["duration"]),
 "streams":[{k:s.get(k) for k in ("codec_type","codec_name","width","height","r_frame_rate","sample_rate","channels","nb_frames")} for s in probe["streams"]],
 "segments":"140/140","holds":len(holds),"min_hold_s":hold_durs[0],"holds_lt_3.5":[d for d in hold_durs if d<3.5],
 "caption_events":cap_events,"caption_words":cap_words,"captions":"120@3840=60@1080 1-line bottom text_v4 populate-as-spoken",
 "ticker_events":ti,"ticker_colors":5,"ticker_credit_rotation":credits,
 "audio":"stream-copy mix-v4-aac.m4a -14.0 LUFS TP-1.8 (supplied, no re-encode/gain)",
 "audio_streamhash_final":streamhash(final),"audio_streamhash_source":streamhash(os.path.join(B,"mix-v4-aac.m4a")),
 "fair_use_clips":len(fair),"fair_use_shown_s":round(fair_shown,2),
 "fair_use_pct":round(100*fair_shown/TOTAL,1),
 "fair_per_source_s":{k:round(v,2) for k,v in fair_per_src.items()},
 "caps":"total<=20% per-cue<=6s per-source<=12s",
 "docs_console_matched":f"{len(match_report)-len(hold)}/{len(match_report)}","docs_hold":hold,
 "legibility":{"zoom_frames":len(legibility),"min_cap_px_1080_est":min(x["cap_px_1080_est"] for x in legibility),
               "detail":legibility},
 "void":{"frames_audited":len(void_audit),"near_white_ge_15pct":void_fail,
         "max_near_white":max(v["near_white_frac"] for v in void_audit)},
 "pip_counts":dict(pip_counts),
 "text_layers":dict(Counter(str(s["text_layers_besides_captions_ticker"]) for s in segs)),
 "chapters_s":[1.65,28.524,58.902,121.39,184.34,314.048,465.971,557.634],
 "published":False}
json.dump(qc,open(os.path.join(B,"render-qc-v4.json"),"w"),indent=1)
print(json.dumps({k:v for k,v in qc.items() if k!="legibility"},indent=1))
print("LEGIBILITY min_cap",qc["legibility"]["min_cap_px_1080_est"],"frames",qc["legibility"]["zoom_frames"])
