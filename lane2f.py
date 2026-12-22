import re,os,json,subprocess,concurrent.futures as cf
os.makedirs('out',exist_ok=True); os.makedirs('frames',exist_ok=True); os.makedirs('yt',exist_ok=True)
from curl_cffi import requests as creq
def cget(u):
 try:
  r=creq.get(u,impersonate='chrome124',timeout=25); return r.status_code,r.text
 except Exception as e: return 0,str(e)
# Dareful own uploads only (reject shutterstock previews)
pages=['https://dareful.com/fog-mist-landscape/','https://dareful.com/foggy-mountain-landscape/','https://dareful.com/free-4k-stock-video-clip-of-times-square-in-new-york-city-stock-footage/','https://dareful.com/sunset-sunrise-landscape/','https://dareful.com/people-beach-ocean/']
man=[]
for p in pages:
 st,b=cget(p); urls=[u for u in re.findall(r'https?://[^"\\ ]+\.mp4[^"\\ ]*',b) if 'dareful.com/wp-content' in u]
 print('DAREFUL',p,st,urls[:3],flush=True)
 for u in urls[:2]: man.append({'provider':'dareful','page':p,'url':u.split('?')[0]})
for i,m in enumerate(man):
 m['idx']=i; m['frames']=[]
 for j,t in enumerate([1.0,4.0,7.0]):
  fn=f"frames/df-{i:02d}-{j}.jpg"
  subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',m['url'],'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',fn],timeout=45,capture_output=True)
  if os.path.exists(fn) and os.path.getsize(fn)>2000: m['frames'].append({'t':t,'file':fn})
json.dump(man,open('out/manifest-dareful.json','w'),indent=1)
from PIL import Image,ImageDraw
items=[(f"df{m['idx']} {m['page'].split('/')[-2][:28]} t{fr['t']}",fr['file']) for m in man for fr in m['frames']]
if items:
 cols,tw,th=6,320,200; rows=(len(items)+cols-1)//cols
 im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,(lab,path) in enumerate(items):
  x,y=(i%cols)*tw,(i//cols)*(th+22); t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22)); dr.text((x+4,y+4),lab[:52],fill=(255,255,0))
 im.save('out/sheet-dareful.jpg',quality=72)
# YouTube with bgutil POT
r=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360]','--simulate','-j','https://www.youtube.com/watch?v=J3wZoqElCgs'],capture_output=True,text=True,timeout=120)
print('YTBG2',r.returncode,r.stderr[-250:].replace('\n',' '),flush=True)
json.dump({'rc':r.returncode,'err':r.stderr[-300:]},open('out/yt-bgutil2.json','w'))
if r.returncode==0:
 SEARCHES=['Daily Stoic Seneca','Daily Stoic Marcus Aurelius','Einzelganger Stoicism','Marcus Aurelius statue Rome documentary','Seneca philosopher documentary','Epictetus Stoic documentary','memento mori hourglass','cold shower discipline','funeral mourners','comfort is killing you stoic','no one is coming to save you','Seneca shortness of life']
 sel=[]; seen=set()
 for q in SEARCHES:
  rr=subprocess.run(['yt-dlp','--no-warnings','-j','--flat-playlist',f'ytsearch3:{q}'],capture_output=True,text=True,timeout=90)
  for line in rr.stdout.splitlines()[:3]:
   try:d=json.loads(line)
   except:continue
   if d.get('id') in seen or not d.get('duration') or d['duration']>1800: continue
   seen.add(d['id']); sel.append({'query':q,'id':d['id'],'title':d.get('title'),'channel':d.get('channel') or d.get('uploader'),'duration':d['duration']})
 sel=sel[:24]
 for m in sel:
  fn=f"yt/{m['id']}.mp4"
  rr=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360][ext=mp4]/worst[height<=360]/worst','-o',fn,f"https://www.youtube.com/watch?v={m['id']}"],capture_output=True,text=True,timeout=240)
  m['dl_rc']=rr.returncode; print('DL',m['id'],rr.returncode,os.path.getsize(fn) if os.path.exists(fn) else 0,flush=True)
  if os.path.exists(fn) and os.path.getsize(fn)>10000:
   step=max(8,int(m['duration']/30)); m['step']=step; m['frames']=[]
   for i,t in enumerate(range(0,int(m['duration']),step)):
    f=f"yt/{m['id']}-{i:02d}.jpg"
    subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',fn,'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',f],timeout=60,capture_output=True)
    if os.path.exists(f): m['frames'].append({'t':t,'file':f})
   os.remove(fn)
 json.dump(sel,open('out/manifest-youtube6.json','w'),indent=1)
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
  im.save(f"out/sheet-yt6-{vi:02d}-{m['id']}.jpg",quality=72)
