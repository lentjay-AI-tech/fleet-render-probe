import os,json,sys,base64,glob
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
EXPECT="UCXWcviVByQ54QQ8ZOn9ux_Q"
tok=json.loads(os.environ["YT_TOKEN_WRITTEN_JSON"])
creds=Credentials(token=tok.get("token"),refresh_token=tok["refresh_token"],token_uri=tok["token_uri"],client_id=tok["client_id"],client_secret=tok["client_secret"],scopes=tok.get("scopes"))
yt=build("youtube","v3",credentials=creds)
ch=yt.channels().list(part="snippet",mine=True).execute()["items"]
print("CHANNELS",[(c["id"],c["snippet"]["title"]) for c in ch],flush=True)
assert ch and ch[0]["id"]==EXPECT, f"WRONG_CHANNEL {ch}"
items=json.load(open("scripts/religious_upload6_items.json"))
results={}
for it in items:
    # dedupe exact title
    s=yt.search().list(part="snippet",forMine=True,type="video",q=it["title"],maxResults=10).execute()
    dup=[i["id"]["videoId"] for i in s.get("items",[]) if i["snippet"]["title"]==it["title"]]
    if dup:
        print("DUPE_SKIP",it["key"],dup[0],flush=True); results[it["key"]]=dup[0]; continue
    mp4=os.path.join("work",it["key"],it["mp4"])
    assert os.path.getsize(mp4)>1_000_000, mp4
    body={"snippet":{"title":it["title"],"description":it["desc"],"tags":[t.strip() for t in it["tags"].split(",")],"categoryId":"27","defaultLanguage":"en"},
          "status":{"privacyStatus":"public","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
    media=MediaFileUpload(mp4,mimetype="video/mp4",resumable=True,chunksize=8*1024*1024)
    req=yt.videos().insert(part="snippet,status",body=body,media_body=media)
    resp=None
    while resp is None:
        status,resp=req.next_chunk()
        if status: print(it["key"],"PROGRESS",int(status.progress()*100),flush=True)
    vid=resp["id"]; results[it["key"]]=vid
    print("UPLOADED",it["key"],vid,"https://www.youtube.com/watch?v="+vid,flush=True)
    # thumbnail
    thumb=None
    if it.get("thumb"):
        p=os.path.join("work",it["key"],it["thumb"])
        if os.path.exists(p): thumb=p
    if it.get("thumb_b64"):
        thumb=f"/tmp/{it['key']}-thumb.jpg"; open(thumb,"wb").write(base64.b64decode(it["thumb_b64"]))
    if thumb:
        try:
            yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(thumb,mimetype="image/jpeg")).execute()
            print("THUMB_OK",it["key"],flush=True)
        except Exception as e: print("THUMB_FAIL",it["key"],str(e)[:300],flush=True)
    if it.get("playlist"):
        try:
            yt.playlistItems().insert(part="snippet",body={"snippet":{"playlistId":it["playlist"],"resourceId":{"kind":"youtube#video","videoId":vid}}}).execute()
            print("PLAYLIST_OK",it["key"],flush=True)
        except Exception as e: print("PLAYLIST_FAIL",it["key"],str(e)[:300],flush=True)
    json.dump(results,open("religious-upload6-result.json","w"),indent=1)
print("RESULT_JSON",json.dumps(results))
# verify
v=yt.videos().list(part="snippet,status",id=",".join(results.values())).execute()
for i in v.get("items",[]): print("VERIFY",i["id"],i["status"]["privacyStatus"],i["snippet"]["channelId"],i["snippet"]["title"])
assert len(v.get("items",[]))==6
