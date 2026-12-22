import subprocess,json,os
os.makedirs('yt',exist_ok=True); os.makedirs('out',exist_ok=True)
SEARCHES=['Marcus Aurelius statue documentary','Seneca philosopher documentary','Epictetus Stoic documentary','Musonius Rufus Stoic','Enchiridion Epictetus book explained','ancient Roman funeral documentary','Marcus Aurelius Meditations documentary','Stoic cold shower discipline']
man=[]
for q in SEARCHES:
 r=subprocess.run(['yt-dlp','--no-warnings','-j','--flat-playlist',f'ytsearch3:{q}'],capture_output=True,text=True,timeout=120)
 for line in r.stdout.splitlines()[:3]:
  try: d=json.loads(line)
  except: continue
  man.append({'query':q,'id':d.get('id'),'title':d.get('title'),'channel':d.get('channel') or d.get('uploader'),'duration':d.get('duration'),'url':d.get('url') or ('https://www.youtube.com/watch?v='+str(d.get('id')))})
 print(q,len(man),r.returncode,r.stderr[:200],flush=True)
# dedupe, cap duration 3600, download 360p first 12
seen=set(); sel=[]
for m in man:
 if m['id'] in seen or (m['duration'] or 9999)>3600: continue
 seen.add(m['id']); sel.append(m)
sel=sel[:14]
for m in sel:
 fn=f"yt/{m['id']}.mp4"
 r=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360][ext=mp4]/worst[height<=360]/worst','-o',fn,m['url']],capture_output=True,text=True,timeout=300)
 m['dl_rc']=r.returncode; m['dl_err']=r.stderr[-300:]
 print('DL',m['id'],r.returncode,os.path.getsize(fn) if os.path.exists(fn) else 0,flush=True)
 if os.path.exists(fn):
  dur=m['duration'] or 600; step=max(10,int(dur/24)); m['step']=step; m['frames']=[]
  for i,t in enumerate(range(0,int(dur),step)):
   f=f"yt/{m['id']}-{i:02d}.jpg"
   subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',fn,'-frames:v','1','-vf','scale=320:-2','-q:v','6','-y',f],timeout=60,capture_output=True)
   if os.path.exists(f): m['frames'].append({'t':t,'file':f})
  os.remove(fn)
json.dump(sel,open('out/manifest-youtube.json','w'),indent=1)
from PIL import Image,ImageDraw
for vi,m in enumerate(sel):
 items=m.get('frames',[])
 if not items: continue
 cols=6; tw,th=320,200; rows=(len(items)+cols-1)//cols
 im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,fr in enumerate(items):
  x,y=(i%cols)*tw,(i//cols)*(th+22)
  try:
   t=Image.open(fr['file']).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22))
  except: pass
  dr.text((x+4,y+4),f"{m['id']} t={fr['t']}s",fill=(255,255,0))
 im.save(f"out/sheet-yt-{vi:02d}-{m['id']}.jpg",quality=72)
print('YT done',len(sel))
