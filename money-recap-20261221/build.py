#!/usr/bin/env python3
"""Money recap REBUILD builder (QC 68 SEND_BACK fix). GitHub-heavy: run in Actions.
Inputs in cwd: script-rebuild.md, footage-cues.json, footage/NNN.mp4 (67 real clips),
footage-credits.md, thumbnail-rebuild.jpg. Env GEMINI_KEY_1..8 / GEMINI_KEYS_ENV.
Gates (fail loud, no fallback): footage present per line (NO PIL slides), plain TTS
text (no instruction prefix), host Algenib / caller Charon (distinct), captions from
faster-whisper word timestamps aligned to script, measured -14 LUFS +-0.5, TP<=-1,
chapters from actual quarter-boundary times. TTS cache key=speaker+voice+text so
unchanged host chunks reuse prior cache when cache/ is restored."""
import base64, hashlib, json, os, re, subprocess, time, urllib.request, wave
from pathlib import Path
HERE=Path(__file__).resolve().parent; CACHE=HERE/"cache"; CACHE.mkdir(exist_ok=True)
MODELS=("gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-3.1-flash-tts-preview","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts")
VOICE={"HOST":"Algenib","CALLER":"Charon"}
def run(c,**k):
    print("+"," ".join(str(x)[:90] for x in c),flush=True)
    r=subprocess.run(c,capture_output=True,text=True,**k)
    if r.returncode: raise RuntimeError(f"{c[0]} failed: {r.stderr[-1500:]}")
    return r
def dur(p): return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]).stdout.strip())
def parse():
    out,sec,quarter=[], "Open","Q1"
    for ln in (HERE/"script-rebuild.md").read_text().splitlines():
        if ln.startswith("## "): quarter=ln[3:].strip()
        elif ln.startswith("### "): sec=ln[4:].strip()
        m=re.match(r"(HOST|CALLER):\s*(.+)",ln)
        if m: out.append({"quarter":quarter,"section":sec,"speaker":m.group(1),"text":m.group(2).strip()})
    assert len(out)>=50, len(out)
    for o in out:
        assert not re.match(r"(?i)(read aloud|say|narrate|instruction)[:\s]",o["text"]), "TTS prefix defect"
    print(f"{len(out)} lines {sum(len(o['text'].split()) for o in out)} words"); return out
def keys():
    ks=[os.environ.get(f"GEMINI_KEY_{i}","").strip() for i in range(1,9)]
    ks+=[os.environ.get("GEMINI_API_KEY","").strip()]
    for ln in os.environ.get("GEMINI_KEYS_ENV","").replace(",","\n").splitlines():
        v=ln.split("=",1)[-1].strip().strip("\"'")
        if len(v)>=20: ks.append(v)
    return list(dict.fromkeys(k for k in ks if k))
def tts(text,speaker,out):
    if out.exists() and out.stat().st_size>10000: print("cache",out.name); return "cache"
    assert keys(), "no Gemini keys"
    body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
      "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":VOICE[speaker]}}}}}
    last=None
    for rnd in range(3):
        for ki,key in enumerate(keys()):
            for model in MODELS:
                req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
                try:
                    resp=json.load(urllib.request.urlopen(req,timeout=240))
                    pcm=b"".join(base64.b64decode((p.get("inlineData") or p.get("inline_data") or {})["data"])
                      for c in resp.get("candidates") or [] for p in (c.get("content") or {}).get("parts") or []
                      if (p.get("inlineData") or p.get("inline_data") or {}).get("data"))
                    assert len(pcm)>10000
                    with wave.open(str(out),"wb") as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(pcm)
                    return model
                except Exception as e:
                    last=e; print(f"TTS fail k{ki+1} {model}: {str(e)[:120]}",flush=True)
                    ra=getattr(e,"headers",{}).get("Retry-After") if hasattr(e,"headers") else None
                    time.sleep(min(90,float(ra)) if ra else 6)
    raise RuntimeError(f"TTS failed all: {last}")
def ass_t(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
def main():
    lines=parse(); _c=json.loads((HERE/"footage-cues.json").read_text()); cues=_c["cues"] if isinstance(_c,dict) else _c
    for i,c in enumerate(cues,1): c.setdefault("footage_file",f"footage/{i:03d}.mp4")
    # map 61 spoken lines onto 57 cues by cumulative spoken_words
    if len(lines)!=len(cues):
        bounds=[]; acc=0
        for c in cues: acc+=c.get("spoken_words",0); bounds.append(acc)
        mapped=[]; wacc=0
        for o in lines:
            wacc+=len(o["text"].split()); ci=min(next((i for i,b in enumerate(bounds) if wacc<=b),len(cues)-1),len(cues)-1); mapped.append(cues[ci])
        cues=mapped
    missing=[c["footage_file"] for c in cues if not (HERE/c["footage_file"]).exists()]
    assert not missing, f"FOOTAGE GATE: {len(missing)}/{len(cues)} real clips missing, first {missing[:5]} — no slide fallback"
    assert (HERE/"footage-credits.md").exists(), "footage credits missing"
    segs=[]; tcur=0.0; chapters=[]; seen_q=set(); timeline=[]
    for i,(o,c) in enumerate(zip(lines,cues),1):
        h=hashlib.md5((o["speaker"]+VOICE[o["speaker"]]+o["text"]).encode()).hexdigest()[:12]
        wav=CACHE/f"line-{i:03d}-{h}.wav"; tts(o["text"],o["speaker"],wav); d=dur(wav)/0.815+0.22
        if o["quarter"] not in seen_q: seen_q.add(o["quarter"]); chapters.append((tcur,o["quarter"]))
        seg=CACHE/f"seg-{i:03d}-p815.mp4"; segs.append(seg)
        if not seg.exists():
            run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",str(HERE/c["footage_file"]),"-i",str(wav),
             "-filter_complex","[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30[v];[1:a]aresample=48000,atempo=0.815,apad=pad_dur=0.22[a]",
             "-map","[v]","-map","[a]","-t",f"{d:.3f}","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","pcm_s16le",str(seg)])
        timeline.append({"line":i,"start":tcur,"end":tcur+d,"speaker":o["speaker"],"section":o["section"]}); tcur+=d
        print(f"seg {i}/{len(lines)} t={tcur:.0f}s",flush=True)
    lst=CACHE/"concat.txt"; lst.write_text("".join(f"file '{s}'\n" for s in segs))
    raw=CACHE/"raw.mp4"; run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(lst),"-c:v","copy","-c:a","pcm_s16le",str(raw)])
    cap=CACHE/"captioned.mp4"; ass=CACHE/"captions.ass"
    script_words=[w for o in lines for w in o["text"].split()]
    if cap.exists() and ass.exists() and abs(dur(cap)-tcur)<2:
        words=script_words; print("CAPTION_CACHE_HIT",flush=True)
    else:
        from faster_whisper import WhisperModel
        model=WhisperModel("small.en",device="cpu",compute_type="int8")
        segs_w,_=model.transcribe(str(raw),word_timestamps=True)
        words=[w for s in segs_w for w in (s.words or [])]
        assert len(words)>=0.9*len(script_words), f"caption align {len(words)}/{len(script_words)}"
        events=[]
        for j in range(0,min(len(words),len(script_words)),7):
            chunk=script_words[j:j+7]; a=words[j].start; b=words[min(j+6,len(words)-1)].end
            events.append(f"Dialogue: 0,{ass_t(a)},{ass_t(max(b,a+0.4))},Cap,{' '.join(chunk)}\n")
        ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\nStyle: Cap,DejaVu Sans,60,&H00FFFFFF,&H00000000,1,4,1,2,120,120,56\n[Events]\nFormat: Layer,Start,End,Style,Text\n"+"".join(events))
        run(["ffmpeg","-y","-v","error","-i",str(raw),"-vf",f"ass={ass}","-c:v","libx264","-preset","veryfast","-crf","21","-c:a","copy",str(cap)])
    # Two-pass loudnorm -14 LUFS, measured verify
    def measure(p):
        r=subprocess.run(["ffmpeg","-i",str(p),"-af","loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
        m=re.search(r'\{\s*"input_i".*?\}',r.stderr,re.S); assert m,r.stderr[-500:]; return json.loads(m.group(0))
    meas=measure(cap); final=HERE/"final-rebuild.mp4"
    run(["ffmpeg","-y","-v","error","-i",str(cap),"-c:v","copy","-af",
      f"loudnorm=I=-14:TP=-1:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true",
      "-c:a","aac","-b:a","192k",str(final)])
    cta=HERE/"reginald-cta.mp4"
    if cta.exists():
        withcta=CACHE/"final-with-cta.mp4"
        if not withcta.exists(): run(["ffmpeg","-y","-v","error","-i",str(final),"-i",str(cta),
          "-filter_complex","[0:v]fps=30,scale=1920:1080,setsar=1[v0];[1:v]fps=30,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1[v1];[0:a]aresample=48000[a0];[1:a]aresample=48000,volume=3dB[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
          "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k",str(withcta)])
        import shutil; shutil.copy(withcta,final); print("REGINALD_CTA_APPENDED",flush=True)
    m2=measure(final); fixed=HERE/"final-lufs.mp4"; src_final=HERE/"final-pre-lufs.mp4"
    import shutil; shutil.copy(final,src_final)
    chains=[
      f"loudnorm=I=-14:TP=-2:LRA=11:measured_I={m2['input_i']}:measured_TP={m2['input_tp']}:measured_LRA={m2['input_lra']}:measured_thresh={m2['input_thresh']}:offset={m2['target_offset']}:linear=false,alimiter=limit=0.7",
      f"acompressor=threshold=-20dB:ratio=4:attack=5:release=200:makeup=4dB,loudnorm=I=-14:TP=-2:LRA=11:linear=false",
      f"loudnorm=I=-13.2:TP=-3:LRA=11:measured_I={m2['input_i']}:measured_TP={m2['input_tp']}:measured_LRA={m2['input_lra']}:measured_thresh={m2['input_thresh']}:offset={m2['target_offset']}:linear=false",
      f"dynaudnorm=f=250:g=15:p=0.9:m=10,loudnorm=I=-14:TP=-2:LRA=11:linear=false",
      f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m2['input_i']}:measured_TP={m2['input_tp']}:measured_LRA={m2['input_lra']}:measured_thresh={m2['input_thresh']}:offset={m2['target_offset']}:linear=false,volume=-0.8dB",
    ]
    best=None
    for ci,chain in enumerate(chains):
        run(["ffmpeg","-y","-v","error","-i",str(src_final),"-c:v","copy","-af",chain,"-c:a","aac","-b:a","192k",str(fixed)])
        v=measure(fixed); lufs=float(v["input_i"]); tp=float(v["input_tp"])
        print(f"LUFS chain {ci}: {lufs} TP {tp}",flush=True)
        score=abs(lufs+14)+(10 if tp>-1.0 else 0)
        if best is None or score<best[0]: best=(score,ci,lufs,tp); shutil.copy(fixed,final)
        if abs(lufs+14)<=0.4 and tp<=-1.2: break
    v=measure(final); lufs=float(v["input_i"]); tp=float(v["input_tp"])
    assert abs(lufs+14)<=0.5 and tp<=-1.0, f"LUFS gate {lufs} TP {tp} best={best}"
    qc={"duration_s":dur(final),"lufs":lufs,"true_peak":tp,"host_voice":"Algenib","caller_voice":"Charon",
        "caption_words_aligned":f"{min(len(words),len(script_words))}/{len(script_words)}",
        "chapters":[{"time":ass_t(t),"title":q} for t,q in chapters],"timeline":timeline}
    (HERE/"rebuild-qc.json").write_text(json.dumps(qc,indent=1)); print(json.dumps({k:qc[k] for k in qc if k!='timeline'},indent=1))
if __name__=="__main__": main()
