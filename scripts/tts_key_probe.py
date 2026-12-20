#!/usr/bin/env python3
"""TTS key-pool probe (reliability 2026-12-20): pool contains dead keys
(402 payment, 403 free-tier-unavailable, 429 quota). Blind per-run pick landed
on dead keys (Chronos r5 403, money 402). Probe each key with 1-word TTS in
hash-rotated order, export first working key via $GITHUB_ENV / stdout file.
Usage: tts_key_probe.py <seed>  -> writes GEMINI_API_KEY to $GITHUB_ENV if set,
else prints chosen index only. Never logs key values."""
import hashlib,json,os,sys,urllib.request,urllib.error
def pool():
 ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
 ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
 return [k for k in dict.fromkeys(ks) if k]
def probe(key):
 body={"contents":[{"parts":[{"text":"Say: ok"}]}],
  "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
 req=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
 try:
  r=json.load(urllib.request.urlopen(req,timeout=60))
  return 200 if r.get("candidates") else 0
 except urllib.error.HTTPError as e: return e.code
 except Exception: return -1
def choose(seed):
 ks=pool()
 if not ks: return None,[]
 start=int(hashlib.sha256(seed.encode()).hexdigest(),16)%len(ks)
 order=ks[start:]+ks[:start]; results=[]
 for i,k in enumerate(order):
  code=probe(k); results.append(code)
  print(f"key probe slot{i}: HTTP{code}",flush=True)
  if code==200: return k,results
 return None,results
if __name__=="__main__":
 seed=sys.argv[1] if len(sys.argv)>1 else os.environ.get("GITHUB_RUN_ID","x")
 key,results=choose(seed)
 if not key:
  print(f"SEND_BACK all {len(results)} pool keys dead for TTS: {results}"); sys.exit(3)
 env=os.environ.get("GITHUB_ENV")
 if env:
  with open(env,"a") as f: f.write(f"GEMINI_API_KEY={key}\n")
 print("TTS working key selected via probe (value not logged)")
