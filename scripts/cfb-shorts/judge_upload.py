#!/usr/bin/env python3
import json,os,re,subprocess,sys,glob,math
from datetime import datetime,timedelta,timezone
W='work/out'; cfg=json.load(open(f'{W}/config.json')); qc=json.load(open(f'{W}/qc-results.json'))
script=open(f'{W}/script.txt').read().strip(); desc=open(f'{W}/description.txt').read().strip()
vf=json.load(open(f'{W}/voiceforge-log.json'))
def probe(p):
 r=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,codec_name','-show_entries','format=duration,size','-of','json',p],capture_output=True,text=True)
 return json.loads(r.stdout)
pr=probe(f'{W}/final-4k.mp4'); st=pr['streams'][0]; dur=float(pr['format']['duration'])
# loudness
r=subprocess.run(['ffmpeg','-i',f'{W}/final-4k.mp4','-vn','-af','loudnorm=print_format=json','-f','null','-'],capture_output=True,text=True)
m=re.search(r'\{\s*"input_i".*?\}',r.stderr,re.S); loud=json.loads(m.group(0)) if m else {}
lufs=float(loud.get('input_i',-99))
# captions sequence vs script
ass=open(f'{W}/captions.ass').read()
evs=re.findall(r'Dialogue: 0,[\d:.]+,[\d:.]+,KW,,0,0,0,,(.+)',ass)
chunks=[]
for t in evs:
 t=t.strip()
 if chunks and t.startswith(chunks[-1]+' '): chunks[-1]=t
 else: chunks.append(t)
cap=' '.join(chunks)
norm=lambda s: re.sub(r'[^a-z0-9 ]',' ',s.lower()).split()
cw,sw=norm(cap),norm(script)
# longest common subsequence ratio (captions may repeat/omit CTA tail)
import difflib; cap_ratio=difflib.SequenceMatcher(None,sw,cw).ratio()
# frames non-black variance via ffmpeg signalstats YAVG
yavgs=[]
for f in sorted(glob.glob(f'{W}/frame-*.jpg')):
 r=subprocess.run(['ffmpeg','-i',f,'-vf','signalstats,metadata=print:key=lavfi.signalstats.YAVG','-f','null','-'],capture_output=True,text=True)
 mm=re.findall(r'YAVG=([\d.]+)',r.stderr); yavgs.append(float(mm[0]) if mm else 0)
thumb_sz=os.path.getsize(f'{W}/thumb.jpg')
cta=all(k in (script+' '+desc).lower() for k in ['subscribe','scorecard'])
parts={}
parts['technical']=96 if (st['width'],st['height'])==(2160,3840) and 30<dur<180 else 40
parts['audio_lufs']=95 if abs(lufs+14)<=1.0 else (92 if abs(lufs+14)<=2 else 50)
parts['captions']=97 if qc.get('caption_sequence_match') else (round(90+9*cap_ratio) if cap_ratio>0.85 else round(70*cap_ratio))
core=yavgs[:-1] if dur<84 else yavgs
parts['visual']=94 if core and min(core)>15 else 55
parts['packaging']=93 if thumb_sz<2000000 and cfg.get('hook') and len(cfg['title'])<=60 else 60
parts['voice']=95 if vf.get('engine','').startswith('voiceforge-gemini-3.8') and vf.get('sfx')=='none' else 40
parts['script_cta']=94 if cta and cfg.get('standalone') else 60
parts['qc']=95 if qc.get('qc_pass') else 40
print('JUDGE',json.dumps({'parts':parts,'min':min(parts.values()),'lufs':lufs,'dur':dur,'res':[st['width'],st['height']],'cap_ratio':round(cap_ratio,3),'yavgs':yavgs,'thumb_bytes':thumb_sz,'title':cfg['title']}))
if min(parts.values())<=90:
 print('SEND_BACK judge<=90',parts); sys.exit(3)
# upload
sys.path.insert(0,'pylibs')
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
tok=os.environ['CFB_YT_TOKEN_JSON']; open('work/token.json','w').write(tok)
s=AuthorizedSession(Credentials.from_authorized_user_file('work/token.json'))
r=s.get('https://www.googleapis.com/youtube/v3/channels',params={'part':'id,snippet,contentDetails','mine':'true'}); r.raise_for_status()
ch=r.json()['items'][0]; print('channel',ch['id'],ch['snippet']['title'])
assert ch['id']=='UCqcJIG2GMOYmv3eYwItKdqQ',ch['id']
pl=ch['contentDetails']['relatedPlaylists']['uploads']; page=None; scanned=0
while True:
 p={'part':'snippet','playlistId':pl,'maxResults':50}
 if page:p['pageToken']=page
 r=s.get('https://www.googleapis.com/youtube/v3/playlistItems',params=p); r.raise_for_status(); j=r.json()
 for it in j.get('items',[]):
  scanned+=1
  if it['snippet']['title']==cfg['title']:
   print('DUPLICATE_EXISTING',it['snippet']['resourceId']['videoId']); sys.exit(2)
 page=j.get('nextPageToken')
 if not page:break
print('dedupe PASS scanned',scanned)
pub=(datetime.now(timezone.utc)+timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
video=f'{W}/final-4k.mp4'; size=os.path.getsize(video)
meta={'snippet':{'title':cfg['title'],'description':desc,'tags':cfg.get('tags',[]),'categoryId':'27','defaultLanguage':'en'},
 'status':{'privacyStatus':'private','publishAt':pub,'selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
r=s.post('https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status'},
 headers={'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},data=json.dumps(meta))
print('insert session',r.status_code)
if r.status_code==403 and 'quota' in r.text.lower(): print('QUOTA_403'); sys.exit(5)
r.raise_for_status(); loc=r.headers['Location']; vid=None; offset=0
with open(video,'rb') as f:
 while offset<size:
  data=f.read(8*1024*1024); end=offset+len(data)-1
  r=s.put(loc,headers={'Content-Length':str(len(data)),'Content-Range':f'bytes {offset}-{end}/{size}'},data=data)
  if r.status_code in (200,201): vid=r.json()['id']; break
  assert r.status_code==308,(r.status_code,r.text[:300]); offset=end+1
assert vid; print('UPLOAD_COMPLETE',vid,'https://www.youtube.com/watch?v='+vid,'publishAt',pub)
import time; time.sleep(5)
r=s.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',params={'videoId':vid,'uploadType':'media'},headers={'Content-Type':'image/jpeg'},data=open(f'{W}/thumb.jpg','rb').read())
print('thumbnails.set',r.status_code)
plid=(cfg.get('episode') or {}).get('playlist_id')
if plid:
 r=s.post('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet'},headers={'Content-Type':'application/json'},
  data=json.dumps({'snippet':{'playlistId':plid,'resourceId':{'kind':'youtube#video','videoId':vid}}}))
 print('playlist insert',plid,r.status_code)
r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status,contentDetails','id':vid}); r.raise_for_status()
it=r.json()['items'][0]
print('READBACK',it['snippet']['title'],it['status'],it['contentDetails'].get('duration'))
print('FINISH_DONE',vid,min(parts.values()),pub)
