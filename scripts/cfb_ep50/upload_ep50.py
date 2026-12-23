#!/usr/bin/env python3
"""Ep50 upload: dedupe scan, private+publishAt, thumb, captions, playlist, AI YES, verify."""
import json, os, sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession

WORK = os.environ.get("WORK", "work/a")
pkg = json.load(open(f"{WORK}/ep50-upload-package.json"))
qc = json.load(open(f"{WORK}/qc.json"))
print("QC", qc)
assert qc["asr_ratio"] >= 0.90, "ASR gate"
assert abs(float(qc["loudness_I"]) + 14) <= 1.0, "loudness gate"
assert float(qc["true_peak"]) <= -1.0, "TP gate"
tok = json.loads(os.environ["YT_TOKEN_CFB_JSON"])
s = AuthorizedSession(Credentials.from_authorized_user_info(tok))
API = "https://www.googleapis.com/youtube/v3"
_r=s.get(f"{API}/channels", params={"part":"snippet,contentDetails","mine":"true"}); print("channels",_r.status_code,_r.text[:500]); ch=_r.json()["items"][0]
print("channel", ch["id"], ch["snippet"]["title"])
assert ch["id"] == pkg["channel_id"]
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
titles, page = [], None
while True:
    p = {"part":"snippet","playlistId":uploads,"maxResults":50}
    if page: p["pageToken"] = page
    d = s.get(f"{API}/playlistItems", params=p).json()
    for it in d.get("items", []): titles.append((it["snippet"]["title"], it["snippet"]["resourceId"]["videoId"]))
    page = d.get("nextPageToken")
    if not page: break
print("uploads scanned", len(titles))
dup = [t for t in titles if t[0].strip().lower() == pkg["title"].strip().lower() or "harts dressed ohio" in t[0].lower()]
print("dupes", dup)
if dup:
    json.dump({"video_id": dup[0][1], "duplicate_guard": True}, open("result-ep50.json","w"))
    print("DUPLICATE GUARD - no upload"); sys.exit(0)

video = f"{WORK}/final-ep50-4k.mp4"; size = os.path.getsize(video)
meta = {"snippet": {"title": pkg["title"], "description": pkg["description"], "tags": pkg["tags"],
                    "categoryId": pkg["category_id"], "defaultLanguage": "en"},
        "status": {"privacyStatus": "private", "publishAt": pkg["publishAt"], "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True, "embeddable": True}}
r = s.post("https://www.googleapis.com/upload/youtube/v3/videos",
           params={"part":"snippet,status","uploadType":"resumable"},
           headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4",
                    "Content-Type": "application/json"}, json=meta)
print("session", r.status_code); r.raise_for_status()
loc = r.headers["Location"]
with open(video, "rb") as f:
    up = s.put(loc, data=f, headers={"Content-Type":"video/mp4","Content-Length":str(size)})
print("upload", up.status_code, up.text[:300]); up.raise_for_status()
vid = up.json()["id"]; print("VIDEO_ID", vid)
# thumbnail (downscale copy if >2MB handled in packet: use as-is, API accepts <=2MB; shrink via PIL if needed)
thumb = f"{WORK}/ep50-harts-thumbnail-final.jpg"
if os.path.getsize(thumb) > 1_900_000:
    from PIL import Image
    im = Image.open(thumb); im.thumbnail((1920,1080)); im.save("/tmp/thumb.jpg", quality=88); thumb = "/tmp/thumb.jpg"
with open(thumb, "rb") as f:
    tr = s.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                params={"videoId": vid, "uploadType": "media"},
                headers={"Content-Type":"image/jpeg"}, data=f.read())
print("thumb", tr.status_code, tr.text[:200])
# captions
cap_meta = {"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}}
srt = open(f"{WORK}/ep50-captions.srt","rb").read()
cr = s.post("https://www.googleapis.com/upload/youtube/v3/captions",
            params={"part":"snippet","uploadType":"resumable"},
            headers={"X-Upload-Content-Length": str(len(srt)), "X-Upload-Content-Type":"application/octet-stream",
                     "Content-Type":"application/json"}, json=cap_meta)
print("cap session", cr.status_code, cr.text[:200])
if cr.status_code == 200:
    cu = s.put(cr.headers["Location"], data=srt, headers={"Content-Type":"application/octet-stream"})
    print("captions", cu.status_code, cu.text[:200])
# playlist
pr = s.post(f"{API}/playlistItems", params={"part":"snippet"},
            json={"snippet": {"playlistId": pkg["playlist_id"],
                              "resourceId": {"kind":"youtube#video","videoId":vid}}})
print("playlist", pr.status_code, pr.text[:200])
# AI disclosure update + verify
v = s.get(f"{API}/videos", params={"part":"snippet,status,contentDetails","id":vid}).json()["items"][0]
upd = {"id": vid, "snippet": v["snippet"], "status": v["status"]}
upd["status"]["containsSyntheticMedia"] = True
ur = s.put(f"{API}/videos", params={"part":"snippet,status"}, json=upd)
print("ai update", ur.status_code, ur.text[:200])
v = s.get(f"{API}/videos", params={"part":"snippet,status,contentDetails","id":vid}).json()["items"][0]
caps = s.get(f"{API}/captions", params={"part":"snippet","videoId":vid}).json()
res = {"video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
       "privacy": v["status"].get("privacyStatus"), "publishAt": v["status"].get("publishAt"),
       "madeForKids": v["status"].get("madeForKids"), "duration": v["contentDetails"].get("duration"),
       "thumbnails": list(v["snippet"].get("thumbnails", {}).keys()),
       "captions": [c["snippet"].get("language") for c in caps.get("items", [])],
       "playlist_status": pr.status_code, "thumb_status": tr.status_code}
json.dump(res, open("result-ep50.json","w"), indent=1)
print("RESULT", json.dumps(res))
