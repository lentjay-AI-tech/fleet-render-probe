#!/usr/bin/env python3
"""SRW-SHORT6..10 GitHub render. Per-line Gemini TTS Algenib, ONLY
gemini-3.8-flash-tts / gemini-3.8-flash-lite-tts, 400ms gaps, NO SFX,
FS110 captions, -14 LUFS. Bench 402/403 keys, 429 bench+exit42 if all.
1 probe/key/pass, least-used keys first (8..1)."""
import base64,hashlib,json,os,re,subprocess,sys,time,urllib.request,urllib.error,wave,zipfile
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
      "Style: Default,Arial,110,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,0,8,40,40,300,1\n\n[Events]\n"
      "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev=[]
    for w in words:
        txt=re.sub(r"[^A-Za-z0-9'.]","",w["w"]).upper()
        if txt: ev.append(f"Dialogue: 0,{ass_t(w['s'])},{ass_t(max(w['e'],w['s']+0.18))},Default,,0,0,0,,{{\\fad(30,60)}}{txt}")
    open(out,"w").write(head+"\n".join(ev)+"\n"); return len(ev)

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
            for f in ("final-candidate.mp4","narration.wav","captions.ass","captions.words.json",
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
    """DEFECT2 fix: measure-then-attenuate only. Gain capped by TP headroom
    (target TP<=-1.2); never volume+alimiter (raised TP past gate)."""
    li,tp=measure_loud(final)
    for attempt in range(6):
        print(sid,"loudcheck",attempt,li,tp,flush=True)
        if -14.7<=li<=-13.3 and tp<=-1.05: break
        gain=min(-14.0-li,-1.2-tp)
        if abs(gain)<0.05: break
        tmpf=os.path.join(work,"final-fix.mp4")
        run(["ffmpeg","-v","error","-y","-i",final,"-c:v","copy","-af",
             f"volume={gain:.2f}dB","-c:a","aac","-b:a","160k",tmpf])
        os.replace(tmpf,final); li,tp=measure_loud(final)
    print(sid,"loudcheck final",li,tp,flush=True)
    loud={"gate":"PASS" if -14.7<=li<=-13.3 and tp<=-1.05 else "FAIL",
          "integrated_lufs":li,"true_peak_dbtp":tp,"target":"-14 +/-0.7 LUFS, TP <= -1.05"}
    return loud

def main():
    if os.environ.get("GITHUB_ACTIONS"):
        subprocess.run([sys.executable,"-m","pip","install","-q","--upgrade","av>=14","faster-whisper>=1.1"],check=False)
    from faster_whisper import WhisperModel
    import numpy as np
    model=WhisperModel("base",device="cpu",compute_type="int8")
    bed=os.path.join(PKG,"bed.mp3"); results=RESULTS
    for sid in SHORTS:
        sdir=os.path.join(PKG,"work","shorts",sid); work=os.path.join(sdir,"render"); os.makedirs(work,exist_ok=True)
        _fin=os.path.join(sdir,"final-candidate.mp4")
        if os.path.exists(_fin) and os.path.getsize(_fin)>100000 and os.path.exists(os.path.join(sdir,"loudness-gate.json")):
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
            if not (os.path.exists(lw) and os.path.getsize(lw)>5000): models_used.append(tts_line(line,lw))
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
        ncap=captions(words,os.path.join(sdir,"captions.ass"))
        segs_mp4=[]
        for i,cue in enumerate(manifest):
            d=max(0.6,bounds[i+1]-bounds[i]); clip=os.path.join(work,f"cue{i+1:02d}.mp4")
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
             f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true",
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
        aqc={"whisper_word_ratio":ratio,"words_heard":len(words),"caption_events":ncap,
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
    write_bundle()
if __name__=="__main__":
    try: main()
    except SystemExit as e:
        if e.code==42:
            try: write_bundle()
            except Exception as be: print("checkpoint bundle failed",be,flush=True)
        raise
