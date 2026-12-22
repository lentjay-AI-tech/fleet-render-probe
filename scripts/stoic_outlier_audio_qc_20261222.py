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
# dynamic loudnorm pass to land -14+-0.7, TP<=-1.5 target
af=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
    f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=false")
tmp=pathlib.Path(f"{ep}-narration-v3.wav")
subprocess.run(["ffmpeg","-y","-v","error","-i",str(src),"-af",af,"-ar","24000","-ac","1",str(tmp)],check=True)
r=subprocess.run(["ffmpeg","-i",str(tmp),"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
m2=json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",r.stderr,re.S).group(0))
out["loudness_v3"]={"input_i":m2["input_i"],"input_tp":m2["input_tp"]}
out["final_sha256_v3"]=hashlib.sha256(tmp.read_bytes()).hexdigest()
print(ep,"LUFSv3",m2["input_i"],"TP",m2["input_tp"],flush=True)
src=tmp
from faster_whisper import WhisperModel
wm=WhisperModel("base",device="cpu",compute_type="int8",cpu_threads=4)
subprocess.run(["ffmpeg","-y","-v","error","-i",str(src),"-ar","16000","-ac","1",f"{ep}-16k.wav"],check=True)
import wave as _w, numpy as np
with _w.open(f"{ep}-16k.wav") as wf: raw=wf.readframes(wf.getnframes())
audio=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
segs,_=wm.transcribe(audio,language="en",vad_filter=True,beam_size=1)
heard=" ".join(s.text for s in segs)
norm=lambda t:re.findall(r"[a-z0-9']+",t.lower())
want,got=norm((base/ep/"spoken_clean.txt").read_text()),norm(heard)
out["asr"]={"words_want":len(want),"words_heard":len(got),
            "seq_ratio":round(difflib.SequenceMatcher(None,want,got).ratio(),4)}
pathlib.Path(f"{ep}-asr.txt").write_text(heard)
pathlib.Path(f"{ep}-qc.json").write_text(json.dumps(out,indent=1))
print(ep,"ASR",out["asr"],flush=True)
