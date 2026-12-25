#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.parse
os.chdir(os.path.dirname(os.path.abspath(__file__)))
tok = json.loads(os.environ["YT_TOKEN_U10MT_JSON"]) if os.environ.get("YT_TOKEN_U10MT_JSON") else json.load(open(os.path.expanduser("~/workspace/youtube-tokens/token_u10mt.json")))
def post(url, data, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST")
    with urllib.request.urlopen(req) as r:
        return r.status, dict(r.headers), r.read()
# refresh
body = urllib.parse.urlencode({k: tok[k] for k in ("client_id", "client_secret", "refresh_token") if k in tok} | {"grant_type": "refresh_token"}).encode()
_, _, raw = post(tok.get("token_uri", "https://oauth2.googleapis.com/token"), body,
                 {"Content-Type": "application/x-www-form-urlencoded"})
access = json.loads(raw)["access_token"]
H = {"Authorization": f"Bearer {access}"}
def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())
ch = get("https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true")
print("CHANNEL", [(c["id"], c["snippet"]["title"]) for c in ch.get("items", [])])
title = "It Read My Pen. The Astra Tests That Actually Held Up"
# dedupe exact title on channel
q = urllib.parse.urlencode({"part": "snippet", "forMine": "true", "type": "video", "q": title, "maxResults": 10})
res = get(f"https://www.googleapis.com/youtube/v3/search?{q}")
for it in res.get("items", []):
    print("EXISTING", it["id"].get("videoId"), it["snippet"]["title"])
    if it["snippet"]["title"] == title:
        print("DUPLICATE_HOLD"); sys.exit(3)
desc = open("description.txt").read()
meta = {"snippet": {"title": title, "description": desc, "tags": ["GPT-6.3 Astra", "Astra tested", "claim vs tested", "AI news"],
                    "categoryId": "28"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
size = os.path.getsize("final-4k.mp4")
req = urllib.request.Request(
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
    data=json.dumps(meta).encode(), method="POST",
    headers={**H, "Content-Type": "application/json", "X-Upload-Content-Length": str(size),
             "X-Upload-Content-Type": "video/mp4"})
with urllib.request.urlopen(req) as r:
    session = r.headers["Location"]
print("SESSION ok size", size)
with open("final-4k.mp4", "rb") as f:
    data = f.read()
req = urllib.request.Request(session, data=data, method="PUT",
                             headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
with urllib.request.urlopen(req) as r:
    vid = json.loads(r.read())
print("VIDEO", vid["id"], vid["status"])
vid_id = vid["id"]
# thumbnail
req = urllib.request.Request(
    f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid_id}",
    data=open("thumb.jpg", "rb").read(), method="POST",
    headers={**H, "Content-Type": "image/jpeg"})
with urllib.request.urlopen(req) as r:
    print("THUMB", r.status)
# captions
cap_meta = {"snippet": {"videoId": vid_id, "language": "en", "name": "English", "isDraft": False}}
boundary = "----truths2boundary"
srt = open("captions.srt", "rb").read()
payload = (f"--{boundary}\r\nContent-Type: application/json\r\n\r\n".encode() + json.dumps(cap_meta).encode() +
           f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + srt +
           f"\r\n--{boundary}--\r\n".encode())
req = urllib.request.Request(
    "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet",
    data=payload, method="POST",
    headers={**H, "Content-Type": f"multipart/related; boundary={boundary}"})
with urllib.request.urlopen(req) as r:
    print("CAPTIONS", r.status, json.loads(r.read()).get("id"))
print("LINK https://youtu.be/" + vid_id)
