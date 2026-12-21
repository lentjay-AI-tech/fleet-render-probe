#!/usr/bin/env python3
"""TTS preflight probe v2 (Nick Bilton/Ben Burtt, 2026-12-20).
WHY: truths 50688266469 burned render on all keys 429/402 (no probe, no
checkout so shim never loaded); money 50685705580 probe flash-only, all 9
dead, red exit3. FIX: BEFORE render probe flash -> pro -> 3.1, every pool
key per model (hash-rotated), Algenib only, $0. First 200 wins: export
GEMINI_API_KEY + TTS_WORKING_MODEL to $GITHUB_ENV (shim rewrites bundle
model to working model first). Exit 3 = none working; caller queues
auto-rerun (scripts/queue_rerun.py), never red render. No key values logged."""
import hashlib,json,os,sys,urllib.request,urllib.error
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview"]
def pool():
 ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
 ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
 ks+=[os.environ.get("GEMINI_API_KEY","")]
 return [k for k in dict.fromkeys(ks) if k]
def probe(key,model):
 body={"contents":[{"parts":[{"text":"Say: ok"}]}],
  "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
 req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
 try:
  r=json.load(urllib.request.urlopen(req,timeout=60))
  return 200 if r.get("candidates") else 0
 except urllib.error.HTTPError as e: return e.code
 except Exception: return -1
def choose(seed,probe_fn=probe):
 ks=pool()
 if not ks: return None,None,[]
 start=int(hashlib.sha256(seed.encode()).hexdigest(),16)%len(ks)
 order=ks[start:]+ks[:start]; results=[]
 for model in MODELS:
  codes=[]
  for i,k in enumerate(order):
   code=probe_fn(k,model); codes.append(code)
   print(f"tts probe {model} slot{i}: HTTP{code}",flush=True)
   if code==200: return k,model,results+[(model,codes)]
  results.append((model,codes))
  if codes and all(c==404 for c in codes):
   print(f"tts probe {model}: model absent (404 all keys), next model",flush=True)
 return None,None,results
if __name__=="__main__":
 seed=sys.argv[1] if len(sys.argv)>1 else os.environ.get("GITHUB_RUN_ID","x")
 key,model,results=choose(seed)
 if not key:
  print(f"POOL_EXHAUSTED all models/keys dead: {results} -> queue auto-rerun, no red render"); sys.exit(3)
 env=os.environ.get("GITHUB_ENV")
 if env:
  with open(env,"a") as f: f.write(f"GEMINI_API_KEY={key}\nTTS_WORKING_MODEL={model}\n")
 print(f"TTS_WORKING model={model} (key value not logged) flash-first fallback chain {MODELS}")
