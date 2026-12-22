import re,os,json,subprocess,urllib.request,urllib.parse,concurrent.futures as cf
os.makedirs('frames',exist_ok=True); os.makedirs('out',exist_ok=True)
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36','Accept-Language':'en-US,en;q=0.9'}
def get(u):
 try:
  r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25)
  return r.status,r.read().decode('utf-8','ignore')
 except Exception as e: return getattr(e,'code',0),str(e)
QUERIES=[
 ("O3-C002","older man talking younger man serious"),("O3-C003","man waiting alone door"),("O3-C004","hourglass sand falling"),
 ("O3-C005","funeral mourners cemetery"),("O3-C013","man repairing chair"),("O3-C015","tired man table head hands"),
 ("O3-C017","man standing closed door hallway"),("O3-C019","man entering gym"),("O3-C021","man waiting clock room"),
 ("O3-C022","bored man office cubicle"),("O3-C023","family dinner argument"),("O3-C026","couple arguing living room"),
 ("O3-C034","man holding wallet"),("O3-C035","hands counting coins"),("O3-C039","man paying cash shop"),
 ("O3-C041","man scrolling phone night bed"),("O3-C044","tired worker leaving office"),("O3-C045","man writing weekly planner"),
 ("O3-C047","man closing laptop reading book"),("O3-C048","craftsman workshop concentrated"),("O3-C052","man failing weight lifting gym"),
 ("O3-C055","leaking faucet dripping"),("O3-C058","man walking stage spotlight"),("O3-C063","old man writing desk"),
 ("O3-C065","crowd walking ignoring man"),("O3-C069","old gravestone cemetery"),("O3-C070","man breathing sunrise field"),
 ("O3-C071","man performing stage spotlight"),("O3-C072","audience looking phones"),("O3-C074","man shower water"),
 ("O3-C075","man silent business meeting"),("O3-C078","two men serious conversation"),("O3-C079","confident man walking office"),
 ("O3-C081","man removing mask"),("O3-C084","man speaking boardroom meeting"),("O3-C086","man couch snacks television"),
 ("O3-C087","man cold shower"),("O3-C095","man meditating silence"),("O3-C097","man sleeping bed fan"),
 ("O3-C098","man drinking coffee morning kitchen"),("O3-C099","man phone dark room scrolling"),("O3-C101","man walking street morning"),
 ("O3-C103","man packing boxes home"),("O3-C105","friends drinking bar laughing"),("O3-C109","man looking mirror"),
 ("O3-C110","friends couch watching television"),("O3-C112","couple arguing kitchen"),("O3-C114","factory workers assembly"),
 ("O3-C116","man writing list paper"),("O3-C118","drawing line ground chalk"),("O3-C126","man cemetery gravestone"),
 ("O3-C128","father family home embrace"),("O3-C130","lazy man couch remote"),("O3-C132","wall clock ticking"),
 ("O3-C134","father son phone call"),("O3-C136","woman packing box office"),("O3-C137","doctor talking patient"),
 ("O3-C138","man writing notebook list"),("O3-C143","man closing book standing"),("O3-C145","man giving book friend"),
 ("O3-C146","man phone notification night"),("O3-C008","old philosophy book library"),("O3-C031","man coins clock desk"),
 ("O3-C093","man locked room window"),("O3-C124","man opening door morning"),("O3-C040","empty wallet desk"),
]
man=[]
def scrape(cue,q):
 out=[]
 for prov,url,pat in [
  ('pexels','https://www.pexels.com/search/videos/'+urllib.parse.quote(q)+'/',r'https://videos\.pexels\.com/video-files/[^"\\ ]+\.mp4'),
  ('pixabay','https://pixabay.com/videos/search/'+urllib.parse.quote(q)+'/',r'https://cdn\.pixabay\.com/video/[^"\\ ]+\.mp4')]:
  st,body=get(url); urls=[]
  for u in re.findall(pat,body):
   u=u.replace('\\u002F','/')
   key=re.sub(r'[^0-9]','',u.split('/')[-2] if prov=='pexels' else u.split('/')[-1])[:12]
   if key not in [x[0] for x in urls]: urls.append((key,u))
  print(cue,prov,st,len(urls),flush=True)
  for key,u in urls[:2]: out.append({'cue':cue,'query':q,'provider':prov,'key':key,'url':u,'search_url':url})
 return out[:3]
with cf.ThreadPoolExecutor(8) as ex:
 for r in ex.map(lambda x:scrape(*x),QUERIES): man+=r
# extra lanes probe
for prov,url in [('videvo','https://www.videvo.net/search/hourglass/'),('dareful','https://dareful.com/'),('mazwai','https://mazwai.com/search?q=hourglass'),('openverse','https://api.openverse.org/v1/images/?q=Seneca%20bust&page_size=5')]:
 st,body=get(url); print('PROBE',prov,st,len(body),body[:200].replace('\n',' '),flush=True)
 json.dump({'provider':prov,'status':st,'len':len(body)},open(f'out/probe-{prov}.json','w'))
 if prov=='openverse' and st==200: open('out/openverse-seneca.json','w').write(body)
def frames(item):
 idx=man.index(item); item['idx']=idx; item['frames']=[]
 for j,t in enumerate([1.0,4.0,7.0]):
  fn=f"frames/{idx:03d}-{j}.jpg"
  r=subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',item['url'],'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',fn],timeout=60,capture_output=True)
  if os.path.exists(fn) and os.path.getsize(fn)>2000: item['frames'].append({'t':t,'file':fn})
 return item
with cf.ThreadPoolExecutor(10) as ex: man=list(ex.map(frames,man))
json.dump(man,open('out/manifest-stock.json','w'),indent=1)
print('STOCK',len(man),'withframes',sum(1 for m in man if m['frames']))
# Openverse named stills
named=['Seneca bust','Marcus Aurelius statue','Epictetus philosopher','Musonius Rufus','Enchiridion','Meditations Marcus Aurelius manuscript','Seneca philosopher','Marcus Aurelius bust']
ov=[]
for q in named:
 st,body=get('https://api.openverse.org/v1/images/?q='+urllib.parse.quote(q)+'&page_size=8&license_type=all')
 print('OV',q,st,flush=True)
 if st!=200: continue
 try: d=json.loads(body)
 except: continue
 for r in d.get('results',[])[:5]:
  ov.append({'query':q,'title':r.get('title'),'license':r.get('license'),'license_version':r.get('license_version'),'creator':r.get('creator'),'url':r.get('url'),'landing':r.get('foreign_landing_url'),'source':r.get('source')})
for i,o in enumerate(ov):
 if not o['url']: continue
 fn=f"frames/ov-{i:03d}.jpg"; o['file']=fn
 subprocess.run(['ffmpeg','-v','error','-i',o['url'],'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',fn],timeout=40,capture_output=True)
json.dump(ov,open('out/manifest-openverse.json','w'),indent=1)
print('OV items',len(ov))
# contact sheets
from PIL import Image,ImageDraw
def sheet(items,fn,cols=6,tw=320,th=200):
 rows=(len(items)+cols-1)//cols; im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,(label,path) in enumerate(items):
  x,y=(i%cols)*tw,(i//cols)*(th+22)
  try:
   t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22))
  except Exception: pass
  dr.text((x+4,y+4),label[:52],fill=(255,255,0))
 im.save(fn,quality=72)
items=[]
for m in man:
 for fr in m['frames']: items.append((f"{m['idx']} {m['cue']} {m['provider']} t{fr['t']}",fr['file']))
for s in range(0,len(items),36): sheet(items[s:s+36],f'out/sheet-stock-{s//36:02d}.jpg')
items=[(f"ov{i} {o['query']} {o['license']}",o.get('file','')) for i,o in enumerate(ov) if o.get('file') and os.path.exists(o['file'])]
for s in range(0,len(items),36): sheet(items[s:s+36],f'out/sheet-ov-{s//36:02d}.jpg')
print('sheets done')
