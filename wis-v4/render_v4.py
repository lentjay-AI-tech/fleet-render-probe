import json, os, re, subprocess, sys, shutil, wave, struct, math
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
# scene -> (source, src_in, src_len)  src_len<=6, natural speed, stretch cap 1.35
CUES=json.load(open("wis-v4/cues_v4.json"))
SOURCES={"bp":"BibleProject","minno":"Minno - Bible Stories for Kids"}
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: print("FAIL"," ".join(cmd),r.stderr[-2500:]); sys.exit(1)
    return r
def esc(t): return t.replace("\\","\\\\").replace(":","\\:").replace("'","’").replace("%","\\%").replace(",","\\,")
os.makedirs("out",exist_ok=True); os.makedirs("work",exist_ok=True)
sb=json.load(open("wis-v3/wis-plagues/storyboard.json")); scenes=sb["scenes"]
starts=[]; t=0.0
for s in scenes: starts.append(t); t+=s["duration"]
# --- tighten audio per scene ---
run(["ffmpeg","-nostdin","-v","error","-y","-i","wis-v3/wis-plagues/final-v2.mp4","-vn","-ac","1","-ar","48000","work/audio.wav"])
w=wave.open("work/audio.wav"); sr=w.getframerate(); n=w.getnframes()
raw=w.readframes(n); w.close()
import array; a=array.array("h"); a.frombytes(raw)
# global utterance detection: 52 speech segments separated by ~1s silence
win=sr//100; vals=[]
for j in range(0,len(a)-win,win):
    seg=a[j:j+win]; vals.append(math.sqrt(sum(x*x for x in seg)/len(seg)))
segs=[]; cur=None
for k,v in enumerate(vals):
    if v>700:
        if cur is None: cur=[k,k]
        else: cur[1]=k
    elif cur and k-cur[1]>35:
        segs.append(cur); cur=None
if cur: segs.append(cur)
assert len(segs)==len(scenes), f"utterances {len(segs)} != scenes {len(scenes)}"
new_durs=[]; pieces=[]
for i,s in enumerate(scenes):
    sp0,sp1=segs[i][0]/100,(segs[i][1]+1)/100
    cut0=max(0,sp0-0.10); cut1=sp1+(0.70 if i==len(scenes)-1 else 0.38)
    dur=cut1-cut0; new_durs.append(dur)
    p=f"work/a{i:02d}.wav"; pieces.append(p)
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{cut0:.3f}","-i","work/audio.wav",
         "-t",f"{dur:.3f}","-c:a","pcm_s16le",p])
    print("scene",i,"old",round(s["duration"],2),"new",round(dur,2),"speech",round(sp0,2),round(sp1,2),flush=True)
open("work/alist.txt","w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in pieces))
run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i","work/alist.txt","-c:a","pcm_s16le","work/audio-tight.wav"])
new_starts=[]; t=0.0
for d in new_durs: new_starts.append(t); t+=d
total=t; print("TOTAL",round(total,2),"was",round(sum(s["duration"] for s in scenes),2),flush=True)
# --- ASR word timing on tightened audio ---
from faster_whisper import WhisperModel
model=WhisperModel("small.en",device="cpu",compute_type="int8")
import numpy as np
_w=wave.open("work/audio-tight.wav"); _a=array.array("h"); _a.frombytes(_w.readframes(_w.getnframes()))
_audio=(np.array(_a,dtype=np.float32)/32768.0)[::3]
segs,info=model.transcribe(_audio,word_timestamps=True,vad_filter=False,beam_size=5)
asr=[]
for seg in segs:
    for wd in (seg.words or []): asr.append((wd.start,wd.end,wd.word.strip()))
print("ASR words",len(asr),flush=True)
def norm(x): return re.sub(r"[^a-z0-9']","",x.lower())
import difflib
scene_words=[]
for i,s in enumerate(scenes):
    lo,hi=new_starts[i]-0.15,new_starts[i]+new_durs[i]+0.15
    pool=[w for w in asr if lo<=w[0]<hi]
    words=s["narration"].split()
    sm=difflib.SequenceMatcher(a=[norm(w) for w in words],b=[norm(w[2]) for w in pool],autojunk=False)
    anchors={}
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag=="equal":
            for k in range(i2-i1): anchors[i1+k]=(pool[j1+k][0],pool[j1+k][1])
    # interpolate unmatched
    times=[None]*len(words)
    for k,v in anchors.items(): times[k]=v
    known=sorted(anchors)
    for k in range(len(words)):
        if times[k]: continue
        prev=[x for x in known if x<k]; nxt=[x for x in known if x>k]
        if prev and nxt:
            p0,n0=prev[-1],nxt[0]; f=(k-p0)/(n0-p0)
            st=anchors[p0][1]+f*(anchors[n0][0]-anchors[p0][1]); times[k]=(st,st+0.15)
        elif prev: times[k]=(anchors[prev[-1]][1]+0.05*(k-prev[-1]),anchors[prev[-1]][1]+0.2)
        elif nxt: times[k]=(max(new_starts[i],anchors[nxt[0]][0]-0.2*(nxt[0]-k)),anchors[nxt[0]][0])
        else:
            st=new_starts[i]+new_durs[i]*k/len(words); times[k]=(st,st+0.2)
    ws=[]
    for k,wd in enumerate(words):
        st,en=times[k]
        st=max(new_starts[i]+0.02,min(st,new_starts[i]+new_durs[i]-0.15))
        en=max(st+0.08,min(en,new_starts[i]+new_durs[i]-0.02))
        ws.append((wd,st-new_starts[i],en-new_starts[i]))
    for k in range(1,len(ws)):
        if ws[k][1]<ws[k-1][1]+0.05: ws[k]=(ws[k][0],ws[k-1][1]+0.05,max(ws[k][2],ws[k-1][1]+0.12))
    scene_words.append(ws)
    print("align",i,"script",len(words),"asr",len(pool),"matched",len(anchors),flush=True)
json.dump({"asr_words":asr,"scene_words":scene_words,"new_starts":new_starts,"new_durs":new_durs},
          open("out/wis-plagues-asr-words-v4.json","w"),indent=1)
def srt_ts(x):
    h=int(x//3600); m=int(x%3600//60); s=x%60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".",",")
with open("out/wis-plagues-captions-v4.srt","w") as f:
    for i,s in enumerate(scenes):
        ws=scene_words[i]
        f.write(f"{i+1}\n{srt_ts(new_starts[i]+ws[0][1])} --> {srt_ts(new_starts[i]+ws[-1][2]+0.25)}\n{s['narration']}\n\n")
# --- visuals per scene ---
ledger=[]
for i,s in enumerate(scenes):
    dur=new_durs[i]; frames=round(dur*24)
    # diagram base from v2, retimed to new dur (covers old caption with navy bar in overlay pass)
    diag=f"work/d{i:02d}.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{starts[i]:.3f}","-i","wis-v3/wis-plagues/final-v2.mp4",
         "-t",f"{s['duration']:.3f}","-an","-vf",f"setpts={dur/s['duration']:.4f}*PTS,fps=24,scale=1920:1080,setsar=1",
         "-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
         "-video_track_timescale","24000",diag])
    visual=diag; credit=None
    if str(i) in CUES:
        src,src_in,src_len=CUES[str(i)]; credit=SOURCES[src]
        disp=min(dur,src_len*1.35,6.0)
        foot=f"work/f{i:02d}.mp4"; fframes=min(frames,round(disp*24))
        grade=",eq=saturation=0.62:contrast=1.04,colorbalance=rs=0.06:gs=0.02:bs=-0.06,vignette=PI/5" if src=="minno" else ""
        run(["ffmpeg","-nostdin","-v","error","-y","-i",f"wis-v4/clips/cue{i:02d}.mp4",
             "-an","-vf",
             f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,setpts={disp/src_len:.4f}*PTS,fps=24{grade}",
             "-frames:v",str(fframes),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
             "-video_track_timescale","24000",foot])
        if frames-fframes>6:
            # xfade footage -> diagram tail (0.25s), tail offset so diagram motion continues
            tail=f"work/t{i:02d}.mp4"; tframes=frames-fframes+6
            run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{(fframes-6)/24:.3f}","-i",diag,
                 "-frames:v",str(tframes),"-an","-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
                 "-video_track_timescale","24000",tail])
            visual=f"work/v{i:02d}.mp4"
            run(["ffmpeg","-nostdin","-v","error","-y","-i",foot,"-i",tail,"-filter_complex",
                 f"[0:v][1:v]xfade=transition=fade:duration=0.25:offset={(fframes-6)/24:.3f},fps=24,format=yuv420p[v]",
                 "-map","[v]","-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
                 "-video_track_timescale","24000",visual])
        else:
            visual=foot
        ledger.append(dict(scene=i,narration=s["narration"],scene_start=round(new_starts[i],2),
                           scene_dur=round(dur,2),source=credit,src_in=src_in,src_len=src_len,
                           footage_display_s=round(fframes/24,2),stretch=round(disp/src_len,2)))
    # overlay pass: top bar (footage only; diagram already has it), bottom navy caption bar,
    # credit, ASR word-populate captions
    draws=["drawbox=x=0:y=996:w=iw:h=84:color=0x14264a@1:t=fill"]
    if credit:
        draws += ["drawbox=x=0:y=0:w=iw:h=86:color=0x14264a@1:t=fill",
                  f"drawtext=fontfile={FONT}:text='WRITTEN IN SCRIPTURE':fontsize=34:fontcolor=white:x=48:y=26",
                  f"drawtext=fontfile={FONT}:text='10 PLAGUES - EVERY GOD FELL':fontsize=32:fontcolor=0xffd678:x=w-text_w-48:y=27",
                  f"drawtext=fontfile={FONT}:text='{esc('Footage: '+credit+' (fair use)')}':fontsize=27:fontcolor=white:borderw=2:bordercolor=black:x=48:y=952"]
    ws=scene_words[i]; words=[w[0] for w in ws]
    full=s["narration"]; sz=54
    while sz>30 and len(full)*0.56*sz>1920-140: sz-=2
    for k in range(len(words)):
        a=ws[k][1]; b=ws[k+1][1] if k+1<len(words) else dur+1
        text=" ".join(words[:k+1])
        draws.append(f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize={sz}:fontcolor=white:"
                     f"x=(w-text_w)/2:y=1038-text_h/2:enable='between(t\\,{a:.3f}\\,{b:.3f})'")
    cap=f"work/c{i:02d}.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y","-i",visual,"-an","-vf",",".join(draws),
         "-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
         "-video_track_timescale","24000",cap])
    # segment with 0.22s freeze head (except scene 0) for xfade chain
    seg=f"work/s{i:02d}.mp4"
    if i==0:
        shutil.copy(cap,seg)
    else:
        run(["ffmpeg","-nostdin","-v","error","-y","-i",visual,"-i",cap,"-filter_complex",
             "[0:v]trim=end_frame=1,setpts=PTS-STARTPTS,loop=loop=5:size=1:start=0,fps=24,format=yuv420p[fr];"
             "[fr][1:v]concat=n=2:v=1:a=0[v]","-map","[v]",
             "-c:v","libx264","-preset","veryfast","-crf","18","-r","24","-video_track_timescale","24000",seg])
    print("visual",i,"footage" if credit else "diagram",round(dur,2),flush=True)
# --- xfade chain all scenes ---
inputs=[]; 
for i in range(len(scenes)): inputs+=["-i",f"work/s{i:02d}.mp4"]
fc=""; prev="[0:v]"
for i in range(1,len(scenes)):
    out=f"[x{i}]" if i<len(scenes)-1 else "[vout]"
    fc+=f"{prev}[{i}:v]xfade=transition=fade:duration=0.22:offset={new_starts[i]-0.22:.3f}{out};"
    prev=out
fc=fc.rstrip(";")
run(["ffmpeg","-nostdin","-v","error","-y",*inputs,"-filter_complex",fc,"-map","[vout]",
     "-c:v","libx264","-preset","medium","-crf","18","-r","24","work/video.mp4"])
# --- mux loudnorm audio ---
run(["ffmpeg","-nostdin","-v","error","-y","-i","work/video.mp4","-i","work/audio-tight.wav",
     "-map","0:v","-map","1:a","-c:v","copy",
     "-af","loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000","-c:a","aac","-b:a","160k",
     "-t",f"{total:.3f}","-movflags","+faststart","out/wis-plagues-final-v4.mp4"])
json.dump(dict(video="wis-plagues",version=4,clips_landed=len(ledger),scenes_total=len(scenes),
               footage_seconds=round(sum(x["footage_display_s"] for x in ledger),1),
               runtime_s=round(total,2),cues=ledger),open("out/wis-plagues-footage-ledger-v4.json","w"),indent=1)
# chapters from new starts: scene idx anchors
anchors=[(0,"The Nile Turned to Blood"),(3,"Israel Under Slavery"),(9,"Plagues 1-3: Blood, Frogs, Gnats"),
         (21,"Plagues 4-6: Flies, Livestock, Boils"),(30,"Plagues 7-9: Hail, Locusts, Darkness"),
         (41,"The Tenth Strike and the Passover Lamb"),(47,"Every False God Exposed"),(51,"Next: Babylon's Final Night")]
with open("out/wis-plagues-chapters-v4.txt","w") as f:
    for idx,title in anchors:
        x=new_starts[idx]; f.write(f"{int(x//60):02d}:{int(x%60):02d} {title}\n")
print("DONE v4",len(ledger),"/",len(scenes),round(total,1),flush=True)
