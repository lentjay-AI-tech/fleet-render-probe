#!/usr/bin/env python3
"""Ep49 GitHub-side upload v2: dedupe exact title, private+publishAt, thumb,
captions, playlist, comment, read-back verify. Token from env secret only."""
import glob, json, os, time
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
WORK=os.environ.get("WORK","work/a")
pkg=json.load(open(glob.glob(f"{WORK}/*-upload-package-with-infomercial.json")[0]))
video=f"{WORK}/final-ep49-4k.mp4"; thumb=glob.glob(f"{WORK}/*-thumbnail-final.jpg")[0]
srt=glob.glob(f"{WORK}/ep49-captions-with-infomercial.srt")[0]
assert pkg["privacy"]=="private" and pkg["publishAt"]=="2026-12-28T01:00:00Z"
assert pkg["playlist_id"]=="PLT41D7aO35xQ" and pkg["ai_disclosure"] is True and pkg["made_for_kids"] is False
s=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_CFB_JSON"])))
r=s.get("https://www.googleapis.com/youtube/v3/channels",params={"part":"id,contentDetails","mine":"true"})
print("channels",r.status_code,r.text[:400],flush=True); r.raise_for_status()
ch=r.json()["items"][0]; assert ch["id"]==pkg["channel_id"],ch["id"]
uploads=ch["contentDetails"]["relatedPlaylists"]["uploads"]; page=None; n=0
while True:
    kw={"part":"snippet","playlistId":uploads,"maxResults":50}
    if page: kw["pageToken"]=page
    d=s.get("https://www.googleapis.com/youtube/v3/playlistItems",params=kw).json()
    for it in d.get("items",[]):
        n+=1; assert it["snippet"]["title"]!=pkg["title"],f"DUPLICATE {it['snippet']['resourceId']['videoId']}"
    page=d.get("nextPageToken")
    if not page: break
print("dedupe clean scanned",n,pkg["title"],pkg["publishAt"],flush=True)
size=os.path.getsize(video)
meta={"snippet":{"title":pkg["title"],"description":pkg["description"],"tags":pkg["tags"],
  "categoryId":pkg["category_id"],"defaultLanguage":"en"},
 "status":{"privacyStatus":"private","publishAt":pkg["publishAt"],"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
r=s.post("https://www.googleapis.com/upload/youtube/v3/videos",params={"uploadType":"resumable","part":"snippet,status"},
  headers={"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"video/mp4"},
  data=json.dumps(meta)); r.raise_for_status(); loc=r.headers["Location"]; vid=None
with open(video,"rb") as f:
    off=0
    while off<size:
        data=f.read(16*1024*1024); end=off+len(data)-1
        for attempt in range(6):
            try: r=s.put(loc,headers={"Content-Length":str(len(data)),"Content-Range":f"bytes {off}-{end}/{size}"},data=data,timeout=300); break
            except Exception as e: print("chunk retry",attempt,type(e).__name__,flush=True); time.sleep(15)
        if r.status_code in (200,201): vid=r.json()["id"]; break
        assert r.status_code==308,r.text[:300]; off=end+1
        print(f"{off/size*100:.0f}%",flush=True)
assert vid; print("UPLOAD_COMPLETE",vid,"https://www.youtube.com/watch?v="+vid,flush=True)
json.dump({"video_id":vid,"title":pkg["title"],"publishAt":pkg["publishAt"]},open("result-ep49.json","w"))
def retry(label,fn):
    for i in range(5):
        r=fn(); print(label,i+1,r.status_code,flush=True)
        if r.status_code<300: return r
        if r.status_code in (429,500,502,503) and i<4: time.sleep([60,180,300,600][i]); continue
        print(label,"FAILED pending",r.text[:200]); return r
img=open(thumb,"rb").read()
retry("thumbnail",lambda: s.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
  params={"videoId":vid},headers={"Content-Type":"image/jpeg"},data=img))
cap=open(srt,"rb").read(); b="----cfbboundary"
body=(f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
  f"{json.dumps({'snippet':{'videoId':vid,'language':'en','name':'','isDraft':False}})}\r\n"
  f"--{b}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()+cap+f"\r\n--{b}--".encode()
retry("captions",lambda: s.post("https://www.googleapis.com/upload/youtube/v3/captions",
  params={"uploadType":"multipart","part":"snippet"},headers={"Content-Type":f"multipart/related; boundary={b}"},data=body))
retry("playlist",lambda: s.post("https://www.googleapis.com/youtube/v3/playlistItems",params={"part":"snippet"},
  json={"snippet":{"playlistId":pkg["playlist_id"],"resourceId":{"kind":"youtube#video","videoId":vid}}}))
if pkg.get("comment_text"):
    retry("comment",lambda: s.post("https://www.googleapis.com/youtube/v3/commentThreads",params={"part":"snippet"},
      json={"snippet":{"videoId":vid,"topLevelComment":{"snippet":{"textOriginal":pkg["comment_text"]}}}}))
it=s.get("https://www.googleapis.com/youtube/v3/videos",params={"part":"snippet,status","id":vid}).json()["items"][0]
pl=s.get("https://www.googleapis.com/youtube/v3/playlistItems",
  params={"part":"snippet","playlistId":pkg["playlist_id"],"videoId":vid,"maxResults":5}).json()
print("VERIFY",json.dumps({"video_id":vid,"title":it["snippet"]["title"],"privacy":it["status"].get("privacyStatus"),
 "publishAt":it["status"].get("publishAt"),"madeForKids":it["status"].get("madeForKids"),
 "containsSyntheticMedia":it["status"].get("containsSyntheticMedia"),
 "thumbnails":list(it["snippet"].get("thumbnails",{}).keys()),
 "in_playlist":any(x["snippet"]["resourceId"]["videoId"]==vid for x in pl.get("items",[]))}),flush=True)
print("STUDIO-OWED paid promotion YES, end screen playlist+subscribe final20s, pin comment, AI toggle verify")
