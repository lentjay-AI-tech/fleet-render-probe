import subprocess,json,os,re,urllib.request,urllib.parse,io
os.makedirs('out',exist_ok=True); os.makedirs('yt',exist_ok=True); os.makedirs('frames',exist_ok=True)
# --- curl_cffi impersonation test + stock scrape ---
try:
 from curl_cffi import requests as creq
 def cget(u):
  r=creq.get(u,impersonate='chrome124',timeout=25); return r.status_code,r.text
except Exception as e:
 print('curl_cffi import fail',e); cget=lambda u:(0,'')
for name,u in [('pexels','https://www.pexels.com/search/videos/hourglass/'),('pixabay','https://pixabay.com/videos/search/hourglass/'),('videvo','https://www.videvo.net/search/hourglass/'),('mazwai','https://mazwai.com/search?q=hourglass'),('dareful','https://dareful.com/sitemap.xml')]:
 st,body=cget(u); print('CFFI',name,st,len(body),body[:120].replace('\n',' '),flush=True)
QUERIES=[("O3-C002","older man talking younger man"),("O3-C003","man waiting alone"),("O3-C004","hourglass"),("O3-C005","funeral cemetery mourners"),("O3-C013","man repairing chair"),("O3-C015","tired man"),("O3-C017","man door hallway"),("O3-C019","man gym entrance"),("O3-C021","man waiting clock"),("O3-C022","bored office man"),("O3-C023","family dinner argument"),("O3-C026","couple arguing"),("O3-C034","man wallet"),("O3-C035","counting coins hands"),("O3-C039","paying cash"),("O3-C041","man scrolling phone night"),("O3-C044","tired worker office"),("O3-C045","writing planner"),("O3-C047","closing laptop book"),("O3-C048","craftsman workshop"),("O3-C052","weightlifting fail"),("O3-C055","dripping faucet"),("O3-C058","man stage spotlight"),("O3-C063","old man writing"),("O3-C065","crowd street man"),("O3-C069","gravestone cemetery"),("O3-C070","man sunrise field breathing"),("O3-C071","stage performer spotlight"),("O3-C072","audience phones"),("O3-C074","man shower"),("O3-C075","business meeting man"),("O3-C078","two men conversation"),("O3-C079","confident man office walking"),("O3-C081","removing mask man"),("O3-C084","man speaking meeting"),("O3-C086","man couch television snacks"),("O3-C087","cold shower man"),("O3-C095","man meditating"),("O3-C097","man bed fan sleeping"),("O3-C098","man coffee morning"),("O3-C099","man phone dark"),("O3-C101","man walking street"),("O3-C103","packing boxes"),("O3-C105","friends bar drinking"),("O3-C109","man mirror"),("O3-C110","friends couch television"),("O3-C112","couple kitchen argument"),("O3-C114","factory workers"),("O3-C116","writing list"),("O3-C118","chalk line ground"),("O3-C126","man cemetery"),("O3-C128","family embrace home"),("O3-C130","lazy man couch"),("O3-C132","wall clock"),("O3-C134","father son call"),("O3-C136","woman packing office box"),("O3-C137","doctor patient"),("O3-C138","writing notebook"),("O3-C143","closing book"),("O3-C145","giving book"),("O3-C146","phone notification night")]
man=[]
import concurrent.futures as cf
def scrape(cue,q):
 out=[]
 for prov,url,pat in [('pexels','https://www.pexels.com/search/videos/'+urllib.parse.quote(q)+'/',r'https://videos\.pexels\.com/video-files/[^"\\ ]+\.mp4'),('pixabay','https://pixabay.com/videos/search/'+urllib.parse.quote(q)+'/',r'https://cdn\.pixabay\.com/video/[^"\\ ]+\.mp4')]:
  try: st,body=cget(url)
  except Exception as e: st,body=0,''
  urls=[]; seen=set()
  for u in re.findall(pat,body):
   u=u.replace('\\u002F','/'); key=u.split('/')[-2] if prov=='pexels' else u.split('/')[-1].split('-')[0]
   if key in seen: continue
   seen.add(key); urls.append(u)
  print(cue,prov,st,len(urls),flush=True)
  for u in urls[:2]: out.append({'cue':cue,'query':q,'provider':prov,'url':u,'search_url':url})
 return out[:3]
with cf.ThreadPoolExecutor(6) as ex:
 for r in ex.map(lambda x:scrape(*x),QUERIES): man+=r
for i,m in enumerate(man): m['idx']=i
def frames(m):
 m['frames']=[]
 for j,t in enumerate([1.0,4.0,7.0]):
  fn=f"frames/st-{m['idx']:03d}-{j}.jpg"
  subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',m['url'],'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',fn],timeout=60,capture_output=True)
  if os.path.exists(fn) and os.path.getsize(fn)>2000: m['frames'].append({'t':t,'file':fn})
 return m
with cf.ThreadPoolExecutor(10) as ex: man=list(ex.map(frames,man))
json.dump(man,open('out/manifest-stock2.json','w'),indent=1)
print('STOCK2',len(man),'withframes',sum(1 for m in man if m['frames']))
from PIL import Image,ImageDraw
items=[(f"{m['idx']} {m['cue']} {m['provider']} t{fr['t']}",fr['file']) for m in man for fr in m['frames']]
for s in range(0,len(items),36):
 chunk=items[s:s+36]; cols,tw,th=6,320,200; rows=(len(chunk)+cols-1)//cols
 im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,(lab,path) in enumerate(chunk):
  x,y=(i%cols)*tw,(i//cols)*(th+22)
  try:
   t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22))
  except:pass
  dr.text((x+4,y+4),lab[:52],fill=(255,255,0))
 im.save(f'out/sheet-stock2-{s//36:02d}.jpg',quality=72)
# --- yt POT test ---
for args in [[],['--extractor-args','youtube:player_client=tv']]:
 r=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360]','--simulate','-j','https://www.youtube.com/watch?v=J3wZoqElCgs']+args,capture_output=True,text=True,timeout=120)
 print('POTTEST',args,r.returncode,r.stderr[-200:].replace('\n',' '),flush=True)
 if r.returncode==0: json.dump({'ok_args':args},open('out/yt-pot.json','w')); break
# --- OV extra named ---
UA={'User-Agent':'Mozilla/5.0'}
def get(u):
 try:
  r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25); return r.status,r.read()
 except Exception as e: return getattr(e,'code',0),b''
ov=[]
for q in ['Musonius Rufus statue','Epictetus portrait','Enchiridion 1567','Meditations Marcus Aurelius 1643','Marcus Aurelius Meditations book','Epictetus bust','Seneca Letters manuscript']:
 st,body=get('https://api.openverse.org/v1/images/?q='+urllib.parse.quote(q)+'&page_size=10&license_type=all')
 print('OV3',q,st,flush=True)
 if st!=200: continue
 for r in json.loads(body).get('results',[]):
  if r.get('license') in ('by-nc','by-nc-sa','by-nc-nd','by-nd'): continue
  ov.append({'query':q,'title':r.get('title'),'license':r.get('license'),'license_version':r.get('license_version'),'creator':r.get('creator'),'url':r.get('url'),'landing':r.get('foreign_landing_url')})
for i,o in enumerate(ov):
 st,body=get(o['url'] or '')
 if st!=200 or len(body)<3000: continue
 try:
  im=Image.open(io.BytesIO(body)).convert('RGB'); im.thumbnail((640,640)); fn=f'frames/ov3-{i:03d}.jpg'; im.save(fn,quality=80); o['file']=fn
 except: pass
json.dump(ov,open('out/manifest-openverse3.json','w'),indent=1)
items=[(f"ov3-{i} {o['query']} {o['license']}",o['file']) for i,o in enumerate(ov) if o.get('file')]
if items:
 cols,tw,th=6,320,260; rows=(len(items)+cols-1)//cols
 im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,(lab,path) in enumerate(items):
  x,y=(i%cols)*tw,(i//cols)*(th+22); t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22)); dr.text((x+4,y+4),lab[:52],fill=(255,255,0))
 im.save('out/sheet-ov3.jpg',quality=75)
print('OV3',len(ov),len(items))
