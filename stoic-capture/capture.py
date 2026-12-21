import json,os,subprocess,hashlib,urllib.request,urllib.parse,sys,time
CUES=json.load(open('stoic-capture/cues.json'))
SKIP=set(json.loads(os.environ.get('SKIP_IDS','[]')))  # source ids to reject
ONLY=os.environ.get('ONLY','')  # comma old_id:i list, empty=all
only=set(ONLY.split(',')) if ONLY else None
os.makedirs('bundle/clips',exist_ok=True); os.makedirs('bundle/frames',exist_ok=True)
used=set(SKIP); manifest=[]
def get(url,headers={}):
 req=urllib.request.Request(url,headers={'User-Agent':'stoic-capture',**headers})
 return json.load(urllib.request.urlopen(req,timeout=30))
def pexels(q):
 k=os.environ.get('PEXELS_API_KEY','')
 if not k: return []
 d=get('https://api.pexels.com/videos/search?'+urllib.parse.urlencode({'query':q,'orientation':'portrait','per_page':15,'size':'medium'}),{'Authorization':k})
 out=[]
 for v in d.get('videos',[]):
  files=[f for f in v['video_files'] if f['height']>f['width'] and f['width']>=540]
  if files and v['duration']>=4:
   f=min(files,key=lambda x:abs(x['width']-720))
   out.append({'src':'pexels','id':f"pexels-{v['id']}",'url':f['link'],'credit':f"Pexels / {v['user']['name']}",'page':v['url'],'w':f['width'],'h':f['height']})
 return out
def pixabay(q):
 k=os.environ.get('PIXABAY_API_KEY','')
 if not k: return []
 d=get('https://pixabay.com/api/videos/?'+urllib.parse.urlencode({'key':k,'q':q,'per_page':20,'safesearch':'true'}))
 out=[]
 for v in d.get('hits',[]):
  for s in v['videos'].values():
   if s['height']>s['width'] and s['width']>=540 and v['duration']>=4:
    out.append({'src':'pixabay','id':f"pixabay-{v['id']}",'url':s['url'],'credit':f"Pixabay / {v['user']}",'page':v['pageURL'],'w':s['width'],'h':s['height']}); break
 return out
for n,c in enumerate(CUES):
 key=f"{c['old_id']}:{c['i']}"
 if only and key not in only: continue
 cands=[]
 for fn in (pexels,pixabay):
  try: cands+=fn(c['query'])
  except Exception as e: print(key,fn.__name__,'ERR',e,flush=True)
  if any(x['id'] not in used for x in cands): break
 pick=next((x for x in cands if x['id'] not in used),None)
 if not pick:
  manifest.append({**c,'status':'BLOCKED_NO_MATCH'}); print(key,'BLOCKED',flush=True); continue
 used.add(pick['id'])
 name=f"{c['pipeline']}_{c['old_id']}_c{c['i']}.mp4"; dst=f'bundle/clips/{name}'
 try:
  subprocess.run(['ffmpeg','-v','error','-y','-i',pick['url'],'-t','4','-an','-vf','scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280','-c:v','libx264','-crf','26','-preset','veryfast',dst],check=True,timeout=120)
  fr=f"bundle/frames/{name[:-4]}.jpg"
  subprocess.run(['ffmpeg','-v','error','-y','-ss','1.5','-i',dst,'-frames:v','1','-vf','scale=180:320',fr],check=True,timeout=60)
  sha=hashlib.sha256(open(dst,'rb').read()).hexdigest()
  manifest.append({**c,'status':'CAPTURED','file':f'clips/{name}','frame':f'frames/{name[:-4]}.jpg','sha256':sha,'source':pick['src'],'source_id':pick['id'],'credit':pick['credit'],'source_page':pick['page'],'src_w':pick['w'],'src_h':pick['h'],'vertical_native':pick['h']>pick['w'],'audio':'stripped'})
 except Exception as e:
  manifest.append({**c,'status':'BLOCKED_DOWNLOAD','err':str(e)[:200],'source_id':pick['id']})
 print(n+1,'/',len(CUES),key,manifest[-1]['status'],flush=True)
 time.sleep(0.2)
json.dump(manifest,open('bundle/asset-manifest.json','w'),indent=1)
# contact sheets: 4 shorts per sheet
from PIL import Image,ImageDraw
caps=[m for m in manifest if m['status']=='CAPTURED']
shorts={}
for m in caps: shorts.setdefault((m['pipeline'],m['old_id']),[]).append(m)
keys=sorted(shorts)
for si in range(0,len(keys),4):
 sheet=Image.new('RGB',(7*184,4*348),'white'); dr=ImageDraw.Draw(sheet)
 for r,k in enumerate(keys[si:si+4]):
  dr.text((2,r*348+2),f"{k[0]}/{k[1]}",fill='black')
  for m in sorted(shorts[k],key=lambda x:x['i']):
   try:
    im=Image.open('bundle/'+m['frame']); sheet.paste(im,(m['i']*184+2,r*348+20))
    dr.text((m['i']*184+4,r*348+322),f"c{m['i']}",fill='black')
   except Exception: pass
 sheet.save(f'bundle/sheet-{si//4:02d}.jpg',quality=80)
print('CAPTURED',len(caps),'/',len(manifest),'shorts',len(shorts))
