import os, json, urllib.request, urllib.error
keys=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]+[os.environ.get("GEMINI_API_KEY","")]
for idx,k in enumerate([x for x in keys if x],1):
    try:
        r=json.load(urllib.request.urlopen("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100&key="+k,timeout=30))
        names=[m["name"].replace("models/","") for m in r.get("models",[]) if "generateContent" in m.get("supportedGenerationMethods",[])]
        print(f"key{idx} OK models:", [n for n in names if "flash" in n][:20], flush=True)
    except urllib.error.HTTPError as e:
        print(f"key{idx} HTTP {e.code}", e.read()[:200], flush=True)
    except Exception as e:
        print(f"key{idx} ERR", str(e)[:150], flush=True)
