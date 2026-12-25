import json,os,subprocess,sys
group=sys.argv[1]
QUERIES={
 "a":["n8n telegram bot workflow tutorial","n8n workflow canvas nodes explained official"],
 "b":["Google AI Studio Gemini API key tutorial","Gemini AI chat prompt demo google"],
 "c":["person texting phone couch free stock footage","hands typing laptop close up free stock footage"],
 "d":["video editing timeline close up stock footage","sorting photos files desk stock footage","server room data center stock footage"],
 "e":["Google Drive folders organizing files tutorial","AI agent workflow automation explained animation"],
}
os.makedirs("src",exist_ok=True); os.makedirs("sheets",exist_ok=True)
meta=[]
for q in QUERIES[group]:
    r=subprocess.run(["yt-dlp","--flat-playlist","-J",f"ytsearch20:{q}"],capture_output=True,text=True)
    try: entries=json.loads(r.stdout).get("entries",[])
    except Exception: entries=[]
    meta.append({"query":q,"top20":[{"id":e.get("id"),"title":e.get("title"),"channel":e.get("channel"),"duration":e.get("duration"),"views":e.get("view_count")} for e in entries]})
    print(q,len(entries),flush=True)
    picked=0
    for e in entries:
        if picked>=3: break
        d=e.get("duration") or 9999
        if d<8 or d>900: continue
        vid=e["id"]; out=f"src/{vid}.mp4"
        if not os.path.exists(out):
            rr=subprocess.run(["yt-dlp","-q","--no-warnings","-N","8","-f","bv*[height<=720][protocol*=m3u8]/bv*[height<=720]","-o",out,f"https://www.youtube.com/watch?v={vid}"],capture_output=True,text=True)
            print("dl",vid,rr.returncode,rr.stderr[-200:],flush=True)
        if os.path.exists(out) and os.path.getsize(out)>200000:
            picked+=1
            # frames every 8s, labeled, tiled sheets of 24
            subprocess.run(["ffmpeg","-y","-v","error","-i",out,"-vf","fps=1/8,scale=384:216,drawtext=text='%{pts\\:hms}':x=8:y=8:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.7","-q:v","5",f"sheets/{vid}-%03d.jpg"])
            frames=sorted(f for f in os.listdir("sheets") if f.startswith(vid+"-"))
            for i in range(0,len(frames),24):
                chunk=frames[i:i+24]
                lst="sheets/list.txt"; open(lst,"w").write("".join(f"file '{f}'\n" for f in chunk))
                subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-vf","tile=6x4:margin=4:padding=4","-frames:v","1",f"sheets/SHEET-{vid}-{i//24}.jpg"],cwd=".")
            for f in frames: os.remove(f"sheets/{f}")
            meta.append({"downloaded":vid,"title":e.get("title"),"channel":e.get("channel"),"duration":d,"query":q})
json.dump(meta,open(f"sheets/meta-{group}.json","w"),indent=1)
print("DONE",group,os.listdir("sheets"))
