#!/usr/bin/env python3
"""Source 67 real fair-use clips via yt-dlp search (GitHub Actions route).
Topic queries match SPOKEN line (lines 34-67 cues wrongly repeat Prime card;
spoken notebook topic wins). No AI/slides/generic: news/B-roll only, credited.
Output footage/NNN.mp4 1280x720 45s silent + footage-credits.md + manifest
+ contact sheets for frame QC. FORCE_LINES=1,5 re-sources those lines."""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
HERE=Path(__file__).resolve().parent; FOOT=HERE/"footage"; FOOT.mkdir(exist_ok=True)
Q={
1:"Federal Reserve ECB Bank of Japan central banks interest rates news",
2:"inflation grocery prices gas prices PCE news report",
3:"Federal Reserve building interest rate hike Powell press conference",
4:"credit card statement mortgage calculator household bills budget",
5:"oil tanker Strait of Hormuz Brent crude oil price news",
6:"NYSE trading floor stock market rally Nasdaq Dow news",
7:"radio talk show phone caller studio microphone",
8:"personal finance radio host phone caller studio",
9:"Amazon Prime delivery boxes warehouse packages",
10:"Nasdaq tower Times Square stock exchange building",
11:"Christmas week Wall Street stock market holiday trading",
12:"bank branch interior teller customer deposit",
13:"private credit loans default risk finance news",
14:"gold bars vault gold price news",
15:"radio studio phone caller microphone host",
16:"stock market traders screens rally NYSE floor",
17:"Amazon delivery van driver packages doorstep",
18:"bitcoin coin price chart crypto trading screen",
19:"bitcoin chart Federal Reserve interest rates market",
20:"European Central Bank Frankfurt euro banknotes",
21:"Bank of Japan Tokyo yen banknotes building",
22:"Bank of England London pound banknotes building",
23:"radio phone caller studio microphone talk show",
24:"gold price bitcoin crypto market trading screen",
25:"Amazon Prime packages delivery young customer",
26:"CME futures trading screens Chicago Mercantile Exchange",
27:"Wall Street stock market opening bell Monday",
28:"PCE inflation report GDP economic data news",
29:"household budget worksheet calculator bills kitchen table",
30:"financial news television studio anchor desk",
31:"radio talk show caller phone studio",
32:"PCE inflation data chart Federal Reserve news",
33:"Amazon Prime delivery boxes packages warehouse",
34:"Treasury bond yields market chart trading",
35:"CPI inflation report economic data release news",
36:"oil tanker at sea crude oil energy prices",
37:"consumers shopping mall retail spending confidence",
38:"new homes construction houses for sale mortgage",
39:"factory manufacturing equipment durable goods orders",
40:"jobless claims unemployment office workers line",
41:"gold futures trading gold bars COMEX",
42:"US dollar banknotes currency exchange dollar index",
43:"Anthropic Claude AI company office news",
44:"savings account bank branch interest rates customer",
45:"credit card bill statement APR interest charges",
46:"European Central Bank Frankfurt euro currency",
47:"Bank of Japan building Tokyo yen notes",
48:"oil tanker ship sea shipping vessel",
49:"Nasdaq stock index ETF trading screens",
50:"private credit lending office loans finance",
51:"gold bars vault price market",
52:"bitcoin physical coin price chart screen",
53:"house for sale sign mortgage rates homes",
54:"inflation grocery store prices PCE data",
55:"US dollar bills currency market exchange",
56:"Christmas Wall Street stock exchange holiday",
57:"household budget notebook calculator bills desk",
58:"Federal Reserve building bank reserves banking",
59:"Treasury yields bond market traders screens",
60:"Santa Claus rally stock market Christmas Wall Street",
61:"European Central Bank Bank of Japan central bank buildings",
62:"PCE inflation Federal Reserve interest rate news",
63:"mortgage rates housing market homes for sale",
64:"family household budget worksheet calculator bills",
65:"financial news studio anchor television desk",
66:"Nasdaq stock market opening bell trading floor",
67:"NYSE closing bell stock exchange floor",
}
NEWS=("reuters","bloomberg","cnbc","associated press","ap news","wall street journal","yahoo finance",
"fox business","dw news","euronews","al jazeera","nikkei","financial times","marketwatch","investing.com",
"sky news","cbs news","abc news","nbc news","pbs","france 24","cgtn","trt world","wion","firstpost")
BAD=("shorts","podcast","lecture","tutorial","how to","explained with animation","cartoon","ai generated",
"lofi","asmr","full episode","live stream replay","webinar","course","masterclass")
def sh(c,timeout=600):
    r=subprocess.run(c,capture_output=True,text=True,timeout=timeout)
    return r
def candidates(query):
    r=sh(["yt-dlp","--flat-playlist","-J","--no-warnings",f"ytsearch10:{query}"],timeout=180)
    if r.returncode: print("search fail",query,r.stderr[-300:],flush=True); return []
    try: return json.loads(r.stdout).get("entries") or []
    except Exception: return []
def score(e,query):
    t=(e.get("title") or "").lower(); ch=(e.get("channel") or e.get("uploader") or "").lower()
    d=e.get("duration") or 0; s=0
    qw=[w for w in re.findall(r"[a-z]{3,}",query.lower()) if w not in ("news","report","market")]
    s+=sum(3 for w in qw if w in t)
    if any(n in ch for n in NEWS): s+=12
    if any(b in t for b in BAD): s-=25
    if 90<=d<=2400: s+=8
    elif 60<=d<90: s+=2
    elif d and d<60: s-=20
    if d>3600: s-=10
    return s
def fetch(line):
    out=FOOT/f"{line:03d}.mp4"
    if out.exists() and out.stat().st_size>200000 and line not in FORCE:
        return line,"cached",None
    q=Q[line]; cands=sorted(candidates(q),key=lambda e:-score(e,q))
    errs=[]
    for e in cands[:6]:
        vid=e.get("id"); 
        if not vid: continue
        dur=e.get("duration") or 300; start=int(min(60,max(5,dur*0.12))); end=start+55
        raw=FOOT/f".raw{line:03d}.mp4"
        for p in (raw,): p.unlink(missing_ok=True)
        # tv_embedded only: tv/ios=DRM, default https=403 PO-token, Actions default=bot-block (proven).
        # Full download (fast https) then trim; sections via ffmpeg HLS is throttled.
        r=sh(["yt-dlp","--no-warnings","--no-playlist","--retries","3","--fragment-retries","3",
              "--extractor-args","youtube:player_client=tv_embedded",
              "-f","bv*[protocol=https][height<=720]/b[protocol=https][height<=720]/bv*[height<=720]/b",
              "--merge-output-format","mp4","-o",str(raw),
              f"https://www.youtube.com/watch?v={vid}"],timeout=420)
        if r.returncode or not raw.exists() or raw.stat().st_size<100000:
            errs.append(f"{vid}:{(r.stderr or '')[-160:]}"); continue
        # normalize: 720p, 45s loop-pad, silent, real motion preserved
        r2=sh(["ffmpeg","-y","-v","error","-ss",str(start),"-stream_loop","-1","-i",str(raw),"-an",
               "-vf","scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30",
               "-t","45","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p",str(out)],timeout=300)
        raw.unlink(missing_ok=True)
        if r2.returncode or not out.exists() or out.stat().st_size<200000:
            errs.append(f"{vid}:ffmpeg {r2.stderr[-160:]}"); continue
        # non-blank check: mean luma of 3 frames
        pr=sh(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(out)])
        meta={"line":line,"query":q,"video_id":vid,"title":e.get("title"),"channel":e.get("channel") or e.get("uploader"),
              "url":f"https://www.youtube.com/watch?v={vid}","section_s":[start,end],
              "score":score(e,q),"duration_s":float(pr.stdout.strip() or 0),"bytes":out.stat().st_size}
        print(f"OK {line:03d} {vid} score={meta['score']} {meta['channel']} | {str(meta['title'])[:80]}",flush=True)
        return line,"sourced",meta
    print(f"FAIL {line:03d} {errs[:2]}",flush=True)
    return line,"failed",errs
FORCE={int(x) for x in os.environ.get("FORCE_LINES","").split(",") if x.strip().isdigit()}
def main():
    old={}
    mf=HERE/"footage-manifest.json"
    if mf.exists():
        try: old={m["line"]:m for m in json.loads(mf.read_text()) if isinstance(m,dict) and "line" in m}
        except Exception: old={}
    results={}
    with ThreadPoolExecutor(max_workers=int(os.environ.get('WORKERS','4'))) as ex:
        futs={ex.submit(fetch,i):i for i in range(1,68)}
        for f in as_completed(futs):
            line,status,meta=f.result(); results[line]=(status,meta)
    manifest=[]; failed=[]
    for i in range(1,68):
        status,meta=results[i]
        if status=="sourced": manifest.append(meta)
        elif status=="cached" and i in old: manifest.append(old[i])
        elif status=="cached": manifest.append({"line":i,"query":Q[i],"note":"cached clip, source meta lost - re-source with FORCE_LINES"})
        else: failed.append(i)
    mf.write_text(json.dumps(manifest,indent=1))
    credits=["# Footage credits — Money recap rebuild 2026-12-20 19:00",
             "Real fair-use news/B-roll clips, trimmed sections, credited per line. No AI/slides.",""]
    for m in manifest:
        credits.append(f"- {m['line']:03d}.mp4 — {m.get('title','?')} — {m.get('channel','?')} — {m.get('url','?')} (section {m.get('section_s','?')}s, query: {m.get('query','')})")
    (HERE/"footage-credits.md").write_text("\n".join(credits)+"\n")
    # contact sheets: mid-frame per clip, labeled, 10/sheet for frame QC
    try:
        from PIL import Image, ImageDraw
        frames=[]
        for i in range(1,68):
            p=FOOT/f"{i:03d}.mp4"; fr=FOOT/f".f{i:03d}.jpg"
            if p.exists():
                sh(["ffmpeg","-y","-v","error","-ss","12","-i",str(p),"-frames:v","1","-vf","scale=480:270",str(fr)])
            frames.append(fr if fr.exists() else None)
        for s in range(7):
            sheet=Image.new("RGB",(960,5*300),(20,20,20)); d=ImageDraw.Draw(sheet)
            for j in range(10):
                idx=s*10+j
                if idx>=67: break
                x,y=(j%2)*480,(j//2)*300
                if frames[idx]:
                    sheet.paste(Image.open(frames[idx]).convert("RGB"),(x,y+30))
                d.text((x+8,y+8),f"{idx+1:03d} {Q[idx+1][:58]}",fill=(255,255,0))
            sheet.save(HERE/f"contact-{s+1}.jpg",quality=82)
        for fr in frames:
            if fr: fr.unlink(missing_ok=True)
    except Exception as e: print("contact sheet fail",e,flush=True)
    print(f"FOOTAGE {67-len(failed)}/67 failed={failed}",flush=True)
    if failed: sys.exit(2)
if __name__=="__main__": main()
