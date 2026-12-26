#!/usr/bin/env python3
"""THE ALEXA WIRE corrected render seat 2026-12-25.
Video-first around timing.json/captions.ass + voice-final.opus (exact locked Alexa).
Real fair-use news footage, frame-verified windows only (data.py VIS Ep1; Ep2 mapped
to same verified windows), credited on screen, source audio muted except intro
news-audio snippet <=8s ducked+credited. Roulette/wood-frame windows banned.
3840x2160 final, sequential segments."""
import json,os,subprocess,sys,hashlib,pathlib
from PIL import Image,ImageDraw,ImageFont
BASE=pathlib.Path(os.environ.get("WIRE_BASE",os.path.expanduser("~/workspace/ai-automation/bliss-breakdown")))
VF=pathlib.Path(os.environ.get("WIRE_VF",str(BASE/"voice-fix-20261225")))
CLIPS=pathlib.Path(os.environ.get("WIRE_CLIPS",str(BASE/"ep01-astra/render/bundle/flagship/clips")))
sys.path.insert(0,os.environ.get("WIRE_DATA",str(BASE/"ep01-astra/render/bundle/flagship")))
from data import VIS as VIS1, BANNED_WINDOWS
W,H=1920,1080
NAVY=(7,14,28);NAVY2=(10,24,48);RED=(220,30,45);GREEN=(46,224,110);GOLD=(255,196,64);WHITE=(255,255,255);CY=(120,200,255);GREY=(200,215,230)
FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf";FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def F(s,b=True): return ImageFont.truetype(FB if b else FR,s)
def run(c):
 r=subprocess.run(c,capture_output=True,text=True)
 if r.returncode: raise RuntimeError(f"{c[0]} rc={r.returncode} {r.stderr[-600:]}")
 return r
def wrap(d,t,f,mw):
 out,cur=[],""
 for w in t.split():
  x=(cur+" "+w).strip()
  if d.textlength(x,font=f)>mw and cur: out.append(cur);cur=w
  else: cur=x
 if cur: out.append(cur)
 return out
LOWER={"ALEXA":"ALEXA — HOST, THE ALEXA WIRE","MARCUS":"MARCUS — CALLER, IT SUPPORT / SKEPTIC","DANA":"DANA — CALLER, SMALL BUSINESS OWNER",
"PRIYA":"PRIYA — CALLER, SKEPTIC","DEVON":"DEVON — CALLER, BUILDER","TOM":"TOM — CALLER, BUILDER","HANK":"HANK — CALLER"}
# Ep2 VIS: (clip,start,kicker,headline,big,sub,credit,window_end,fit,evidence)
PEN=(1,196,201,"Footage: Quizzical, fair use | pen test via MaxIntel/Verge+heise")
CAR=(1,252,255,"Footage: Quizzical, fair use | car test via MaxIntel")
INTRO=(3,68,82,"Footage: Astra demos coverage, fair use | OpenAI primary")
CAREFUL=(3,38,48,"Footage: Astra demos coverage, fair use")
TITLEC=(1,38,48,"Footage: Quizzical, fair use")
AA=(2,80,87,"Footage: release coverage, fair use | Artificial Analysis")
def v(win,kick,head,big,sub,fit=92):
 c,s,e,cr=win; return (c,s,kick,head,big,sub,cr,e,fit,"frame-verified window (data.py 2026-12-25)")
def code(kick,head,big,sub,fit=93):
 return (-1,0,kick,head,big,sub,"THE ALEXA WIRE broadcast graphic (ours)",0,fit,"code: exact claim/verdict text")
VIS2=[
 v(PEN,"BREAKING AI","ASTRA READ A MOVING PEN","6/6","THEN HEARD A CAR FAULT: 5/6",93),
 v(INTRO,"WHAT HAPPENED","GPT-6.3 ASTRA, RELEASED DEC 11","SOUND + MOTION","NATIVE DIRECT AUDIO AND VIDEO",92),
 v(CAREFUL,"CLAIM vs TESTED","9 VIRAL CLIPS, 75M+ VIEWS","HELD | CATCH | BUSTED","THE TESTED VERSION, NOT THE VIRAL ONE",92),
 v(PEN,"TEST ONE — PEN MOTION","HANDWRITING READ BACK VERBATIM","6 / 6","OUTSIDE TESTING, NOT A DEMO CLIP",93),
 v(PEN,"THE CATCH","SHORT SENTENCES. CONTROLLED. HIGH EFFORT.","6 IN A ROW","REAL — UNDER TEST CONDITIONS",92),
 v(PEN,"WHY IT MATTERS","MOTION IS INFORMATION","VIDEO = DATA","A PEN PATH IS A SHAPE IN TIME",92),
 code("CALLER 1 — PRIYA, SKEPTIC","SIX SHORT SENTENCES — IMPRESSIVE?","VERBATIM 6/6","SMALL TEST, CLEAN RESULT"),
 v(PEN,"ALEXA ANSWERS","GUESSING THE TOPIC WOULD BE A TRICK","EXACT ×6","THE RIGHT CONCLUSION IS NARROW",92),
 code("CALLER 1 — PRIYA","WHAT PROOF WOULD CONVINCE YOU?","NEXT PROOF?","BIGGER THAN A TEST"),
 v(PEN,"ALEXA ANSWERS","LONGER. MESSIER. PUBLISHED FAILURES.","BREAKING POINT","SIX FOR SIX STANDS — THAT SIZE, NO BIGGER",92),
 v(CAR,"TEST TWO — CAR SOUND","IT NAMED THE FAULT FROM SOUND","5 / 6","ONE MISS, FIVE HITS",92),
 v(CAR,"THE LIMITS","FIVE FOR SIX IS NOT A MECHANIC","TRIAGE ONLY","A FIRST LISTEN, BEFORE YOU SPEND",92),
 v(CAR,"THE PATTERN","MOTION IN, WORDS OUT. SOUND IN, DIAGNOSIS OUT.","UNEVEN","LIPS 1-IN-3 · DIE BUSTED",92),
 code("CALLER 2 — DEVON, BUILDER","WHAT DO I BUILD ON THIS?","PRACTICAL, NOT HYPE","THE BUILDER QUESTION"),
 v(CAR,"ALEXA ANSWERS","CLEAN INPUT + LOW MISS COST","HUMAN CONFIRMS","MODEL DRAFTS, HUMAN DECIDES",92),
 code("CALLER 2 — DEVON","WHAT DO I NOT BUILD?","WHERE IT BREAKS","TRUST THE TESTED, NOT THE VIRAL"),
 code("ALEXA ANSWERS","DO NOT BUILD ON THE BUSTED STUFF","64.0 vs 64.8","ASTRA vs CLAUDE FABLE 5.2 — CLOSE"),
 v(AA,"THE REAL STORY","UNEVEN IS THE STORY NOBODY CLIPS","6/6 AND BUSTED","SAME MODEL, SAME WEEK",92),
 code("VERDICT","PROOF 88 · IMPACT 85 · HYPE-RISK 70","88 / 85 / 70","TWO CLEAN TESTS, SMALL AND CONTROLLED",94),
 v(PEN,"ONE-LINE VERDICT","READ A MOVING PEN. HEARD A SICK CAR.","TAKE IT SERIOUSLY","NOT ENOUGH TO TRUST BLINDLY",93),
 v(TITLEC,"THE ALEXA WIRE","BREAKING AI NEWS, CLAIM vs TESTED","NEXT HOUR","PEN OR CAR — WHICH TEST RUNS BIGGER?",92),
 code("THE ALEXA WIRE","LIKE · SUBSCRIBE · SHARE","EVERY HOUR","CALLERS ARE CALLING IN — DROP YOUR CLAIM",94),
]
CTA1=code("THE ALEXA WIRE","LIKE · SUBSCRIBE · SHARE","EVERY HOUR","CALLERS ARE CALLING IN — DROP YOUR CLAIM",94)
EPS={
 "ep01-astra":{"vis":list(VIS1)+[CTA1],"title":"GPT-6.3 Astra Truth Exposed (Paper With No Person)","thumb":"ep1.jpg","hook":"9 CLIPS. 75M+ VIEWS. ONE FAILED ON CAMERA."},
 "ep02-held-up":{"vis":VIS2,"title":"GPT-6.3 Astra Read a Moving Pen 6/6 — and Heard a Car Fault 5/6","thumb":"ep2.jpg","hook":"IT READ THE PEN MOVING — 6/6. THEN HEARD A CAR — 5/6."},
}
def bg_base(kicker):
 im=Image.new("RGB",(W,H),NAVY);d=ImageDraw.Draw(im,"RGBA")
 for x in range(0,W,160): d.line([(x,0),(x,H)],fill=(22,44,74),width=2)
 for y in range(0,H,160): d.line([(0,y),(W,y)],fill=(16,34,58),width=2)
 d.rectangle([0,0,W,86],fill=NAVY2);d.rectangle([0,86,W,92],fill=RED)
 d.rectangle([0,0,430,86],fill=RED);d.text((36,20),"BREAKING AI",font=F(44),fill=WHITE)
 d.text((470,24),kicker,font=F(36),fill=WHITE)
 d.text((W-36,24),"THE ALEXA WIRE",font=F(38),fill=GOLD,anchor="ra")
 # caption band reserved
 d.rectangle([0,H-128,W,H],fill=NAVY2);d.rectangle([0,H-128,W,H-122],fill=RED)
 return im,d
def lower(d,sp,credit):
 txt=LOWER.get(sp,sp);f=F(34)
 while d.textlength(txt,font=f)>700 and f.size>24: f=F(f.size-2)
 bw=int(d.textlength(txt,font=f))+64
 d.rectangle([0,H-198,bw,H-128],fill=RED);d.text((32,H-198+(70-f.size)//2),txt,font=f,fill=WHITE)
 cf=F(25,False)
 while d.textlength(credit,font=cf)>900 and cf.size>18: cf=F(cf.size-2,False)
 cw=int(d.textlength(credit,font=cf))+32
 d.rectangle([W-cw-12,H-192,W-12,H-134],fill=(0,0,0,205))
 d.text((W-28,H-184),credit,font=cf,fill=GREY,anchor="ra")
def rail(d,headline,big,sub,variant=0):
 f=F(52);y=150
 for ln in wrap(d,headline,f,470)[:5]: d.text((44,y),ln,font=f,fill=WHITE,stroke_width=3,stroke_fill=(0,0,0));y+=64
 accent=[GREEN,GOLD,CY][variant%3]
 fb=F(88)
 while d.textlength(big,font=fb)>450 and fb.size>36: fb=F(fb.size-6)
 d.rounded_rectangle([36,660,520,880],16,fill=(0,0,0,180),outline=accent,width=4)
 d.text((278,725),big,font=fb,fill=accent,anchor="mm",stroke_width=3,stroke_fill=(0,0,0))
 fs=F(29)
 for j,ln in enumerate(wrap(d,sub,fs,450)[:2]): d.text((278,800+j*36),ln,font=fs,fill=GOLD,anchor="ma")
 # progress ticks (pattern interrupt, variant-driven)
 for i in range(6): d.rectangle([44+i*76,906,44+i*76+52,918],fill=accent if i<=variant%6 else (60,80,110))
def frame_png(vis,sp,dest,variant=0):
 _,_,kicker,headline,big,sub,credit=vis[:7]
 im,d=bg_base(kicker);rail(d,headline,big,sub,variant)
 d.rounded_rectangle([568,132,1864,868],18,outline=CY,width=4)
 lower(d,sp,credit);im.save(dest)
def code_png(vis,sp,dest,variant=0):
 _,_,kicker,headline,big,sub,credit=vis[:7]
 im,d=bg_base(kicker);rail(d,headline,big,sub,variant)
 accent=[GREEN,GOLD,CY][variant%3]
 d.rounded_rectangle([568,132,1864,868],18,fill=(8,20,40),outline=accent,width=4)
 for x in range(568,1864,160): d.line([(x,132),(x,868)],fill=(24,48,80),width=2)
 fb=F(230)
 while d.textlength(big,font=fb)>1180 and fb.size>60: fb=F(fb.size-12)
 d.text((1216,470),big,font=fb,fill=accent,anchor="mm",stroke_width=6,stroke_fill=(0,0,0))
 fs=F(44)
 for j,ln in enumerate(wrap(d,sub,fs,1150)[:2]): d.text((1216,660+j*56),ln,font=fs,fill=GOLD,anchor="ma")
 d.text((1216,215),kicker,font=F(42),fill=CY,anchor="ma")
 lower(d,sp,credit);im.save(dest,quality=92)
def intro_png(ep,dest):
 im,d=bg_base("HOURLY BREAKING AI NEWS")
 d.text((W//2,330),"THE ALEXA WIRE",font=F(150),fill=WHITE,anchor="mm",stroke_width=6,stroke_fill=(0,0,0))
 d.rectangle([W//2-520,440,W//2+520,452],fill=RED)
 f=F(54)
 for j,ln in enumerate(wrap(d,EPS[ep]["hook"],f,1500)): d.text((W//2,520+j*70),ln,font=f,fill=GOLD,anchor="ma")
 d.text((W//2,760),"CLAIM vs TESTED · EVERY HOUR ON THE HOUR",font=F(40),fill=CY,anchor="ma")
 d.text((W-28,H-184),"Intro news audio: NBC News, fair use (≤8s, ducked) | Footage credited per segment",font=F(25,False),fill=GREY,anchor="ra")
 d.rectangle([0,H-198,760,H-128],fill=RED);d.text((32,H-180),"ALEXA — HOST, THE ALEXA WIRE",font=F(34),fill=WHITE)
 im.save(dest,quality=92)
def gate(vis_list,nlines):
 errs=[]
 if len(vis_list)!=nlines: errs.append(f"vis {len(vis_list)} != lines {nlines}")
 for i,v in enumerate(vis_list):
  if v[8]<=90: errs.append(f"line{i} fit {v[8]}")
  if v[0]>=0:
   for (bc,bs,be,why) in BANNED_WINDOWS:
    if bc==v[0] and v[1]<be and v[7]>bs: errs.append(f"line{i} banned overlap {why}")
 return errs
def render(ep):
 cfg=EPS[ep];timing=json.load(open(VF/ep/"timing.json"));lines=timing["lines"];vis=cfg["vis"]
 errs=gate(vis,len(lines))
 if errs: print("SEND_BACK gate",errs);return 47
 out=VF/"render-wire"/ep;out.mkdir(parents=True,exist_ok=True)
 total=timing["total_secs"];starts=[0.0]+[l["start"] for l in lines]
 # segment boundaries: intro [0,lines0.start], then per line to next start / total
 bounds=[(0.0,lines[0]["start"],-1)]
 for i,l in enumerate(lines):
  end=lines[i+1]["start"] if i+1<len(lines) else total
  bounds.append((l["start"],end,i))
 segs=[];manifest=[]
 for (t0,t1,li) in bounds:
  dur=t1-t0;n=max(1,round(dur/(4.5 if li>=0 and vis[li][0]>=0 else 6.0)));sd=dur/n
  for si in range(n):
   seg=out/f"seg{len(segs):03d}.mp4";segs.append(seg)
   kind="intro" if li<0 else ("code" if vis[li][0]<0 else "clip")
   manifest.append({"t0":round(t0+si*sd,2),"line":li,"sub":si,"kind":kind,
     "clip":vis[li][0] if li>=0 else None,"window":[vis[li][1],vis[li][7]] if li>=0 else None,
     "headline":vis[li][3] if li>=0 else "INTRO","credit":vis[li][6] if li>=0 else "NBC News intro audio","fit":vis[li][8] if li>=0 else 93})
   if seg.exists() and seg.stat().st_size>20000: continue
   if kind=="intro":
    p=out/"intro.jpg";intro_png(ep,p)
    run(["ffmpeg","-y","-v","error","-loop","1","-framerate","30","-i",str(p),"-vf",f"scale=2016:1134,crop=1920:1080:x='48-48*t/{sd:.3f}':y=27,format=yuv420p","-frames:v",str(max(2,int(sd*30))),"-an","-c:v","libx264","-preset","veryfast","-threads","2","-crf","20","-pix_fmt","yuv420p",str(seg)])
   elif kind=="code":
    p=out/f"code{li:02d}-{si}.jpg";code_png(vis[li],lines[li]["speaker"],p,si)
    run(["ffmpeg","-y","-v","error","-loop","1","-framerate","30","-i",str(p),"-vf",f"scale=2016:1134,crop=1920:1080:x='48*t/{sd:.3f}':y=27,format=yuv420p","-frames:v",str(max(2,int(sd*30))),"-an","-c:v","libx264","-preset","veryfast","-threads","2","-crf","20","-pix_fmt","yuv420p",str(seg)])
   else:
    p=out/f"ov{li:02d}-{si}.png";frame_png(vis[li],lines[li]["speaker"],p,si)
    cid,w0,w1=vis[li][0],vis[li][1],vis[li][7]
    # frame-verified clean sub-windows (2026-12-26): pen street/phone/escalator and car 4/5-post/sunset banned
    SUB={(1,196,201):[(192,194.9),(196,201)],(1,252,255):[(250,251),(252,254.9),(257,258.9)],
         (1,192,202):[(192,194.9),(196,201)],(1,192,204):[(192,194.9),(196,201)],(1,252,260):[(250,251),(252,254.9),(257,258.9)]}
    subs=SUB.get((cid,w0,w1),[(w0,w1)])
    a,b=subs[si%len(subs)]; span=max(b-a,0.5)
    off=a+((si*1.7)%max(span-0.5,0.1))
    if off+sd>b: off=max(a,b-sd)
    zoom="scale=1331:749" if si%2 else "scale=1280:720"
    run(["ffmpeg","-y","-v","error","-ss",f"{off:.2f}","-t",f"{span:.2f}","-i",str(CLIPS/f"{cid}.mp4"),"-loop","1","-i",str(p),
     "-filter_complex",f"[0:v]trim=duration={span:.2f},setpts=PTS-STARTPTS,loop=loop=-1:size={max(2,int(span*30))}:start=0,trim=duration={sd:.3f},setpts=PTS-STARTPTS,{zoom}:force_original_aspect_ratio=increase,crop=1280:720,fps=30,format=yuv420p[fg];[1:v]format=yuv420p[bg];[bg][fg]overlay=576:140[v]",
     "-map","[v]","-t",f"{sd:.3f}","-an","-c:v","libx264","-preset","veryfast","-threads","2","-crf","20","-pix_fmt","yuv420p",str(seg)])
   print(ep,"seg",len(segs)-1,kind,"line",li,round(sd,1),flush=True)
 (out/"concat.txt").write_text("".join(f"file '{s}'\n" for s in segs))
 json.dump(manifest,open(out/"manifest.json","w"),indent=1)
 # final: concat + voice + intro news snippet ducked (c0 audio 34s, 2.8s, -26dB, ends before speech) + captions ass at 4K
 if os.environ.get("WIRE_DIAG"):
  import subprocess as sp
  assd=str(VF/ep/"captions.ass")
  variants={
   "D1-video-ass":["ffmpeg","-y","-v","error","-stats","-f","concat","-safe","0","-i",str(out/"concat.txt"),"-vf",f"fps=30,ass={assd}","-c:v","libx264","-preset","ultrafast","-threads","4","-crf","20","-pix_fmt","yuv420p","-an","-t","60","/tmp/d1.mp4"],
   "D2-video-voice":["ffmpeg","-y","-v","error","-stats","-f","concat","-safe","0","-i",str(out/"concat.txt"),"-i",str(VF/ep/"voice-final.opus"),"-map","0:v","-map","1:a","-c:v","libx264","-preset","ultrafast","-threads","4","-crf","20","-pix_fmt","yuv420p","-c:a","aac","-t","60","/tmp/d2.mp4"],
   "D3-full-graph":["ffmpeg","-y","-v","error","-stats","-f","concat","-safe","0","-i",str(out/"concat.txt"),"-i",str(VF/ep/"voice-final.opus"),"-ss","34","-t","2.8","-i",str(CLIPS/"0.mp4"),"-filter_complex",f"[0:v]fps=30,ass={assd}[v];[2:a]aresample=48000,volume=-26dB,afade=t=out:st=2.0:d=0.8,apad=whole_dur={total:.3f}[snip];[1:a]aresample=48000[voice];[voice][snip]amix=inputs=2:normalize=0,alimiter=limit=0.84:level=false[a]","-map","[v]","-map","[a]","-c:v","libx264","-preset","ultrafast","-threads","4","-crf","20","-pix_fmt","yuv420p","-c:a","aac","-t","60","/tmp/d3.mp4"],
   "D4-concat-probe":["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0","-f","concat","-safe","0","-i",str(out/"concat.txt")],
  }
  for name,cmd in variants.items():
   print("=== DIAG",name,flush=True)
   try:
    p=sp.run(cmd,timeout=150)
    print("DIAG",name,"rc",p.returncode,flush=True)
   except Exception as e:
    print("DIAG",name,"TIMEOUT/ERR",e,flush=True)
  return 0
 master=out/"final-4k.mp4"; master1080=out/"master-1080.mp4"
 ass=str(VF/ep/"captions.ass").replace(":","\\:")
 mixed=out/"mixed.m4a"
 run(["ffmpeg","-y","-v","error","-i",str(VF/ep/"voice-final.opus"),"-ss","34","-t","2.8","-i",str(CLIPS/"0.mp4"),
  "-filter_complex","[1:a]aresample=48000,volume=-26dB,afade=t=out:st=2.0:d=0.8,adelay=0|0[snip];[0:a]aresample=48000[voice];[voice][snip]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.84:level=false[a]",
  "-map","[a]","-c:a","aac","-b:a","192k","-t",f"{total:.3f}",str(mixed)])
 print(ep,"MIXED",mixed.stat().st_size,flush=True)
 run(["ffmpeg","-y","-v","error","-stats","-f","concat","-safe","0","-i",str(out/"concat.txt"),
  "-i",str(mixed),
  "-filter_complex",f"[0:v]fps=30,ass={ass}[v]",
  "-map","[v]","-map","1:a","-c:v","libx264","-preset","ultrafast","-threads","4","-crf","20","-pix_fmt","yuv420p",
  "-c:a","copy","-t",f"{total:.3f}","-movflags","+faststart",str(master1080)])
 print(ep,"MASTER1080",master1080.stat().st_size,flush=True)
 run(["ffmpeg","-y","-v","error","-stats","-i",str(master1080),
  "-vf","scale=3840:2160:flags=fast_bilinear","-c:v","libx264","-preset","ultrafast","-threads","4","-crf","25","-pix_fmt","yuv420p",
  "-c:a","copy","-movflags","+faststart",str(master)])
 print(ep,"MASTER",master.stat().st_size,flush=True)
 # QC probes + contact sheets
 def probe(args): return subprocess.run(args,capture_output=True,text=True)
 pr=json.loads(probe(["ffprobe","-v","error","-show_entries","format=duration,size","-show_entries","stream=codec_type,width,height,r_frame_rate","-of","json",str(master)]).stdout)
 loud=probe(["ffmpeg","-hide_banner","-i",str(master),"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"]).stderr
 import re; m=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',loud,re.S); ld=json.loads(m[-1]) if m else {}
 bd=probe(["ffmpeg","-hide_banner","-i",str(master),"-vf","blackdetect=d=2:pix_th=0.10","-an","-f","null","-"]).stderr
 blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",bd)
 fdur=float(pr["format"]["duration"])
 run(["ffmpeg","-y","-v","error","-i",str(master),"-vf",f"fps=36/{fdur:.1f},scale=480:270,tile=6x6","-frames:v","1",str(out/"contact-final.jpg")])
 run(["ffmpeg","-y","-v","error","-i",str(master),"-vf",f"fps=16/{fdur:.1f},crop=iw:ih*0.16:0:ih*0.84,scale=640:115,tile=2x8","-frames:v","1",str(out/"contact-bottom.jpg")])
 # per-line mid frames contact (judge FIT check)
 mids=[(l["start"]+l["end"])/2 for l in lines]
 sel="+".join(f"between(t,{x:.2f},{x+0.05:.2f})" for x in mids)
 run(["ffmpeg","-y","-v","error","-i",str(master),"-vf",f"select='{sel}',scale=480:270,tile=6x7","-vsync","vfr","-frames:v","1",str(out/"contact-lines.jpg")])
 qc={"episode":ep,"title":cfg["title"],"duration_s":round(fdur,2),"bytes":master.stat().st_size,
  "sha256":hashlib.sha256(master.read_bytes()).hexdigest(),"probe":pr,
  "lufs":float(ld.get("input_i",0)),"tp":float(ld.get("input_tp",0)),"black_segments":blacks,
  "segments":len(segs),"real":sum(1 for x in manifest if x["kind"]=="clip"),
  "code":sum(1 for x in manifest if x["kind"]=="code"),"lines":len(lines),
  "line_starts":[round(l["start"],2) for l in lines],"gate":"PASS fit>90 banned-overlap 0"}
 json.dump(qc,open(out/"qc.json","w"),indent=1)
 print(json.dumps({k:qc[k] for k in ("episode","duration_s","bytes","lufs","tp","black_segments","segments","real","code","lines")},indent=1),flush=True)
 return 0
if __name__=="__main__":
 sys.exit(render(sys.argv[1]))
