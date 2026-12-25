#!/usr/bin/env python3
"""Walter Murch seat: segment-cut source video to hole-cut audio, loudnorm -14,
burn word-timed captions (1-line bottom 60; Shorts middle-top 110), evidence.
Fail-closed: any missing piece recorded, never faked."""
import json, os, re, subprocess, sys, hashlib, glob

VID = sys.argv[1]
items = {i["video_id"]: i for i in json.load(open("items.json"))}
it = items[VID]
os.makedirs("out", exist_ok=True)
ev = {"video_id": VID, "channel": it["channel"], "title": it["title"], "route": it["route"]}

def run(c, **k):
    return subprocess.run(c, capture_output=True, text=True, **k)

def probe(p):
    r = run(["ffprobe","-v","error","-show_entries","format=duration,size","-show_entries",
             "stream=codec_type,width,height","-of","json",p])
    return json.loads(r.stdout) if r.returncode == 0 else {}

# 1) download source video+audio, info, auto captions, thumbnail (paced by matrix max-parallel)
import os as _os
if _os.path.exists(f"src/{VID}.mp4"):
    class R: returncode=0; stderr=""
    r=R()
else:
    r = run(["yt-dlp","--extractor-args","youtube:player_client=tv_embedded","--no-playlist","--no-warnings",
         "-f","bv*[height<=720]+ba/b[height<=720]/b","--merge-output-format","mp4",
         "--write-info-json","--write-auto-subs","--sub-langs","en.*","--sub-format","json3",
         "--write-thumbnail","--convert-thumbnails","jpg",
         "-o",f"src/{VID}.%(ext)s","--",f"https://www.youtube.com/watch?v={VID}"], timeout=900)
ev["download_rc"] = r.returncode
ev["download_err"] = (r.stderr or "")[-500:]
src = f"src/{VID}.mp4"
if not os.path.exists(src):
    cands = [f for f in glob.glob(f"src/{VID}.*") if f.rsplit(".",1)[-1] in ("mp4","webm","mkv")]
    src = cands[0] if cands else src
if not os.path.exists(src):
    ev["built"] = False; ev["blocker"] = "source download failed"
    json.dump(ev, open(f"out/{VID}-evidence.json","w"), indent=1); print(json.dumps(ev)); sys.exit(0)
info = {}
ip = f"src/{VID}.info.json"
if os.path.exists(ip): info = json.load(open(ip))
ev["live_title"] = info.get("title"); ev["live_channel"] = info.get("channel")
ev["live_channel_id"] = info.get("channel_id"); ev["views"] = info.get("view_count")
ev["upload_date"] = info.get("upload_date")
desc = info.get("description") or ""
ev["desc_urls"] = re.findall(r"https?://[^\s)>\]]+", desc)
ev["tags"] = info.get("tags") or []
pr = probe(src); ev["src_probe"] = pr
dur = float(pr.get("format",{}).get("duration") or it["live_dur"])
vs = [s for s in pr.get("streams",[]) if s.get("codec_type")=="video"]
W = vs[0].get("width",1920) if vs else 1920; H = vs[0].get("height",1080) if vs else 1080
ev["src_w"], ev["src_h"], ev["src_dur"] = W, H, dur
is_short = H > W or dur <= 65 and "#shorts" in (it["title"] or "").lower()
ev["is_short"] = bool(is_short)

# 2) holes: ledger/fix list; derive only when rebuild route has none (K-FxNr2Jac8)
holes = [tuple(h) for h in it["holes"]]
if it["route"] == "REBUILD_HOLES" and not holes:
    r = run(["ffmpeg","-nostdin","-i",src,"-af","silencedetect=noise=-45dB:d=0.5","-f","null","-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    holes = [(a,b) for a,b in zip(starts,ends) if b-a > 0.55]
    ev["holes_derived_silencedetect"] = holes
if it["route"] != "EAR_CONFIRM":
    r = run(["ffmpeg","-nostdin","-i",src,"-af","silencedetect=noise=-45dB:d=0.75","-f","null","-"])
    st=[float(x) for x in re.findall(r"silence_start: ([\d.]+)",r.stderr)]
    en=[float(x) for x in re.findall(r"silence_end: ([\d.]+)",r.stderr)]
    extra=[(a,b) for a,b in zip(st,en) if b-a>0.8 and a>0.5 and b<dur-0.5]
    ev["extra_silences_cut"]=extra
    holes=sorted(holes+extra)
    # merge overlaps
    merged=[]
    for a,b in holes:
        if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(merged[-1][1],b))
        else: merged.append((a,b))
    holes=merged
ev["holes_n"] = len(holes)
# keep segments: cut (hole_start+0.35 .. hole_end) -> 0.35s breathing remains
segs, prev, cut = [], 0.0, 0.0
for a,b in sorted(holes):
    ke = a + 0.35
    if ke > prev: segs.append((prev, ke))
    cut += max(0.0,(b-a)-0.35); prev = max(prev,b)
if prev < dur: segs.append((prev, dur))
ev["segs_n"], ev["cut_s"] = len(segs), round(cut,2)
def retime(t):
    """map source time -> cut time; None if inside a removed span"""
    off = 0.0
    for a,b in sorted(holes):
        if a+0.35 <= t < b: return None
        if t >= b: off += (b-a)-0.35
    return t - off

# 3) captions from json3 word timings -> ASS populate-as-spoken, 1 line
words = []
def _wc(p):
    try:
        d=json.load(open(p)); return sum(1 for e in d.get("events",[]) for s in (e.get("segs") or []) if (s.get("utf8") or "").strip())
    except Exception: return 0
for jp in sorted(glob.glob(f"src/{VID}*.json3"), key=_wc, reverse=True):
    try: d = json.load(open(jp))
    except Exception: continue
    for e in d.get("events",[]):
        t0 = e.get("tStartMs",0)/1000.0
        for s in e.get("segs",[]) or []:
            w = (s.get("utf8") or "").strip()
            if w and w != "\n":
                words.append((t0 + s.get("tOffsetMs",0)/1000.0, w))
    if words: break
ev["caption_words_src"] = len(words)
# group into 1-line chunks <=40 chars, event per word cumulative
chunks, cur = [], []
for t,w in words:
    if cur and len(" ".join(x[1] for x in cur+[ (t,w)])) > 40:
        chunks.append(cur); cur = []
    cur.append((t,w))
if cur: chunks.append(cur)
def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h}:{m:02d}:{s:05.2f}"
fs = 110 if is_short else 60
# scale font to actual height (60 @1080p reference; Shorts 110 @1920)
fs_px = int(round(fs * (H/1920 if is_short else H/1080))) or fs
align = 8 if is_short else 2
margin_v = int(H*0.18) if is_short else int(H*0.04)
ass = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,Alignment,MarginL,MarginR,MarginV,Outline,Shadow
Style: Cap,DejaVu Sans,{fs_px},&H00FFFFFF,&H00000000,&H64000000,1,{align},40,40,{margin_v},3,1
[Events]
Format: Layer,Start,End,Style,Text"""]
nev = 0
for ci,ch in enumerate(chunks):
    nxt = chunks[ci+1][0][0] if ci+1 < len(chunks) else ch[-1][0]+2.0
    for wi,(t,w) in enumerate(ch):
        rt = retime(t)
        if rt is None: continue
        end_src = ch[wi+1][0] if wi+1 < len(ch) else min(nxt, t+2.5)
        re_ = retime(end_src)
        if re_ is None or re_ <= rt: re_ = rt + 0.3
        text = " ".join(x[1] for x in ch[:wi+1]).replace("{","").replace("}","")
        ass.append(f"Dialogue: 0,{ts(rt)},{ts(re_)},Cap,{text}")
        nev += 1
ev["caption_events"] = nev
ev["caption_font_px"] = fs_px
open(f"out/{VID}.ass","w").write("\n".join(ass))
transcript = " ".join(w for _,w in words)
open(f"out/{VID}-transcript.txt","w").write(transcript)
ev["transcript_words"] = len(transcript.split())

# 4) render: segment-cut video+audio identically, caption burn, loudnorm 2-pass on cut audio
# pass A: cut audio only -> loudnorm measure
if len(segs) > 1:
    fc_a = ";".join(f"[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{i}]" for i,(a,b) in enumerate(segs))
    fc_a += ";" + "".join(f"[a{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[outa]"
    r = run(["ffmpeg","-nostdin","-y","-i",src,"-filter_complex",fc_a,"-map","[outa]","-ar","48000","-c:a","aac","-b:a","192k",f"out/{VID}-cut.m4a"])
else:
    r = run(["ffmpeg","-nostdin","-y","-i",src,"-vn","-ar","48000","-c:a","aac","-b:a","192k",f"out/{VID}-cut.m4a"])
ev["cut_audio_rc"] = r.returncode
cut_a = f"out/{VID}-cut.m4a"
r = run(["ffmpeg","-nostdin","-i",cut_a,"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
m = re.search(r'\{\s*"input_i".*?\}', r.stderr, re.S)
ln = None
if m:
    j = json.loads(m.group(0))
    ln = (f"loudnorm=I=-14:TP=-3.0:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
ev["loudnorm_measured"] = bool(ln)
r = run(["ffmpeg","-nostdin","-y","-i",cut_a,"-af",(ln+",alimiter=limit=0.70:level=false") if ln else "loudnorm=I=-14:TP=-3,alimiter=limit=0.70:level=false",
         "-ar","48000","-c:a","aac","-b:a","192k",f"out/{VID}-fixed.m4a"])
ev["fixed_audio_rc"] = r.returncode
# verify fixed audio
r = run(["ffmpeg","-nostdin","-i",f"out/{VID}-fixed.m4a","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
m = re.search(r'\{\s*"input_i".*?\}', r.stderr, re.S)
if m:
    j = json.loads(m.group(0)); ev["final_lufs"] = float(j["input_i"]); ev["final_tp"] = float(j["input_tp"])
r = run(["ffmpeg","-nostdin","-i",f"out/{VID}-fixed.m4a","-af","silencedetect=noise=-45dB:d=0.7","-f","null","-"])
ev["final_holes_gt0.7s"] = len(re.findall(r"silence_start", r.stderr))
ev["fixed_audio_sha256"] = hashlib.sha256(open(f"out/{VID}-fixed.m4a","rb").read()).hexdigest()
# pass B: cut video + burn captions (if any) + fixed audio
vf_parts = []
if len(segs) > 1:
    fc_v = ";".join(f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]" for i,(a,b) in enumerate(segs))
    fc_v += ";" + "".join(f"[v{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[vc]"
    if nev: fc_v += f";[vc]ass=out/{VID}.ass[vout]"
    else: fc_v = fc_v.replace("[vc]","[vout]")
    cmd = ["ffmpeg","-nostdin","-y","-i",src,"-i",f"out/{VID}-fixed.m4a","-filter_complex",fc_v,
           "-map","[vout]","-map","1:a","-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p",
           "-r","30","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",f"out/{VID}-final.mp4"]
else:
    vf = f"ass=out/{VID}.ass" if nev else "null"
    cmd = ["ffmpeg","-nostdin","-y","-i",src,"-i",f"out/{VID}-fixed.m4a","-vf",vf,
           "-map","0:v","-map","1:a","-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p",
           "-r","30","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",f"out/{VID}-final.mp4"]
r = run(cmd, timeout=1800)
ev["render_rc"] = r.returncode; ev["render_err"] = (r.stderr or "")[-600:]
fin = f"out/{VID}-final.mp4"
ev["built"] = os.path.exists(fin) and os.path.getsize(fin) > 100000
if ev["built"]:
    pr = probe(fin); ev["final_dur"] = float(pr["format"]["duration"]); ev["final_size"] = int(pr["format"]["size"])
    ev["final_sha256"] = hashlib.sha256(open(fin,"rb").read()).hexdigest()
    # contact sheet 6 frames
    run(["ffmpeg","-nostdin","-y","-i",fin,"-vf",
         f"fps=6/{ev['final_dur']:.1f},scale=426:-1,tile=3x2","-frames:v","1",f"out/{VID}-frames.jpg"])
# thumbnail inherited live (judge checks GTA/custom + likeness; not claimed new)
for t in glob.glob(f"src/{VID}.jpg"):
    subprocess.run(["cp",t,f"out/{VID}-thumb-live.jpg"])
ev["thumb_live"] = os.path.exists(f"out/{VID}-thumb-live.jpg")
# packaging: first line sells channel + subscribe, original desc/links kept, chapters from transcript chunks
first = f"Subscribe to {it['channel']} — new videos every week. Watch to the end, then grab the links below."
chapters = []
if chunks and ev.get("final_dur"):
    n = 5
    for k in range(n):
        ch = chunks[min(len(chunks)-1, int(len(chunks)*k/n))]
        rt = retime(ch[0][0]) or 0
        label = " ".join(x[1] for x in ch)[:48].strip().title()
        chapters.append(f"{int(rt//60)}:{int(rt%60):02d} {label}")
pkg = {"video_id": VID, "channel": it["channel"], "channel_id": ev.get("live_channel_id"),
       "title": ev.get("live_title") or it["title"],
       "description": first + "\n\n" + desc + ("\n\nChapters:\n" + "\n".join(chapters) if chapters else ""),
       "tags": ev["tags"], "category_id": "27", "privacy": "private",
       "desc_urls": ev["desc_urls"], "chapters": chapters,
       "end_screen_spec": "Studio: 1 video element (best next) + subscribe element, last 20s",
       "auto_chapters": "OFF (own chapters in description)", "ai_disclosure": "Studio: set per content",
       "pinned_comment": "Studio: pin product/affiliate link comment after publish"}
json.dump(pkg, open(f"out/{VID}-packaging.json","w"), indent=1)
ev["packaging_urls_n"] = len(ev["desc_urls"]); ev["chapters_n"] = len(chapters)
json.dump(ev, open(f"out/{VID}-evidence.json","w"), indent=1)
print(json.dumps({k:ev.get(k) for k in ("video_id","built","final_dur","final_lufs","final_tp",
      "final_holes_gt0.7s","caption_events","packaging_urls_n","thumb_live","final_sha256")}))
