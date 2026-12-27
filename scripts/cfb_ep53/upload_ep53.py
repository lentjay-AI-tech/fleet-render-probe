#!/usr/bin/env python3
"""Ep53 upload: private+publishAt, dedupe exact title, thumb/captions/playlist/AI YES, verify."""
import json, os, sys, time
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
W=os.environ.get("WORK","work/a")
pkg=json.load(open(f"{W}/ep53-upload-package-with-infomercial.json"))
# PREVENTION GATE 2026-12-26: defective pre-CTA-fix artifact (cta85) must
# never upload, incl. scheduled reruns pointing at the old render run.
assert pkg.get("cta_fix")=="2026-12-26-cta85-v1", "HOLD: artifact predates CTA fix, rebuild + fresh judge >90 every part required"
assert "Collapse Scorecard" in pkg["description"] and pkg["comment_text"].startswith("FREE first")
assert pkg.get("end_screen",{}).get("required") is True
assert pkg["privacy"]=="private" and pkg["publishAt"]=="2027-01-01T01:00:00Z"
assert pkg["ai_disclosure"] is True and pkg["made_for_kids"] is False and pkg["paid_promotion"] is True
video=f"{W}/final-ep53-4k.mp4"; thumb=f"{W}/ep53-thumbnail-final.jpg"; caps=f"{W}/ep53-captions-with-infomercial.srt"
for p in (video,thumb,caps): assert os.path.getsize(p)>1000,p
s=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_CFB_JSON"])))
r=s.get("https://www.googleapis.com/youtube/v3/channels",params={"part":"id,contentDetails","mine":"true"})
if not r.ok: print("CHANNELS_ERR",r.status_code,r.text[:600],flush=True)
r.raise_for_status()
ch=r.json()["items"][0]; assert ch["id"]==pkg["channel_id"],ch["id"]
uploads=ch["contentDetails"]["relatedPlaylists"]["uploads"]; page=None; n=0
while True:
    kw={"part":"snippet","playlistId":uploads,"maxResults":50}
    if page: kw["pageToken"]=page
    d=s.get("https://www.googleapis.com/youtube/v3/playlistItems",params=kw).json()
    for it in d.get("items",[]):
        n+=1
        assert it["snippet"]["title"]!=pkg["title"],f"DUPLICATE {it['snippet']['resourceId']['videoId']}"
    page=d.get("nextPageToken")
    if not page: break
print("dedupe scanned",n,"exact-title hits 0",flush=True)
size=os.path.getsize(video)
meta={"snippet":{"title":pkg["title"],"description":pkg["description"],"tags":pkg["tags"],
"categoryId":pkg["category_id"],"defaultLanguage":"en"},
"status":{"privacyStatus":"private","publishAt":pkg["publishAt"],
"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
r=s.post("https://www.googleapis.com/upload/youtube/v3/videos",
 params={"uploadType":"resumable","part":"snippet,status"},
 headers={"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Length":str(size),
 "X-Upload-Content-Type":"video/mp4"},data=json.dumps(meta)); r.raise_for_status()
loc=r.headers["Location"]; vid=None
with open(video,"rb") as f:
    off=0
    while off<size:
        data=f.read(8*1024*1024); end=off+len(data)-1
        r=s.put(loc,headers={"Content-Length":str(len(data)),"Content-Range":f"bytes {off}-{end}/{size}"},data=data)
        if r.status_code in (200,201): vid=r.json()["id"]; break
        assert r.status_code==308,r.text[:300]
        off=end+1; print(f"{off/size*100:.0f}%",flush=True)
assert vid; print("UPLOAD_COMPLETE",vid,"https://www.youtube.com/watch?v="+vid,flush=True)
json.dump({"video_id":vid,"url":"https://www.youtube.com/watch?v="+vid},open("result-ep53.json","w"))
def retry(label,fn):
    for i in range(5):
        r=fn(); print(label,i+1,r.status_code,flush=True)
        if r.status_code<300: return r
        if r.status_code in (429,500,502,503) and i<4: time.sleep([60,180,300,600][i]); continue
        print(label,"FAILED pending (never re-upload):",r.text[:200]); return r
retry("thumbnail",lambda:s.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
 params={"videoId":vid},headers={"Content-Type":"image/jpeg"},data=open(thumb,"rb").read()))
srt=open(caps,"rb").read(); b="----cfbboundary"
cap=json.dumps({"snippet":{"videoId":vid,"language":"en","name":"","isDraft":False}})
body=(f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{cap}\r\n"
 f"--{b}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()+srt+f"\r\n--{b}--".encode()
retry("captions",lambda:s.post("https://www.googleapis.com/upload/youtube/v3/captions",
 params={"uploadType":"multipart","part":"snippet"},
 headers={"Content-Type":f"multipart/related; boundary={b}"},data=body))
retry("playlist",lambda:s.post("https://www.googleapis.com/youtube/v3/playlistItems",
 params={"part":"snippet"},json={"snippet":{"playlistId":pkg["playlist_id"],
 "resourceId":{"kind":"youtube#video","videoId":vid}}}))
if pkg.get("comment_text"):
    retry("comment",lambda:s.post("https://www.googleapis.com/youtube/v3/commentThreads",
     params={"part":"snippet"},json={"snippet":{"videoId":vid,"topLevelComment":
     {"snippet":{"textOriginal":pkg["comment_text"]}}}}))
v=s.get("https://www.googleapis.com/youtube/v3/videos",params={"part":"snippet,status","id":vid}).json()["items"][0]
print("VERIFY",json.dumps({"id":vid,"title":v["snippet"]["title"],"privacy":v["status"].get("privacyStatus"),
"publishAt":v["status"].get("publishAt"),"madeForKids":v["status"].get("madeForKids"),
"thumbnails":list(v["snippet"].get("thumbnails",{}).keys())}),flush=True)
print("STUDIO-OWED paid promotion YES + end screen playlist/subscribe final20s + pin comment + AI toggle verify",vid)
