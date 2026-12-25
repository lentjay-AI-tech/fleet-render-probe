#!/usr/bin/env python3
"""Upload rebuilt CFB ep PRIVATE + 12h hold, full packaging, verify read-back.
Never touches scheduled originals (allow-listed ids only in duplicate scan)."""
import os, json, time, datetime, urllib.request
EP = os.environ["EP"]; ALLOW = set(os.environ["ALLOW_IDS"].split(","))
tok = json.loads(os.environ["YT_TOKEN_CFB_JSON"])
data = urllib.parse.urlencode({"client_id":tok["client_id"],"client_secret":tok["client_secret"],
    "refresh_token":tok["refresh_token"],"grant_type":"refresh_token"}).encode() if False else None
import urllib.parse
data = urllib.parse.urlencode({"client_id":tok["client_id"],"client_secret":tok["client_secret"],
    "refresh_token":tok["refresh_token"],"grant_type":"refresh_token"}).encode()
access = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://oauth2.googleapis.com/token", data=data)))["access_token"]
H = {"Authorization": f"Bearer {access}"}
def api(method, url, body=None, headers=None, raw=None):
    req = urllib.request.Request(url, method=method, data=raw if raw is not None else
        (json.dumps(body).encode() if body is not None else None),
        headers={**H, **(headers or {}), **({"Content-Type":"application/json"} if body is not None else {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            b = r.read(); return r.status, r.headers, (json.loads(b) if b and b[:1] in b"{" else b)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode()[:600]
pkg = json.load(open("ev/package-fixed.json"))
# duplicate scan: exact title, allow scheduled original only
st,_,ch = api("GET","https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")
print("channel", st, "" if st==200 else str(ch)[:400], flush=True)
assert st==200, f"channel read {st}"
uploads_pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, page = [], ""
while True:
    st,_,r = api("GET", f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId={uploads_pl}&maxResults=50{page}")
    if st != 200: print("scan fail", st, r); break
    ids += [i["snippet"]["resourceId"]["videoId"] for i in r["items"]]
    if "nextPageToken" not in r: break
    page = "&pageToken=" + r["nextPageToken"]
dupes = []
for i in range(0, len(ids), 50):
    st,_,r = api("GET", "https://www.googleapis.com/youtube/v3/videos?part=snippet&id=" + ",".join(ids[i:i+50]))
    if st == 200:
        dupes += [v["id"] for v in r["items"] if v["snippet"]["title"] == pkg["title"] and v["id"] not in ALLOW]
print("scanned", len(ids), "exact-title dupes excl allow", dupes, flush=True)
assert not dupes, f"duplicate exact title: {dupes}"
hold_end = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12)
body = {"snippet":{"title":pkg["title"],"description":pkg["description"],"tags":pkg["tags"],
                   "categoryId":pkg["category_id"]},
        "status":{"privacyStatus":"private",
                  "selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}  # NO publishAt: private+12h checker hold, owner exact approval before any public/swap
size = os.path.getsize("work/rebuilt.mp4")
st,hd,r = api("POST","https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
              body=body, headers={"X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"video/mp4"})
print("init", st, flush=True); assert st == 200, r
loc = hd["Location"]
with open("work/rebuilt.mp4","rb") as f: payload = f.read()
req = urllib.request.Request(loc, method="PUT", data=payload,
    headers={"Content-Length":str(size),"Content-Type":"video/mp4"})
with urllib.request.urlopen(req, timeout=1800) as resp:
    vid = json.load(resp)["id"]
print("uploaded", vid, flush=True)
# thumbnail
thumb = open(f"scripts/cfb4546_rebuild/bundle{EP}/thumb.jpg","rb").read()
st,_,r = api("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
              headers={"Content-Type":"image/jpeg"}, raw=thumb)
print("thumb", st, flush=True)
# playlist
st,_,r = api("POST","https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
    body={"snippet":{"playlistId":pkg["playlist_id"],"resourceId":{"kind":"youtube#video","videoId":vid}}})
print("playlist", st, flush=True)
# captions SRT
srt = open("ev/captions.srt","rb").read()
meta = {"snippet":{"videoId":vid,"language":"en","name":"English","isDraft":False}}
boundary = "cfbboundary42"
payload = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
           f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + srt + f"\r\n--{boundary}--".encode()
st,_,r = api("POST","https://www.googleapis.com/upload/youtube/v3/captions?part=snippet",
              headers={"Content-Type":f"multipart/related; boundary={boundary}"}, raw=payload)
print("captions", st, str(r)[:200], flush=True)
time.sleep(20)
st,_,r = api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=snippet,status,contentDetails&id={vid}")
v = r["items"][0]
result = {"ep":EP,"video_id":vid,"link":f"https://www.youtube.com/watch?v={vid}",
  "privacy":v["status"]["privacyStatus"],"publishAt":v["status"].get("publishAt"),
  "hold_end_utc":hold_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
  "title":v["snippet"]["title"],"desc_first_line":v["snippet"]["description"].splitlines()[0],
  "duration":v["contentDetails"]["duration"],"thumb_status":st}
json.dump(result, open(f"result-ep{EP}.json","w"), indent=1)
print(json.dumps(result, indent=1), flush=True)
