import json,urllib.request,urllib.parse
def wiki(q):
 u='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','generator':'search','gsrsearch':q+' filetype:video','gsrnamespace':6,'gsrlimit':20,'prop':'imageinfo','iiprop':'url|size|mime|extmetadata'})
 d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'stoic-capture/1.0'}),timeout=30))
 pages=d.get('query',{}).get('pages',{}).values()
 vids=[p for p in pages if p.get('imageinfo') and 'video' in p['imageinfo'][0]['mime']]
 return len(vids),[(p['title'][:60],p['imageinfo'][0]['width'],p['imageinfo'][0]['height']) for p in vids[:3]]
for q in ['marcus aurelius rome','man writing','squat exercise','man walking street','sunrise','boxing training','couple arguing','phone scrolling']:
 try: print(q,wiki(q))
 except Exception as e: print(q,'ERR',e)
