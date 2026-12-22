import json,subprocess,re,hashlib,pathlib,zipfile,sys,difflib
ep=sys.argv[1]; R="lentjay-AI-tech/fleet-render-probe"
subprocess.run(["gh","release","download","stoic-outlier-audio-20261222-v2-51084709754","-R",R,"-p","stoic-outlier-audio-20261222-v2.zip","--clobber"],check=True)
subprocess.run(["gh","release","download","stoic-outlier-regen-20261222","-R",R,"-p","*.zip","-D","regen","--clobber"],check=True)
with zipfile.ZipFile("stoic-outlier-audio-20261222-v2.zip") as z: z.extractall(".")
rz=next(pathlib.Path("regen").glob("*.zip"))
with zipfile.ZipFile(rz) as z: z.extractall("regenx")
base=next(pathlib.Path("regenx").rglob("O1/spoken_clean.txt")).parent.parent
src=pathlib.Path(f"out/{ep}-narration.wav")
r=subprocess.run(["ffmpeg","-i",str(src),"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
m=json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",r.stderr,re.S).group(0))
out={"ep":ep,"loudness_v2":{"input_i":m["input_i"],"input_tp":m["input_tp"]},
     "final_sha256_v2":hashlib.sha256(src.read_bytes()).hexdigest()}
print(ep,"LUFS",m["input_i"],"TP",m["input_tp"],flush=True)
from faster_whisper import WhisperModel
wm=WhisperModel("base",device="cpu",compute_type="int8",cpu_threads=4)
segs,_=wm.transcribe(str(src),language="en",vad_filter=True,beam_size=1)
heard=" ".join(s.text for s in segs)
norm=lambda t:re.findall(r"[a-z0-9']+",t.lower())
want,got=norm((base/ep/"spoken_clean.txt").read_text()),norm(heard)
out["asr"]={"words_want":len(want),"words_heard":len(got),
            "seq_ratio":round(difflib.SequenceMatcher(None,want,got).ratio(),4)}
pathlib.Path(f"{ep}-asr.txt").write_text(heard)
pathlib.Path(f"{ep}-qc.json").write_text(json.dumps(out,indent=1))
print(ep,"ASR",out["asr"],flush=True)
