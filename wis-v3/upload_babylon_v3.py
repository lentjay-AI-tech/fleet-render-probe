import os, json, datetime, sys
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

TITLE = "1 Night Babylon Fell Shock (Writing on Wall)"
DESC = """Written in Scripture brings the Bible to life — subscribe for Bible stories, end-times news, and prophecy explained straight from the text.

1 Night Babylon Fell Shock (Writing on Wall)
King Belshazzar drank from God's sacred vessels — and a hand wrote his doom on the palace wall. Daniel read the four words that ended an empire before dawn: Mene, Tekel, Peres. Our original narration and teaching, with brief fair-use footage clips credited below for commentary and education.

Free resources and books: https://jasons-newsletter-d9a419.beehiiv.com/
Playlist: Bible Stories https://www.youtube.com/playlist?list=PLKwTDXIjd71M

00:00 A Hand Wrote on the Wall
00:13 The Feast and the Sacred Vessels
00:44 The Writing Appears
01:16 Daniel Is Remembered
01:42 Nebuchadnezzar's Warning
02:03 Mene, Tekel, Peres
02:31 Babylon Falls That Night
02:41 Pride, Mercy, and the Scales
03:10 Next: Ten Plagues Broke Egypt

Footage credit (fair use, brief clips, transformed with original narration): AnimatedWonder Kids
AI disclosure: YES — synthetic narration voice, original script."""
TAGS = ["daniel 5","belshazzar","babylon","writing on the wall","mene tekel","bible stories","old testament","written in scripture"]
PLAYLIST = "PLKwTDXIjd71M"

tok = json.loads(os.environ["YT_TOKEN_WRITTEN_JSON"])
creds = Credentials(token=tok.get("token"), refresh_token=tok["refresh_token"], token_uri=tok["token_uri"],
                    client_id=tok["client_id"], client_secret=tok["client_secret"], scopes=tok.get("scopes"))
yt = build("youtube", "v3", credentials=creds)
ch = yt.channels().list(part="snippet,contentDetails", mine=True).execute()["items"][0]
print("CHANNEL", ch["id"], ch["snippet"]["title"], flush=True)
assert "Written" in ch["snippet"]["title"], f"wrong channel {ch['snippet']['title']}"
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
# dedupe exact title
found = []
page = None
while True:
    r = yt.playlistItems().list(part="snippet", playlistId=uploads, maxResults=50, pageToken=page).execute()
    for it in r["items"]:
        if it["snippet"]["title"].strip().lower() == TITLE.lower():
            found.append(it["snippet"]["resourceId"]["videoId"])
    page = r.get("nextPageToken")
    if not page: break
print("DEDUPE existing", found, flush=True)
if found:
    json.dump({"deduped": True, "existing": found, "title": TITLE}, open("upload-result.json","w"))
    sys.exit(0)

publish_at = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
body = {"snippet": {"title": TITLE, "description": DESC, "tags": TAGS, "categoryId": "27"},
        "status": {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True}}
media = MediaFileUpload("wis-babylon-final-v3.mp4", chunksize=8*1024*1024, resumable=True)
try:
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st: print("upload", int(st.progress()*100), "%", flush=True)
except Exception as e:
    print("insert with containsSyntheticMedia failed, retry without:", str(e)[:300], flush=True)
    body["status"].pop("containsSyntheticMedia", None)
    media = MediaFileUpload("wis-babylon-final-v3.mp4", chunksize=8*1024*1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st: print("upload", int(st.progress()*100), "%", flush=True)
vid = resp["id"]
print("VIDEO_ID", vid, "publishAt", publish_at, flush=True)
out = {"video_id": vid, "title": TITLE, "privacy": "private", "publishAt": publish_at,
       "watch": f"https://www.youtube.com/watch?v={vid}", "channel": ch["snippet"]["title"]}
try:
    yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload("thumbnail.jpg")).execute()
    out["thumbnail"] = "set"
except Exception as e:
    out["thumbnail"] = f"FAIL {str(e)[:200]}"
try:
    yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": PLAYLIST,
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
    out["playlist"] = "added"
except Exception as e:
    out["playlist"] = f"FAIL {str(e)[:200]}"
# verify readback
v = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
out["verify"] = {"title": v["snippet"]["title"], "privacy": v["status"]["privacyStatus"],
                 "publishAt": v["status"].get("publishAt"), "channelId": v["snippet"]["channelId"]}
print(json.dumps(out, indent=1), flush=True)
json.dump(out, open("upload-result.json", "w"), indent=1)
