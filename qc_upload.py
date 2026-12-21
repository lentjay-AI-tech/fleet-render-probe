import os,json,subprocess,hashlib,pathlib,re,sys
mode=os.environ["MODE"]; meta=json.loads(os.environ["META_JSON"])
if mode=="yt-probe":
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    tok=json.loads(os.environ[meta.get("token_env","YT_TOKEN_JSON")])
    creds=Credentials(token=tok.get("token"),refresh_token=tok["refresh_token"],token_uri=tok["token_uri"],client_id=tok["client_id"],client_secret=tok["client_secret"],scopes=tok.get("scopes"))
    yt=build("youtube","v3",credentials=creds); out={}
    try: out["mine_channel"]=[(c["id"],c["snippet"]["title"]) for c in yt.channels().list(part="snippet",mine=True).execute().get("items",[])]
    except Exception as e: out["mine_channel"]=f"FAIL {e}"[:300]
    try: out["mine_playlists"]=[(c["id"],c["snippet"]["title"],c["snippet"]["channelId"],c["status"]["privacyStatus"]) for c in yt.playlists().list(part="snippet,status",mine=True,maxResults=50).execute().get("items",[])]
    except Exception as e: out["mine_playlists"]=f"FAIL {e}"[:300]
    try: out["target_playlist"]=[(c["id"],c["snippet"]["title"],c["snippet"]["channelId"],c["status"]["privacyStatus"]) for c in yt.playlists().list(part="snippet,status",id=meta["playlist"]).execute().get("items",[])]
    except Exception as e: out["target_playlist"]=f"FAIL {e}"[:300]
    try:
        _v=yt.videos().list(part="snippet,status",id=meta["video_id"]).execute().get("items",[])
        out["video"]=[(c["id"],c["snippet"]["channelId"],c["snippet"]["channelTitle"],c["status"]["privacyStatus"]) for c in _v]
        if _v: out["snippet"]={"title":_v[0]["snippet"]["title"],"description":_v[0]["snippet"]["description"],"tags":_v[0]["snippet"].get("tags",[]),"categoryId":_v[0]["snippet"].get("categoryId")}
    except Exception as e: out["video"]=f"FAIL {e}"[:300]
    pathlib.Path("qc-out").mkdir(exist_ok=True); pathlib.Path("qc-out/upload.json").write_text(json.dumps(out,indent=1)); print(json.dumps(out,indent=1),flush=True); sys.exit(0)
if mode=="thumb-playlist":
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    tok=json.loads(os.environ[meta.get("token_env","YT_TOKEN_JSON")])
    creds=Credentials(token=tok.get("token"),refresh_token=tok["refresh_token"],token_uri=tok["token_uri"],client_id=tok["client_id"],client_secret=tok["client_secret"],scopes=tok.get("scopes"))
    yt=build("youtube","v3",credentials=creds); vid=meta["video_id"]; out={"video_id":vid}
    # idempotency: check playlist membership first (quota-cheap list)
    try:
        items=yt.playlistItems().list(part="snippet",playlistId=meta["playlist"],videoId=vid,maxResults=5).execute().get("items",[])
        out["playlist_existing"]=len(items)
    except Exception as e:
        out["playlist_existing"]=f"FAIL {e}"[:300]; items=[]
    thumb=pathlib.Path("thumb.jpg")
    if thumb.exists():
        try: yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(str(thumb))).execute(); out["thumb"]="set"
        except Exception as e: out["thumb"]=f"FAIL {e}"[:300]
    else: out["thumb"]="MISSING"
    if meta.get("playlist") and not items:
        try: yt.playlistItems().insert(part="snippet",body={"snippet":{"playlistId":meta["playlist"],"resourceId":{"kind":"youtube#video","videoId":vid}}}).execute(); out["playlist"]="added"
        except Exception as e: out["playlist"]=f"FAIL {e}"[:300]
    elif items: out["playlist"]="already"
    pathlib.Path("qc-out").mkdir(exist_ok=True); pathlib.Path("qc-out/upload.json").write_text(json.dumps(out,indent=1)); print(json.dumps(out,indent=1),flush=True); sys.exit(0)
mp4s=sorted(pathlib.Path("src").rglob("*.mp4"),key=lambda p:p.stat().st_size,reverse=True)
cand=[p for p in mp4s if ("final" in p.name or "REBUILD" in p.name)]
v=cand[0] if cand else mp4s[0]
def run(c): return subprocess.run(c,capture_output=True,text=True)
pr=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_type,width,height","-of","json",str(v)]).stdout)
dur=float(pr["format"]["duration"]); sha=hashlib.sha256(v.read_bytes()).hexdigest()
lr=run(["ffmpeg","-hide_banner","-i",str(v),"-af","loudnorm=print_format=json","-f","null","-"])
m=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',lr.stderr,re.S); loud=json.loads(m[-1]) if m else {}
# contact sheet full-watch sampling every dur/25
pathlib.Path("qc-out").mkdir(exist_ok=True)
run(["ffmpeg","-y","-v","error","-i",str(v),"-vf",f"fps=25/{dur:.1f},scale=384:216,tile=5x5","-frames:v","1","qc-out/contact.jpg"])
# black/freeze detect
bd=run(["ffmpeg","-hide_banner","-i",str(v),"-vf","blackdetect=d=2:pix_th=0.10","-an","-f","null","-"])
blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",bd.stderr)
qc={"file":str(v),"sha256":sha,"bytes":v.stat().st_size,"duration_s":round(dur,2),"probe":pr,
 "loudness":{"lufs":float(loud.get("input_i",0)),"tp":float(loud.get("input_tp",0))},
 "black_segments":blacks,"title":meta["title"]}
pathlib.Path("qc-out/qc.json").write_text(json.dumps(qc,indent=1)); print(json.dumps(qc,indent=1),flush=True)
if mode!="upload": sys.exit(0)
# true-peak gate: single-pass loudnorm overshoots TP (Ep06 +0.69); gain-reduce until TP<=-1
src=v; loud={}
for gain in (0,-2,-4):
    fixed=pathlib.Path("fixed.mp4")
    af=f"loudnorm=I=-14:TP=-2:LRA=11,alimiter=limit=0.85,volume={gain}dB"
    r=run(["ffmpeg","-y","-v","error","-i",str(src),"-c:v","copy","-af",af,"-c:a","aac","-b:a","192k",str(fixed)])
    assert r.returncode==0, r.stderr[-500:]
    lr=run(["ffmpeg","-hide_banner","-i",str(fixed),"-af","loudnorm=print_format=json","-f","null","-"])
    m=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',lr.stderr,re.S); loud=json.loads(m[-1]) if m else {}
    print("TP gate gain",gain,loud.get("input_i"),loud.get("input_tp"),flush=True)
    if float(loud.get("input_tp",99))<=-1.0: break
assert float(loud.get("input_tp",99))<=-1.0, f"SEND_BACK true peak {loud.get('input_tp')}"
v=fixed; sha=hashlib.sha256(v.read_bytes()).hexdigest()
qc.update(sha256=sha,bytes=v.stat().st_size,loudness={"lufs":float(loud.get("input_i",0)),"tp":float(loud.get("input_tp",0))},audio_fix="loudnorm I=-14 TP=-2 alimiter gain-gate")
pathlib.Path("qc-out/qc.json").write_text(json.dumps(qc,indent=1)); print("FIXED",json.dumps(qc["loudness"]),sha,flush=True)
# YouTube upload
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
tok=json.loads(os.environ[meta.get("token_env","YT_TOKEN_JSON")])
creds=Credentials(token=tok.get("token"),refresh_token=tok["refresh_token"],token_uri=tok["token_uri"],client_id=tok["client_id"],client_secret=tok["client_secret"],scopes=tok.get("scopes"))
yt=build("youtube","v3",credentials=creds)
body={"snippet":{"title":meta["title"],"description":meta["description"],"tags":meta.get("tags",[]),"categoryId":"27"},
 "status":{"privacyStatus":"public","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
req=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(v),chunksize=8*1024*1024,resumable=True))
resp=None
while resp is None:
 st,resp=req.next_chunk(); print("upload",st.progress() if st else 1,flush=True)
vid=resp["id"]; print("VIDEO_ID",vid,"https://youtu.be/"+vid,flush=True)
out={"video_id":vid,"url":"https://youtu.be/"+vid,"sha256":sha,"title":meta["title"]}
thumb=pathlib.Path("thumb.jpg")
if thumb.exists():
 try: yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(str(thumb))).execute(); out["thumb"]="set"
 except Exception as e: out["thumb"]=f"FAIL {e}"[:300]
if meta.get("playlist"):
 try: yt.playlistItems().insert(part="snippet",body={"snippet":{"playlistId":meta["playlist"],"resourceId":{"kind":"youtube#video","videoId":vid}}}).execute(); out["playlist"]="added"
 except Exception as e: out["playlist"]=f"FAIL {e}"[:300]
pathlib.Path("qc-out/upload.json").write_text(json.dumps(out,indent=1)); print(json.dumps(out,indent=1))
