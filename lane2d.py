import re,os,json,subprocess,urllib.parse,concurrent.futures as cf
os.makedirs('out',exist_ok=True); os.makedirs('frames',exist_ok=True)
from curl_cffi import requests as creq
def cget(u):
 try:
  r=creq.get(u,impersonate='chrome124',timeout=25); return r.status_code,r.text
 except Exception as e: return 0,str(e)
for name,u in [('videvo','https://www.videvo.net/search/hourglass/'),('mazwai','https://mazwai.com/search?q=hourglass'),('dareful','https://dareful.com/main-sitemap.xml')]:
 st,body=cget(u); print('PROBE',name,st,len(body),flush=True)
 open(f'out/probe-{name}.txt','w').write(body[:400000])
 print(' mp4s',re.findall(r'https?://[^"\\ ]+\.mp4[^"\\ ]*',body)[:6])
 print(' locs',re.findall(r'<loc>([^<]+)</loc>',body)[:10])
QUERIES=[("O3-C004","hourglass"),("O3-C005","funeral"),("O3-C041","man phone night"),("O3-C055","dripping water"),("O3-C063","old man writing"),("O3-C069","gravestone"),("O3-C074","shower man"),("O3-C086","man couch"),("O3-C087","cold shower"),("O3-C095","meditation man"),("O3-C099","phone dark"),("O3-C109","man mirror"),("O3-C132","clock"),("O3-C002","two men talking"),("O3-C022","office man"),("O3-C026","couple arguing"),("O3-C035","coins hands"),("O3-C052","weightlifting"),("O3-C058","stage spotlight"),("O3-C070","sunrise man"),("O3-C084","business meeting"),("O3-C101","man walking"),("O3-C105","friends bar"),("O3-C126","cemetery"),("O3-C137","doctor patient")]
man=[]
def scrape(cue,q):
 out=[]
 for prov,url in [('mazwai','https://mazwai.com/search?q='+urllib.parse.quote(q)),('videvo','https://www.videvo.net/search/'+urllib.parse.quote(q)+'/')]:
  st,body=cget(url)
  urls=[]
  for u in re.findall(r'https?://[^"\\ ]+\.mp4[^"\\ ]*',body):
   u=u.replace('\\u002F','/').split('?')[0]
   if u not in urls: urls.append(u)
  print(cue,prov,st,len(urls),flush=True)
  for u in urls[:2]: out.append({'cue':cue,'query':q,'provider':prov,'url':u,'search_url':url})
 return out[:3]
with cf.ThreadPoolExecutor(6) as ex:
 for r in ex.map(lambda x:scrape(*x),QUERIES): man+=r
for i,m in enumerate(man): m['idx']=i
def frames(m):
 m['frames']=[]
 for j,t in enumerate([1.0,4.0,7.0]):
  fn=f"frames/vm-{m['idx']:03d}-{j}.jpg"
  subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',m['url'],'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',fn],timeout=45,capture_output=True)
  if os.path.exists(fn) and os.path.getsize(fn)>2000: m['frames'].append({'t':t,'file':fn})
 return m
with cf.ThreadPoolExecutor(10) as ex: man=list(ex.map(frames,man))
json.dump(man,open('out/manifest-vm.json','w'),indent=1)
print('VM',len(man),'withframes',sum(1 for m in man if m['frames']))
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
 im.save(f'out/sheet-vm-{s//36:02d}.jpg',quality=72)
for args in [[],['--extractor-args','youtube:player_client=tv,web']]:
 r=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360]','--simulate','-j','https://www.youtube.com/watch?v=J3wZoqElCgs']+args,capture_output=True,text=True,timeout=120)
 print('YTWPC',args,r.returncode,r.stderr[-200:].replace('\n',' '),flush=True)
