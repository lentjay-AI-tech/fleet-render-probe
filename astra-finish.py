#!/usr/bin/env python3
import json, os, subprocess, sys, re, hashlib
from datetime import datetime, timedelta, timezone

KEY = sys.argv[1]
CFG = {
 "truths1": dict(src="truths1.mp4", thumb="truths1.jpg", token_env="YT_TOKEN_U10MT_JSON", money=False,
   title="Astra Read the PIN? Truth vs the 75M-View Hype", thumb_score=92,
   first="Subscribe — Under 10 Minute Truths breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Seventy five million views"),(60,"What Astra actually is"),(105,"Claim one, the PIN"),(225,"Claim two, the shredded documents"),(345,"Lip reading and the hidden die"),(405,"The pattern"),(465,"The numbers"),(510,"Label everything")], est=522),
 "truths2": dict(src="truths2.mp4", thumb="truths2.jpg", token_env="YT_TOKEN_U10MT_JSON", money=False,
   title="It Read My Pen. The Astra Tests That Actually Held Up", thumb_score=93,
   first="Subscribe — Under 10 Minute Truths breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"The clip nobody argued about"),(50,"Handwriting from pen motion"),(160,"The car fault from sound"),(260,"Party tricks, real skills"),(360,"Strong pattern matcher, weak oracle"),(435,"The numbers"),(495,"What you actually do")], est=521),
 "money1": dict(src="money1.mp4", thumb="money1.jpg", token_env="YT_TOKEN_MONEY_JSON", money=True,
   title="11x Cheaper Than Claude? Astra's $4.40 Task, Tested", thumb_score=95,
   first="Subscribe — Under 10 Minute Money breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Eleven times cheaper"),(70,"Tested Terminal-Bench math"),(160,"API pricing and caching"),(260,"Claim vs tested experiments"),(380,"The move")], est=521),
 "money2": dict(src="money2.mp4", thumb="money2.jpg", token_env="YT_TOKEN_MONEY_JSON", money=True,
   title="Can Astra Read Your Bank PIN? Claim vs Tested", thumb_score=94,
   first="Subscribe — Under 10 Minute Money breaks down what Astra really did, claim vs tested, no hype.",
   chapters=[(0,"Can it read your PIN"),(70,"PIN claim vs tested"),(170,"Shredded docs and the CNN fail"),(280,"Privacy money rules"),(380,"Cheap tasks, real risk")], est=509),
}[KEY]

def run(cmd):
    print("+", " ".join(cmd[:8]), flush=True)
    subprocess.run(cmd, check=True)

def probe_dur(f):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))

def loudness(f):
    r = subprocess.run(["ffmpeg","-i",f,"-vn","-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
    j = json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}")+1])
    return float(j["input_i"]), float(j["input_tp"])

src = CFG["src"]; dur = probe_dur(src)
print(KEY, "src_dur", dur, flush=True)

# ASR word timestamps
from faster_whisper import WhisperModel
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-vn","-ac","1","-ar","16000","asr.wav"],check=True)
model = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = model.transcribe("asr.wav", word_timestamps=True, language="en", vad_filter=True)
words = []
for s in segs:
    for w in (s.words or []):
        t = w.word.strip()
        if t: words.append((t, round(w.start,3), round(w.end,3)))
print("words", len(words), words[:5], words[-5:], flush=True)
assert len(words) > 400, "ASR too few words SEND_BACK"
transcript = " ".join(w[0] for w in words)
open(f"{KEY}-transcript.txt","w").write(transcript)
json.dump(words, open(f"{KEY}-words.json","w"))

# Reginald CTA words (known lines, timing.json gaps) appended for money captions
cta_dur = 0.0
if CFG["money"]:
    cta_dur = probe_dur("pig-cta.mp4")
    # transcribe CTA too for word-for-word captions
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i","pig-cta.mp4","-vn","-ac","1","-ar","16000","cta.wav"],check=True)
    segs,_ = model.transcribe("cta.wav", word_timestamps=True, language="en", vad_filter=True)
    off = dur + 0.5
    for s in segs:
        for w in (s.words or []):
            t=w.word.strip()
            if t: words.append((t, round(w.start+off,3), round(w.end+off,3)))
    print("words_with_cta", len(words), flush=True)

# ASS captions 1-line bottom60, max 42 chars / 7 words, populate as spoken
def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h}:{m:02d}:{s:05.2f}"
cues=[]; cur=[]
for w in words:
    trial = cur+[w]
    if len(trial)>7 or len(" ".join(x[0] for x in trial))>42:
        if cur: cues.append(cur)
        cur=[w]
    else: cur=trial
    if w[0].endswith((".","?","!")) and len(cur)>=3:
        cues.append(cur); cur=[]
if cur: cues.append(cur)
ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","",
"[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,60,60,36,1","",
"[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for c in cues:
    text = " ".join(x[0] for x in c).replace("{","").replace("}","")
    ass.append(f"Dialogue: 0,{ts(c[0][1])},{ts(max(c[-1][2],c[0][1]+0.3))},Cap,,0,0,0,,{text}")
open(f"{KEY}.ass","w").write("\n".join(ass))
print("cues", len(cues), flush=True)

# Build final: scale1920 burn captions scale3840; money concat CTA after 0.5s gap
final = f"{KEY}-final.mp4"
loud = "loudnorm=I=-14:TP=-1.5:LRA=11"
if CFG["money"]:
    fc = (f"[0:v]scale=1920:1080:flags=lanczos,subtitles={KEY}.ass,scale=3840:2160:flags=lanczos,fps=30,format=yuv420p[v0];"
          f"[1:v]scale=3840:2160:flags=lanczos,fps=30,format=yuv420p[v1];"
          f"[0:a]aresample=48000,apad=pad_dur=0.5[a0];[1:a]aresample=48000[a1];"
          f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a];[a]{loud}[aout]")
    run(["ffmpeg","-y","-loglevel","error","-i",src,"-i","pig-cta.mp4","-filter_complex",fc,
         "-map","[v]","-map","[aout]","-c:v","libx264","-preset","veryfast","-crf","20",
         "-c:a","aac","-b:a","192k","-movflags","+faststart",final])
else:
    fc = f"[0:v]scale=1920:1080:flags=lanczos,subtitles={KEY}.ass,scale=3840:2160:flags=lanczos,fps=30,format=yuv420p[v];[0:a]{loud}[aout]"
    run(["ffmpeg","-y","-loglevel","error","-i",src,"-filter_complex",fc,
         "-map","[v]","-map","[aout]","-c:v","libx264","-preset","veryfast","-crf","20",
         "-c:a","aac","-b:a","192k","-movflags","+faststart",final])

fdur = probe_dur(final); lufs, tp = loudness(final)
print("FINAL", final, "dur", fdur, "LUFS", lufs, "TP", tp, flush=True)
for attempt in range(3):
    if -14.5 <= lufs <= -13.5: break
    gain = -14.0 - lufs
    tmpf = f"{KEY}-gain.mp4"
    run(["ffmpeg","-y","-loglevel","error","-i",final,"-c:v","copy",
         "-af",f"volume={gain:.2f}dB,alimiter=limit=0.84","-c:a","aac","-b:a","192k",
         "-movflags","+faststart",tmpf])
    os.replace(tmpf, final)
    lufs, tp = loudness(final)
    print("GAIN", attempt, gain, "LUFS", lufs, "TP", tp, flush=True)
assert fdur < 600, "over 10min SEND_BACK"
assert -15.0 <= lufs <= -13.0, f"LUFS {lufs} SEND_BACK"
# contact sheet + caption frame check
run(["ffmpeg","-y","-loglevel","error","-i",final,"-vf","fps=1/30,scale=480:270,tile=4x4","-frames:v","1",f"{KEY}-sheet.jpg"])
sha = hashlib.sha256(open(final,'rb').read()).hexdigest()

# chapters scaled to actual main duration
scale = dur / CFG["est"]
chap_lines=[]
for t,label in CFG["chapters"]:
    st=int(t*scale)
    if chap_lines and st - chap_lines[-1][0] < 10: continue
    chap_lines.append((st,label))
if CFG["money"]: chap_lines.append((int(dur+0.5),"Reginald"))
chapters = "\n".join(f"{s//60:02d}:{s%60:02d} {l}" for s,l in chap_lines)
desc = CFG["first"] + "\n\nClaim vs tested: every viral Astra experiment labelled — what was claimed, what independent tests actually showed. Unverified claims are never presented as proven.\n\nChapters:\n" + chapters + "\n\nSources discussed include The Verge replication tests and CNN's shredded-document test. AI-generated cinematic visuals (NotebookLM), synthetic media disclosed.\n\n#GPT63Astra #AstraTested #ClaimVsTested"
if CFG["money"]:
    desc += "\n\nAs an Amazon Associate, I earn from qualifying purchases through links in the description, at no extra cost to you."
tags = ["GPT-6.3 Astra","Astra tested","claim vs tested", "Under 10 Minute Money" if CFG["money"] else "Under 10 Minute Truths"]

result = dict(key=KEY,title=CFG["title"],thumb_score=CFG["thumb_score"],src_dur=dur,final_dur=fdur,
              lufs=lufs,tp=tp,words=len(words),cues=len(cues),sha256=sha,transcript_head=transcript[:600])

# dedupe + upload private+12h
try:
    tok = json.loads(os.environ[CFG["token_env"]])
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(token=tok.get("token"), refresh_token=tok["refresh_token"], token_uri=tok["token_uri"],
                        client_id=tok["client_id"], client_secret=tok["client_secret"])
    yt = build("youtube","v3",credentials=creds)
    ch = yt.channels().list(part="snippet,contentDetails", mine=True).execute()["items"][0]
    result["channel_id"]=ch["id"]; result["channel"]=ch["snippet"]["title"]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    existing=None; page=None
    while True:
        r=yt.playlistItems().list(part="snippet",playlistId=uploads,maxResults=50,pageToken=page).execute()
        for i in r.get("items",[]):
            if i["snippet"]["title"].strip().lower()==CFG["title"].strip().lower():
                existing=i["snippet"]["resourceId"]["videoId"]
        page=r.get("nextPageToken")
        if not page or existing: break
    if existing:
        result["video_id"]=existing; result["deduped"]=True
        print("DEDUPE existing", existing, flush=True)
    else:
        publish_at=(datetime.now(timezone.utc)+timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
        body={"snippet":{"title":CFG["title"],"description":desc,"tags":tags,"categoryId":"27"},
              "status":{"privacyStatus":"private","publishAt":publish_at,"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
        media=MediaFileUpload(final,mimetype="video/mp4",resumable=True,chunksize=8*1024*1024)
        req=yt.videos().insert(part="snippet,status",body=body,media_body=media)
        resp=None
        while resp is None:
            st,resp=req.next_chunk()
            if st: print("upload",int(st.progress()*100),flush=True)
        vid=resp["id"]; result["video_id"]=vid; result["publish_at"]=publish_at; result["deduped"]=False
        print("UPLOADED",vid,publish_at,flush=True)
        try:
            yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(CFG["thumb"],mimetype="image/jpeg")).execute()
            result["thumbnail"]="set"
        except Exception as e:
            result["thumbnail"]=f"FAIL {e}"[:300]
        # caption track upload (SRT from cues)
        srt=[]
        for n,c in enumerate(cues,1):
            def st2(t):
                h=int(t//3600);m=int(t%3600//60);s=t%60
                return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".",",")
            srt.append(f"{n}\n{st2(c[0][1])} --> {st2(max(c[-1][2],c[0][1]+0.3))}\n{' '.join(x[0] for x in c)}\n")
        open(f"{KEY}.srt","w").write("\n".join(srt))
        try:
            yt.captions().insert(part="snippet",body={"snippet":{"videoId":vid,"language":"en","name":"English","isDraft":False}},
                media_body=MediaFileUpload(f"{KEY}.srt",mimetype="application/octet-stream")).execute()
            result["caption_track"]="set"
        except Exception as e:
            result["caption_track"]=f"FAIL {e}"[:300]
except Exception as e:
    result["upload_error"]=str(e)[:400]
    json.dump(result,open(f"{KEY}-result.json","w"),indent=1)
    print("UPLOAD_PENDING",result["upload_error"],flush=True)
    sys.exit(3)
result["url"]="https://www.youtube.com/watch?v="+result["video_id"]
json.dump(result,open(f"{KEY}-result.json","w"),indent=1)
print("RESULT",json.dumps(result),flush=True)
