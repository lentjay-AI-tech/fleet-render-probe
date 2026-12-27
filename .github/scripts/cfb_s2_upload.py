import json, os, sys, hashlib, zipfile, tarfile, io, time
import requests
RUN_ID=os.environ['RUN_ID']; ART=os.environ['ARTIFACT_NAME']; TITLE=os.environ['TITLE']
DESC=open('/tmp/description.txt').read(); TAGS=json.loads(os.environ['TAGS_JSON'])
EXPECT_SHA=os.environ.get('EXPECT_SHA',''); PLAYLIST=os.environ.get('PLAYLIST_ID','')
CHANNEL='UCqcJIG2GMOYmv3eYwItKdqQ'
# download artifact
gh={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'}
r=requests.get(f'https://api.github.com/repos/lentjay-AI-tech/fleet-render-probe/actions/runs/{RUN_ID}/artifacts',headers=gh); r.raise_for_status()
arts=[a for a in r.json()['artifacts'] if a['name']==ART]
assert arts, 'artifact not found'
aid=arts[0]['id']; print('artifact',aid,arts[0]['size_in_bytes'])
r=requests.get(f'https://api.github.com/repos/lentjay-AI-tech/fleet-render-probe/actions/artifacts/{aid}/zip',headers=gh,stream=True); r.raise_for_status()
open('/tmp/art.zip','wb').write(r.content)
z=zipfile.ZipFile('/tmp/art.zip'); print(z.namelist())
enc=[n for n in z.namelist() if n.endswith('.tgz.enc')][0]
open('/tmp/bundle.tgz.enc','wb').write(z.read(enc))
import subprocess
subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-pass','env:BUNDLE_KEY','-in','/tmp/bundle.tgz.enc','-out','/tmp/bundle.tgz'],check=True)
tf=tarfile.open('/tmp/bundle.tgz'); names=tf.getnames(); print(names)
def extract(suffix,out):
    m=[n for n in names if n.endswith(suffix)]
    assert m, suffix
    open(out,'wb').write(tf.extractfile(m[0]).read()); return out
extract('final-4k.mp4','/tmp/final.mp4'); extract('thumb.jpg','/tmp/thumb.jpg')
sha=hashlib.sha256(open('/tmp/final.mp4','rb').read()).hexdigest()
print('final_bytes',os.path.getsize('/tmp/final.mp4'),'sha256',sha,'thumb_bytes',os.path.getsize('/tmp/thumb.jpg'))
if EXPECT_SHA: assert sha==EXPECT_SHA, 'SHA MISMATCH'
# YT session
d=json.loads(os.environ['CFB_YT_TOKEN_JSON'])
r=requests.post(d['token_uri'],data={'client_id':d['client_id'],'client_secret':d['client_secret'],'refresh_token':d['refresh_token'],'grant_type':'refresh_token'})
print('refresh',r.status_code); r.raise_for_status()
s=requests.Session(); s.headers['Authorization']='Bearer '+r.json()['access_token']
r=s.get('https://www.googleapis.com/youtube/v3/channels',params={'part':'snippet','mine':'true'}); r.raise_for_status()
ch=r.json()['items'][0]; print('CHANNEL',ch['id'],ch['snippet']['title'])
assert ch['id']==CHANNEL
# dedupe exact title
r=s.get('https://www.googleapis.com/youtube/v3/search',params={'part':'snippet','forMine':'true','type':'video','q':TITLE,'maxResults':10}); r.raise_for_status()
hits=[i for i in r.json().get('items',[]) if i['snippet']['title']==TITLE]
if hits:
    print('DEDUPE_EXISTING',hits[0]['id']['videoId']); sys.exit(0)
size=os.path.getsize('/tmp/final.mp4')
body={'snippet':{'title':TITLE,'description':DESC,'tags':TAGS,'categoryId':'27'},
      'status':{'privacyStatus':'public','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
r=s.post('https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status'},
         headers={'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},
         data=json.dumps(body))
print('init',r.status_code, r.text[:300] if r.status_code!=200 else '')
if r.status_code!=200: sys.exit(2)
loc=r.headers['Location']; data=open('/tmp/final.mp4','rb').read(); CH=8*1024*1024; off=0; vid=None
while off<size:
    end=min(off+CH,size)-1
    rr=requests.put(loc,headers={'Content-Length':str(end-off+1),'Content-Range':f'bytes {off}-{end}/{size}'},data=data[off:end+1])
    if rr.status_code==308:
        rng=rr.headers.get('Range',''); off=int(rng.split('-')[-1])+1 if rng else end+1; continue
    if rr.status_code in (200,201): vid=rr.json()['id']; break
    print('PUT_FAIL',rr.status_code,rr.text[:300]); sys.exit(3)
print('VIDEO_ID',vid)
# thumbnail
r=s.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',params={'videoId':vid,'uploadType':'media'},
         headers={'Content-Type':'image/jpeg'},data=open('/tmp/thumb.jpg','rb').read())
print('thumbnail_set',r.status_code, r.text[:200] if r.status_code!=200 else '')
# playlist
if PLAYLIST:
    r=s.post('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet'},
             json={'snippet':{'playlistId':PLAYLIST,'resourceId':{'kind':'youtube#video','videoId':vid}}})
    print('playlist_add',r.status_code, r.text[:200] if r.status_code not in (200,201) else '')
time.sleep(15)
r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status,contentDetails','id':vid})
it=r.json()['items'][0]
print('READBACK',json.dumps({'id':vid,'privacy':it['status']['privacyStatus'],'title':it['snippet']['title'],
  'duration':it['contentDetails']['duration'],'thumbs':sorted(it['snippet'].get('thumbnails',{}).keys()),
  'madeForKids':it['status'].get('madeForKids'),'containsSyntheticMedia':it['status'].get('containsSyntheticMedia')}))
