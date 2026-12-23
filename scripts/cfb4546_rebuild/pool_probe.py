#!/usr/bin/env python3
"""Pool probe: download archive footage pool per ep, extract labeled frames
for human whitelist curation (Ken Burns seat)."""
import os, re, json, subprocess, urllib.request, urllib.parse
EP = os.environ["EP"]; W = "work"; EV = "ev"
os.makedirs(f"{W}/pool", exist_ok=True); os.makedirs(EV, exist_ok=True)
QUERIES = {
 "45": ["five and dime store","variety store","main street america 1950","steel mill pennsylvania",
   "lunch counter diner","department store shopping","discount store shopping","cash register retail",
   "candy store counter","small town main street","shopping mall","retail store closing",
   "christmas shopping store","steel factory workers","river town","general store interior",
   "toy store children","clothing store shopping","grocery store 1950","empty storefront",
   "streetcar trolley town","train station small town","christmas store window","school children street",
   "church small town","bank main street","warehouse loading dock"],
 "46": ["drugstore pharmacy","pharmacist prescription counter","soda fountain","pittsburgh pennsylvania",
   "corner store neighborhood","department store shopping","medicine bottles pharmacy",
   "main street america 1950","shopping mall","store sign","suburban shopping center",
   "cash register retail","christmas shopping store","small town pharmacy","grocery store 1950",
   "empty storefront","hospital pharmacy","beauty counter cosmetics","candy store counter",
   "city street traffic 1960","white coat pharmacist","prescription files","store sign crew ladder",
   "hospital medicine","neighborhood street houses","bus street corner","bank building merger",
   "office meeting businessmen"],
}[EP]
def dur(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]))
pool = []
for q in QUERIES:
    try:
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
          {"q":f'({q}) AND mediatype:movies',"fl[]":"identifier,title,description,subject",
           "rows":"10","output":"json"})
        docs = json.load(urllib.request.urlopen(url, timeout=30))["response"]["docs"]
    except Exception as ex:
        print("search fail", q, str(ex)[:100]); continue
    got = 0
    for d in docs:
        if got >= 4 or len(pool) >= 72: break
        ident = d["identifier"]
        if any(p["id"] == ident for p in pool): continue
        try:
            meta = json.load(urllib.request.urlopen(f"https://archive.org/metadata/{ident}", timeout=30))
            files = [f for f in meta.get("files",[]) if f["name"].lower().endswith(".mp4")
                     and 3_000_000 < int(f.get("size",0)) < 90_000_000]
            if not files: continue
            f0 = min(files, key=lambda f: int(f["size"]))
            out = f"{W}/pool/{ident}.mp4"
            if not os.path.exists(out):
                urllib.request.urlretrieve(f"https://archive.org/download/{ident}/{urllib.parse.quote(f0['name'])}", out)
            dd = dur(out)
            if dd < 15: os.remove(out); continue
            pool.append({"id":ident,"path":out,"dur":dd,"query":q,"title":str(d.get("title",""))[:120]})
            got += 1; print("pool", ident, round(dd), q, flush=True)
        except Exception as ex:
            print("pool fail", ident, str(ex)[:100])
json.dump(pool, open(f"{EV}/pool.json","w"), indent=1)
# labeled frame strips: 3 frames per clip, 8 clips per sheet
for si in range(0, len(pool), 8):
    batch = pool[si:si+8]; strips = []
    for i,p in enumerate(batch):
        frames = []
        for j,frac in enumerate((0.25,0.5,0.75)):
            fp = f"{W}/pf-{si+i}-{j}.jpg"
            subprocess.run(["ffmpeg","-y","-v","error","-ss",str(p["dur"]*frac),"-i",p["path"],
                            "-vf","scale=426:240","-frames:v","1","-q:v","4",fp], check=False)
            frames.append(fp)
        strip = f"{W}/strip-{si+i}.jpg"
        label = re.sub(r"[^A-Za-z0-9 _.-]","", f"{si+i} {p['id'][:44]}")[:60]
        subprocess.run(["ffmpeg","-y","-v","error","-i",frames[0],"-i",frames[1],"-i",frames[2],
            "-filter_complex",
            f"[0][1][2]hstack=inputs=3,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{label}':x=8:y=8:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.7[v]",
            "-map","[v]","-frames:v","1","-q:v","4",strip], check=False)
        if os.path.exists(strip): strips.append(strip)
    if strips:
        inputs = []
        for st in strips: inputs += ["-i", st]
        subprocess.run(["ffmpeg","-y","-v","error"]+inputs+
            ["-filter_complex",f"{''.join(f'[{i}]' for i in range(len(strips)))}vstack=inputs={len(strips)}[v]",
             "-map","[v]","-frames:v","1","-q:v","4",f"{EV}/pool-sheet-{si//8}.jpg"], check=False)
print("POOL_PROBE_DONE", EP, len(pool), flush=True)
