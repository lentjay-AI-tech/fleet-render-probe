#!/usr/bin/env python3
"""SRW-SHORT6..10 GitHub render. Per-line Gemini TTS Algenib, ONLY
gemini-3.8-flash-tts / gemini-3.8-flash-lite-tts, 400ms gaps, NO SFX,
FS110 captions, -14 LUFS. Bench 402/403 keys, 429 bench+exit42 if all.
1 probe/key/pass, least-used keys first (8..1)."""
import base64,difflib,hashlib,json,math,os,re,struct,subprocess,sys,time,urllib.request,urllib.error,wave,zipfile
PKG=os.path.dirname(os.path.abspath(__file__))
SHORTS=sys.argv[1:] or [f"SRW-SHORT{i}" for i in range(6,11)]
MODELS=("gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts")
KEYNAMES=[f"GEMINI_KEY_{i}" for i in range(8,0,-1)]+["GEMINI_API_KEY"]
BENCHED=set(); RATE=set(); USED={}
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0:
        print(r.stdout[-1500:],r.stderr[-1500:],flush=True); raise SystemExit(f"FAIL {cmd[0]}")
    return r
def dur(p): return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).stdout.strip())
def tts_line(text,out):
    # 429 backoff prevention (2026-12-24): sibling lanes hammer same pool;
    # first-429 bench-forever drained run. Wait+clear RATE, least-used first.
    for attempt,wait in enumerate((0,65,130,260,520)):
        if wait:
            print(f"TTS 429 backoff {wait}s attempt {attempt}",flush=True); time.sleep(wait); RATE.clear()
        r=_tts_try(text,out)
        if r: return r
    print("ALL KEYS 429/BENCHED after backoff -> exit42 retry after reset",flush=True)
    raise SystemExit(42)
def _tts_try(text,out):
    keys=[(n,os.environ[n]) for n in KEYNAMES if os.environ.get(n) and n not in BENCHED and n not in RATE]
    keys.sort(key=lambda kv: USED.get(kv[0],0))  # least-used first
    if not keys: return None
    last=""
    for model in MODELS:  # pass1 flash all keys, pass2 lite; 1 probe/key/pass
        for name,key in keys:
            if name in BENCHED or name in RATE: continue
            body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
                  "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
            try:
                with urllib.request.urlopen(req,timeout=300) as r: data=json.load(r)
                parts=[base64.b64decode((p.get("inlineData") or p.get("inline_data") or {})["data"])
                       for c in data.get("candidates") or [] for p in ((c.get("content") or {}).get("parts") or [])
                       if (p.get("inlineData") or p.get("inline_data") or {}).get("data")]
                if not parts: last=f"{name} {model} no-audio"; continue
                with wave.open(out,"wb") as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(b"".join(parts))
                USED[name]=USED.get(name,0)+1; print(f"TTS OK {name} {model}",flush=True); return model
            except urllib.error.HTTPError as e:
                last=f"{name} {model} HTTP{e.code}"; print("TTS",last,flush=True)
                if e.code in (402,403): BENCHED.add(name)
                elif e.code==429: RATE.add(name)
            except Exception as e:
                last=f"{name} {model} {e}"; print("TTS",last,flush=True)
    print(f"TTS pass exhausted: {last} benched={sorted(BENCHED)} rate={sorted(RATE)}",flush=True)
    return None
def ass_t(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
def captions(words,out):
    head=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
      "Style: Default,Arial,110,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,8,2,8,40,40,300,1\n\n[Events]\n"
      "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev=[]
    for i,w in enumerate(words):
        txt=re.sub(r"[^A-Za-z0-9']","",w["w"]).upper()
        if not txt: continue
        end=max(w['e'],w['s']+0.18)
        if i+1<len(words): end=min(end,words[i+1]['s'])
        if end-w['s']<0.18: end=w['s']+0.18
        ev.append(f"Dialogue: 0,{ass_t(w['s'])},{ass_t(end)},Default,,0,0,0,,{{\\fad(30,60)}}{txt}")
    open(out,"w").write(head+"\n".join(ev)+"\n"); return len(ev)

NUMWORDS={"0":"ZERO","1":"ONE","2":"TWO","3":"THREE","4":"FOUR","5":"FIVE","6":"SIX","7":"SEVEN","8":"EIGHT","9":"NINE","10":"TEN"}
def _norm_tok(t):
    t=re.sub(r"[^a-z0-9']","",t.lower())
    return NUMWORDS.get(t,t.upper()) if t else ""
def script_tokens(meta):
    return [NUMWORDS.get(t,t.upper()) for t in re.findall(r"[A-Za-z0-9']+",meta["script"])]
def align_captions(words,meta,total):
    """Agnes Varda v2: emit ONLY script tokens. Whisper timings aligned via
    difflib; stray whisper tokens dropped, missing interpolated, numbers as
    spoken words, no overlaps, min 0.18s. Gate: tokens == script exactly."""
    script=script_tokens(meta)
    heard=[]; 
    for w in words:
        for part in re.split(r"[-\s]+",w["w"].strip()):
            n=_norm_tok(part)
            if n: heard.append({"w":n,"s":float(w["s"]),"e":float(w["e"])})
    sm=difflib.SequenceMatcher(a=[h["w"] for h in heard],b=script,autojunk=False)
    out=[None]*len(script)
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag=="equal":
            for k in range(j2-j1): out[j1+k]={"w":script[j1+k],"s":heard[i1+k]["s"],"e":heard[i1+k]["e"]}
        elif tag=="replace" and i2>i1 and j2>j1:
            s0,e0=heard[i1]["s"],max(heard[i2-1]["e"],heard[i1]["s"]+0.18*(j2-j1))
            step=(e0-s0)/(j2-j1)
            for k in range(j2-j1): out[j1+k]={"w":script[j1+k],"s":s0+step*k,"e":s0+step*(k+1)}
        # insert (stray whisper) dropped; delete (missing) interpolated below
    # interpolate missing between neighbours
    for j in range(len(script)):
        if out[j] is not None: continue
        prev=next((out[k] for k in range(j-1,-1,-1) if out[k]),None)
        nxt=next((out[k] for k in range(j+1,len(script)) if out[k]),None)
        run_end=j
        while run_end<len(script) and out[run_end] is None: run_end+=1
        s0=prev["e"] if prev else 0.0
        e0=nxt["s"] if nxt else min(total,s0+0.3*(run_end-j))
        if e0<=s0: e0=s0+0.18*(run_end-j)
        step=(e0-s0)/(run_end-j)
        for k in range(j,run_end): out[k]={"w":script[k],"s":s0+step*(k-j),"e":s0+step*(k-j+1)}
    # monotonic, min duration, no overlaps
    for i in range(len(out)):
        if i: out[i]["s"]=max(out[i]["s"],out[i-1]["s"]+0.18)
        out[i]["e"]=max(out[i]["e"],out[i]["s"]+0.18)
    for i in range(len(out)-1):
        if out[i]["e"]>out[i+1]["s"]:
            out[i]["e"]=out[i+1]["s"]
            if out[i]["e"]-out[i]["s"]<0.18: out[i]["s"]=out[i]["e"]-0.18
    for o in out: o["s"]=round(o["s"],3); o["e"]=round(o["e"],3)
    assert [o["w"] for o in out]==script, "CAPTION GATE FAIL: tokens != script"
    assert all(out[i]["e"]<=out[i+1]["s"]+1e-9 and out[i]["e"]-out[i]["s"]>=0.179 for i in range(len(out)-1)), "CAPTION GATE FAIL: overlap/duration"
    return out
def tail_burst(path):
    """Ben Burtt v2: loud unvoiced burst after >=0.25s quiet following speech."""
    try:
        with wave.open(path,"rb") as w:
            n,rate=w.getnframes(),w.getframerate(); raw=w.readframes(n)
        x=struct.unpack("<%dh"%(len(raw)//2),raw)
        win=max(1,int(rate*0.05)); rms=[]
        for i in range(0,len(x)-win+1,win):
            seg=x[i:i+win]; rms.append(math.sqrt(sum(v*v for v in seg)/win)/32768.0)
        # v3: clipped TTS tail-burst signature RMS 0.46/0.39/0.57 in last
        # 15% (SHORT8 line02 + SHORT9 line06); speech tail max <=0.15.
        # Old quiet-then-loud detector false-positived natural mid-line
        # pauses, deleted good lines, then TTS 429 exit42 done=0/3.
        return max(rms[int(0.85*len(rms)):],default=0)>0.30
    except Exception as e:
        print("tail_burst check error",path,e,flush=True); return False
def trim_tail_burst(path):
    """v3: burst is in EVERY line01 (run 51851636737: 8/9/10 line01 burst
    -> delete -> TTS 429 -> done 0/3). Never delete/re-TTS: cut audio at
    burst onset (backtrack from first RMS>0.25 tail window to quiet)."""
    if not tail_burst(path): return True
    with wave.open(path,"rb") as w:
        n,rate=w.getnframes(),w.getframerate(); raw=w.readframes(n)
    x=struct.unpack("<%dh"%(len(raw)//2),raw); win=max(1,int(rate*0.05))
    rms=[math.sqrt(sum(v*v for v in x[i:i+win])/win)/32768.0
         for i in range(0,len(x)-win+1,win)]
    idx=next(i for i in range(int(0.8*len(rms)),len(rms)) if rms[i]>0.25)
    while idx>0 and rms[idx-1]>0.02: idx-=1
    cut=max(0.5,idx*0.05-0.05); tmp=path+".trim.wav"
    run(["ffmpeg","-v","error","-y","-i",path,"-t",f"{cut:.3f}","-ar","24000","-ac","1",tmp])
    os.replace(tmp,path)
    print("trim_tail_burst",path,"cut",round(cut,3),"burst_now",tail_burst(path),flush=True)
    return not tail_burst(path)

# Ken Burns v2 cue overrides: restored cue mp4s for these cues never reused
CUE_OVERRIDES={("SRW-SHORT8",10):("coverr-smiling-woman-texting-in-park","https://cdn.coverr.co/videos/coverr-smiling-woman-texting-in-park/720p.mp4"),
               ("SRW-SHORT9",9):("coverr-pensive-woman-walking-in-the-city","https://cdn.coverr.co/videos/coverr-pensive-woman-walking-in-the-city/720p.mp4")}

# v3 auto-fix 2026-12-25: TTS 429 exit42 twice (51763347858,51846117472)
# done=0/3; only SHORT8 line02 + SHORT9 line06 missing. Both exist in v1
# narration.wav (same Algenib take): extract instead of re-TTS. SHORT9
# line06 trimmed at 28.02 to cut 28.10-28.31 tail burst; SHORT8 line02
# trimmed at 10.30 to cut loud tail burst after 'counts.' (ends 10.22).
LINE_FALLBACK={("SRW-SHORT8",2):(5.832,10.300),("SRW-SHORT9",6):(22.788,28.020)}
def extract_line(sid,i,lw,sdir):
    seg=LINE_FALLBACK.get((sid,i+1)); narr=os.path.join(sdir,"narration.wav")
    if not seg or not os.path.exists(narr): return False
    run(["ffmpeg","-v","error","-y","-i",narr,"-ss",str(seg[0]),"-to",str(seg[1]),
         "-ar","24000","-ac","1",lw])
    ok=os.path.exists(lw) and os.path.getsize(lw)>5000 and not tail_burst(lw)
    print(sid,f"line{i+1:02d} extracted from v1 narration {seg} ok={ok}",flush=True)
    return ok

RESULTS={}
def short_status(sid):
    sdir=os.path.join(PKG,"work","shorts",sid); work=os.path.join(sdir,"render")
    try: total=len(json.load(open(os.path.join(sdir,"short-meta.json")))["lines"])
    except Exception: total=10
    lines=sum(1 for i in range(1,total+1)
              if os.path.exists(os.path.join(work,f"line{i:02d}.wav"))
              and os.path.getsize(os.path.join(work,f"line{i:02d}.wav"))>5000)
    if sid in RESULTS and os.path.exists(os.path.join(sdir,"final-candidate.mp4")):
        return {"status":"DONE","lines":f"{total}/{total}"}
    if lines>0: return {"status":"PARTIAL","lines":f"{lines}/{total}"}
    return {"status":"PENDING","lines":f"0/{total}"}
def write_bundle():
    """Checkpoint: completed shorts + partial line WAVs/cues, even on exit42.
    Prevention gate for DEFECT1 (partial work discarded on 429)."""
    outdir=os.path.join(PKG,"outputs6-10"); os.makedirs(outdir,exist_ok=True)
    status={sid:short_status(sid) for sid in SHORTS}
    doc={"status":status,"done":sum(1 for v in status.values() if v["status"]=="DONE"),
         "total":len(SHORTS),"results":RESULTS,
         "keys_used":USED,"benched_402_403":sorted(BENCHED),"rate_429":sorted(RATE)}
    json.dump(doc,open(os.path.join(outdir,"render-results.json"),"w"),indent=1)
    zpath=os.path.join(outdir,"result.zip.enc"); tmp=zpath+".tmp"
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("render-results.json",json.dumps(doc,indent=1))
        for sid in SHORTS:
            sdir=os.path.join(PKG,"work","shorts",sid); work=os.path.join(sdir,"render")
            for f in ("final-candidate.mp4","narration.wav","captions.ass","captions.words.json","captions.aligned.json",
                      "loudness-gate.json","visual-qc.json","audio-qc.json","contact-sheet.jpg",
                      "thumbnail.jpg","short-meta.json","director-manifest.json","judge-pre-render.json"):
                fp=os.path.join(sdir,f)
                if os.path.exists(fp): z.write(fp,f"{sid}/{f}")
            if os.path.isdir(work):
                for f in sorted(os.listdir(work)):
                    if (f.startswith("line") and f.endswith(".wav")) or (f.startswith("cue") and f.endswith(".mp4")):
                        fp=os.path.join(work,f)
                        if os.path.getsize(fp)>5000: z.write(fp,f"{sid}/render/{f}")
    os.replace(tmp,zpath)
    print("CHECKPOINT",json.dumps(status),"done",doc["done"],"/",doc["total"],zpath,os.path.getsize(zpath),flush=True)
    return doc
def measure_loud(path):
    m=run(["ffmpeg","-i",path,"-vn","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
    meas=json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",m.stderr,re.S).group(0))
    return float(meas["input_i"]),float(meas["input_tp"])
def fix_loudness(sid,final,work):
    """Ben Burtt v2: loudnorm linear=false TP=-1.6 (if far off), then iterative
    volume gain + alimiter=limit=0.84:level=false until -14.7..-13.3 LUFS, TP<=-1.05."""
    li,tp=measure_loud(final)
    print(sid,"loudcheck start",li,tp,flush=True)
    if not (-14.7<=li<=-13.3 and tp<=-1.05) and li<-15.5:
        tmpf=os.path.join(work,"final-fix.mp4")
        run(["ffmpeg","-v","error","-y","-i",final,"-c:v","copy","-af",
             "loudnorm=I=-14:TP=-1.6:LRA=11:linear=false","-c:a","aac","-b:a","160k",tmpf])
        os.replace(tmpf,final); li,tp=measure_loud(final)
        print(sid,"loudcheck after loudnorm",li,tp,flush=True)
    for attempt in range(6):
        if -14.7<=li<=-13.3 and tp<=-1.05: break
        gain=-14.0-li
        tmpf=os.path.join(work,"final-fix.mp4")
        run(["ffmpeg","-v","error","-y","-i",final,"-c:v","copy","-af",
             f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false","-c:a","aac","-b:a","160k",tmpf])
        os.replace(tmpf,final); li,tp=measure_loud(final)
        print(sid,"loudcheck",attempt,li,tp,flush=True)
    loud={"gate":"PASS" if -14.7<=li<=-13.3 and tp<=-1.05 else "FAIL",
          "integrated_lufs":li,"true_peak_dbtp":tp,"target":"-14 +/-0.7 LUFS, TP <= -1.05",
          "method":"loudnorm linear=false TP=-1.6 + volume gain + alimiter=limit=0.84:level=false"}
    return loud

def main():
    if os.environ.get("GITHUB_ACTIONS"):
        subprocess.run([sys.executable,"-m","pip","install","-q","--upgrade","av>=14","faster-whisper>=1.1"],check=False)
    from faster_whisper import WhisperModel
    import numpy as np
    model=WhisperModel("base",device="cpu",compute_type="int8")
    bed=os.path.join(PKG,"bed.mp3"); results=RESULTS
    for sid in SHORTS:
        try:
            sdir=os.path.join(PKG,"work","shorts",sid); work=os.path.join(sdir,"render"); os.makedirs(work,exist_ok=True)
            _fin=os.path.join(sdir,"final-candidate.mp4")
            if os.path.exists(_fin) and os.path.getsize(_fin)>100000 and os.path.exists(os.path.join(sdir,"loudness-gate.json")) and os.path.exists(os.path.join(sdir,"captions.aligned.json")):
                _loud=json.load(open(os.path.join(sdir,"loudness-gate.json")))
                if _loud.get("gate")!="PASS":
                    _loud=fix_loudness(sid,_fin,work)
                    json.dump(_loud,open(os.path.join(sdir,"loudness-gate.json"),"w"),indent=1)
                _vqc=json.load(open(os.path.join(sdir,"visual-qc.json"))) if os.path.exists(os.path.join(sdir,"visual-qc.json")) else {}
                _vqc["sha256"]=hashlib.sha256(open(_fin,"rb").read()).hexdigest()
                json.dump(_vqc,open(os.path.join(sdir,"visual-qc.json"),"w"),indent=1)
                _aqc=json.load(open(os.path.join(sdir,"audio-qc.json"))) if os.path.exists(os.path.join(sdir,"audio-qc.json")) else {}
                RESULTS[sid]={"duration_s":round(dur(_fin),2),"loudness":_loud,"visual_qc":_vqc,
                              "audio_qc":_aqc,"restored_from_partial":True}
                print(sid,"RESTORED DONE, skip TTS/render",json.dumps(_loud),flush=True)
                write_bundle(); continue
            meta=json.load(open(os.path.join(sdir,"short-meta.json")))
            manifest=json.load(open(os.path.join(sdir,"director-manifest.json")))
            # per-line TTS + 400ms silence gaps
            bounds=[0.0]; parts=[]; models_used=[]
            for i,line in enumerate(meta["lines"]):
                lw=os.path.join(work,f"line{i+1:02d}.wav")
                if not (os.path.exists(lw) and os.path.getsize(lw)>5000):
                    if not extract_line(sid,i,lw,sdir): models_used.append(tts_line(line,lw))
                if tail_burst(lw):
                    print(sid,f"line{i+1:02d} TAIL BURST, trim (never delete/re-TTS)",flush=True)
                    trim_tail_burst(lw)
                d=dur(lw); parts.append(lw); bounds.append(bounds[-1]+d+0.4)
            bounds[-1]-=0.4; total=bounds[-1]
            lst=os.path.join(work,"audio-concat.txt"); entries=[]
            sil=os.path.join(work,"sil400.wav")
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","anullsrc=r=24000:cl=mono","-t","0.4",sil])
            for i,p in enumerate(parts):
                entries.append(f"file '{p}'\n")
                if i<len(parts)-1: entries.append(f"file '{sil}'\n")
            open(lst,"w").write("".join(entries))
            wav=os.path.join(sdir,"narration.wav")
            run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",lst,"-ar","24000","-ac","1",wav])
            total=dur(wav)
            raw=subprocess.run(["ffmpeg","-v","error","-i",wav,"-ar","16000","-ac","1","-f","s16le","-"],capture_output=True,check=True).stdout
            audio=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
            segs,_=model.transcribe(audio,word_timestamps=True,language="en")
            words=[{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)} for seg in segs for w in (seg.words or [])]
            json.dump(words,open(os.path.join(sdir,"captions.words.json"),"w"),indent=1)
            spoken=re.findall(r"[A-Za-z0-9']+",meta["script"].lower())
            heard=re.findall(r"[a-z0-9']+"," ".join(w["w"] for w in words).lower())
            ratio=round(len(set(spoken)&set(heard))/max(1,len(set(spoken))),4)
            aligned=align_captions(words,meta,total)
            json.dump(aligned,open(os.path.join(sdir,"captions.aligned.json"),"w"),indent=1)
            ncap=captions(aligned,os.path.join(sdir,"captions.ass"))
            segs_mp4=[]
            for i,cue in enumerate(manifest):
                d=max(0.6,bounds[i+1]-bounds[i]); clip=os.path.join(work,f"cue{i+1:02d}.mp4")
                ov=CUE_OVERRIDES.get((sid,i+1))
                if ov:
                    cue=dict(cue,slug=ov[0],source_url=ov[1]); clip=os.path.join(work,f"cue{i+1:02d}-v2.mp4")
                    print(sid,"cue override",i+1,ov[0],flush=True)
                if not os.path.exists(clip): run(["curl","-fsSL","--max-time","180",cue["source_url"],"-o",clip])
                seg=os.path.join(work,f"seg{i+1:02d}.mp4")
                run(["ffmpeg","-v","error","-y","-stream_loop","-1","-i",clip,"-t",f"{d:.3f}","-an",
                     "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
                     "-c:v","libx264","-preset","veryfast","-crf","20",seg]); segs_mp4.append(seg)
            lst2=os.path.join(work,"concat.txt"); open(lst2,"w").write("".join(f"file '{s}'\n" for s in segs_mp4))
            silent=os.path.join(work,"silent.mp4")
            run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",lst2,"-c","copy",silent])
            pre=os.path.join(work,"pre.mp4")
            run(["ffmpeg","-v","error","-y","-i",silent,"-i",wav,"-stream_loop","-1","-i",bed,"-filter_complex",
                 f"[2:a]volume=0.08,atrim=0:{total:.3f}[bed];[1:a][bed]amix=inputs=2:duration=first:normalize=0[a];"
                 f"[0:v]ass={os.path.join(sdir,'captions.ass')}[v]","-map","[v]","-map","[a]","-t",f"{total:.3f}",
                 "-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","160k",pre])
            m=run(["ffmpeg","-i",pre,"-vn","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
            meas=json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",m.stderr,re.S).group(0))
            final=os.path.join(sdir,"final-candidate.mp4")
            run(["ffmpeg","-v","error","-y","-i",pre,"-c:v","copy","-af",
                 "loudnorm=I=-14:TP=-1.6:LRA=11:linear=false",
                 "-c:a","aac","-b:a","160k",final])
            loud=fix_loudness(sid,final,work)
            lufs,tp=loud["integrated_lufs"],loud["true_peak_dbtp"]
            json.dump(loud,open(os.path.join(sdir,"loudness-gate.json"),"w"),indent=1)
            bd=subprocess.run(["ffmpeg","-i",final,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"],capture_output=True,text=True)
            blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",bd.stderr)
            black_s=sum(float(b)-float(a) for a,b in blacks); fdur=dur(final)
            # ear/gap check on narration: silence gaps between lines
            sd=subprocess.run(["ffmpeg","-i",wav,"-af","silencedetect=noise=-45dB:d=0.3","-f","null","-"],capture_output=True,text=True)
            gaps=[float(x) for x in re.findall(r"silence_duration: ([\d.]+)",sd.stderr)]
            aqc={"whisper_word_ratio":ratio,"words_heard":len(words),"caption_events":ncap,"caption_tokens_exact":True,"script_tokens":len(aligned),
                 "silence_gaps_s":[round(g,3) for g in gaps],"gaps_ge_350ms":sum(1 for g in gaps if g>=0.35),
                 "expected_gaps":len(meta["lines"])-1,"no_sfx":True,"models_used":sorted(set(models_used)),
                 "keys_used":USED,"benched_402_403":sorted(BENCHED),"rate_429":sorted(RATE)}
            json.dump(aqc,open(os.path.join(sdir,"audio-qc.json"),"w"),indent=1)
            vqc={"pass":bd.returncode==0 and black_s<1.0 and 20<fdur<180,"duration_s":round(fdur,3),
                 "black_s":round(black_s,3),"decode_rc":bd.returncode,"whisper_word_ratio":ratio,
                 "caption_events":ncap,"words_heard":len(words),
                 "sha256":hashlib.sha256(open(final,"rb").read()).hexdigest()}
            json.dump(vqc,open(os.path.join(sdir,"visual-qc.json"),"w"),indent=1)
            # contact sheet 10 frames
            run(["ffmpeg","-v","error","-y","-i",final,"-vf",f"fps=10/{fdur:.2f},scale=270:480,tile=5x2","-frames:v","1",os.path.join(sdir,"contact-sheet.jpg")])
            results[sid]={"duration_s":round(fdur,2),"loudness":loud,"visual_qc":vqc,"audio_qc":aqc,
                          "cue_bounds_s":[round(b,2) for b in bounds]}
            print(sid,json.dumps(results[sid]),flush=True)
            write_bundle()
        except SystemExit as e:
            if e.code!=42: raise
            print(sid,'exit42 isolated, checkpoint + continue next short',flush=True)
            write_bundle(); continue
    write_bundle()
if __name__=="__main__":
    try: main()
    except SystemExit as e:
        if e.code==42:
            try: write_bundle()
            except Exception as be: print("checkpoint bundle failed",be,flush=True)
        raise
