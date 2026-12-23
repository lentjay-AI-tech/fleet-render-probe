import json,os,time,glob,datetime
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
EP=os.environ['EP']; ALLOW=set(os.environ['ALLOW_IDS'].split(','))
pkg=json.load(open('work/package-fixed.json')); video='work/fixed.mp4'
thumb=glob.glob('work/packet/*-thumbnail-final.jpg')[0]
tok=json.loads(os.environ['YT_TOKEN_CFB_JSON']); s=AuthorizedSession(Credentials.from_authorized_user_info(tok))
r=s.get('https://www.googleapis.com/youtube/v3/channels',params={'part':'id,contentDetails','mine':'true'}); r.raise_for_status()
ch=r.json()['items'][0]; assert ch['id']==pkg['channel_id'],ch['id']
uploads=ch['contentDetails']['relatedPlaylists']['uploads']; page=None; found=[]
while True:
 kw={'part':'snippet','playlistId':uploads,'maxResults':50}
 if page: kw['pageToken']=page
 d=s.get('https://www.googleapis.com/youtube/v3/playlistItems',params=kw).json()
 for it in d.get('items',[]):
  if it['snippet']['title']==pkg['title']: found.append(it['snippet']['resourceId']['videoId'])
 page=d.get('nextPageToken')
 if not page: break
print('exact-title existing',found,'allow',ALLOW,flush=True)
assert all(v in ALLOW for v in found),f'DUPLICATE exact title {found}'
size=os.path.getsize(video)
meta={'snippet':{'title':pkg['title'],'description':pkg['description'],'tags':pkg['tags'],'categoryId':pkg['category_id'],'defaultLanguage':'en'},'status':{'privacyStatus':'private','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
r=s.post('https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status'},headers={'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},data=json.dumps(meta)); r.raise_for_status(); loc=r.headers['Location']; vid=None
with open(video,'rb') as f:
 off=0
 while off<size:
  data=f.read(16*1024*1024); end=off+len(data)-1
  for attempt in range(6):
   try: r=s.put(loc,headers={'Content-Length':str(len(data)),'Content-Range':f'bytes {off}-{end}/{size}'},data=data,timeout=300); break
   except Exception as e: print('retry',attempt,type(e).__name__,flush=True); time.sleep(15)
  if r.status_code in (200,201): vid=r.json()['id']; break
  assert r.status_code==308,r.text[:300]; off=end+1
  if off%(160*1024*1024)<16*1024*1024: print(f'{off/size*100:.0f}%',flush=True)
assert vid; print('UPLOAD_COMPLETE',vid,flush=True)
now=datetime.datetime.now(datetime.timezone.utc)
result={'episode':EP,'video_id':vid,'url':'https://www.youtube.com/watch?v='+vid,'privacy':'private','publishAt':None,'uploaded_utc':now.isoformat(),'hold_end_utc':(now+datetime.timedelta(hours=12)).isoformat(),'title':pkg['title'],'existing_exact_title':found}
json.dump(result,open(f'result-ep{EP}.json','w'),indent=1)
def retry(label,fn):
 for i in range(5):
  r=fn(); print(label,i+1,r.status_code,flush=True)
  if r.status_code<300: return r
  if r.status_code in (429,500,502,503) and i<4: time.sleep([60,180,300,600][i]); continue
  print(label,'FAILED',r.text[:200]); return r
img=open(thumb,'rb').read()
retry('thumbnail',lambda:s.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',params={'videoId':vid},headers={'Content-Type':'image/jpeg'},data=img))
cap_srt=open('work/fixed.srt','rb').read(); b='----cfbboundary'
cap=json.dumps({'snippet':{'videoId':vid,'language':'en','name':'','isDraft':False}})
body=(f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{cap}\r\n--{b}\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+cap_srt+f'\r\n--{b}--'.encode()
retry('captions',lambda:s.post('https://www.googleapis.com/upload/youtube/v3/captions',params={'uploadType':'multipart','part':'snippet'},headers={'Content-Type':f'multipart/related; boundary={b}'},data=body))
retry('playlist',lambda:s.post('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet'},json={'snippet':{'playlistId':pkg['playlist_id'],'resourceId':{'kind':'youtube#video','videoId':vid}}}))
retry('comment',lambda:s.post('https://www.googleapis.com/youtube/v3/commentThreads',params={'part':'snippet'},json={'snippet':{'videoId':vid,'topLevelComment':{'snippet':{'textOriginal':pkg['comment_text']}}}}))
r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status,contentDetails','id':vid}); it=r.json()['items'][0]
pl=s.get('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet','playlistId':pkg['playlist_id'],'videoId':vid,'maxResults':5}).json()
caps=s.get('https://www.googleapis.com/youtube/v3/captions',params={'part':'snippet','videoId':vid}).json()
result['verify']={'privacy':it['status'].get('privacyStatus'),'publishAt':it['status'].get('publishAt'),'madeForKids':it['status'].get('madeForKids'),'containsSyntheticMedia':it['status'].get('containsSyntheticMedia'),'duration':it['contentDetails'].get('duration'),'thumbnails':list(it['snippet'].get('thumbnails',{}).keys()),'desc_first_line':it['snippet']['description'].splitlines()[0],'tags':it['snippet'].get('tags'),'in_playlist':any(x['snippet']['resourceId']['videoId']==vid for x in pl.get('items',[])),'captions':[c['snippet'].get('language') for c in caps.get('items',[])]}
json.dump(result,open(f'result-ep{EP}.json','w'),indent=1); print('VERIFY',json.dumps(result),flush=True)
print('STUDIO-OWED paid-promotion YES + end-screen playlist/subscribe final20s + pin comment + auto-chapters OFF verify on',vid)
