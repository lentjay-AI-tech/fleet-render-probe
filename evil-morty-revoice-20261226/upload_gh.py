#!/usr/bin/env python3
import json,os,pathlib,glob,hashlib,datetime,sys
BASE=pathlib.Path(__file__).resolve().parent
mp4s=glob.glob(str(BASE/"artifact/**/*.mp4"),recursive=True); assert mp4s
f=pathlib.Path(mp4s[0])
sha=hashlib.sha256(f.read_bytes()).hexdigest()
assert sha=="bda16a12fcc6a7af37ef3629fc408545d5f43cada2f0a8c95995354f4de1b0d7", sha
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
tok=json.loads(os.environ["YT_TOKEN_U10MT_JSON"])
creds=Credentials(token=tok.get("token"),refresh_token=tok["refresh_token"],token_uri=tok["token_uri"],
 client_id=tok["client_id"],client_secret=tok["client_secret"],scopes=tok.get("scopes"))
yt=build("youtube","v3",credentials=creds)
ch=yt.channels().list(part="snippet,contentDetails",mine=True).execute()["items"][0]
print("channel",ch["id"],ch["snippet"]["title"],flush=True)
TITLE="1 Morty Beat Every Rick (He Wanted Out) #Shorts"
ORIGINAL="QkC3og5njH8"; RELATED="vfUtM2BvefM"
def vinfo(vid):
    r=yt.videos().list(part="snippet,status,contentDetails",id=vid).execute()
    if not r.get("items"): return None
    it=r["items"][0]
    return {"id":vid,"title":it["snippet"]["title"],"privacy":it["status"]["privacyStatus"],
            "duration":it["contentDetails"]["duration"],"channel":it["snippet"]["channelId"],
            "publishAt":it["status"].get("publishAt")}
orig_before=vinfo(ORIGINAL); print("original_before",orig_before,flush=True)
assert orig_before and orig_before["privacy"]=="public", "original not public - HOLD"
# dedupe: any other exact-title video besides original = rebuilt already uploaded
pl=ch["contentDetails"]["relatedPlaylists"]["uploads"]; page=None; dupes=[]
for _ in range(6):
    r=yt.playlistItems().list(part="snippet",playlistId=pl,maxResults=50,pageToken=page).execute()
    for it in r["items"]:
        vid=it["snippet"]["resourceId"]["videoId"]
        if it["snippet"]["title"]==TITLE and vid!=ORIGINAL:
            dupes.append(vid)
    page=r.get("nextPageToken")
    if not page: break
print("exact_title_dupes_excl_original",dupes,flush=True)
if dupes:
    print("HOLD dedupe: rebuilt already exists",dupes); sys.exit(5)
CREDIT=("Show footage: brief fair-use clips from official Adult Swim / Rick and Morty uploads "
 "(Evil Morty Returns; Evil Morty's Dark Backstory; Evil Morty Gets Arrested; Evil Morty Battle) "
 "and brief escape-scene clips, credited, commentary/analysis over muted clips. "
 "Rick and Morty is property of its respective owners. Narration and script original.")
DESC=("One Morty beat every Rick alive. He destroyed the Central Finite Curve and escaped.\n"
 f"Full story: https://youtu.be/{RELATED}\nSubscribe to Under 10 Minute Truths.\n"
 +CREDIT+"\n#RickAndMorty #EvilMorty #Shorts")
TAGS=["rick and morty","evil morty","president morty","central finite curve","rickmurai jack",
 "the ricklantis mixup","omega device","evil morty explained","rick and morty season 9","under 10 minute truths"]
publish=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
body={"snippet":{"title":TITLE,"description":DESC,"tags":TAGS,"categoryId":"27"},
      "status":{"privacyStatus":"private","publishAt":publish,"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
req=yt.videos().insert(part="snippet,status",body=body,
    media_body=MediaFileUpload(str(f),chunksize=16*1024*1024,resumable=True))
resp=None
while resp is None:
    st,resp=req.next_chunk(); print("progress",st.progress() if st else 1,flush=True)
vid=resp["id"]; print("VIDEO_ID",vid,"https://youtu.be/"+vid,flush=True)
thumb="not_attempted"
try:
    yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(str(BASE/"thumbnail-short.jpg"))).execute(); thumb="set"
except Exception as e: thumb=f"FAIL {str(e)[:200]}"
out={"video_id":vid,"url":"https://youtu.be/"+vid,"title":TITLE,"description":DESC,"tags":TAGS,
 "categoryId":"27","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True,"related":RELATED,
 "publishAt":publish,"thumb":thumb,"sha256":sha,"verify":vinfo(vid),
 "original_before":orig_before,"original_after":vinfo(ORIGINAL)}
(BASE/"upload-result.json").write_text(json.dumps(out,indent=1))
print(json.dumps(out,indent=1)); print("UPLOAD DONE")
