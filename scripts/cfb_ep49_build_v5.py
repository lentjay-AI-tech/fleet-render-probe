#!/usr/bin/env python3
"""Ep49 Horne's GitHub build v5 (2026-12-24 judge SEND_BACK root-fix: whisper 16kHz resample — v4 fed 24kHz samples as 16kHz, timestamps x1.5, captions interleaved/plug chunk deleted/tail truncated; coherence gates; visual repeat cap). v4: (2026-12-24 SEND_BACK loop): dynamic loudnorm+limiter TP gate, caption hard gates, >=3.6s shots, widened pool, 0.5s transition gaps, end card. v2 base: Orus voice, whisper QC w/ re-TTS of weak paras,
word-populate captions FS60, keyword-matched stills, infomercial splice,
loudnorm -14 LUFS, 4K final, QC json. Bundle/ decrypted by workflow."""
import base64, difflib, hashlib, json, os, random, re, shutil, subprocess, time, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
os.makedirs("work/audio",exist_ok=True); os.makedirs("work/assets",exist_ok=True)
os.makedirs("work/seg",exist_ok=True); os.makedirs("out",exist_ok=True)
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: print("FAIL",cmd[:3],r.stderr[-700:],flush=True); raise SystemExit(1)
    return r
def probe(p): return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",p]).stdout)["format"]["duration"])
run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","sine=frequency=110:duration=1","-af","lowpass=f=420,highpass=f=60,tremolo=f=0.1:d=0.08,volume=0.0045","-f","null","-"]); print("bed filter probe PASS",flush=True)
script=json.load(open("work/audio-local/script.json")) if os.path.exists("work/audio-local/script.json") else json.load(open("bundle/script.json")); paras=script["paras"]; PLUG=script["plug_para"]-1
INF=81.506; VOICE="Orus"
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts"]  # 3.8 only, no generic/fallback voices
def pool():
    ks=[l.split("=",1)[1].strip().strip("\"'") for l in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in l and not l.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS=pool(); print("keys",len(KEYS),"voice",VOICE,flush=True)
working=None
def tts(text,out,rotate=0):
    global working
    body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
      "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":VOICE}}}}}
    order=[(m,k) for m in MODELS for k in range(len(KEYS))]
    if working: order=[working]+[o for o in order if o!=working]
    if rotate and order: order=order[rotate%len(order):]+order[:rotate%len(order)]  # para32 retry: rotate $0 keys/models, gemini-3.8 only
    for model,ki in order:
        try:
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEYS[ki]})
            r=json.load(urllib.request.urlopen(req,timeout=240))
            raw=base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            if raw[:4]==b"RIFF": open(out,"wb").write(raw)
            else:
                with wave.open(out,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(raw)
            working=(model,ki); return model
        except Exception as e: print("tts fail",model,ki,getattr(e,"code",str(e)[:40]),flush=True)
    raise SystemExit("SEND_BACK tts pool exhausted")
# ---- PREFLIGHT visual pool >=75 BEFORE any TTS burn (51718846411 pool46<75 after TTS) ----
def fetch_bytes(url,ua):
    for attempt in range(5):
        try:
            time.sleep(0.35+random.random()*0.35)  # pacing+jitter, never hammer Commons/bundle hosts
            req=urllib.request.Request(url,headers={"User-Agent":ua})
            return urllib.request.urlopen(req,timeout=60).read()
        except Exception as e:
            code=getattr(e,"code",None)
            wait=(8*(2**attempt) if code==429 else 2*(2**attempt))+random.random()*2
            print("fetch retry",attempt,code,url[:80],"wait",round(wait,1),flush=True)
            if attempt==4 or (code==429 and attempt>=1): raise  # 51756820777: 5x128s/asset burned 36min; skip asset, widen continues, pool>=75 gate kept
            time.sleep(wait)
assets=json.load(open("bundle/assets.json"))
def fetch(a):
    out=f"work/assets/a{assets.index(a):02d}.jpg"
    try:
        open(out,"wb").write(fetch_bytes(a["url"],"cfb-ep49/2.0"))
        run(["ffmpeg","-y","-loglevel","error","-i",out,"-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080","-frames:v","1","-update","1","-q:v","3",out+".p.jpg"])
        os.replace(out+".p.jpg",out); return out
    except Exception as e: print("asset fail",a.get("title"),e,flush=True); return None
with ThreadPoolExecutor(3) as ex: paths=list(ex.map(fetch,assets))  # paced bundle fetch (was 8, no pacing)
pool_assets=[(a,p) for a,p in zip(assets,paths) if p]
pool_assets=[(a,p) for a,p in pool_assets if not re.search(r"census|enumeration|grocery|supermarket|banana|ledger|document|aerial|drone view|stage|concert|mirrored|mirror image|kaleidoscope|abstract|wallpaper|texture pattern", (a.get("title","")+" "+a.get("tags","")).lower())]
print("assets",len(pool_assets),"/",len(assets),flush=True); assert len(pool_assets)>=25
# V4 widen pool: Wikimedia Commons historic Pittsburgh / department-store stills
if True:
    import urllib.parse
    seen={a.get("title","").lower() for a,_ in pool_assets}
    for q in ["Horne department store Pittsburgh","Pittsburgh historic buildings","department store vintage photograph","Pittsburgh street historic","retail history storefront","Pittsburgh architecture historic","shopping district vintage","department store display","Pittsburgh river bridges","vintage store interior","historic downtown shops","Pittsburgh incline railway","department store elevator","Christmas window display vintage","Pittsburgh trolley","menswear vintage store","bridal shop vintage","toy store vintage","Pittsburgh courthouse","theater marquee vintage","furniture store vintage","Pittsburgh department store historic","downtown Pittsburgh 1900 street","Pittsburgh steel mill historic","department store interior 1950","Pittsburgh skyline historic","Pittsburgh trolley historic","department store window display historic","Pittsburgh bridges historic","department store elevator historic","Pittsburgh Christmas tree","retail store counter historic","Pittsburgh incline historic","shopping mall 1980 interior","Macy department store historic","Lazarus department store","Federated Department Stores","Associated Dry Goods","Dillard department store","department store advertising poster vintage","department store storefront 1970","department store escalator historic","wedding dress shop vintage","christening gown vintage","Pittsburgh downtown 1970","Christmas tree lighting ceremony Pittsburgh","department store shopping bag vintage","mens suit store vintage","Pittsburgh street scene 1960","department store interior historic","Pittsburgh downtown historic street","department store display window vintage","retail clerk counter vintage","Pittsburgh market historic","department store facade historic","shopping arcade historic interior","Pittsburgh department store christmas","vintage clothing store interior","department store toy department vintage","Pittsburgh union station historic","department store restaurant vintage","historic main street shops","Pittsburgh golden triangle historic","retail storefront vintage photograph","department store grand opening","Pittsburgh streetcar historic","women shopping vintage store","department store shoe department vintage","historic shopping district street","Pittsburgh point state park historic","department store perfume counter vintage","historic hotel lobby Pittsburgh","department store bridal salon vintage","Pittsburgh riverfront historic photograph","vintage toy store interior","department store book department vintage","historic theater marquee Pittsburgh","department store furniture floor vintage","Pittsburgh courthouse historic","vintage menswear store interior"]:
        try:
            api="https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrlimit=50&prop=imageinfo&iiprop=url|size|mime&iiurlwidth=1280&format=json&gsrsearch="+urllib.parse.quote(q+" filetype:bitmap")
            data=json.loads(fetch_bytes(api,"cfb-ep49/4.0"))
            for pg in (data.get("query",{}).get("pages",{}) or {}).values():
                ii=(pg.get("imageinfo") or [{}])[0]; title=pg.get("title","")
                if ii.get("mime")!="image/jpeg" or ii.get("width",0)<800: continue
                if title.lower() in seen: continue
                if re.search(r"census|enumeration|district|fallingwater|ahn |medical|hospital|logo|map of|diagram|grocery|supermarket|banana|document|ledger|record book|page of|book page|aerial|drone view|stage|concert|mirrored|mirror image|kaleidoscope|abstract|wallpaper|texture pattern|spice|herb|dried|temple|japan|engine|motor|machinery|aircraft|airplane|catalogue|catalog|basement|pipe|statue|angel|fountain|pizza|food court|planet|floor plan|marshall field|steve|knapp|fenwick|music store|market stall|produce|vegetable|fruit stall|model of|miniature",title.lower()): continue  # v5.2 judge SEND_BACK: 1940 census/enumeration docs filled 8/24 contact tiles
                seen.add(title.lower())
                a={"title":title,"url":ii.get("thumburl") or ii.get("url"),"tags":" ".join(re.findall(r"[a-z']+",title.lower()))}
                out=f"work/assets/c{len(pool_assets):02d}.jpg"
                try:
                    open(out,"wb").write(fetch_bytes(a["url"],"cfb-ep49/4.0"))
                    run(["ffmpeg","-y","-loglevel","error","-i",out,"-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080","-frames:v","1","-update","1","-q:v","3",out+".p.jpg"])
                    os.replace(out+".p.jpg",out); pool_assets.append((a,out))
                except Exception as e: print("commons asset fail",title[:60],e,flush=True)
            if len(pool_assets)>=340: break  # v5.4 unique floor: cap2 x ~600 shots
        except Exception as e: print("commons query failed (continuing)",q,e,flush=True); time.sleep(5+random.random()*3)

# Openverse second source (Wikimedia 429 root-fix 2026-12-25 pool94<285)
if len(pool_assets)<340:
    import urllib.parse as _up
    for q in ["Horne department store Pittsburgh","Pittsburgh historic buildings","department store vintage photograph","Pittsburgh street historic","retail history storefront","Pittsburgh architecture historic","shopping district vintage","department store display","Pittsburgh river bridges","vintage store interior","historic downtown shops","Pittsburgh incline railway","department store elevator","Christmas window display vintage","Pittsburgh trolley","menswear vintage store","bridal shop vintage","toy store vintage","Pittsburgh courthouse","theater marquee vintage","furniture store vintage","Pittsburgh department store historic","downtown Pittsburgh historic street","department store interior vintage","Pittsburgh steel mill historic","department store window display","Pittsburgh bridges historic","shopping mall interior vintage","Macy department store","Lazarus department store","department store escalator","Pittsburgh Christmas tree","vintage clothing store interior","department store facade","historic main street shops","Pittsburgh trolley historic","department store toy department","women shopping vintage store","Pittsburgh skyline historic","retail storefront vintage"]:
        if len(pool_assets)>=340: break
        try:
            u="https://api.openverse.org/v1/images/?"+_up.urlencode({"q":q,"page_size":20,"size":"large","filter_dead":"false","page":1+(len(pool_assets)//60)%3})
            data=json.loads(fetch_bytes(u,"cfb-ep49/4.0"))
            for r in data.get("results",[]):
                title="OV:"+str(r.get("title") or r.get("id"))[:90]
                if not r.get("url") or (r.get("width") or 0)<800: continue
                if title.lower() in seen: continue
                if re.search(r"census|enumeration|district|fallingwater|ahn |medical|hospital|logo|map of|diagram|grocery|supermarket|banana|document|ledger|record book|page of|book page|aerial|drone view|stage|concert|mirrored|mirror image|kaleidoscope|abstract|wallpaper|texture pattern|spice|herb|dried|temple|japan|engine|motor|machinery|aircraft|airplane|catalogue|catalog|basement|pipe|statue|angel|fountain|pizza|food court|planet|floor plan|marshall field|steve|knapp|fenwick|music store|market stall|produce|vegetable|fruit stall|model of|miniature",title.lower()): continue
                seen.add(title.lower())
                a={"title":title,"url":r["url"],"tags":" ".join(re.findall(r"[a-z']+",title.lower()))}
                out=f"work/assets/c{len(pool_assets):02d}.jpg"
                try:
                    open(out,"wb").write(fetch_bytes(a["url"],"cfb-ep49/4.0"))
                    run(["ffmpeg","-y","-loglevel","error","-i",out,"-vf","scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080","-frames:v","1","-update","1","-q:v","3",out+".p.jpg"])
                    os.replace(out+".p.jpg",out); pool_assets.append((a,out))
                except Exception as e: print("openverse asset fail",title[:60],e,flush=True)
        except Exception as e: print("openverse query failed (continuing)",q,e,flush=True); time.sleep(3)
    print("PREFLIGHT pool after openverse",len(pool_assets),flush=True)
print("PREFLIGHT pool widened to",len(pool_assets),flush=True); assert len(pool_assets)>=285, f"VISUAL POOL GATE pool={len(pool_assets)}<240 (v5.4 cap-reuse2 unique floor, judge88 unique115/387 repeats5x)"
para_files={}
for i,p in enumerate(paras):
    if i==PLUG: continue
    local=f"work/audio-local/para{i+1:02d}.mp3"
    if os.path.exists(local):
        out=f"work/audio/para{i+1:02d}.wav"
        run(["ffmpeg","-y","-loglevel","error","-i",local,"-ar","24000","-ac","1",out])
        print(i+1,"local-Orus",len(p.split()),flush=True); para_files[i]=out
    else:
        out=f"work/audio/para{i+1:02d}.wav"; print(i+1,tts(p,out),len(p.split()),flush=True); para_files[i]=out
# ---- whisper adjudication ----
from faster_whisper import WhisperModel
wm=WhisperModel("medium",device="cpu",compute_type="int8")
NUM={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000}
EQ={"horns":"horne","hornes":"horne","horne's":"horne","kaufmans":"kaufmann","kaufmann's":"kaufmann","macy's":"macy","macys":"macy",
"dillard's":"dillard","honour":"honor","honours":"honor","favourite":"favorite","centre":"center","theatre":"theater","organised":"organized",
"realised":"realized","civilised":"civilized","judgement":"judgment","storeys":"stories","storey":"story","oclock":"oclock","o'clock":"oclock",
"their":"there","they're":"there","its":"it","it's":"it","to":"to","too":"to","two":"2","for":"for","four":"4","ate":"8","eight":"8",
"christening":"christening","monongahela":"monongahela","allegheny":"allegheny","stanwix":"stanwix","federated":"federated","lazarus":"lazarus"}
def stem(t):
    for suf in ("ing","edly","ed","es","s"):
        if len(t)>4 and t.endswith(suf): return t[:-len(suf)]
    return t
def norm(text):
    toks=re.findall(r"[a-z0-9']+",text.lower().replace("’","'")); out=[]; i=0
    while i<len(toks):
        if toks[i] in NUM:
            val=cur=0; j=i
            while j<len(toks) and toks[j] in NUM:
                v=NUM[toks[j]]
                if v==100: cur=(cur or 1)*100
                elif v==1000: val+=(cur or 1)*1000; cur=0
                else: cur+=v
                j+=1
            out.append(str(val+cur)); i=j
        else:
            t=EQ.get(toks[i],toks[i].strip("'")); out.append(stem(t)); i+=1
    return [t for t in out if t]
def transcribe(path):
    # ROOT FIX v5: faster-whisper assumes 16kHz numpy input; para wavs are 24kHz.
    # v4 fed raw 24k samples -> every word timestamp x1.5 -> SRT interleaved
    # para-by-para, plug-window gate deleted real narration, tail truncated.
    import numpy as np
    p16=path+".16k.wav"
    run(["ffmpeg","-y","-loglevel","error","-i",path,"-ar","16000","-ac","1",p16])
    with wave.open(p16) as w:
        assert w.getframerate()==16000, "WHISPER SR GATE"
        audio=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768.0
    segs,_=wm.transcribe(audio,word_timestamps=True,language="en",beam_size=1)
    return [{"w":w.word.strip(),"s":w.start,"e":w.end} for s in segs for w in (s.words or [])]
def ratio_of(p,heard): return difflib.SequenceMatcher(a=norm(p),b=norm(" ".join(h["w"] for h in heard)),autojunk=False).ratio()
heard_map={}
for i,p in enumerate(paras):
    if i==PLUG: continue
    h=transcribe(para_files[i]); r=ratio_of(p,h); heard_map[i]=(h,r)
    _dur=probe(para_files[i]); _span=h[-1]["e"] if h else 0
    print(f"  span para{i+1:02d} heard_end={_span:.1f} file_dur={_dur:.1f}",flush=True)
    assert _span<=_dur+2.0, f"TIMESTAMP SPAN GATE para{i+1} {_span}>{_dur} (sample-rate stretch?)"
    print(f"whisper para{i+1:02d} {r:.4f}",flush=True)
    _a,_b=norm(p),norm(" ".join(x["w"] for x in h))
    for _t,_i1,_i2,_j1,_j2 in difflib.SequenceMatcher(a=_a,b=_b,autojunk=False).get_opcodes():
        if _t!="equal": print("  DIFF",_a[_i1:_i2],"->",_b[_j1:_j2],flush=True)
    _att=0
    while r<0.95 and KEYS and _att<8:  # v5.4 judge88 para32 fault0.9206: retry re-TTS until whisper>=0.95, rotate keys/models
        _att+=1; alt=para_files[i]+".alt.wav"
        try:
            tts(p,alt,rotate=_att); h2=transcribe(alt); r2=ratio_of(p,h2)
            assert (h2[-1]["e"] if h2 else 0)<=probe(alt)+2.0, "TIMESTAMP SPAN GATE alt"
            print(f"  re-tts para{i+1:02d} att{_att} {r2:.4f} (best {r:.4f})",flush=True)
            if r2>r: os.replace(alt,para_files[i]); heard_map[i]=(h2,r2); r=r2
            else: os.remove(alt)
        except SystemExit:
            print(f"  re-tts para{i+1:02d} pool exhausted att{_att}, keeping best r={r:.4f}",flush=True)
            if os.path.exists(alt): os.remove(alt)
            if i==31 and _att<4: print("  para32 quota backoff 180s rotate again",flush=True); time.sleep(180); continue
            break
tokens=[]; para_start={}; offset=0.0; tot=tw=0; faults=[]
for i,p in enumerate(paras):
    if i==PLUG: para_start[i]=offset; offset+=INF+0.5; continue
    heard,r=heard_map[i]; tot+=r*len(p.split()); tw+=len(p.split())
    if r<0.93: faults.append({"para":i+1,"ratio":round(r,4)})
    st=p.split(); a=[re.sub(r"[^a-z0-9']","",t.lower()) for t in st]
    b=[re.sub(r"[^a-z0-9']","",h["w"].lower()) for h in heard]
    times=[None]*len(a)
    for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
        if tag=="equal":
            for k in range(i2-i1): times[i1+k]=(heard[j1+k]["s"],heard[j1+k]["e"])
    dur=probe(para_files[i]); last=(0.0,0.0)
    for k in range(len(a)):
        if times[k]: last=times[k]
        else:
            nxt=next((times[j] for j in range(k+1,len(a)) if times[j]),(dur,dur))
            times[k]=(last[1],max(last[1]+0.05,nxt[0]))
    para_start[i]=offset
    for tok,(s,e) in zip(st,times): tokens.append({"w":tok,"s":round(offset+s,3),"e":round(offset+e,3),"para":i})
    offset+=dur+0.5
match=tot/tw; plug_s=para_start[PLUG]; final_dur=offset-0.5
print(f"MATCH {match:.4f} faults={faults} plug={plug_s:.1f} dur={final_dur:.1f}",flush=True)
if match<0.97: print("SEND_BACK whisper <0.97"); raise SystemExit(2)
# ---- captions ----
def group(toks):
    # PREVENTION GATE 2026-12-24: 551/1021 cues overlapped, 684 >38 chars (2-line wrap).
    lines=[]; cur=[]
    for t in toks:
        if cur and len(" ".join([x["w"] for x in cur]+[t["w"]]))>34: lines.append(cur); cur=[]
        cur.append(t)
        if t["w"].endswith((".","?","!")): lines.append(cur); cur=[]
    if cur: lines.append(cur)
    return lines
cues=[]
for ln in group([t for t in tokens if t["para"]<PLUG]): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
for blk in re.split(r"\n\n+",open("bundle/infomercial-captions.srt").read().strip()):
    ls=blk.splitlines(); m=re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)",ls[1]); g=[int(x) for x in m.groups()]
    cues.append((plug_s+g[0]*3600+g[1]*60+g[2]+g[3]/1000,plug_s+g[4]*3600+g[5]*60+g[6]+g[7]/1000," ".join(ls[2:]),None))
for ln in group([t for t in tokens if t["para"]>PLUG]): cues.append((ln[0]["s"],ln[-1]["e"]," ".join(x["w"] for x in ln),ln))
# V4 CAPTION GATES: split infomercial cues <=34, no narration in plug window,
# no zero-duration, SRT end <= duration, 0 overlap. (v3: 10 cues >34, 10 zero-dur,
# narration interleaved in plug, SRT +11.72s past end.)
split=[]
for s,e,txt,toks in cues:
    if toks is None and len(txt)>34:
        words=txt.split(); chunks=[]; cur=""
        for w in words:
            if cur and len(cur)+1+len(w)>34: chunks.append(cur); cur=w
            else: cur=(cur+" "+w).strip()
        if cur: chunks.append(cur)
        span=(e-s)/max(1,len(chunks))
        for k,ch in enumerate(chunks): split.append((s+k*span,s+(k+1)*span-0.02,ch,None))
    else: split.append((s,e,txt,toks))
cues=[]
for s,e,txt,toks in split:
    if toks is not None and s<plug_s+INF and e>plug_s:  # narration vs plug window
        if s<plug_s: e=min(e,plug_s-0.02)
        elif s>=plug_s+INF: pass
        else: continue
    e=min(e,final_dur-0.05)
    if e-s<0.12: e=s+0.12
    if s>=final_dur-0.05: continue
    cues.append((s,min(e,final_dur-0.02),txt,toks))
cues.sort(key=lambda c:c[0])
fixed=[]
for s,e,txt,toks in cues:
    if fixed and s<fixed[-1][1]: s=fixed[-1][1]
    if e-s<0.4 and fixed and len(fixed[-1][2])+1+len(txt)<=34 and (fixed[-1][3] is None)==(toks is None):
        ps,pe,ptxt,ptoks=fixed[-1]
        fixed[-1]=(ps,max(pe,e,ps+0.4),ptxt+" "+txt,(ptoks+toks) if (ptoks and toks) else None)
        continue
    if e-s<0.4: e=s+0.4
    if e>final_dur: e=final_dur
    if e-s>=0.39: fixed.append((s,e,txt,toks))
cues=fixed
assert all(c[1]-c[0]>=0.39 for c in cues), "CAPTION MIN-DUR GATE <0.4s"
assert all(len(c[2])<=34 for c in cues), "CAPTION LEN GATE"
assert all(cues[i+1][0]>=cues[i][1] for i in range(len(cues)-1)), "CAPTION OVERLAP GATE"
assert all(c[1]-c[0]>=0.05 for c in cues), "CAPTION ZERO-DUR GATE"
assert cues[-1][1]<=final_dur+0.01, "CAPTION END GATE"
assert not any(t is not None and s<plug_s+INF and e>plug_s for s,e,_,t in cues), "CAPTION PLUG GATE"
print("caption gates PASS cues",len(cues),"maxlen",max(len(c[2]) for c in cues),flush=True)
# V5 COHERENCE GATES (judge 2026-12-24 defects 1-3,5): SRT narration word
# sequence must equal script word sequence exactly (no interleave, no dropped
# chunk, no truncation); plug only at sentence boundary; final cue terminal.
_script_words=[w for i,p in enumerate(paras) if i!=PLUG for w in p.split()]
_srt_words=[w for s,e,txt,t in cues if t is not None for w in txt.split()]
assert _srt_words==_script_words, f"SRT COHERENCE GATE srt={len(_srt_words)} script={len(_script_words)} first_diff={next((k for k in range(min(len(_srt_words),len(_script_words))) if _srt_words[k]!=_script_words[k]),None)}"
_pre=[c for c in cues if c[3] is not None and c[1]<=plug_s+0.01]
_post=[c for c in cues if c[3] is not None and c[0]>=plug_s+INF-0.01]
assert _pre and _pre[-1][2].rstrip().endswith((".","?","!")), f"PLUG BOUNDARY GATE last pre-plug cue: {_pre[-1][2] if _pre else None}"
assert _post and _post[0][2].split()[0]==paras[PLUG+1].split()[0], "PLUG RESUME GATE"
assert cues[-1][2].rstrip().endswith((".","?","!")), f"FINAL CUE GATE: {cues[-1][2]}"
assert "next case file" in " ".join(_srt_words[-12:]).lower(), "NEXT-EP CLOSE GATE"
_tok_sorted=sorted(tokens,key=lambda t:t["s"])
assert [t["w"] for t in _tok_sorted]==_script_words, "ALTERNATING-STREAM GATE token order != script order"
print("coherence gates PASS words",len(_srt_words),"plug_boundary",_pre[-1][2],"| final",cues[-1][2],flush=True)
def srt_t(t): ms=int(round(t*1000)); return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
def ass_t(t): cs=int(round(t*100)); return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
with open("out/ep49-captions-with-infomercial.srt","w") as f:
    for i,(s,e,txt,_) in enumerate(cues,1): f.write(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n{txt}\n\n")
with open("work/captions.ass","w") as f:
    f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,2,40,40,24,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for s,e,txt,toks in cues:
        if toks:
            for k in range(len(toks)):
                en=min(toks[k+1]["s"],e) if k+1<len(toks) else e
                f.write(f"Dialogue: 0,{ass_t(toks[k]['s'])},{ass_t(max(en,toks[k]['s']+0.04))},Default,,0,0,0,,{' '.join(x['w'] for x in toks[:k+1])}\n")
# ---- package ----
CH=[("Cold Open",1),("The Clerk Who Bought a Store",4),("A City Indoors",6),("Horne's Against Kaufmann's",9),
("The Best Place to Shop After All",11),("The Ground Moves",15),("A Division of Somebody Else",16),
("One Owner, Two Rivals",18),("The Deal That Wasn't",20),("What Loyalty Is Worth",22),("Federated",24),
("The Name Comes Down",26),("The Verdict",28),("What Horne's Proved",29),("The Tree Still Lights",30)]
def fmt(t): t=int(round(t)); return f"{t//60}:{t%60:02d}" if t<3600 else f"{t//3600}:{t//60%60:02d}:{t%60:02d}"
chapters=sorted([(para_start[p-1],n) for n,p in CH]+[(plug_s,"Paid promotion")])
ch_str=[f"{fmt(t)} {n}" for t,n in chapters]
pkg=json.load(open("bundle/package-template.json"))
desc=pkg.pop("description_template").replace("{CHAPTERS}","\n".join(ch_str))
if "subscribe" not in desc[:300].lower():
    desc="Closed for Business: a new collapse case file every night at 8. Subscribe so you never miss one.\n\n"+desc
links=("\n\nFREE Collapse Scorecard: https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk"
 "\nCollapse Case Files Vol. 10 ($29): https://buy.stripe.com/dRmeVee4d2Xu2iWgq9bMQ0j"
 "\nBoardroom Blunders Checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05"
 "\nVol. 10 Bundle ($39): https://buy.stripe.com/5kQ14o2lvfKgf5I4HrbMQ0k"
 "\nBook: Horne's: The Best Place to Shop After All by Letitia Stuart Savage (Amazon Associates tag sovereignco05-20; as an Amazon Associate we earn from qualifying purchases).")
if "buy.stripe.com/dRmeVee4d2Xu2iWgq9bMQ0j" not in desc: desc+=links
pkg.update(description=desc,chapters=ch_str,publishAt="2026-12-28T01:00:00Z",privacy="private",
  playlist_id="PLT41D7aO35xQ",ai_disclosure=True,made_for_kids=False,paid_promotion=True,voice=VOICE)
pkg["end_screen"]={"required":True,"window":"final_20s","elements":[{"type":"playlist","playlist_id":"PLT41D7aO35xQ"},{"type":"subscribe"}],"status":"studio_required"}
json.dump(pkg,open("out/ep49-upload-package-with-infomercial.json","w"),indent=1)
print(pkg["title"],pkg["publishAt"],flush=True); print("\n".join(ch_str),flush=True)
# ---- assets + shotplan ----
# V4 PACING: merge across sentences/paras to >=3.6s shots (v3: 932 shots avg 2.70s),
# split only >7.5s, no gap shots, continuous coverage, flush at plug boundary.
shots=[]; cur=[]
for t in tokens:
    if cur and cur[0]["s"]<plug_s and t["s"]>=plug_s+INF: shots.append(cur); cur=[]
    cur.append(t)
    dur=cur[-1]["e"]-cur[0]["s"]
    if (dur>=3.0 and t["w"].endswith((".","?","!"))) or dur>=4.5: shots.append(cur); cur=[]  # v5.4 cuts avg<=5 split<=4.5
if cur:
    if shots and cur[-1]["e"]-cur[0]["s"]<3.0 and (shots[-1][0]["s"]<plug_s)==(cur[0]["s"]<plug_s): shots[-1]+=cur
    else: shots.append(cur)
plan=[]; recent=[]; uses={}
def pick(text):
    words=set(re.findall(r"[a-z']+",text.lower())); best=None; bs=-10**9
    for idx,(a,p) in enumerate(pool_assets):
        if idx in recent[-12:]: continue  # v5.4 adjacency ban 12
        if uses.get(idx,0)>=2: continue  # v5.4 cap reuse<=2 (judge88 repeats5x unique115/387)
        sc=len(words & set(a["tags"].split()))*3+len(words & set(re.findall(r"[a-z']+",a["title"].lower())))
        sc-=uses.get(idx,0)*40
        if idx in recent[-80:]: sc-=120
        if idx in recent[-24:]: sc-=200
        if re.search(r"census|enumeration|district|fallingwater|ahn |medical|hospital|logo|map of|diagram|grocery|supermarket|banana|document|ledger|record book|page of|book page|aerial|drone view|stage|concert|mirrored|mirror image|kaleidoscope|abstract|wallpaper|texture pattern|spice|herb|dried|temple|japan|engine|motor|machinery|aircraft|airplane|catalogue|catalog|basement|pipe|statue|angel|fountain|pizza|food court|planet|floor plan|marshall field|steve|knapp|fenwick|music store|market stall|produce|vegetable|fruit stall|model of|miniature",a["title"].lower()): sc-=1000
        if sc>bs: bs=sc; best=idx
    if best is None:  # pool exhausted under caps: least-used, still adjacency-banned
        cand=[i for i in range(len(pool_assets)) if i not in recent[-12:] and uses.get(i,0)<2] or [i for i in range(len(pool_assets)) if i not in recent[-12:]]
        best=min(cand,key=lambda i:uses.get(i,0)); bs=-999
        print("VISUAL CAP RELAXED least-used",best,uses.get(best,0),flush=True)
    recent.append(best); uses[best]=uses.get(best,0)+1; return best,bs
for n,cur in enumerate(shots):
    s0=0.0 if n==0 else cur[0]["s"]
    if n+1<len(shots):
        nxt=shots[n+1][0]["s"]
        e0=plug_s if (s0<plug_s and nxt>=plug_s+INF) else nxt
    else: e0=final_dur
    if s0>=plug_s+INF and plan and plan[-1][1]<=plug_s+0.01: s0=plug_s+INF
    idx,sc=pick(" ".join(x["w"] for x in cur))
    plan.append((s0,e0,idx,sc," ".join(x["w"] for x in cur)[:80]))
avg_shot=sum(e-s for s,e,_,_,_ in plan)/max(1,len(plan))
print("shots",len(plan),"avg",round(avg_shot,2),"pool",len(pool_assets),"max_use",max(uses.values()) if uses else 0,flush=True)
assert 2.6<=avg_shot<=5.0 and len(plan)<=950, f"SHOT PACING GATE avg={avg_shot:.2f} shots={len(plan)} (v5.4 avg<=5)"
assert len(pool_assets)*2>=len(plan), f"UNIQUE FLOOR GATE pool={len(pool_assets)} shots={len(plan)} cap2 impossible"
assert max(uses.values())<=2, f"VISUAL REPEAT GATE max_use={max(uses.values())} cap2"
assert all(plan[i][2]!=plan[j][2] for i in range(len(plan)) for j in range(max(0,i-12),i)), "VISUAL ADJACENCY GATE"
assert not [pool_assets[i][0]["title"] for _,_,i,_,_ in plan if re.search(r"census|enumeration|district|fallingwater|ahn |medical|hospital|logo|map of|diagram|grocery|supermarket|banana|document|ledger|record book|page of|book page|aerial|drone view|stage|concert|mirrored|mirror image|kaleidoscope|abstract|wallpaper|texture pattern|spice|herb|dried|temple|japan|engine|motor|machinery|aircraft|airplane|catalogue|catalog|basement|pipe|statue|angel|fountain|pizza|food court|planet|floor plan|marshall field|steve|knapp|fenwick|music store|market stall|produce|vegetable|fruit stall|model of|miniature",pool_assets[i][0]["title"].lower())], "VISUAL MISMATCH GATE banned asset in plan"
json.dump([{"s":round(s,2),"e":round(e,2),"asset":pool_assets[i][0]["title"],"score":sc,"cue":cue} for s,e,i,sc,cue in plan],open("out/shotplan.json","w"),indent=1)
print("shots",len(plan),flush=True)
FPS=30
def render_seg(n):
    s,e,idx,sc,cue=plan[n]; frames=max(1,round((e-s)*FPS))
    _m=n%4  # v5.4 stronger motion: pan+zoom variety (judge88 static-ish stills)
    if _m==0: z="min(1.18,1+0.18*on/%d)"%frames; x="(iw-iw/zoom)*(0.15+0.7*on/%d)"%frames; y="(ih-ih/zoom)*0.5"
    elif _m==1: z="max(1.0,1.18-0.18*on/%d)"%frames; x="(iw-iw/zoom)*(0.85-0.7*on/%d)"%frames; y="(ih-ih/zoom)*(0.3+0.4*on/%d)"%frames
    elif _m==2: z="min(1.15,1.03+0.12*on/%d)"%frames; x="(iw-iw/zoom)*0.5"; y="(ih-ih/zoom)*(0.85-0.7*on/%d)"%frames
    else: z="max(1.02,1.16-0.14*on/%d)"%frames; x="(iw-iw/zoom)*(0.2+0.6*on/%d)"%frames; y="(ih-ih/zoom)*(0.8-0.6*on/%d)"%frames
    vf=f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s=1920x1080:fps={FPS},setsar=1"
    run(["ffmpeg","-y","-loglevel","error","-threads","1","-i",pool_assets[idx][1],"-vf",vf,"-frames:v",str(frames),
         "-c:v","libx264","-crf","28","-preset","ultrafast","-pix_fmt","yuv420p",f"work/seg/shot{n:04d}.mp4"])
pre=[n for n,(s,e,i,sc,c) in enumerate(plan) if e<=plug_s+0.01]
post=[n for n,(s,e,i,sc,c) in enumerate(plan) if s>=plug_s+INF-0.01]
with ThreadPoolExecutor(4) as ex: list(ex.map(render_seg,pre+post))
def concat(paths,out):
    lst=out+".txt"; open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in paths))
    run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-c","copy",out])
concat([f"work/seg/shot{n:04d}.mp4" for n in pre],"work/video-pre.mp4")
concat([f"work/seg/shot{n:04d}.mp4" for n in post],"work/video-post.mp4")
run(["ffmpeg","-y","-loglevel","error","-i","work/infomercial.mp4","-vf","scale=1920:1080,fps=30,setsar=1",
     "-c:v","libx264","-crf","20","-preset","ultrafast","-pix_fmt","yuv420p","-an","work/video-inf.mp4"])
concat(["work/video-pre.mp4","work/video-inf.mp4","work/video-post.mp4"],"work/video-full.mp4")
# ---- audio ----
uni=[]
for i in range(len(paras)):
    src="work/infomercial.mp4" if i==PLUG else para_files[i]
    u=f"work/audio/uni{i+1:02d}.wav"
    run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ar","48000","-ac","2","-c:a","pcm_s16le",u]); uni.append(u)
run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","0.5","-c:a","pcm_s16le","work/audio/silence.wav"])
lst="work/audio-concat.txt"
_seq=[]
for _u in uni: _seq += [_u,"work/audio/silence.wav"]
open(lst,"w").write("".join(f"file '{os.path.abspath(u)}'\n" for u in _seq[:-1]))
run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-vn","-ar","48000","-ac","2","-c:a","pcm_s16le","work/narration-full.wav"])
ndur=probe("work/narration-full.wav")
print(f"audio dur {ndur:.2f} expected {final_dur:.2f}",flush=True)
assert abs(ndur-final_dur)<3, "AUDIO DUR MISMATCH"
# v5.3 bed: Am-F-C-G chord pad harmonics+tremolo (v5.2 static sine drone = audio90; house .m4a not in GH bundle)
_chords=[(110.00,164.81,261.63),(87.31,130.81,220.00),(130.81,196.00,329.63),(98.00,146.83,246.94)]
_inputs=[]; _fc=[]
for _ci,_ch in enumerate(_chords):
    for _f in _ch:
        _inputs+=["-f","lavfi","-i",f"sine=frequency={_f}:duration=8"]
        _inputs+=["-f","lavfi","-i",f"sine=frequency={_f*2}:duration=8"]
    _fc.append("".join(f"[{i}]" for i in range(_ci*6,_ci*6+6))+f"amix=inputs=6,volume=0.5,afade=t=in:d=1.5,afade=t=out:st=6.5:d=1.5[ch{_ci}]")
_fc.append("[ch0][ch1][ch2][ch3]concat=n=4:v=0:a=1,lowpass=f=420,highpass=f=60,tremolo=f=0.1:d=0.08,volume=0.0045[pad]")  # v5.4 bed less synthetic: -7dB, darker
run(["ffmpeg","-y","-loglevel","error"]+_inputs+["-filter_complex",";".join(_fc),"-map","[pad]","-t","32","-ar","48000","-ac","2","work/bed-loop.wav"])
run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i","work/bed-loop.wav","-t",str(ndur),"-af",f"afade=t=in:d=3,afade=t=out:st={max(0,int(ndur)-4)}:d=4","-ar","48000","-ac","2","work/bed.wav"])
run(["ffmpeg","-y","-loglevel","error","-i","work/narration-full.wav","-i","work/bed.wav",
     "-filter_complex","[0][1]amix=inputs=2:duration=first:normalize=0[mix]","-map","[mix]","-ar","48000","-ac","2","work/mix.wav"])
r=run(["ffmpeg","-i","work/mix.wav","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
meas=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
# ROOT FIX 2026-12-24: linear=true only applies gain; input TP +0.66 with -0.69dB
# gain landed TP -0.65 (audiofix 51643917384 QC FAIL, LUFS -14.09 pass).
# Dynamic loudnorm + true-peak limiter at -2dB leaves AAC overshoot headroom.
print("loudnorm meas",meas,flush=True)
ln=(f"loudnorm=I=-14:TP=-2:LRA=9:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}"
    f":measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=false,"
    "volume=1.0dB,alimiter=limit=0.71:attack=5:release=50:level=false,aresample=48000")  # v5.3 run51780656294 TP-3.31 PASS but LUFS-14.76 FAIL>=-14.6: limit0.63->0.71 volume0.63->1.0dB (est LUFS~-14.1 TP~-2.0, gates unchanged). v5.2 run51770165477 QC TP -0.48 FAIL gate<=-1.0 (AAC overshoot past -2dB limiter): limit 0.794->0.63 (-4dB) margin, gate unchanged. v5.1: dynamic loudnorm undershoots -14 by 0.63LU (v4+v5 both -14.63); gain pre-limiter, TP capped (audiofix-proven)
# ROOT FIX 2026-12-25 run51765295335: drawtext text='Next case file: ...' colon breaks ffmpeg filtergraph parse at FINAL encode after ~28min. textfile=+expansion=none: no filtergraph escaping of overlay copy ever. Prevention: 1-frame dry-parse probe of EXACT final vf+af before full render, fail in seconds.
open("work/endcard-next.txt","w").write("Next case file: Dead Retailers playlist")
open("work/endcard-sub.txt","w").write("SUBSCRIBE - new case file nightly at 8")
_es,_ee=max(0,int(final_dur)-20),int(final_dur)+1
_dt="drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:textfile=%s:expansion=none:fontsize=44:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=16:x=%s:y=64:enable='between(t,%d,%d)'"
_vf="subtitles=work/captions.ass,"+(_dt%("work/endcard-next.txt","80",_es,_ee))+","+(_dt%("work/endcard-sub.txt","w-text_w-80",_es,_ee))
_probe=subprocess.run(["ffmpeg","-y","-loglevel","error","-ss",str(_es+1),"-i","work/video-full.mp4","-i","work/mix.wav","-vf",_vf,"-af",ln,"-frames:v","1","-frames:a","1","-f","null","-"],capture_output=True,text=True)
assert _probe.returncode==0, "FILTERGRAPH PROBE FAIL (pre-render gate): "+_probe.stderr[-2000:]
print("filtergraph probe PASS (textfile end-screen, 1 frame)",flush=True)
run(["ffmpeg","-y","-loglevel","error","-i","work/video-full.mp4","-i","work/mix.wav","-vf",_vf,
     "-af",ln,"-c:v","libx264","-crf","23","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-t",str(final_dur),"work/final-1080.mp4"])
run(["ffmpeg","-y","-loglevel","error","-i","work/final-1080.mp4","-vf","scale=3840:2160:flags=lanczos",
     "-c:v","libx264","-crf","30","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","copy","out/final-ep49-4k.mp4"])
if os.path.exists("assets/ep49-thumb-v2.jpg"): shutil.copy("assets/ep49-thumb-v2.jpg","out/ep49-hornes-thumbnail-final.jpg")
# ---- QC ----
fdur=probe("out/final-ep49-4k.mp4")
r=run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","loudnorm=I=-14:TP=-1:LRA=9:print_format=json","-f","null","-"])
fm=json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-af","silencedetect=noise=-45dB:d=2.5","-f","null","-"],capture_output=True,text=True)
sil=re.findall(r"silence_start: ([\d.]+)",r.stderr)
r=subprocess.run(["ffmpeg","-i","out/final-ep49-4k.mp4","-vf","blackdetect=d=1.0:pix_th=0.05","-an","-f","null","-"],capture_output=True,text=True)
blacks=re.findall(r"black_start:([\d.]+)",r.stderr)
sha=hashlib.sha256(open("out/final-ep49-4k.mp4","rb").read()).hexdigest()
run(["ffmpeg","-y","-loglevel","error","-i","out/final-ep49-4k.mp4","-vf",f"fps=24/{fdur},scale=480:270,tile=6x4","-frames:v","1","-q:v","4","out/contact-sheet.jpg"])
qc={"duration_s":round(fdur,2),"expected_s":round(final_dur,2),"lufs":float(fm["input_i"]),"true_peak":float(fm["input_tp"]),
 "whisper_match":round(match,4),"whisper_faults":faults,"silences_gt2.5s":sil,"black_segments":blacks,
 "shots":len(plan),"assets_ok":len(pool_assets),"plug_at_s":round(plug_s,2),"chapters":ch_str,
 "caption_cues":len(cues),"srt_words":len(_srt_words),"script_words":len(_script_words),"final_cue":cues[-1][2],"caption_max_len":max(len(c[2]) for c in cues),"caption_end_s":round(cues[-1][1],2),"avg_shot_s":round(avg_shot,2),"max_asset_use":max(uses.values()) if uses else 0,"sha256":sha,"bytes":os.path.getsize("out/final-ep49-4k.mp4"),"voice":VOICE,
 "publishAt":pkg["publishAt"],"title":pkg["title"],"bed":"chord-pad-v54-low","unique_assets":len(uses),"end_card_burned":True}
qc["qc_pass"]=bool(abs(fdur-final_dur)<3 and -14.6<=qc["lufs"]<=-13.4 and qc["true_peak"]<=-1.0 and match>=0.97 and not blacks and avg_shot<=5.0 and len(plan)<=950 and max(uses.values())<=2 and qc["caption_max_len"]<=34 and qc["caption_end_s"]<=fdur+0.01)
json.dump(qc,open("out/qc.json","w"),indent=1); print(json.dumps(qc,indent=1),flush=True)
open("out/final-4k.sha256","w").write(sha+"  final-ep49-4k.mp4\n")
print("BUILD DONE",qc["qc_pass"],flush=True)
assert qc["qc_pass"], "QC GATE FAIL v4"
