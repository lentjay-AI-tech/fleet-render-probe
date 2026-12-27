#!/usr/bin/env python3
# THE CIRCUIT WIRE ep03-eta-rl render (Walter Murch). Adapted ep02 v9:
# CURE0018 (Ken Burns visuals/FIT, owner go 2026-12-27 00:18 ET; canonical+duration waived ONLY):
# opaque caption/headline/credit bands, C25 strip cover h460 opaque, blur-fill pillarbox,
# persistent credit+Archive, literal data cards 18 cues, C13 logo-free window, C31 OmniSimulate credit,
# C17/C18 vendor-animation label + inset framing, caller cards. NO render by this seat.
# CURE1721: FIT-1700 windows C07/C11/C14/C15/C22/C26/C28/C30/C34 + captions v3 <=7w sha-gated. Was CURE1400: Ben audio AS-IS retimed 588.370 + Ken FIT 13/13 full-frame pad, logo-crop retired,
# bottom caption band, headline margin x140, end single-line drawtexts.
# Native 3840x2160 segments. No upload/post by this script.
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
ROOT=os.environ.get("EP03_ROOT",os.path.expanduser("~/workspace/ai-automation/circuit-wire/ep03-eta-rl"))
OUT=os.environ.get("EP03_OUT",f"{ROOT}/render/final"); SEG=f"{OUT}/seg"; os.makedirs(SEG,exist_ok=True)
lines=json.load(open(f"{ROOT}/voice/cure1400/TIMING-cure1400.json"))['lines']
TOTAL=round(lines[-1]['episode_end_s'],3)
import hashlib
ASS_SHA="237ba72116d97da34a412d46760d845cb2dd25a168d3381c4ade071444c1374c"
_ass_p=f"{ROOT}/render/cure1721/captions-cure1721.ass"
assert hashlib.sha256(open(_ass_p,"rb").read()).hexdigest()==ASS_SHA,"ASS sha mismatch SEND_BACK"
ass=open(_ass_p).read()
ass=ass.replace(",1,3,1,2,60,60,48,1",",3,2,0,2,60,60,48,1").replace("&H64000000","&H40000000")
assert ",3,2,0,2,60,60,48,1" in ass
header=ass.split("[Events]")[0]+"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
events=[ln.split(",",9) for ln in ass.splitlines() if ln.startswith("Dialogue:")]
assert ',.' not in ass, 'punctuation leakage ,. in captions SEND_BACK'
assert all(',.' not in l['text'] for l in lines), 'punctuation leakage ,. in spoken lines SEND_BACK'
def ts(s):
 h,m,sec=s.split(":"); return int(h)*3600+int(m)*60+float(sec)
def fmt(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
FONT=f"{ROOT}/render/final/fonts/DejaVuSans-Bold.ttf"
# cue: (source file, start_s, credit, headline)
SRC={
"C01":("src-efeS9AczbTk.mp4",45,"Yuke Zhu SURREAL","24% TO 76%"),
"C02":("src-efeS9AczbTk.mp4",20,"Yuke Zhu SURREAL","UNSEEN, IN SIMULATION"),
"C03":("src-og4c1urBoqA.mp4",122,"Stephen James RLBench","THE CIRCUIT WIRE"),
"C04":("src-og4c1urBoqA.mp4",133.5,"Stephen James RLBench","DEC 26, 00:41 ET"),
"C05":("src-8morJEViRoM.mp4",10,"Simon Bogh Franka sim","27B, STEP 436"),
"C06":("src-og4c1urBoqA.mp4",45,"Stephen James RLBench","EYES + BODY STATE"),
"C07":("src-8morJEViRoM.mp4",37,"Simon Bogh Franka sim","CLEAN MCP PLUG"),
"C08":("src-EWaBPuqieeA.mp4",30,"Manriquez Franka RL","VERIFIED REWARD"),
"C09":("src-og4c1urBoqA.mp4",157,"Stephen James RLBench","190/250 UNSEEN"),
"C10":("src-og4c1urBoqA.mp4",13.5,"Stephen James RLBench","WHY UNSEEN MATTERS"),
"C11":("src-og4c1urBoqA.mp4",102,"Stephen James RLBench","438 TASKS, 79.27%"),
"C12":("src-og4c1urBoqA.mp4",52,"Stephen James RLBench","STRONG NEAR TRAINING"),
"C13":("src-yMUOEfq5Mf8.mp4",5,"Caio Barros cloth sim","KITCHEN: 60.85%"),
"C14":("src-QpVb_uPA5v8.mp4",5,"Robotics Center Silicon Valley","CALLER: DANA"),
"C15":("src-8morJEViRoM.mp4",25,"Simon Bogh Franka sim","BUYING THE EXPERIMENT"),
"C16":("src-efeS9AczbTk.mp4",204,"Yuke Zhu SURREAL","CLAIMED vs TESTED"),
"C17":("src-a_tXcmEeGxo.mp4",42,"NVIDIA","55GB CATCH"),
"C18":("src-a_tXcmEeGxo.mp4",60,"NVIDIA","SERVER-CLASS ONLY"),
"C19":("src-efeS9AczbTk.mp4",169,"Yuke Zhu SURREAL","ABLATION HONESTY"),
"C20":("src-8morJEViRoM.mp4",0,"Simon Bogh Franka sim","PROMPTS CARRY WEIGHT"),
"C21":("src-QpVb_uPA5v8.mp4",20,"Robotics Center Silicon Valley","DUAL-ARM: 66%"),
"C22":("src-og4c1urBoqA.mp4",71,"Stephen James RLBench","HALFWAY RECAP"),
"C23":("src-QpVb_uPA5v8.mp4",35,"Robotics Center Silicon Valley","CALLER: MARCUS"),
"C24":("src-QpVb_uPA5v8.mp4",50,"Robotics Center Silicon Valley","NOT ON MY FLOOR"),
"C25":("src-slwUiRT_IJQ.mp4",15,"RoboticsLabSapienza","SAFETY ENVELOPE"),
"C26":("src-efeS9AczbTk.mp4",110,"Yuke Zhu SURREAL","WHAT CONVINCES?"),
"C27":("src-8morJEViRoM.mp4",55,"Simon Bogh Franka sim","3 PROOFS NEEDED"),
"C28":("src-efeS9AczbTk.mp4",140,"Yuke Zhu SURREAL","OPEN vs CLOSED"),
"C29":("src-8morJEViRoM.mp4",70,"Simon Bogh Franka sim","THE EXPERIMENT ESCAPED"),
"C30":("src-efeS9AczbTk.mp4",153.7,"Yuke Zhu SURREAL","COUNT DENOMINATORS"),
"C31":("src-yMUOEfq5Mf8.mp4",35,"Caio Barros cloth sim / OmniSimulate","CONTACT-RICH = HARD"),
"C32":("src-efeS9AczbTk.mp4",217.5,"Yuke Zhu SURREAL","SIGNAL, NOT RESULT"),
"C33":("src-EWaBPuqieeA.mp4",150,"Manriquez Franka RL","3 FLIP TRIGGERS"),
"C34":("src-8morJEViRoM.mp4",113.5,"Simon Bogh Franka sim","PLAN FOR BOTH"),
"C35":("src-8morJEViRoM.mp4",88,"Simon Bogh Franka sim","THAT'S THE WIRE"),
}
WIN={'C13': (13.0, 'once'), 'C07': (17.0, 'once'), 'C11': (18.8, 'once'), 'C14': (13.0, 'once'), 'C15': (11.8, 'once'), 'C22': (18.6, 'once'), 'C30': (15.2, 'once'), 'C34': (14.4, 'once'), 'C02': (7.0, 'loop'), 'C04': (18.6, 'once'), 'C09': (18.5, 'once'), 'C10': (14.899999999999999, 'once'), 'C12': (18.799999999999997, 'once'), 'C16': (10.0, 'loop'), 'C17': (12.6, 'once'), 'C18': (14.9, 'once'), 'C19': (17.5, 'once'), 'C20': (15.7, 'once'), 'C25': (16.7, 'once'), 'C26': (11.2, 'once'), 'C28': (11.4, 'once'), 'C32': (6.0, 'loop'), 'C35': (16.200000000000003, 'once')}
jobs=[]
for i,l in enumerate(lines):
 cue=l['cue']
 start=0.0 if i==0 else (lines[i-1]['episode_end_s']+l['episode_start_s'])/2
 end=TOTAL if i==len(lines)-1 else (l['episode_end_s']+lines[i+1]['episode_start_s'])/2
 dur=end-start; n=0; cap=f"{SEG}/{cue}.ass"
 with open(cap,"w") as f:
  f.write(header)
  for p in events:
   if start-0.01<=ts(p[1])<end:
    q=p.copy(); q[1]=fmt(max(0,ts(p[1])-start)); q[2]=fmt(min(dur,ts(p[2])-start)); q[4]=""; n+=1
    f.write(",".join(q)+"\n")
 src,src_start,cred,head=SRC[cue]
 open(f"{SEG}/{cue}.head.txt","w").write(head.replace("%",chr(92)+"%"))
 open(f"{SEG}/{cue}.credit.txt","w").write("Footage: "+cred)
 # FIT-CURE-1400 framing law: full-frame pad-to-16:9 ALL35, logo-crop retired,
 # no watermark/logo/credit removal. Changed cues trim exact window, loop/slow per specs.
 pre=""
 speed=1.25
 if cue in WIN:
  win,mode=WIN[cue]
  if mode=="pingpong":
   pre=f"trim=end={win},setpts=PTS-STARTPTS,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0,loop=loop=-1:size=51:start=0,setpts=N/(30*TB),zoompan=z='min(1+0.0009*on,1.45)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=3840x2160:fps=30,"
   speed=1.0
  elif mode=="loop":
   pre=f"trim=end={win},setpts=PTS-STARTPTS,fps=30,loop=loop=-1:size={int(win*30)}:start=0,setpts=N/(30*TB),"
   speed=1.0
  else:
   pre=f"trim=end={win},setpts=PTS-STARTPTS,"
   speed=max(0.85,min(1.35,dur/win))
 inset=0.82 if cue in ("C17","C18","C31") else 0.88 if cue in ("C08","C33","C34","C35") else 1.0
 vf=(f"{pre}split[bg][fg];[bg]scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,gblur=sigma=42,eq=brightness=-0.10:saturation=0.85[bgb];"
     f"[fg]scale=w='min(3840,iw*2160/ih)*{inset}':h='min(2160,ih*3840/iw)*{inset}':flags=lanczos[fgs];[bgb][fgs]overlay=(W-w)/2:(H-h)/2,"
     f"setpts={speed}*PTS,fps=30,eq=saturation=1.06:contrast=1.03,unsharp=5:5:0.3:5:5:0.0,setsar=1,format=yuv420p")
 vf+=",drawbox=x=0:y=h-170:w=iw:h=170:c=black@1.0:t=fill"
 vf+=(f",drawtext=fontfile={FONT}:textfile={SEG}/{cue}.credit.txt:fontsize=56:fontcolor=white:box=1:boxcolor=black@1.0:boxborderw=28:x=64:y=48"
      f",drawbox=x=0:y=h-560:w=iw:h=190:c=black@0.94:t=fill:enable='lt(t,{0 if cue=='C01' else 4.5})'"
      f",drawbox=x=0:y=h-560:w=iw:h=10:c=0xffb020@0.95:t=fill:enable='lt(t,{0 if cue=='C01' else 4.5})'"
      f",drawtext=fontfile={FONT}:textfile={SEG}/{cue}.head.txt:fontsize=104:fontcolor=white:x=140:y=h-505:enable='lt(t,{0 if cue=='C01' else 4.5})'")
 vf+=f",drawtext=fontfile={FONT}:text='Archive footage':fontsize=56:fontcolor=white:box=1:boxcolor=black@1.0:boxborderw=24:x=w-tw-64:y=48"
 if cue=="C01":
  vf+=(f",drawtext=fontfile={FONT}:text='24\\\\% - 76\\\\%':fontsize=340:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=44:x=(w-tw)/2:y=300:enable='between(t,0.3,3.6)'"
       f",drawtext=fontfile={FONT}:text='THE CIRCUIT WIRE':fontsize=170:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=32:x=(w-tw)/2:y=(h-th)/2:enable='between(t,6.6,7.94)'")
 if cue=="C02":
  open(f"{SEG}/C02.payoff.txt","w").write("UNSEEN TASKS, SIM ONLY")
  vf+=f",drawtext=fontfile={FONT}:textfile={SEG}/C02.payoff.txt:fontsize=150:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=36:x=(w-tw)/2:y=320:enable='between(t,0.3,4.4)'"
 if cue=="C11":
  vf+=(f",drawtext=fontfile={FONT}:text='438 TASKS':fontsize=130:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=36:x=(w-tw)/2:y=340:enable='between(t,5,14)'"
       f",drawtext=fontfile={FONT}:text='1736/2190 = 79.27 percent':fontsize=130:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=36:x=(w-tw)/2:y=540:enable='between(t,5,14)'")
 if cue=="C30":
  vf+=(f",drawtext=fontfile={FONT}:text='190/250 UNSEEN':fontsize=130:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=36:x=(w-tw)/2:y=340:enable='between(t,5,12)'"
       f",drawtext=fontfile={FONT}:text='0 REAL ROBOTS':fontsize=130:fontcolor=white:box=1:boxcolor=black@0.62:boxborderw=36:x=(w-tw)/2:y=540:enable='between(t,5,12)'")
 if cue=="C35":
  vf+=(f",drawbox=x=(iw-2400)/2:y=480:w=2400:h=900:c=black@0.78:t=fill:enable='gte(t,{dur-10:.2f})'"
       f",drawtext=fontfile={FONT}:text='THAT’S THE WIRE':fontsize=120:fontcolor=white:x=(w-tw)/2:y=600:enable='gte(t,{dur-10:.2f})'"
       f",drawtext=fontfile={FONT}:text='Like - Subscribe - Share':fontsize=120:fontcolor=white:x=(w-tw)/2:y=780:enable='gte(t,{dur-10:.2f})'"
       f",drawtext=fontfile={FONT}:text='Unseen passed, or sim mirage?':fontsize=120:fontcolor=white:x=(w-tw)/2:y=960:enable='gte(t,{dur-10:.2f})'"
       f",drawtext=fontfile={FONT}:text='Next Wire at half past':fontsize=120:fontcolor=white:x=(w-tw)/2:y=1140:enable='gte(t,{dur-10:.2f})'")
 if cue=="C25":  # FIT-2000: cover source burned-in caption strip (~11% h) under own caption band; no crop
  vf+=",drawbox=x=0:y=h-460:w=iw:h=460:c=black@1.0:t=fill"

 CARDS={"C04":("ETA-RL-27B - OPEN WEIGHTS","Apache 2.0 - Dec 26, 00:41 ET"),"C05":("27B - STEP 436","8 shards - ~55GB BF16"),"C07":("CLEAN MCP PLUG","5 open harnesses - optional SDK"),"C09":("190/250 UNSEEN = 76%","Base: 59/247 = 23.9%"),"C12":("LIBERO 86.92%","LIBERO Pro 81.25%"),"C13":("ROBOCASA KITCHEN 60.85%","47 tasks - weakest suite"),"C16":("CLAIMED 76% UNSEEN","TESTED: sim only - 0 real robots"),"C17":("55GB - SERVER GPU","Vendor animation - not a demo"),"C18":("DOWNLOADABLE","is not deployable - vendor animation"),"C19":("NO CRITERIA: 79.73%","Criteria are not the magic"),"C20":("RAW PROMPTS: 68.24%","Scaffolding carries weight"),"C21":("DUAL-ARM 66%","RoboTwin 2.0 - 50 tasks"),"C22":("24% TO 76% - SIM ONLY","Open weights - 0 physical robots"),"C25":("SAFETY ENVELOPE","Human supervision - validate in sim"),"C26":("WHAT CONVINCES?","An auditable test"),"C27":("3 PROOFS","Reproduce - physical arms - quantized"),"C29":("CLAIMED: robot brain","TESTED: simulator score"),"C32":("GENERALIZATION SIGNAL","Not a robot result"),"C33":("3 FLIP TRIGGERS","Reproduction - physical - quantized")}
 if cue in CARDS:
  _a,_b=CARDS[cue]
  vf+=(f",drawbox=x=(iw-2600)/2:y=420:w=2600:h=430:c=black@0.90:t=fill:enable='between(t,5,12)'"
       f",drawtext=fontfile={FONT}:text='{_a}':fontsize=118:fontcolor=white:x=(w-tw)/2:y=500:enable='between(t,5,12)'"
       f",drawtext=fontfile={FONT}:text='{_b}':fontsize=84:fontcolor=0xffb020:x=(w-tw)/2:y=660:enable='between(t,5,12)'")
 if cue in ("C14","C23"):
  _who="CALLER 1: DANA - ROBOTICS INVESTOR" if cue=="C14" else "CALLER 2: MARCUS - WAREHOUSE OPS"
  vf+=(f",drawbox=x=(iw-2800)/2:y=380:w=2800:h=240:c=black@0.94:t=fill:enable='between(t,0.3,6)'"
       f",drawtext=fontfile={FONT}:text='{_who}':fontsize=104:fontcolor=white:x=(w-tw)/2:y=445:enable='between(t,0.3,6)'")
 vf+=f",subtitles={cap}:fontsdir={ROOT}/render/final/fonts"
 out=f"{SEG}/{cue}.mp4"
 cmd=["ffmpeg","-nostdin","-y","-v","error","-stream_loop","-1","-ss",str(src_start),"-i",f"{ROOT}/references/{src}",
      "-t",f"{dur:.3f}","-frames:v",str(int(round(dur*30)) ),"-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-threads",os.environ.get("FFTHREADS","1"),
      "-crf","21","-maxrate","16M","-bufsize","32M","-r","30","-video_track_timescale","30000",out]
 jobs.append((cue,start,end,dur,n,cmd))
json.dump({"ass_sha256":ASS_SHA,"cues":[{"cue":j[0],"start":round(j[1],3),"dur":round(j[3],3),"captions":j[4],"src":SRC[j[0]][0],"src_start":SRC[j[0]][1],"credit":SRC[j[0]][2],"win":WIN.get(j[0]),"gradient_s":0} for j in jobs]},open(f"{OUT}/plan.json","w"),indent=1)
def valid(out,dur):
 if not(os.path.exists(out) and os.path.getsize(out)>200000): return False
 r=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",out],capture_output=True,text=True)
 try: return abs(float(r.stdout.strip())-dur)<0.6
 except Exception: return False
def run(j):
 cue,dur,cmd=j[0],j[3],j[5]
 if valid(cmd[-1],dur): print("skip-valid",cue,flush=True); return cue
 for a in (1,2,3):
  print("render",cue,a,flush=True)
  r=subprocess.run(cmd,capture_output=True,text=True)
  if valid(cmd[-1],dur): print("done",cue,os.path.getsize(cmd[-1]),flush=True); return cue
  print("fail",cue,a,r.returncode,r.stderr[-400:],flush=True)
 return cue+"-FAILED"
if __name__=="__main__":
 sel=jobs
 if len(sys.argv)>1 and sys.argv[1]!="--all": sel=[j for j in jobs if j[0] in sys.argv[1].split(",")]
 with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS","4"))) as ex: res=list(ex.map(run,sel))
 print("SEGMENTS",res,flush=True)
 if any("FAILED" in r for r in res): sys.exit(1)
