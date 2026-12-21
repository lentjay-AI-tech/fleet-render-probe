import json,os,sys,time,urllib.request,urllib.parse,re
from PIL import Image,ImageDraw
UA={"User-Agent":"WrittenInScripture/1.0 (justjay472026@gmail.com)"}
def get(u):
    for a in range(3):
        try:
            r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60))
            if 'error' in r: raise Exception(r['error'].get('code'))
            return r
        except Exception as e:
            print('retry',e); time.sleep(5*(a+1))
    return {}
def commons(query,kind,limit=12):
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","list":"search","srsearch":f"filetype:{kind} {query}","srnamespace":6,"srlimit":limit,"format":"json"})
    r=get(u); titles=[x["title"] for x in r.get("query",{}).get("search",[])]
    if not titles: return []
    u2="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":"|".join(titles),"prop":"imageinfo","iiprop":"url|size|mime","iiurlwidth":640,"format":"json"})
    r2=get(u2); by={}
    for pg in (r2.get("query",{}).get("pages",{}) or {}).values():
        ii=(pg.get("imageinfo") or [{}])[0]; by[pg.get("title","")]=ii
    out=[]
    for title in titles:
        ii=by.get(title,{})
        if kind=='video' and not ii.get("mime","").startswith("video"): continue
        if kind=='bitmap' and not ii.get("mime","").startswith("image"): continue
        fn=title[5:] if title.startswith("File:") else title
        out.append({"source":"Wikimedia Commons"+(" photo" if kind=='bitmap' else ""),"title":title,"url":ii.get("descriptionurl"),
          "dl":(ii.get("thumburl") if kind=='bitmap' else "https://commons.wikimedia.org/wiki/Special:FilePath/"+urllib.parse.quote(fn)+"?width=1280"),
          "thumb":ii.get("thumburl"),"photo":kind=='bitmap',"key":("photo:" if kind=='bitmap' else "commons:")+title,"size":ii.get("size",0)})
    return out
SYN={
"europe city skyline night aerial":"Brussels skyline night","smartphone identity scan gate":"QR code scanning smartphone",
"european parliament building brussels":"European Parliament Brussels building","person holding smartphone city":"holding smartphone street",
"berlin city aerial winter":"Berlin aerial view","government building flags europe":"European Commission building flags",
"bank building city people walking":"bank building street people","airport security gate people":"airport security checkpoint",
"ancient babylon ruins desert":"Babylon ruins Ishtar","fire flames furnace dark":"furnace fire flames",
"old man praying window light":"man praying church","open bible candlelight pages":"open Bible candle",
"person reading bible home":"reading Bible","city surveillance camera street":"surveillance camera street",
"reading documents desk glasses":"reading documents desk","sunrise mountains valley light":"sunrise mountains valley",
"jerusalem old city sunset":"Jerusalem old city sunset","calendar december winter window":"December calendar winter",
"hands praying bible sunrise":"praying hands Bible","copenhagen denmark city canal":"Copenhagen canal Nyhavn",
"european union flag building":"European Union flag waving","ancient stone tablets museum":"stone tablets museum",
"family kitchen table documents":"family kitchen table","sunrise city skyline golden":"city skyline sunrise",
"volcano eruption ash plume":"volcano eruption ash plume",
"volcano eruption lava night":"volcano lava eruption night","volcano ash cloud mountain":"volcano ash cloud",
"lava flow volcano slope":"lava flow volcano","volcano smoke sky aerial":"volcano smoke aerial",
"earth from space night":"Earth from space night","ancient scroll parchment candle":"Dead Sea Scrolls parchment",
"dry cracked earth field":"cracked dry earth","jerusalem city sunrise aerial":"Jerusalem sunrise aerial",
"person praying church light":"praying church","red sunset sky clouds":"red sunset clouds",
"village mountain indonesia rice fields":"Indonesia rice terraces village","warning sign road mountain":"volcano warning sign",
"open bible pages light":"open Bible pages","sunrise over mountains clouds":"sunrise mountains clouds",
"weather satellite earth clouds":"satellite Earth clouds","hands praying sunrise":"praying hands sunrise",
"stromboli volcano island sea":"Stromboli volcano island","airplane wing clouds sunset":"airplane wing sunset clouds",
"vineyard hills sunset":"vineyard sunset hills","scientist computer screens monitoring":"volcano monitoring screens",
"ocean waves rocky coast":"ocean waves rocky coast","jerusalem dome sunset":"Dome of the Rock sunset",
"jerusalem old city aerial":"Jerusalem old city aerial","protest crowd city night flags":"protest crowd flags night",
"city highway night traffic":"highway traffic night city","newspaper printing press":"newspaper printing press",
"government building flags":"government building flags","gaza city ruins aerial":"Gaza ruins aerial",
"border fence watchtower desert":"border fence desert","military aircraft sky":"military aircraft sky",
"soldiers marching training":"soldiers marching","jerusalem stone street people":"Jerusalem old city street",
"old man praying ancient":"old man praying","ancient scroll parchment":"ancient scroll parchment",
"dome of the rock jerusalem":"Dome of the Rock Jerusalem","city skyline dusk israel":"Tel Aviv skyline dusk",
"olive trees jerusalem sunset":"olive trees Jerusalem","news studio screens world map":"news studio screens",
"open bible sunrise reading":"reading Bible sunrise","water cannon protest street":"water cannon protest",
"hospital corridor medical":"hospital corridor","jerusalem window view sunset":"Jerusalem sunset view",
"airport departure board travellers":"airport departure board","sunrise jerusalem walls golden":"Jerusalem walls sunrise",
"horses running desert dust":"horses running desert"}
ep=sys.argv[1]
d=json.load(open('religious/series1/episodes.json'))[ep]
allc={}
for i,(tag,text,q) in enumerate(d['scenes']):
    syn=SYN.get(q,q); cands=[]
    cands+=commons(syn,'video',8); cands+=commons(syn,'bitmap',8)
    if len(cands)<6: cands+=commons(q,'bitmap',8)
    seen=set(); uniq=[]
    for c in cands:
        if c['key'] in seen: continue
        seen.add(c['key']); uniq.append(c)
    allc[str(i)]=uniq[:8]
    print(ep,i,q,'|',syn,'cands',len(uniq[:8]),flush=True)
    time.sleep(0.3)
import os as _o; _o.makedirs('harvest',exist_ok=True); json.dump(allc,open(f'harvest/cands-{ep}.json','w'),indent=1)
# contact sheets: 5 scenes per sheet, 8 cands each
for sheet in range((len(d['scenes'])+4)//5):
    W,H=8*320,5*210; img=Image.new('RGB',(W,H),'black'); dr=ImageDraw.Draw(img)
    for row in range(5):
        i=sheet*5+row
        if i>=len(d['scenes']): break
        for col,c in enumerate(allc[str(i)]):
            x,y=col*320,row*210
            try:
                data=urllib.request.urlopen(urllib.request.Request(c['thumb'],headers=UA),timeout=30).read()
                open('/tmp/th.jpg','wb').write(data); th=Image.open('/tmp/th.jpg').convert('RGB'); th.thumbnail((320,180)); img.paste(th,(x,y+18))
            except Exception as e: dr.text((x+4,y+40),'NO THUMB',fill='red')
            dr.text((x+4,y+2),f"S{i} C{col} {'VID' if not c['photo'] else 'PHOTO'}",fill='yellow')
            dr.text((x+4,y+192),c['title'][5:52],fill='white')
    out=f'harvest/sheet-{ep}-{sheet}.jpg'
    img.save(out,quality=82); print(out,os.path.getsize(out))
