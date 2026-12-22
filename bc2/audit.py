import json, os, re, subprocess, difflib, hashlib
os.makedirs("out", exist_ok=True)
def run(cmd):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    return r
rep = {}
for vid in ["BwIgEpkZ0Zc", "a5eNqnf4uks"]:
    r = run(["yt-dlp", "--no-warnings", "-J", f"https://www.youtube.com/watch?v={vid}"])
    info = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    fmts = [{"id": f.get("format_id"), "h": f.get("height"), "w": f.get("width"),
             "ext": f.get("ext"), "vcodec": f.get("vcodec"), "acodec": f.get("acodec"),
             "filesize": f.get("filesize") or f.get("filesize_approx")}
            for f in info.get("formats", [])]
    rep[vid] = {"title": info.get("title"), "duration": info.get("duration"),
                "description": info.get("description"), "tags": info.get("tags"),
                "thumbnail": info.get("thumbnail"), "channel": info.get("channel"),
                "max_height": max([f["h"] or 0 for f in fmts], default=0),
                "formats": fmts,
                "subtitles": list((info.get("subtitles") or {}).keys()),
                "auto_captions": list((info.get("automatic_captions") or {}).keys())[:5]}
    run(["yt-dlp", "--no-warnings", "-f", "bestaudio", "-o", f"out/{vid}.%(ext)s",
         f"https://www.youtube.com/watch?v={vid}"])
    run(["yt-dlp", "--no-warnings", "--skip-download", "--write-thumbnail",
         "--write-subs", "--write-auto-subs", "--sub-langs", "en.*", "--sub-format", "vtt",
         "-o", f"out/{vid}.%(ext)s", f"https://www.youtube.com/watch?v={vid}"])
# 1080p attempt a5e, alternate clients
rep["a5e_1080_attempts"] = []
for client in ["default", "tv", "web_safari", "android_vr"]:
    extra = [] if client == "default" else ["--extractor-args", f"youtube:player_client={client}"]
    r = run(["yt-dlp", "--no-warnings", "-f", "bv[height>=1080][ext=mp4]/bv[height>=1080]",
             "-o", "out/a5e-1080.%(ext)s"] + extra +
            ["https://www.youtube.com/watch?v=a5eNqnf4uks"])
    got = [f for f in os.listdir("out") if f.startswith("a5e-1080.")]
    size = os.path.getsize("out/" + got[0]) if got else 0
    rep["a5e_1080_attempts"].append({"client": client, "rc": r.returncode,
        "file": got[0] if got else None, "size": size,
        "err_tail": r.stderr[-400:]})
    if size > 10_000_000:
        rep["a5e_1080_sha256"] = hashlib.sha256(open("out/" + got[0], "rb").read()).hexdigest()
        break
    for g in got: os.remove("out/" + g)
# prep wavs: BwIg gain-match staged fix; a5e plain
src = {v: [f for f in os.listdir("out") if f.startswith(v + ".") and not f.endswith((".vtt", ".webp", ".jpg", ".png"))][0]
       for v in ["BwIgEpkZ0Zc", "a5eNqnf4uks"]}
run(["ffmpeg", "-v", "error", "-y", "-i", "out/" + src["BwIgEpkZ0Zc"],
     "-af", "volume=35.5dB,alimiter=limit=0.89,volume=-2dB", "-ar", "16000", "-ac", "1", "out/BwIgEpkZ0Zc.wav"])
run(["ffmpeg", "-v", "error", "-y", "-i", "out/" + src["a5eNqnf4uks"],
     "-ar", "16000", "-ac", "1", "out/a5eNqnf4uks.wav"])
from faster_whisper import WhisperModel
model = WhisperModel("medium.en", device="cpu", compute_type="int8")
for vid in ["BwIgEpkZ0Zc", "a5eNqnf4uks"]:
    segs, _ = model.transcribe(f"out/{vid}.wav", word_timestamps=True, vad_filter=False)
    words, text = [], []
    for s in segs:
        text.append(s.text.strip())
        for w in (s.words or []):
            words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
    rep[vid]["asr_text"] = " ".join(text)
    rep[vid]["asr_words"] = words
    rep[vid]["asr_word_count"] = len(words)
    print(vid, rep[vid]["asr_text"][:500], flush=True)
# a5e ASR vs YT vtt word sequence
vtts = [f for f in os.listdir("out") if f.startswith("a5eNqnf4uks.") and f.endswith(".vtt")]
if vtts:
    raw = open("out/" + vtts[0]).read()
    vtt_words = re.findall(r"<c>\s*([^<]+)</c>", raw)
    first = re.search(r"\n\s*\n([A-Za-z][^\n<]*)<", raw)
    norm = lambda ws: [re.sub(r"[^a-z0-9']", "", w.lower()) for w in ws if re.sub(r"[^a-z0-9']", "", w.lower())]
    a, b = norm([w["w"] for w in rep["a5eNqnf4uks"]["asr_words"]]), norm(vtt_words)
    sm = difflib.SequenceMatcher(None, a, b)
    rep["a5e_asr_vs_vtt"] = {"asr_n": len(a), "vtt_n": len(b), "ratio": round(sm.ratio(), 4),
                             "vtt_file": vtts[0]}
json.dump(rep, open("out/bc2-report.json", "w"), indent=1)
print("DONE max_h", rep["a5eNqnf4uks"]["max_height"], rep.get("a5e_asr_vs_vtt"))
