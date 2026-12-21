import subprocess,json,urllib.request,urllib.parse
def t(name,fn):
 try: print(name,fn())
 except Exception as e: print(name,'ERR',str(e)[:300])
def yt():
 r=subprocess.run(['yt-dlp','--no-warnings','-f','bv*[height<=720]+ba/b[height<=720]','--download-sections','*0-4','-o','/tmp/yt.%(ext)s','ytsearch1:man writing journal vertical'],capture_output=True,text=True,timeout=120)
 return r.returncode, r.stderr[-300:]
t('YTDLP',yt)
def wiki():
 u='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','generator':'search','gsrsearch':'filetype:video man writing journal','gsrnamespace':6,'gsrlimit':3,'prop':'imageinfo','iiprop':'url|size|mime'})
 d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'stoic-capture'}),timeout=30))
 return [p['title'] for p in d.get('query',{}).get('pages',{}).values()]
t('WIKI',wiki)
def ov():
 u='https://api.openverse.org/v1/videos/?'+urllib.parse.urlencode({'q':'man writing journal','page_size':3})
 d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'stoic-capture'}),timeout=30))
 return d.get('result_count'),[r.get('foreign_landing_url') for r in d.get('results',[])]
t('OPENVERSE',ov)
def arch():
 u='https://archive.org/advancedsearch.php?'+urllib.parse.urlencode({'q':'man writing journal AND mediatype:movies','fl[]':'identifier','rows':3,'output':'json'})
 d=json.load(urllib.request.urlopen(u,timeout=30)); return d['response']['numFound']
t('ARCHIVE',arch)
