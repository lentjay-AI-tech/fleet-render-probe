import json,os,subprocess,hashlib
B=os.path.dirname(os.path.abspath(__file__))
bundle=json.load(open(os.path.join(B,"bundle.json"))); segs=bundle["segs"]; total=bundle["total"]
os.makedirs(os.path.join(B,"work"),exist_ok=True); W=os.path.join(B,"work")
def run(cmd): print("+"," ".join(map(str,cmd))[:200],flush=True); subprocess.run(cmd,check=True)
def dur(f): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))
# circles overlay PNG
from PIL import Image,ImageDraw,ImageFont
im=Image.new("RGBA",(760,760),(0,0,0,0)); d=ImageDraw.Draw(im)
for r,col,lab in [(350,(255,255,255,255),"OUTER: PUBLISH"),(240,(255,210,0,255),"MIDDLE: EARNED"),(130,(235,30,25,255),"INNER: NEVER")]:
 d.ellipse([380-r,380-r,380+r,380+r],outline=col,width=10)
try: f=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",40)
except: f=ImageFont.load_default()
d.text((380,345),"INNER",font=f,fill=(235,30,25,255),anchor="mm")
d.text((380,395),"NEVER",font=f,fill=(235,30,25,255),anchor="mm")
d.text((380,155),"MIDDLE: EARNED",font=f,fill=(255,210,0,255),anchor="mm")
d.text((380,45),"OUTER: PUBLISH",font=f,fill=(255,255,255,255),anchor="mm")
im.save(os.path.join(W,"circles.png"))
seg_files=[]
for i,s in enumerate(segs):
 clip=os.path.join(W,f"c{i:02d}.mp4")
 if not (os.path.exists(clip) and os.path.getsize(clip)>200000):
  run(["curl","-sL","-C","-","--retry","10","--retry-all-errors","-A","Mozilla/5.0","-o",clip,s["url"]])
 print(i,s["label"],os.path.getsize(clip),round(dur(clip),1),flush=True)
 sf=os.path.join(W,f"seg{i:02d}.mp4"); seg_files.append(sf)
 vf="scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=24,setsar=1,format=yuv420p"
 if i==16:
  run(["ffmpeg","-y","-v","error","-stream_loop","-1","-t",str(s["dur"]),"-i",clip,"-loop","1","-t",str(s["dur"]),"-i",os.path.join(W,"circles.png"),
   "-filter_complex",f"[0:v]{vf}[bg];[1:v]scale=760:760[ov];[bg][ov]overlay=W-w-60:(H-h)/2[v]","-map","[v]","-an",
   "-c:v","libx264","-preset","veryfast","-crf","18",sf])
 else:
  run(["ffmpeg","-y","-v","error","-stream_loop","-1","-t",str(s["dur"]),"-i",clip,"-an","-vf",vf,
   "-c:v","libx264","-preset","veryfast","-crf","18",sf])
lst=os.path.join(W,"segs.txt"); open(lst,"w").write("".join(f"file '{x}'\n" for x in seg_files))
concat=os.path.join(W,"concat.mp4")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-c","copy",concat])
print("concat dur",dur(concat))
# voice loudnorm 2-pass -14
voice_in=os.path.join(B,"voice.opus"); voice=os.path.join(W,"voice.wav")
m=subprocess.run(["ffmpeg","-i",voice_in,"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
stats=json.loads(m.stderr[m.stderr.rfind("{"):m.stderr.rfind("}")+1]); print("loudnorm in",stats)
ln=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
 f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}:linear=false,aresample=48000,alimiter=limit=0.78")
run(["ffmpeg","-y","-v","error","-i",voice_in,"-af",ln,"-ac","2",voice])
out1080=os.path.join(W,"video-1080p.mp4")
run(["ffmpeg","-y","-v","error","-i",concat,"-i",voice,"-vf",f"ass={os.path.join(B,'caps.ass')}",
 "-map","0:v","-map","1:a","-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","192k",
 "-t",str(total),"-movflags","+faststart",out1080])
out4k=os.path.join(B,"video-4k.mp4")
run(["ffmpeg","-y","-v","error","-i",out1080,"-vf","scale=3840:2160:flags=lanczos","-c:v","libx264",
 "-preset","faster","-crf","20","-c:a","copy","-movflags","+faststart",out4k])
# measure loudness + contact sheet
m=subprocess.run(["ffmpeg","-i",out4k,"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
meas=json.loads(m.stderr[m.stderr.rfind("{"):m.stderr.rfind("}")+1]); print("loudness out",meas)
frames=[]
for t in range(2,int(total),8):
 fr=os.path.join(W,f"fr{t:03d}.jpg"); frames.append((t,fr))
 subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",out1080,"-frames:v","1","-vf","scale=426:240",fr],check=True)
sheet=Image.new("RGB",(426*4,270*((len(frames)+3)//4)),"black"); dd=ImageDraw.Draw(sheet)
for i,(t,fr) in enumerate(frames):
 X,Y=(i%4)*426,(i//4)*270; sheet.paste(Image.open(fr).convert("RGB"),(X,Y)); dd.text((X+6,Y+244),f"{t}s",fill="yellow")
sheet.save(os.path.join(B,"contact-sheet.jpg"),quality=85)
sha=hashlib.sha256(open(out4k,"rb").read()).hexdigest()
json.dump({"duration_s":round(dur(out4k),2),"size":os.path.getsize(out4k),"sha256":sha,
 "loudness":meas,"segments":len(segs),"distinct_clips":len({s['url'] for s in segs})},
 open(os.path.join(B,"render.json"),"w"),indent=1)
print("DONE",out4k,os.path.getsize(out4k),sha)
