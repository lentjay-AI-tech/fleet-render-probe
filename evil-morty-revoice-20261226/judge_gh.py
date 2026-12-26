#!/usr/bin/env python3
import json,subprocess,re,hashlib,pathlib,glob
BASE=pathlib.Path(__file__).resolve().parent
mp4s=glob.glob(str(BASE/"artifact/**/*.mp4"),recursive=True)
assert mp4s, "no mp4 in artifact"
f=pathlib.Path(mp4s[0])
sha=hashlib.sha256(f.read_bytes()).hexdigest()
def run(c):
    r=subprocess.run(c,capture_output=True,text=True); return r
probe=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(f)]).stdout)
vs=[s for s in probe["streams"] if s["codec_type"]=="video"][0]
au=[s for s in probe["streams"] if s["codec_type"]=="audio"][0]
dur=float(probe["format"]["duration"])
loud=run(["ffmpeg","-hide_banner","-i",str(f),"-af","loudnorm=I=-14:TP=-1:print_format=json","-f","null","-"])
lm=json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}',loud.stderr,re.S)[-1])
def filt(vf=None,af=None):
    c=["ffmpeg","-hide_banner","-i",str(f)]
    if vf: c+=["-vf",vf]
    if af: c+=["-af",af]
    c+=["-f","null","-"]; return run(c).stderr
black=re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",filt(vf="blackdetect=d=0.1:pix_th=0.10"))
freeze=re.findall(r"freeze_start: ([\d.]+)",filt(vf="freezedetect=n=-60dB:d=1.0"))
sil=re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",filt(af="silencedetect=noise=-40dB:d=0.35"),re.S)
scene=filt(vf="select='gt(scene,0.35)',showinfo")
cuts=len(re.findall(r"showinfo",scene))
words=json.loads((BASE/"words.json").read_text())["words"]
ass=(BASE/"short-revoice.ass").read_text()
dialogues=[l for l in ass.splitlines() if l.startswith("Dialogue:")]
# contact + frames
run(["ffmpeg","-y","-v","error","-i",str(f),"-vf","fps=1/6.4,scale=270:480,tile=3x3","-frames:v","1",str(BASE/"judge-contact.jpg")])
for t in [1,8,16,24,32,40,48,55]:
    run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",str(f),"-frames:v","1","-vf","scale=540:960",str(BASE/f"frame-{t:02d}.jpg")])
out={"file":f.name,"sha256":sha,"size":f.stat().st_size,"width":vs["width"],"height":vs["height"],
 "fps":vs.get("r_frame_rate"),"vcodec":vs["codec_name"],"acodec":au["codec_name"],"dur":round(dur,2),
 "lufs":float(lm["input_i"]),"true_peak":float(lm["input_tp"]),"lra":float(lm["input_lra"]),
 "words":len(words),"wpm_gross":round(len(words)/dur*60,1),
 "black_segments":black,"freeze_starts":freeze,"silences_gt035":sil,
 "max_silence_s":max([float(s[2]) for s in sil],default=0),
 "scene_cuts_gt035":cuts,"caption_dialogues":len(dialogues),
 "caption_first":dialogues[0][-120:] if dialogues else None,
 "expected_sha":"bda16a12fcc6a7af37ef3629fc408545d5f43cada2f0a8c95995354f4de1b0d7",
 "sha_match":sha=="bda16a12fcc6a7af37ef3629fc408545d5f43cada2f0a8c95995354f4de1b0d7"}
(BASE/"judge-metrics.json").write_text(json.dumps(out,indent=1))
print(json.dumps(out,indent=1)); print("JUDGE METRICS DONE")
