import base64,hashlib,json,os,re,shutil,subprocess,sys,urllib.request,urllib.error,wave,array,math
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MODELS=["gemini-3.8-flash-lite-tts","gemini-3.8-flash-tts","gemini-3.1-flash-tts-preview","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts"]
VOICES=["Gacrux"]  # named Scripture voice, owner order; NO generic substitute
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: print("FAIL"," ".join(cmd),r.stderr[-2500:],flush=True); sys.exit(1)
    return r
def esc(t): return t.replace("\\","\\\\").replace(":","\\:").replace("'","’").replace("%","\\%").replace(",","\\,")
def pool():
    ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS=pool(); assert KEYS,"no Gemini keys"; print("key pool",len(KEYS),flush=True)
slot=[0]
def tts(text,voice,out_wav):
    # raw narration text only: instructions can never be read aloud
    for model in MODELS:
        for attempt in range(len(KEYS)):
            s=(slot[0]+attempt)%len(KEYS)
            body={"contents":[{"parts":[{"text":text}]}],"generationConfig":{"responseModalities":["AUDIO"],
                  "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":voice}}}}}
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEYS[s]})
            try:
                r=json.load(urllib.request.urlopen(req,timeout=180))
                raw=base64.b64decode(r['candidates'][0]['content']['parts'][0]['inlineData']['data'])
                open(out_wav+".pcm","wb").write(raw)
                run(["ffmpeg","-nostdin","-v","error","-y","-f","s16le","-ar","24000","-ac","1","-i",out_wav+".pcm",
                     "-ar","48000","-ac","1",out_wav])
                slot[0]=(s+1)%len(KEYS)
                print("TTS OK",voice,model,"slot",s,"chars",len(text),flush=True)
                return model
            except Exception as e:
                code=getattr(e,"code",type(e).__name__)
                print("TTS rotate",voice,model,"slot",s,code,flush=True); continue
    raise SystemExit(f"TTS exhausted {voice}: {text[:60]}")
def wav_dur(p):
    w=wave.open(p); d=w.getnframes()/w.getframerate(); w.close(); return d
def trim(p,out):
    # trim head/tail silence to 0.04s pad via threshold scan
    w=wave.open(p); sr=w.getframerate(); n=w.getnframes(); raw=w.readframes(n); w.close()
    a=array.array("h"); a.frombytes(raw); win=sr//100; thr=700; first=last=None
    for i in range(0,len(a)-win,win):
        seg=a[i:i+win]; rms=math.sqrt(sum(x*x for x in seg)/len(seg))
        if rms>thr:
            if first is None: first=i
            last=i+win
    if first is None: shutil.copy(p,out); return wav_dur(out)
    c0=max(0,first/sr-0.04); c1=min(n/sr,last/sr+0.04)
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{c0:.3f}","-i",p,"-t",f"{c1-c0:.3f}","-c:a","pcm_s16le",out])
    return wav_dur(out)
os.makedirs("out",exist_ok=True); os.makedirs("work/tts",exist_ok=True)
sb=json.load(open("wis-v3/wis-plagues/storyboard.json")); scenes=sb["scenes"]
assert len(scenes)==52
old=json.load(open("wis-v4/out-v4/wis-plagues-asr-words-v4.json"))
old_starts,old_durs=old["new_starts"],old["new_durs"]
ledger4=json.load(open("wis-v4/out-v4/wis-plagues-footage-ledger-v4.json"))
footage_scenes={c["scene"] for c in ledger4["cues"]}
# --- audition: same 3-sentence passage, all 3 voices ---
aud_text=" ".join(scenes[i]["narration"] for i in (0,6,41))
aud={}
for v in VOICES:
    raw=f"work/tts/aud-{v}.wav"; model=tts(aud_text,v,raw)
    d=trim(raw,f"work/tts/aud-{v}-trim.wav")
    aud[v]={"model":model,"dur_s":round(d,2),"wpm":round(len(aud_text.split())/d*60)}
    shutil.copy(f"work/tts/aud-{v}-trim.wav",f"out/audition-{v}.wav")
print("AUDITION pre-ASR",aud,flush=True)
# ASR audition + full later with one model load
from faster_whisper import WhisperModel
model_asr=WhisperModel("small.en",device="cpu",compute_type="int8")
def norm(x): return re.sub(r"[^a-z0-9']","",x.lower())
def asr_words(path):
    segs,info=model_asr.transcribe(path,word_timestamps=True,vad_filter=False,beam_size=5)
    return [(wd.start,wd.end,wd.word.strip()) for seg in segs for wd in (seg.words or [])]
def wer(ref,hyp):
    r=[norm(x) for x in ref.split() if norm(x)]; h=[norm(x) for x in hyp if norm(x)]
    dp=list(range(len(h)+1))
    for i,x in enumerate(r,1):
        prev,dp[0]=dp[0],i
        for j,y in enumerate(h,1):
            cur=dp[j]; dp[j]=min(dp[j]+1,dp[j-1]+1,prev+(x!=y)); prev=cur
    return dp[-1]/max(1,len(r))
for v in VOICES:
    words=[w[2] for w in asr_words(f"out/audition-{v}.wav")]
    aud[v]["wer"]=round(wer(aud_text,words),3); aud[v]["asr"]=" ".join(words)
print("AUDITION",json.dumps(aud),flush=True)
# Cicely Berry seat rule: Algenib is locked narrator; keep unless clearly worse WER/pace.
# Pace natural band 135-175 wpm; penalize outside.
def score(v):
    a=aud[v]; pace_pen=0 if 135<=a["wpm"]<=175 else min(abs(a["wpm"]-155)/100,0.3)
    return a["wer"]+pace_pen
ranked=sorted(VOICES,key=score)
voice="Gacrux"  # forced named voice; audition is evidence only
print("VOICE CHOSEN",voice,"scores",{v:round(score(v),3) for v in VOICES},flush=True)
# --- per-scene sentence TTS, breathing gaps 0.35-0.60 ---
ANCHORS={0,3,9,21,30,41,47,51}
pieces=[]; new_durs=[]; scene_log=[]
for i,s in enumerate(scenes):
    raw=f"work/tts/s{i:02d}-raw.wav"; tr=f"work/tts/s{i:02d}.wav"
    m=tts(s["narration"],voice,raw); d=trim(raw,tr)
    wpm=len(s["narration"].split())/d*60
    if wpm>185 or wpm<105:  # gentle pace correction, clamp
        f=max(0.92,min(1.08,155/wpm)); corr=f"work/tts/s{i:02d}-corr.wav"
        run(["ffmpeg","-nostdin","-v","error","-y","-i",tr,"-af",f"atempo={f:.3f}","-c:a","pcm_s16le",corr])
        shutil.move(corr,tr); d=wav_dur(tr); wpm=len(s["narration"].split())/d*60
        print("pace corr",i,round(f,3),flush=True)
    gap=(0.60 if i in (2,40,46,50) else 0.50 if i in ANCHORS or s["narration"].endswith("?") else 0.42)+((i*37)%5-2)*0.03
    if i==len(scenes)-1: gap=0.70
    piece=f"work/tts/p{i:02d}.wav"
    run(["ffmpeg","-nostdin","-v","error","-y","-i",tr,"-af",f"apad=pad_dur={gap:.2f}","-t",f"{d+gap:.3f}","-c:a","pcm_s16le",piece])
    pieces.append(piece); new_durs.append(d+gap)
    scene_log.append({"scene":i,"model":m,"speech_s":round(d,2),"gap_s":gap,"wpm":round(wpm)})
    print("scene",i,"speech",round(d,2),"gap",gap,"wpm",round(wpm),flush=True)
open("work/alist.txt","w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in pieces))
run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i","work/alist.txt","-c:a","pcm_s16le","work/audio-v6.wav"])
new_starts=[]; t=0.0
for d in new_durs: new_starts.append(t); t+=d
total=t; print("TOTAL",round(total,2),"was v4",round(sum(old_durs),2),flush=True)
# --- ASR word timing, alignment, leakage/WER gate ---
asr=asr_words("work/audio-v6.wav"); print("ASR words",len(asr),flush=True)
script=[(i,wd) for i,s in enumerate(scenes) for wd in s["narration"].split()]
full_wer=wer(" ".join(s["narration"] for s in scenes),[w[2] for w in asr])
leak=[w for w in ("storyteller","read aloud","warm voice","narration voice","instructions") if w in " ".join(x[2].lower() for x in asr)]
print("FULL WER",round(full_wer,4),"leak",leak,flush=True)
assert full_wer<0.10 and not leak,"ASR gate fail"
times=[None]*len(script); j=0
for k,(i,wd) in enumerate(script):
    best=None
    for jj in range(j,min(len(asr),j+6)):
        if norm(asr[jj][2])==norm(wd): best=jj; break
    if best is None: best=min(j,len(asr)-1)
    times[k]=(asr[best][0],asr[best][1]); j=min(best+1,len(asr)-1)
scene_words=[[] for _ in scenes]
for k,(i,wd) in enumerate(script):
    st,en=times[k]
    st=max(new_starts[i]+0.02,min(st,new_starts[i]+new_durs[i]-0.20))
    en=max(st+0.08,min(en,new_starts[i]+new_durs[i]-0.05))
    scene_words[i].append((wd,st-new_starts[i],en-new_starts[i]))
for i in range(len(scenes)):
    ws=scene_words[i]
    for k in range(1,len(ws)):
        if ws[k][1]<ws[k-1][1]+0.05: ws[k]=(ws[k][0],ws[k-1][1]+0.05,max(ws[k][2],ws[k-1][1]+0.12))
def srt_ts(x):
    h=int(x//3600); m=int(x%3600//60); sec=x%60
    return f"{h:02d}:{m:02d}:{sec:06.3f}".replace(".",",")
with open("out/wis-plagues-captions-v6.srt","w") as f:
    for i,s in enumerate(scenes):
        ws=scene_words[i]
        f.write(f"{i+1}\n{srt_ts(new_starts[i]+ws[0][1])} --> {srt_ts(new_starts[i]+ws[-1][2]+0.25)}\n{s['narration']}\n\n")
# --- visuals: v4 segments retimed, bottom bar redrawn, new captions ---
for i,s in enumerate(scenes):
    dur=new_durs[i]; frames=round(dur*24)
    base=f"work/b{i:02d}.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{old_starts[i]:.3f}","-t",f"{old_durs[i]:.3f}","-i","v4final.mp4",
         "-an","-vf",f"setpts={dur/old_durs[i]:.4f}*PTS,fps=24,scale=1920:1080,setsar=1",
         "-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
         "-video_track_timescale","24000",base])
    draws=["drawbox=x=0:y=996:w=iw:h=84:color=0x14264a@1:t=fill"]
    if i not in footage_scenes:
        draws.append(f"drawtext=fontfile={FONT}:text='Footage\: BibleProject + Minno (fair use)':fontsize=24:fontcolor=white:borderw=2:bordercolor=black:x=48:y=958")
    ws=scene_words[i]; words=[w[0] for w in ws]; full=s["narration"]; sz=60
    while sz>30 and len(full)*0.56*sz>1920-140: sz-=2
    for k in range(len(words)):
        a=ws[k][1]; b=ws[k+1][1] if k+1<len(words) else dur+1
        text=" ".join(words[:k+1])
        draws.append(f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize={sz}:fontcolor=white:"
                     f"x=(w-text_w)/2:y=1038-text_h/2:enable='between(t\\,{a:.3f}\\,{b:.3f})'")
    cap=f"work/c{i:02d}.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y","-i",base,"-an","-vf","fps=24,setpts=N/(24*TB),"+",".join(draws),
         "-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
         "-video_track_timescale","24000",cap])
    seg=f"work/s{i:02d}.mp4"
    shutil.copy(cap,seg)  # exact-duration segments; freeze head was xfade-only, drifts sync under concat
    print("visual",i,round(dur,2),"cap_sz",sz,flush=True)
# concat demuxer copy (xfade chain collapsed video to 6s in run 51297419579; Babylon-proven route)
open("work/all.txt","w").write("".join(f"file '{os.path.abspath(f'work/s{i:02d}.mp4')}'\n" for i in range(len(scenes))))
run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i","work/all.txt","-c","copy","work/video.mp4"])
# freeze heads add 0.22s x51; trim video to audio total in final mux via -t
# two-pass loudnorm -14 LUFS TP<=-1
run(["ffmpeg","-nostdin","-v","error","-y","-i","work/audio-v6.wav","-af",
     "acompressor=threshold=-18dB:ratio=3:attack=5:release=200:makeup=2,alimiter=limit=0.70:attack=5:release=50",
     "-c:a","pcm_s16le","work/audio-proc.wav"])
r=run(["ffmpeg","-nostdin","-i","work/audio-proc.wav","-af","loudnorm=I=-14:TP=-2.0:LRA=11:print_format=json","-f","null","-"])
meas=json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1]); print("loudnorm meas",meas,flush=True)
af=(f"loudnorm=I=-14:TP=-2.0:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
    f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true,aresample=48000")
run(["ffmpeg","-nostdin","-v","error","-y","-i","work/video.mp4","-i","work/audio-proc.wav",
     "-map","0:v","-map","1:a","-c:v","copy","-af",af,"-c:a","aac","-b:a","160k",
     "-t",f"{total:.3f}","-movflags","+faststart","out/wis-plagues-final-v6.mp4"])
anchors=[(0,"The Nile Turned to Blood"),(3,"Israel Under Slavery"),(9,"Plagues 1-3: Blood, Frogs, Gnats"),
         (21,"Plagues 4-6: Flies, Livestock, Boils"),(30,"Plagues 7-9: Hail, Locusts, Darkness"),
         (41,"The Tenth Strike and the Passover Lamb"),(47,"Every False God Exposed"),(51,"Next: Babylon's Final Night")]
with open("out/wis-plagues-chapters-v6.txt","w") as f:
    for idx,title in anchors:
        x=new_starts[idx]; f.write(f"{int(x//60):02d}:{int(x%60):02d} {title}\n")
json.dump({"voice":voice,"audition":aud,"scores":{v:round(score(v),3) for v in VOICES},
           "full_wer":round(full_wer,4),"leak":leak,"runtime_s":round(total,2),
           "scenes":scene_log,"new_starts":new_starts,"new_durs":new_durs,
           "asr_words":asr,"scene_words":scene_words},open("out/wis-plagues-revoice-v6.json","w"),indent=1)
print("DONE v6 voice",voice,"runtime",round(total,2),"wer",round(full_wer,4),flush=True)

# --- loudness trim loop: land -14.0 +-0.35 LUFS, TP<=-1 ---
for _try in range(3):
    r=run(["ffmpeg","-nostdin","-i","out/wis-plagues-final-v6.mp4","-af","loudnorm=print_format=json","-f","null","-"])
    m=json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
    print("LUFS check",m["input_i"],"TP",m["input_tp"],flush=True)
    delta=-14.0-float(m["input_i"])
    if abs(delta)<=0.35: break
    run(["ffmpeg","-nostdin","-v","error","-y","-i","out/wis-plagues-final-v6.mp4","-map","0:v","-map","0:a",
         "-c:v","copy","-af",f"volume={delta:.2f}dB,alimiter=limit=0.79:attack=5:release=50","-c:a","aac","-b:a","160k",
         "-movflags","+faststart","out/final-trim.mp4"])
    shutil.move("out/final-trim.mp4","out/wis-plagues-final-v6.mp4")
# --- verify gate: fail loud, never ship broken ---
import hashlib
def probe(f):
    r=run(["ffprobe","-v","error","-show_entries","stream=codec_type,duration,nb_frames","-show_entries","format=duration,size","-of","json",f])
    return json.loads(r.stdout)
p=probe("out/wis-plagues-final-v6.mp4")
vd=[s for s in p["streams"] if s["codec_type"]=="video"][0]
r=run(["ffmpeg","-nostdin","-i","out/wis-plagues-final-v6.mp4","-af","loudnorm=print_format=json","-f","null","-"])
fin=json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}")+1])
print("VERIFY video_dur",vd["duration"],"frames",vd["nb_frames"],"LUFS",fin["input_i"],"TP",fin["input_tp"],flush=True)
assert abs(float(vd["duration"])-total)<1.0, "video duration mismatch"
assert int(vd["nb_frames"])>total*20, "video frame count collapsed"
assert -14.5<=float(fin["input_i"])<=-13.5 and float(fin["input_tp"])<=-1.0, "loudness out of spec"
print("VERIFY PASS sha256",hashlib.sha256(open("out/wis-plagues-final-v6.mp4","rb").read()).hexdigest(),flush=True)
