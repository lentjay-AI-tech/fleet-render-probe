import json, re, difflib, subprocess, os
os.makedirs("out", exist_ok=True)
subprocess.run(["ffmpeg","-v","error","-y","-i","bundle/BwIgEpkZ0Zc-fixed.mp4","-vn","-ac","1","-ar","16000","out/bwig.wav"],check=True)
subprocess.run(["ffmpeg","-v","error","-y","-i","bundle/a5e-fixed-audio.mp3","-ac","1","-ar","16000","out/a5e.wav"],check=True)
from faster_whisper import WhisperModel
m = WhisperModel("medium.en", device="cpu", compute_type="int8")
rep = {}
for name in ["bwig","a5e"]:
    segs,_ = m.transcribe(f"out/{name}.wav", word_timestamps=True, vad_filter=False)
    words=[]; text=[]
    for s in segs:
        text.append(s.text.strip())
        for w in (s.words or []):
            words.append({"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3),"p":round(w.probability,3)})
    rep[name]={"text":" ".join(text),"words":words,"n":len(words)}
    print(name, rep[name]["text"][:600], flush=True)
raw=open("bundle/a5eNqnf4uks.en.vtt").read()
vtt=[{"w":w.strip()} for w in re.findall(r"<c>\s*([^<]+)</c>",raw)]
# vtt word timings: <00:00:00.480><c> word</c>
vt=[{"w":w.strip(),"s":round(int(h)*3600+int(mi)*60+float(sec),3)}
    for h,mi,sec,w in re.findall(r"<(\d\d):(\d\d):([\d.]+)><c>\s*([^<]+)</c>",raw)]
rep["a5e_vtt_words"]=vt
norm=lambda ws:[x for x in (re.sub(r"[^a-z0-9']","",w["w"].lower()) for w in ws) if x]
a,b=norm(rep["a5e"]["words"]),norm(vt)
rep["a5e_asr_vs_vtt"]={"asr_n":len(a),"vtt_n":len(b),"ratio":round(difflib.SequenceMatcher(None,a,b).ratio(),4)}
# ASS builder: populate-as-spoken, 1 line chunks
def ts(t):
    h=int(t//3600); mi=int(t%3600//60); s=t%60
    return f"{h}:{mi:02d}:{s:05.2f}"
def ass(words, path, fs, align, marginv, playres, maxchars, end_pad=0.35):
    W,H=playres
    head=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,{fs},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,2,{align},40,40,{marginv},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    chunks=[]; cur=[]
    for w in words:
        if cur and len(" ".join(x["w"] for x in cur))+1+len(w["w"])>maxchars:
            chunks.append(cur); cur=[]
        cur.append(w)
    if cur: chunks.append(cur)
    lines=[head]
    for ci,ch in enumerate(chunks):
        for i,w in enumerate(ch):
            start=w["s"]
            end=ch[i+1]["s"] if i+1<len(ch) else (chunks[ci+1][0]["s"] if ci+1<len(chunks) else w.get("e",w["s"]+0.4)+end_pad)
            if end<=start: end=start+0.08
            txt=" ".join(x["w"] for x in ch[:i+1])
            lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{txt}")
    open(path,"w").write("\n".join(lines)+"\n")
    return len(chunks)
# a5e: FS60 1-line bottom (align2), 1920x1080 playres, marginV 60; vtt words lack end
rep["a5e_ass_chunks"]=ass(vt,"out/a5e-captions-fs60.ass",60,2,60,(1920,1080),44)
# bwig Short: FS110 middle-top (align8, marginV=18% of 1920=346), 1080x1920
rep["bwig_ass_chunks"]=ass(rep["bwig"]["words"],"out/bwig-captions-fs110.ass",110,8,346,(1080,1920),22)
json.dump(rep,open("out/bc2-asr.json","w"),indent=1)
print("DONE",rep["a5e_asr_vs_vtt"],"chunks",rep["a5e_ass_chunks"],rep["bwig_ass_chunks"])
# bwig speech-presence check
for vad in [True, False]:
    segs,info=m.transcribe("out/bwig.wav",word_timestamps=True,vad_filter=vad)
    print("BWIG_VAD",vad,[(s.text.strip(),round(s.no_speech_prob,3),round(s.avg_logprob,3)) for s in segs],flush=True)
