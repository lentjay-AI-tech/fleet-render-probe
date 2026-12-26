#!/usr/bin/env python3
import json,os,sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
PK,EP,DK=sys.argv[1],sys.argv[2],sys.argv[3]
B=os.path.join(PK,EP,DK); CFG=json.load(open(f'{B}/config.json'))
assert int(os.environ.get('JUDGE_MIN','0'))>90,'JUDGE GATE HOLD'
s=None
for name in ['TOK1','TOK2']:
 raw=os.environ.get(name,'')
 if not raw: continue
 try:
  cand=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(raw)))
  r=cand.get('https://www.googleapis.com/youtube/v3/channels',params={'part':'id,contentDetails','mine':'true'})
  print(name,'channels',r.status_code,flush=True)
  if r.status_code==200: s=cand;ch=r.json()['items'][0];break
 except Exception as e: print(name,type(e).__name__,flush=True)
assert s,'NO TOKEN OK (quota) HOLD, never duplicate'
assert ch['id']=='UCqcJIG2GMOYmv3eYwItKdqQ'
up=ch['contentDetails']['relatedPlaylists']['uploads'];page=None;total=0
while True:
 kw={'part':'snippet','playlistId':up,'maxResults':50}
 if page:kw['pageToken']=page
 d=s.get('https://www.googleapis.com/youtube/v3/playlistItems',params=kw).json()
 for it in d.get('items',[]):
  total+=1
  assert it['snippet']['title']!=CFG['title'],f"DUPLICATE {it['snippet']['resourceId']['videoId']}"
 page=d.get('nextPageToken')
 if not page:break
print('dedupe clean scanned',total,flush=True)
video=f'{B}/final.mp4'; size=os.path.getsize(video)
meta={'snippet':{'title':CFG['title'],'description':open(f'{B}/description.txt').read(),'tags':CFG['tags'],'categoryId':'27','defaultLanguage':'en'},
 'status':{'privacyStatus':'public','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
r=s.post('https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status'},
 headers={'X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4','Content-Type':'application/json'},json=meta)
print('init',r.status_code,r.text[:300],flush=True); r.raise_for_status()
url=r.headers['Location']; off=0; vid=None
with open(video,'rb') as f:
 while off<size:
  data=f.read(8*1024*1024); end=off+len(data)-1
  rr=s.put(url,headers={'Content-Length':str(len(data)),'Content-Range':f'bytes {off}-{end}/{size}'},data=data,timeout=300)
  print('chunk',off,rr.status_code,flush=True)
  if rr.status_code in (200,201): vid=rr.json()['id'];break
  assert rr.status_code==308,rr.text[:300]
  off=end+1
assert vid; print('VIDEO',vid,flush=True)
json.dump({'video_id':vid,'title':CFG['title']},open(f'{B}/upload.json','w'))
def retry(label,fn):
 r=fn(); print(label,r.status_code,r.text[:200],flush=True); return r
retry('thumbnail',lambda:s.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',params={'videoId':vid},
 headers={'Content-Type':'image/jpeg'},data=open(f'{B}/thumbnail.jpg','rb').read()))
retry('playlist',lambda:s.post('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet'},
 json={'snippet':{'playlistId':CFG['playlist_id'],'resourceId':{'kind':'youtube#video','videoId':vid}}}))
retry('comment',lambda:s.post('https://www.googleapis.com/youtube/v3/commentThreads',params={'part':'snippet'},
 json={'snippet':{'videoId':vid,'topLevelComment':{'snippet':{'textOriginal':'FREE Collapse Scorecard: https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk\nFull episode airs '+CFG['plug']+' on Closed for Business: '+('https://youtu.be/6UOtLWJ-WJU' if EP=='ep48' else 'https://youtu.be/zZPc0DMIzpE')}}}}))
r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status,contentDetails','id':vid})
print('readback',r.status_code,r.text[:600],flush=True)
print('STUDIO-OWED related-video link to episode + pin comment',vid)
