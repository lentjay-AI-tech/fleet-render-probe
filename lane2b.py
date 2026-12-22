import subprocess,json,os,re,urllib.request,urllib.parse
os.makedirs('out',exist_ok=True); os.makedirs('yt',exist_ok=True); os.makedirs('frames',exist_ok=True)
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36'}
def get(u):
 try:
  r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25); return r.status,r.read()
 except Exception as e: return getattr(e,'code',0),b''
# 1 yt client matrix
clients=['tv','android_vr','ios','mweb','web_safari','android','tv_embedded','web_embedded']
good=None
for c in clients:
 r=subprocess.run(['yt-dlp','--no-warnings','--extractor-args',f'youtube:player_client={c}','-f','worst[height<=360]','--simulate','-j','https://www.youtube.com/watch?v=J3wZoqElCgs'],capture_output=True,text=True,timeout=90)
 print('CLIENT',c,r.returncode,r.stderr[-160:].replace('\n',' '),flush=True)
 if r.returncode==0: good=c; break
json.dump({'good_client':good},open('out/yt-client.json','w'))
SEARCHES=['Daily Stoic Seneca','Daily Stoic Marcus Aurelius','Einzelganger Stoicism','Stoic philosophy documentary statue','Marcus Aurelius statue Rome','Seneca bust museum','Epictetus Discourses','memento mori hourglass stoic','cold shower discipline stoic','funeral mourners whisper stoic','man scrolling phone stoic','comfort is killing you stoic','regret failure stoic','no one is coming to save you stoic','time is running out stoic Seneca shortness of life']
man=[]
if good:
 for q in SEARCHES:
  r=subprocess.run(['yt-dlp','--no-warnings','-j','--flat-playlist',f'ytsearch3:{q}'],capture_output=True,text=True,timeout=90)
  for line in r.stdout.splitlines()[:3]:
   try:d=json.loads(line)
   except:continue
   man.append({'query':q,'id':d.get('id'),'title':d.get('title'),'channel':d.get('channel') or d.get('uploader'),'duration':d.get('duration')})
 seen=set(); sel=[]
 for m in man:
  if m['id'] in seen or not m['duration'] or m['duration']>1800: continue
  seen.add(m['id']); sel.append(m)
 sel=sel[:24]
 for m in sel:
  fn=f"yt/{m['id']}.mp4"
  r=subprocess.run(['yt-dlp','--no-warnings','--extractor-args',f'youtube:player_client={good}','-f','worst[height<=360][ext=mp4]/worst[height<=360]/worst','-o',fn,f"https://www.youtube.com/watch?v={m['id']}"],capture_output=True,text=True,timeout=240)
  m['dl_rc']=r.returncode; print('DL',m['id'],r.returncode,os.path.getsize(fn) if os.path.exists(fn) else 0,flush=True)
  if os.path.exists(fn) and os.path.getsize(fn)>10000:
   step=max(8,int(m['duration']/30)); m['step']=step; m['frames']=[]
   for i,t in enumerate(range(0,int(m['duration']),step)):
    f=f"yt/{m['id']}-{i:02d}.jpg"
    subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',fn,'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',f],timeout=60,capture_output=True)
    if os.path.exists(f): m['frames'].append({'t':t,'file':f})
   os.remove(fn)
 json.dump(sel,open('out/manifest-youtube2.json','w'),indent=1)
 from PIL import Image,ImageDraw
 for vi,m in enumerate(sel):
  items=m.get('frames',[])
  if not items: continue
  cols,tw,th=6,320,200; rows=(len(items)+cols-1)//cols
  im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
  for i,fr in enumerate(items):
   x,y=(i%cols)*tw,(i//cols)*(th+22)
   try:
    t=Image.open(fr['file']).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22))
   except:pass
   dr.text((x+4,y+4),f"{m['id']} t={fr['t']}s",fill=(255,255,0))
  im.save(f"out/sheet-yt2-{vi:02d}-{m['id']}.jpg",quality=72)
# 2 Dareful catalog
st,body=get('https://dareful.com/'); txt=body.decode('utf-8','ignore')
links=sorted(set(re.findall(r'href="(/[^"]*)"',txt)))
print('DAREFUL',st,links[:40],flush=True)
json.dump({'status':st,'links':links},open('out/dareful.json','w'))
# 3 Openverse named, license filter, urllib download
named=['Seneca bust','Marcus Aurelius bust','Marcus Aurelius statue Rome','Epictetus engraving','Musonius Rufus','Enchiridion Epictetus title page','Meditations Marcus Aurelius title page','Seneca On the Shortness of Life','Discourses of Epictetus','Seneca frontispiece']
ov=[]
for q in named:
 st,body=get('https://api.openverse.org/v1/images/?q='+urllib.parse.quote(q)+'&page_size=10&license_type=all')
 print('OV',q,st,flush=True)
 if st!=200: continue
 for r in json.loads(body).get('results',[]):
  if r.get('license') in ('by-nc','by-nc-sa','by-nc-nd','by-nd'): continue
  ov.append({'query':q,'title':r.get('title'),'license':r.get('license'),'license_version':r.get('license_version'),'creator':r.get('creator'),'url':r.get('url'),'landing':r.get('foreign_landing_url'),'source':r.get('source')})
from PIL import Image,ImageDraw
import io
for i,o in enumerate(ov):
 st,body=get(o['url'] or '')
 if st!=200 or len(body)<3000: continue
 try:
  im=Image.open(io.BytesIO(body)).convert('RGB'); im.thumbnail((640,640)); fn=f'frames/ov2-{i:03d}.jpg'; im.save(fn,quality=80); o['file']=fn
 except Exception as e: print('OVIMG fail',i,e)
json.dump(ov,open('out/manifest-openverse2.json','w'),indent=1)
items=[(f"ov2-{i} {o['query']} {o['license']}",o['file']) for i,o in enumerate(ov) if o.get('file')]
cols,tw,th=6,320,260; rows=(len(items)+cols-1)//cols or 1
im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
for i,(lab,path) in enumerate(items):
 x,y=(i%cols)*tw,(i//cols)*(th+22)
 t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22)); dr.text((x+4,y+4),lab[:52],fill=(255,255,0))
im.save('out/sheet-ov2.jpg',quality=75)
print('OV2',len(ov),'imgs',len(items))
