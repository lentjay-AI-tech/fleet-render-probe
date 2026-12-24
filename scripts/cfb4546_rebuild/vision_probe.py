import os, json, urllib.request, urllib.error
keys=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
models=["gemini-3.8-flash","gemini-flash-latest","gemini-3.5-flash-lite","gemini-2.5-flash-lite","gemini-2.5-flash"]
body=json.dumps({"contents":[{"parts":[{"text":"Reply with JSON array [{\"i\":0,\"v\":\"fit\"}] only."}]}],"generationConfig":{"temperature":0,"responseMimeType":"application/json"}}).encode()
for idx,k in enumerate([x for x in keys if x],1):
    for m in models:
        try:
            req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key="+k,data=body,headers={"Content-Type":"application/json"})
            r=json.load(urllib.request.urlopen(req,timeout=60))
            print(f"key{idx} {m} OK", r["candidates"][0]["content"]["parts"][0]["text"][:60], flush=True); break
        except urllib.error.HTTPError as e:
            print(f"key{idx} {m} HTTP {e.code}", e.read()[:160], flush=True)
        except Exception as e:
            print(f"key{idx} {m} ERR", str(e)[:120], flush=True)
