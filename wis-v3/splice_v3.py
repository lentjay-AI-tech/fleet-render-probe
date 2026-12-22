import json, os, subprocess, sys, shutil, urllib.request
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SHA = "439270e290b9e2c41a3d333a5a63699ecdeb3de0"
RAW = f"https://raw.githubusercontent.com/lentjay-AI-tech/whiteboard-forge/{SHA}/footage-job"
CREDITS = {"wis-plagues": "Footage: BibleProject (fair use)",
           "wis-babylon": "Footage: AnimatedWonder Kids (fair use)"}
LABELS = {"wis-plagues": "10 PLAGUES - EVERY GOD FELL",
          "wis-babylon": "BABYLON - THE WRITING ON THE WALL"}
def esc(t): return t.replace("\\","\\\\").replace(":","\\:").replace("'","’").replace("%","\\%").replace(",","\\,")
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: print("FAIL", cmd, r.stderr[-2000:]); sys.exit(1)

for name in ["wis-plagues", "wis-babylon"]:
    sb = json.load(open(f"{name}/storyboard.json")); scenes = sb["scenes"]
    ledger = json.load(open(f"{name}/footage-ledger.json"))
    cues = {c["scene"]: c for c in ledger["cues"]}
    starts = []; t = 0.0
    for s in scenes: starts.append(t); t += s["duration"]
    work = f"out/{name}"; os.makedirs(work, exist_ok=True)
    os.makedirs(f"{name}/clips", exist_ok=True)
    parts = []; out_ledger = []
    for i, s in enumerate(scenes):
        dur = s["duration"]; frames = round(dur*24); out = f"{work}/p{i:02d}.mp4"; parts.append(out)
        if i not in cues:
            run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{starts[i]:.3f}","-i",f"{name}/final-v2.mp4",
                 "-frames:v",str(frames),"-an","-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
                 "-video_track_timescale","24000",out])
            continue
        c = cues[i]; disp = c["footage_display_s"]; src_len = c["src_len"]
        clip = f"{name}/clips/cue{i:02d}.mp4"
        if not os.path.exists(clip):
            urllib.request.urlretrieve(f"{RAW}/{name}/clips/cue{i:02d}.mp4", clip)
        # caption word-populate matching v2: weights len+2, shown when frac*1.10 >= start_frac
        words = s["narration"].split(); weights = [len(w)+2 for w in words]; tot = sum(weights)
        bounds = []; acc = 0
        for w, wt in zip(words, weights):
            bounds.append(acc/tot/1.10); acc += wt
        # font size fit like v2: 58 down while text too wide (approx char width 0.58*sz)
        full = s["narration"]; sz = 58
        while sz > 30 and len(full)*0.56*sz > 1920-160: sz -= 2
        draws = [
            # v2-matching top navy branding bar
            "drawbox=x=0:y=0:w=iw:h=86:color=0x14264a@1:t=fill",
            f"drawtext=fontfile={FONT}:text='WRITTEN IN SCRIPTURE':fontsize=34:fontcolor=white:x=48:y=26",
            f"drawtext=fontfile={FONT}:text='{esc(LABELS[name])}':fontsize=32:fontcolor=0xffd678:x=w-text_w-48:y=27",
            # credit above caption, left
            f"drawtext=fontfile={FONT}:text='{esc(CREDITS[name])}':fontsize=28:fontcolor=white:borderw=2:bordercolor=black:x=48:y=h-128",
        ]
        for w in range(1, len(words)+1):
            a = dur*bounds[w-1]
            b = dur*bounds[w] if w < len(words) else dur+1
            if a >= disp: break
            b = min(b, disp)
            text = " ".join(words[:w]); tw = int(len(text)*0.56*sz)
            draws.append(f"drawbox=x=(iw-{tw})/2-26:y=ih-78:w={tw+52}:h=64:color=0x121218@0.92:t=fill:"
                         f"enable='between(t\\,{a:.3f}\\,{b:.3f})'")
            draws.append(f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize={sz}:fontcolor=white:"
                         f"x=(w-text_w)/2:y=h-46-text_h/2:enable='between(t\\,{a:.3f}\\,{b:.3f})'")
        vf = (f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,"
              f"setpts={disp/src_len:.4f}*PTS,fps=24," + ",".join(draws))
        foot_frames = min(frames, round(disp*24))
        foot = f"{work}/f{i:02d}.mp4"
        run(["ffmpeg","-nostdin","-v","error","-y","-i",clip,"-an","-vf",vf,
             "-frames:v",str(foot_frames),"-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
             "-video_track_timescale","24000",foot])
        if frames - foot_frames > 0:
            tail = f"{work}/t{i:02d}.mp4"
            run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{starts[i]+foot_frames/24:.3f}",
                 "-i",f"{name}/final-v2.mp4","-frames:v",str(frames-foot_frames),"-an",
                 "-c:v","libx264","-preset","veryfast","-crf","18","-r","24",
                 "-video_track_timescale","24000",tail])
            lst = f"{work}/l{i:02d}.txt"
            open(lst,"w").write(f"file '{os.path.abspath(foot)}'\nfile '{os.path.abspath(tail)}'\n")
            run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",lst,"-c","copy",out])
        else:
            shutil.copy(foot, out)
        out_ledger.append(dict(scene=i, narration=s["narration"], scene_start=round(starts[i],2),
                               scene_dur=dur, src_in=c["src_in"], src_len=src_len,
                               footage_display_s=round(foot_frames/24,2)))
        print(name, i, round(foot_frames/24,2), "/", dur, flush=True)
    lst = f"{work}/all.txt"; open(lst,"w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",lst,"-c","copy",f"{work}/video.mp4"])
    # mux v2 audio unchanged (-14 LUFS verified in v2), faststart
    run(["ffmpeg","-nostdin","-v","error","-y","-i",f"{work}/video.mp4","-i",f"{name}/final-v2.mp4",
         "-map","0:v","-map","1:a","-c","copy","-movflags","+faststart",f"out/{name}-final-v3.mp4"])
    json.dump(dict(video=name, base="final-v2.mp4", credit=CREDITS[name],
                   clips_landed=len(out_ledger), scenes_total=len(scenes),
                   footage_seconds=round(sum(x["footage_display_s"] for x in out_ledger),1),
                   cues=out_ledger), open(f"out/{name}-footage-ledger-v3.json","w"), indent=1)
    print("DONE", name, len(out_ledger), "/", len(scenes), flush=True)
