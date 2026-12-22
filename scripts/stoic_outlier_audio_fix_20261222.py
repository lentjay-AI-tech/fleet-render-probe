import json,subprocess,re,hashlib,pathlib,zipfile,sys
R="lentjay-AI-tech/fleet-render-probe"; TAG="stoic-outlier-audio-20261222-51065887836"
subprocess.run(["gh","release","download",TAG,"-R",R,"-p","stoic-outlier-audio-20261222.zip","--clobber"],check=True)
subprocess.run(["gh","release","download","stoic-outlier-regen-20261222","-R",R,"-p","*.zip","-D","regen","--clobber"],check=True)
with zipfile.ZipFile("stoic-outlier-audio-20261222.zip") as z: z.extractall(".")
rz=next(pathlib.Path("regen").glob("*.zip"))
with zipfile.ZipFile(rz) as z: z.extractall("regenx")
base=next(pathlib.Path("regenx").rglob("O1/spoken_clean.txt")).parent.parent
def meas(p):
 r=subprocess.run(["ffmpeg","-i",str(p),"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True)
 m=re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",r.stderr,re.S); return json.loads(m.group(0))
def sha(p):
 h=hashlib.sha256()
 for b in iter(lambda:open(p,'rb').read(1<<20),b""): pass
 data=pathlib.Path(p).read_bytes(); return hashlib.sha256(data).hexdigest()
log=json.loads(pathlib.Path("out/audio-log.json").read_text())
for ep in ("O1","O2","O3"):
 src=pathlib.Path(f"out/{ep}-narration.wav"); m=meas(src)
 af=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
     f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=false")
 tmp=pathlib.Path(f"out/{ep}-narration-v2.wav")
 subprocess.run(["ffmpeg","-y","-v","error","-i",str(src),"-af",af,"-ar","24000","-ac","1",str(tmp)],check=True)
 tmp.replace(src); fm=meas(src)
 log["episodes"][ep]["loudness_v2"]={"input_i":fm["input_i"],"input_tp":fm["input_tp"]}
 log["episodes"][ep]["final_sha256_v2"]=sha(src)
 print(ep,"LUFS",fm["input_i"],"TP",fm["input_tp"],flush=True)
try:
 from faster_whisper import WhisperModel
 wm=WhisperModel("base",device="cpu",compute_type="int8")
 import difflib
 for ep in ("O1","O2","O3"):
  segs,_=wm.transcribe(f"out/{ep}-narration.wav",language="en",vad_filter=True)
  heard=" ".join(s.text for s in segs)
  norm=lambda t:re.findall(r"[a-z0-9']+",t.lower())
  want,got=norm((base/ep/"spoken_clean.txt").read_text()),norm(heard)
  ratio=difflib.SequenceMatcher(None,want,got).ratio()
  log["episodes"][ep]["asr"]={"words_want":len(want),"words_heard":len(got),"seq_ratio":round(ratio,4)}
  pathlib.Path(f"out/{ep}-asr.txt").write_text(heard)
  print(ep,"ASR",round(ratio,4),len(got),"/",len(want),flush=True)
 log.pop("asr_error",None)
except Exception as e:
 log["asr_error"]=f"{type(e).__name__}: {e}"[:300]; print("ASR fail",log["asr_error"],flush=True)
pathlib.Path("out/audio-log.json").write_text(json.dumps(log,indent=1))
sums=[f"{sha(p)}  {p.relative_to('out')}" for p in sorted(pathlib.Path("out").rglob("*")) if p.is_file() and p.name!="SHA256SUMS.txt"]
pathlib.Path("out/SHA256SUMS.txt").write_text("\n".join(sums)+"\n")
print("sums",len(sums))
