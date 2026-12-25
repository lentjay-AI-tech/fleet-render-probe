#!/usr/bin/env python3
# === 4K UPLOAD GATE (owner 2026-12-13 22:46 EST) — wired the right way: exact 3840x2160/2160x3840 ffprobe-verified, non-4K direct-converts or HOLD, never bypass. Do not remove. ===
import os as _os4k, sys as _sys4k
_sys4k.path.insert(0, _os4k.path.expanduser('~/workspace/pipeline-core'))
import upload_4k_guard as _g4k; _g4k.install()
"""Upload ONE judged >90 corrected final PRIVATE +12h publishAt. Dedupe-first,
channel assert, thumbnail set, verify privacy. Env: VID, YT_TOKEN_JSON_RAW, EXPECT_CHANNEL_ID"""
import json, os, sys, datetime
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

VID = os.environ["VID"]
pkg = json.load(open(f"out/{VID}-packaging.json"))
tok = json.loads(os.environ["YT_TOKEN_JSON_RAW"])
creds = Credentials(token=tok.get("token"), refresh_token=tok["refresh_token"],
    token_uri=tok["token_uri"], client_id=tok["client_id"],
    client_secret=tok["client_secret"], scopes=tok.get("scopes"))
yt = build("youtube", "v3", credentials=creds)
res = {"video_id": VID}
try:
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    res["channel_id"], res["channel"] = ch["id"], ch["snippet"]["title"]
    exp = os.environ.get("EXPECT_CHANNEL_ID") or pkg.get("channel_id")
    if exp and ch["id"] != exp:
        res["error"] = f"channel mismatch {ch['id']} != {exp}"; print(json.dumps(res)); sys.exit(0)
    # dedupe: own uploads playlist search by exact title
    up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    page, dup = None, None
    for _ in range(6):
        r = yt.playlistItems().list(part="snippet", playlistId=up, maxResults=50, pageToken=page).execute()
        for i in r.get("items", []):
            if i["snippet"]["title"] == pkg["title"] and i["snippet"]["resourceId"]["videoId"] != VID:
                dup = i["snippet"]["resourceId"]["videoId"]
        page = r.get("nextPageToken")
        if not page or dup: break
    if dup:
        res["dedupe_existing"] = dup; res["uploaded"] = False; print(json.dumps(res)); sys.exit(0)
    pub = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    body = {"snippet": {"title": pkg["title"][:100], "description": pkg["description"][:4900],
                        "tags": (pkg.get("tags") or [])[:30], "categoryId": pkg.get("category_id", "27")},
            "status": {"privacyStatus": "private", "publishAt": pub, "selfDeclaredMadeForKids": False}}
    media = MediaFileUpload(f"out/{VID}-final.mp4", chunksize=8*1024*1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    res["new_video_id"] = resp["id"]; res["watch"] = f"https://youtu.be/{resp['id']}"
    res["publish_at_utc"] = pub
    thumb = f"out/{VID}-thumb-live.jpg"
    if os.path.exists(thumb):
        try:
            yt.thumbnails().set(videoId=resp["id"], media_body=MediaFileUpload(thumb)).execute()
            res["thumbnail_set"] = True
        except HttpError as e:
            res["thumbnail_error"] = str(e)[:200]
    v = yt.videos().list(part="status,snippet", id=resp["id"]).execute()["items"][0]
    res["privacy"] = v["status"]["privacyStatus"]; res["uploaded"] = True
except HttpError as e:
    res["uploaded"] = False; res["http_error"] = e.resp.status; res["error"] = str(e)[:400]
json.dump(res, open(f"out/{VID}-upload.json", "w"), indent=1)
print(json.dumps(res))
