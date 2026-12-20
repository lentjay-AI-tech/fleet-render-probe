"""TTS key-rotation shim (reliability 2026-12-20). Long episodes exhaust one
key mid-run (Chronos ep06 group3 429 after probe-selected key). Bundle scripts
read single GEMINI_API_KEY and retry same key. This sitecustomize wraps
urllib.request.urlopen: on 402/403/429 from generativelanguage, swap
x-goog-api-key to next pool key (GEMINI_KEYS_ENV) and retry, pool-size times.
No key values logged. Inert for all other requests."""
import os, urllib.request, urllib.error
_pool=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
_pool=[k for k in dict.fromkeys(_pool) if k]
if len(_pool)>1:
    _orig=urllib.request.urlopen
    _idx=[0]
    def _urlopen(req,*a,**kw):
        url=getattr(req,"full_url","") or ""
        if "generativelanguage.googleapis.com" not in url:
            return _orig(req,*a,**kw)
        last=None
        for attempt in range(len(_pool)):
            try:
                return _orig(req,*a,**kw)
            except urllib.error.HTTPError as e:
                if e.code not in (402,403,429) or attempt==len(_pool)-1:
                    raise
                last=e; _idx[0]=(_idx[0]+1)%len(_pool)
                print(f"TTS rotate shim: HTTP{e.code} -> next pool key slot{_idx[0]}",flush=True)
                headers=dict(req.headers); headers["X-goog-api-key"]=_pool[_idx[0]]
                req=urllib.request.Request(url,data=req.data,headers=headers,method=req.get_method())
        raise last
    urllib.request.urlopen=_urlopen
