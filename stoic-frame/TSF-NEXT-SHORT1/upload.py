#!/usr/bin/env python3
import os, json, sys, glob
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
tok=json.loads(os.environ['YT_TOKEN_JSON'])
creds=Credentials.from_authorized_user_info(tok)
yt=build('youtube','v3',credentials=creds)
ch=yt.channels().list(part='id,snippet,contentDetails',mine=True).execute()['items'][0]
print('CHANNEL',ch['id'],ch['snippet']['title'])
assert ch['id']=='UCZx6Az81DczttHl7nQZ1QBQ', 'WRONG CHANNEL - abort, no upload'
meta=json.load(open('stoic-frame/TSF-NEXT-SHORT1/metadata.json'))
uploads=ch['contentDetails']['relatedPlaylists']['uploads']
seen=[]; page=None
while True:
    r=yt.playlistItems().list(part='snippet,contentDetails',playlistId=uploads,maxResults=50,pageToken=page).execute()
    for it in r['items']: seen.append((it['contentDetails']['videoId'],it['snippet']['title']))
    page=r.get('nextPageToken')
    if not page: break
print('LIVE_INVENTORY',len(seen))
dup=[v for v in seen if v[1].strip().lower()==meta['title'].strip().lower()]
print('DUPLICATES',dup)
if dup:
    print('DEDUPE_HOLD existing',dup); sys.exit(2)
video=glob.glob('src/**/TSF-NEXT-SHORT1-master-2160x3840.mp4',recursive=True)[0]
body={'snippet':{'title':meta['title'],'description':meta['description'],'tags':meta['tags'],'categoryId':meta['category']},
      'status':{'privacyStatus':'private','selfDeclaredMadeForKids':False}}
req=yt.videos().insert(part='snippet,status',body=body,media_body=MediaFileUpload(video,chunksize=-1,resumable=True))
resp=None
while resp is None:
    status,resp=req.next_chunk(); print('UPLOAD',status.progress() if status else 1)
vid=resp['id']; print('VIDEO_ID',vid,'https://youtube.com/shorts/'+vid)
yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload('stoic-frame/TSF-NEXT-SHORT1/thumbnail.jpg')).execute()
print('THUMBNAIL_SET')
try:
    yt.playlistItems().insert(part='snippet',body={'snippet':{'playlistId':meta['playlist'],'resourceId':{'kind':'youtube#video','videoId':vid}}}).execute()
    print('PLAYLIST_ADDED',meta['playlist'])
except Exception as e: print('PLAYLIST_FAIL',e)
json.dump({'video_id':vid,'url':'https://youtube.com/shorts/'+vid,'privacy':'private','inventory_count':len(seen),'duplicates':0},open('upload-result.json','w'),indent=1)
