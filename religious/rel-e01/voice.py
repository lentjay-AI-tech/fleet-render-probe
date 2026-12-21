#!/usr/bin/env python3
"""REL-E01 Algenib voice: 29 scene chunks, key-pool rotate, 3.8 TTS first.
No key values logged. Exit 1 with denominators if any chunk fails."""
import base64, json, os, sys, urllib.request, wave
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts",
        "gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts",
        "gemini-3.1-flash-tts-preview"]
def pool():
    ks=[ln.split("=",1)[1].strip().strip('"').strip("'")
        for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines()
        if "=" in ln and not ln.strip().startswith("#")]
    ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
    ks+=[os.environ.get("GEMINI_API_KEY","")]
    return [k for k in dict.fromkeys(ks) if k]
KEYS=pool(); print(f"tts pool keys={len(KEYS)} (values not logged)",flush=True)
EP=os.environ.get("EP_NAME","REL-E01"); EP_DIR=os.environ.get("EP_DIR","religious/rel-e01")
chunks=json.load(open(f"{EP_DIR}/chunks.json"))
os.makedirs(f"out/{EP}/voice",exist_ok=True)
done=[]; working=None
for i,text in enumerate(chunks,1):
    out=f"out/{EP}/voice/scene{i:02d}.wav"
    body={"contents":[{"parts":[{"text":text}]}],
          "generationConfig":{"responseModalities":["AUDIO"],
          "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
    order=[(m,k) for m in MODELS for k in range(len(KEYS))]
    if working: order=[working]+[o for o in order if o!=working]
    ok=False
    for model,ki in order:
        req=urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","x-goog-api-key":KEYS[ki]})
        try:
            r=json.load(urllib.request.urlopen(req,timeout=180))
            part=r["candidates"][0]["content"]["parts"][0]["inlineData"]
            raw=base64.b64decode(part["data"])
            if raw[:4]==b"RIFF": open(out,"wb").write(raw)
            else:
                with wave.open(out,"wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
                    w.writeframes(raw)
            print(f"scene{i:02d} ok model={model} keyslot={ki} bytes={len(raw)}",flush=True)
            working=(model,ki); ok=True; break
        except Exception as e:
            print(f"scene{i:02d} fail {model}/{ki}:{getattr(e,'code',str(e)[:40])}",flush=True)
    done.append({"scene":i,"ok":ok,"model":working[0] if ok else None})
    json.dump(done,open(f"out/{EP}/voice/manifest.json","w"),indent=1)
    if not ok:
        print(f"SEND_BACK voice {sum(d['ok'] for d in done)}/{len(chunks)}",flush=True); sys.exit(1)
print(f"VOICE DONE {sum(d['ok'] for d in done)}/{len(chunks)}",flush=True)
