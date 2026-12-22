import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def run(cmd,check=True):
    r=subprocess.run(cmd,capture_output=True,text=True)
    print(" ".join(cmd[:6]),r.returncode,flush=True)
    if check and r.returncode: print(r.stdout[-1500:],r.stderr[-1500:]); sys.exit(1)
    return r
os.makedirs("probe",exist_ok=True)
# metadata searches for consistent second source
meta={}
for q in ["Superbook Let My People Go plagues","AnimatedWonder Kids Moses ten plagues",
          "Bible Animations ten plagues Egypt","Saddleback Kids Moses plagues"]:
    r=run(["yt-dlp","--flat-playlist","--dump-json",f"ytsearch5:{q}"],check=False)
    rows=[]
    for line in r.stdout.splitlines():
        try:
            d=json.loads(line); rows.append({k:d.get(k) for k in ("id","title","channel","duration","view_count")})
        except Exception: pass
    meta[q]=rows; print(q,rows,flush=True)
json.dump(meta,open("probe/search-meta.json","w"),indent=1)
SOURCES={"bp":"https://www.youtube.com/watch?v=0uf-PgW7rqE",
         "cand1":"https://www.youtube.com/watch?v=IUruUO8TRCc"}
# add top superbook hit if any
for q,rows in meta.items():
    if "Superbook" in q and rows:
        SOURCES["superbook"]="https://www.youtube.com/watch?v="+rows[0]["id"]; break
info={}
for name,url in SOURCES.items():
    r=run(["yt-dlp","--dump-json","--no-playlist",url],check=False)
    if r.returncode==0:
        d=json.loads(r.stdout); info[name]={k:d.get(k) for k in ("id","title","channel","duration")}
    print(name,info.get(name),flush=True)
    run(["yt-dlp","--no-playlist","-f","bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]",
         "-o",f"probe/{name}.mp4",url],check=False)
json.dump(info,open("probe/source-info.json","w"),indent=1)
# labeled contact sheets every 2s, 8 cols
for name in SOURCES:
    src=f"probe/{name}.mp4"
    if not os.path.exists(src): print("MISSING",name); continue
    dur=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",src]))
    print(name,"dur",dur,flush=True)
    times=list(range(0,int(dur),2))
    cols,tw,th=8,320,200
    per=64
    for si in range(0,len(times),per):
        chunk=times[si:si+per]; rows=(len(chunk)+cols-1)//cols
        sheet=Image.new("RGB",(cols*tw,rows*th),(20,20,20)); d=ImageDraw.Draw(sheet)
        font=ImageFont.truetype(FONT,22)
        for j,t in enumerate(chunk):
            fr=f"probe/fr.jpg"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-ss",str(t),"-i",src,
                            "-frames:v","1","-vf","scale=320:180",fr],check=False)
            x,y=(j%cols)*tw,(j//cols)*th
            if os.path.exists(fr):
                try: sheet.paste(Image.open(fr).convert("RGB"),(x,y))
                except Exception: pass
            d.rectangle([x,y+180,x+tw,y+th],fill=(0,0,0))
            d.text((x+6,y+182),f"{t}s {t//60}:{t%60:02d}",font=font,fill=(255,220,0))
        out=f"probe/{name}-sheet{si//per}.jpg"; sheet.save(out,quality=72); print(out,flush=True)
print("PROBE DONE")
