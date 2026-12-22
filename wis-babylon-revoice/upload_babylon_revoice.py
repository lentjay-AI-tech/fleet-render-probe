import os, json, datetime, sys
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Exact upload packet for revoiced Babylon. Requires YT_TOKEN_WRITTEN_JSON
# (Written in Scripture UCXWcviVByQ54QQ8ZOn9ux_Q) - secret absent 2026-12-22,
# so API upload is BLOCKED until token minted (owner OAuth tap) or Studio
# browser upload. Old copy 1TiZg1VYEqc: DO NOT DELETE without exact owner go.
# Exact-title dedupe: if existing copies found, exit unless
# ALLOW_DUPLICATE_REVOICE=1 (owner go to supersede old scheduled copy).
TITLE = "1 Night Babylon Fell Shock (Writing on Wall)"
CHAPTERS = open(os.environ.get("CHAPTERS_FILE", "chapters.txt")).read().strip()
DESC = f"""Written in Scripture brings the Bible to life — subscribe for Bible stories, end-times news, and prophecy explained straight from the text.

1 Night Babylon Fell Shock (Writing on Wall)
King Belshazzar drank from God's sacred vessels — and a hand wrote his doom on the palace wall. Daniel read the four words that ended an empire before dawn: Mene, Tekel, Peres. Our original narration and teaching, with brief fair-use footage clips credited below for commentary and education.

Free resources and books: https://jasons-newsletter-d9a419.beehiiv.com/
Playlist: Bible Stories https://www.youtube.com/playlist?list=PLKwTDXIjd71M

{CHAPTERS}

Footage credit (fair use, brief clips, transformed with original narration): AnimatedWonder Kids
AI disclosure: YES — synthetic narration voice, original script."""
TAGS = ["daniel 5", "belshazzar", "babylon", "writing on the wall", "mene tekel",
        "bible stories", "old testament", "written in scripture"]
PLAYLIST = "PLKwTDXIjd71M"
CHANNEL_ID = "UCXWcviVByQ54QQ8ZOn9ux_Q"
VIDEO_FILE = os.environ.get("VIDEO_FILE", "wis-babylon-final-v4-revoice.mp4")

raw = os.environ.get("YT_TOKEN_WRITTEN_JSON", "").strip()
if not raw:
    print("BLOCKED: YT_TOKEN_WRITTEN_JSON absent - no Written in Scripture API token. "
          "Mint token (owner OAuth tap) or Studio browser upload private + publishAt +12h, "
          "AI YES, playlist PLKwTDXIjd71M, own chapters (auto OFF), thumbnail.jpg staged; "
          "custom thumbnail may be blocked by phone-verify - report exact error.")
    json.dump({"blocked": "no_written_token"}, open("upload-result.json", "w")); sys.exit(3)
tok = json.loads(raw)
creds = Credentials(token=tok.get("token"), refresh_token=tok["refresh_token"],
                    token_uri=tok["token_uri"], client_id=tok["client_id"],
                    client_secret=tok["client_secret"], scopes=tok.get("scopes"))
yt = build("youtube", "v3", credentials=creds)
ch = yt.channels().list(part="snippet,contentDetails", mine=True).execute()["items"][0]
print("CHANNEL", ch["id"], ch["snippet"]["title"], flush=True)
assert ch["id"] == CHANNEL_ID, f"wrong channel {ch['id']}"
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
found, page = [], None
while True:
    r = yt.playlistItems().list(part="snippet", playlistId=uploads, maxResults=50, pageToken=page).execute()
    for it in r["items"]:
        if it["snippet"]["title"].strip().lower() == TITLE.lower():
            found.append(it["snippet"]["resourceId"]["videoId"])
    page = r.get("nextPageToken")
    if not page: break
print("DEDUPE existing exact-title", found, flush=True)
if found and os.environ.get("ALLOW_DUPLICATE_REVOICE") != "1":
    json.dump({"deduped": True, "existing": found, "title": TITLE}, open("upload-result.json", "w"))
    print("HOLD: exact title exists; need owner go (supersede/delete old) + ALLOW_DUPLICATE_REVOICE=1")
    sys.exit(0)
publish_at = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
body = {"snippet": {"title": TITLE, "description": DESC, "tags": TAGS, "categoryId": "27"},
        "status": {"privacyStatus": "private", "publishAt": publish_at,
                   "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
media = MediaFileUpload(VIDEO_FILE, chunksize=8 * 1024 * 1024, resumable=True)
try:
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st: print("upload", int(st.progress() * 100), "%", flush=True)
except Exception as e:
    print("insert with containsSyntheticMedia failed, retry without:", str(e)[:300], flush=True)
    body["status"].pop("containsSyntheticMedia", None)
    media = MediaFileUpload(VIDEO_FILE, chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st: print("upload", int(st.progress() * 100), "%", flush=True)
vid = resp["id"]
print("VIDEO_ID", vid, "publishAt", publish_at, flush=True)
out = {"video_id": vid, "title": TITLE, "privacy": "private", "publishAt": publish_at,
       "watch": f"https://www.youtube.com/watch?v={vid}", "channel": ch["snippet"]["title"],
       "existing_exact_title": found}
try:
    yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload("thumbnail.jpg")).execute()
    out["thumbnail"] = "set"
except Exception as e:
    out["thumbnail"] = f"FAILED (phone-verify may block custom thumb): {str(e)[:300]}"
try:
    yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": PLAYLIST, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
    out["playlist"] = PLAYLIST
except Exception as e:
    out["playlist"] = f"FAILED: {str(e)[:300]}"
json.dump(out, open("upload-result.json", "w"), indent=1)
print(json.dumps(out), flush=True)
