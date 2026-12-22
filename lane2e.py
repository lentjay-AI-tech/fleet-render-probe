import re,os,json,subprocess,urllib.parse,urllib.request,io,concurrent.futures as cf
os.makedirs('out',exist_ok=True); os.makedirs('frames',exist_ok=True)
from curl_cffi import requests as creq
def cget(u):
 try:
  r=creq.get(u,impersonate='chrome124',timeout=25); return r.status_code,r.text
 except Exception as e: return 0,str(e)
# Dareful sitemap chain
st,body=cget('https://dareful.com/sitemap.xml'); print('DAREFUL sitemap',st,len(body),body[:500])
locs=re.findall(r'<loc>([^<]+)</loc>',body); print('locs',locs[:20])
pages=[]
for loc in locs[:10]:
 st,b=cget(loc); ls=re.findall(r'<loc>([^<]+)</loc>',b); print(' sub',loc,st,len(ls)); pages+=ls
json.dump(pages,open('out/dareful-pages.json','w'))
print('dareful pages',len(pages),pages[:20])
# sample video pages for mp4 pattern
for p in pages[:5]:
 st,b=cget(p); print(' page',p,st,len(b),re.findall(r'https?://[^"\\ ]+\.mp4[^"\\ ]*',b)[:3])
# Common Crawl index probes
for name,u in [('cc-pexels','https://index.commoncrawl.org/CC-MAIN-2026-30-index?url=pexels.com/search/videos/hourglass*&output=json'),('cc-pixabay','https://index.commoncrawl.org/CC-MAIN-2026-30-index?url=pixabay.com/videos/search/hourglass*&output=json'),('cc-collinfo','https://index.commoncrawl.org/collinfo.json')]:
 st,b=cget(u); print('CC',name,st,len(b),b[:300].replace('\n',' '))
# Openverse retry named missing
UA={'User-Agent':'Mozilla/5.0'}
def get(u):
 try:
  r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25); return r.status,r.read()
 except Exception as e: return getattr(e,'code',0),b''
ov=[]
for q in ['Musonius Rufus','Enchiridion Epictetus','Meditations Marcus Aurelius','Epictetus','Marcus Aurelius Meditations']:
 st,body=get('https://api.openverse.org/v1/images/?q='+urllib.parse.quote(q)+'&page_size=20&license_type=all')
 print('OV5',q,st,flush=True)
 if st!=200: continue
 for r in json.loads(body).get('results',[]):
  if r.get('license') in ('by-nc','by-nc-sa','by-nc-nd','by-nd'): continue
  ov.append({'query':q,'title':r.get('title'),'license':r.get('license'),'license_version':r.get('license_version'),'creator':r.get('creator'),'url':r.get('url'),'landing':r.get('foreign_landing_url')})
from PIL import Image,ImageDraw
for i,o in enumerate(ov):
 st,body=get(o['url'] or '')
 if st!=200 or len(body)<3000: continue
 try:
  im=Image.open(io.BytesIO(body)).convert('RGB'); im.thumbnail((640,640)); fn=f'frames/ov5-{i:03d}.jpg'; im.save(fn,quality=80); o['file']=fn
 except: pass
json.dump(ov,open('out/manifest-openverse5.json','w'),indent=1)
items=[(f"ov5-{i} {o['query']} {o['license']}",o['file']) for i,o in enumerate(ov) if o.get('file')]
if items:
 cols,tw,th=6,320,260; rows=(len(items)+cols-1)//cols
 im=Image.new('RGB',(cols*tw,rows*(th+22)),(20,20,20)); dr=ImageDraw.Draw(im)
 for i,(lab,path) in enumerate(items):
  x,y=(i%cols)*tw,(i//cols)*(th+22); t=Image.open(path).convert('RGB'); t.thumbnail((tw,th)); im.paste(t,(x,y+22)); dr.text((x+4,y+4),lab[:52],fill=(255,255,0))
 im.save('out/sheet-ov5.jpg',quality=75)
print('OV5 items',len(ov),len(items))
# yt test (bgutil server started in wf)
r=subprocess.run(['yt-dlp','--no-warnings','-f','worst[height<=360]','--simulate','-j','https://www.youtube.com/watch?v=J3wZoqElCgs'],capture_output=True,text=True,timeout=120)
print('YTBG',r.returncode,r.stderr[-250:].replace('\n',' '),flush=True)
json.dump({'rc':r.returncode},open('out/yt-bgutil.json','w'))
