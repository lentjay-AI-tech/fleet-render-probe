#!/usr/bin/env python3
"""GH render: Evil Morty Short revoice exact 2160x3840, same Pool visuals retimed."""
import json,re,subprocess,hashlib,pathlib,time,os
BASE=pathlib.Path(__file__).resolve().parent; WORK=BASE/"work"; WORK.mkdir(exist_ok=True)
W,H=2160,3840
SEGS=[("7JXomLN8YUU",4.0,6.52),("7JXomLN8YUU",12.22,6.14),("C22GV3UDR8Q",2.0,6.65),
      ("C22GV3UDR8Q",10.35,7.04),("C22GV3UDR8Q",19.09,6.84),("vVvqnRSdfTM",2.0,6.51),
      ("j8wsKtbZ6Ac",4.0,7.09),("vVvqnRSdfTM",10.21,5.79),("7JXomLN8YUU",20.06,4.94)]
def run(c):
    r=subprocess.run(c,capture_output=True,text=True)
    if r.returncode: raise RuntimeError(f"{c[0]} rc={r.returncode} {r.stderr[-600:]}")
    return r
def dur(p): return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]).stdout)
def at(t):
    h=int(t//3600);m=int(t%3600//60);s=t%60;return f"{h}:{m:02d}:{s:05.2f}"
def parse(t):
    h,m,s=t.split(":"); return int(h)*3600+int(m)*60+float(s)
voice=BASE/"voice-14lufs.opus"; total=dur(voice)
starts=[0.0]
for _,_,d in SEGS[:-1]: starts.append(starts[-1]+d)
ass_lines=(BASE/"short-revoice.ass").read_text().splitlines()
segfiles=[]
for i,(sid,start,need) in enumerate(SEGS):
    sec=BASE/f"sec{i:02d}.mp4"
    for attempt in range(4 if not sec.exists() else 0):
        try:
            run(["yt-dlp","--no-playlist","-f","bv*[height<=1080][ext=mp4]/bv*[height<=1080]/best[height<=1080]",
                 "--download-sections",f"*{start:.2f}-{start+need:.2f}","--force-keyframes-at-cuts",
                 "-o",str(sec),f"https://www.youtube.com/watch?v={sid}"]); break
        except Exception as e:
            print("retry",i,attempt,str(e)[-150:],flush=True); time.sleep(15)
            for p in WORK.glob(sec.name+"*"): p.unlink()
    segass=WORK/f"seg{i:02d}.ass"; out_lines=[]
    for ln in ass_lines:
        if ln.startswith("Dialogue:"):
            parts=ln.split(",",9); a,b=parse(parts[1])-starts[i],parse(parts[2])-starts[i]
            if b<=0 or a>=need: continue
            parts[1]=at(max(a,0)); parts[2]=at(min(b,need)); ln=",".join(parts)
        out_lines.append(ln)
    segass.write_text("\n".join(out_lines))
    segout=WORK/f"finalseg{i:02d}.mp4"; segfiles.append(segout)
    run(["ffmpeg","-y","-v","error","-i",str(sec),"-vf",
         f"trim=duration={need:.3f},setpts=PTS-STARTPTS,fps=30,crop=ih*9/16:ih,scale={W}:{H}:flags=lanczos,unsharp=5:5:0.6,setsar=1,subtitles={segass}",
         "-an","-c:v","libx264","-preset","ultrafast","-crf","21","-maxrate","16000k","-bufsize","32000k",
         "-pix_fmt","yuv420p","-r","30",str(segout)])
    print("seg",i+1,sid,segout.stat().st_size,flush=True)
lst=WORK/"concat.txt"; lst.write_text("\n".join(f"file '{f}'" for f in segfiles))
out=BASE/"final-evil-morty-short-revoice-2160x3840.mp4"
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(lst),"-i",str(voice),
     "-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000",
     "-shortest","-movflags","+faststart",str(out)])
probe=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out)]).stdout)
vs=[s for s in probe["streams"] if s["codec_type"]=="video"][0]
assert (vs["width"],vs["height"])==(W,H),vs
loud=subprocess.run(["ffmpeg","-hide_banner","-i",str(out),"-af","loudnorm=I=-14:TP=-1:print_format=json","-f","null","-"],capture_output=True,text=True)
lm=json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}',loud.stderr,re.S)[-1])
# contact sheet for judge
run(["ffmpeg","-y","-v","error","-i",str(out),"-vf","fps=1/6,scale=270:480,tile=5x2","-frames:v","1",str(BASE/"contact.jpg")])
packet={"file":out.name,"dur":round(dur(out),2),"size":out.stat().st_size,
 "sha256":hashlib.sha256(out.read_bytes()).hexdigest(),"width":vs["width"],"height":vs["height"],
 "fps":vs.get("r_frame_rate"),"lufs":float(lm["input_i"]),"true_peak":float(lm["input_tp"]),
 "segments":SEGS}
(BASE/"packet-gh.json").write_text(json.dumps(packet,indent=1))
print(json.dumps(packet,indent=1)); print("GH RENDER DONE")
