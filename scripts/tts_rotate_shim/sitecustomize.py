"""TTS key-rotation shim (reliability 2026-12-20, fail-fast update Gene Dodaro seat).
Wraps urllib.request.urlopen: on 402/403/429 from generativelanguage, swap
x-goog-api-key to next pool key (GEMINI_KEYS_ENV + GEMINI_KEY_1..8) and retry,
pool-size times. FAIL-FAST: 3 consecutive requests where EVERY pool key returns
402/403/429 (Chronos Ep06 group10 burned 7 attempts x 180s backoff = ~9min wasted
after pool already proven dead) -> print SEND_BACK and os._exit(3) immediately,
no bundle backoff loop. 3 strikes lets bundle try flash/pro/3.1 model fallbacks
once each before exit. Success resets strikes. TTS_POOL_EXHAUST_EXIT=0 disables.
No key values logged. Inert for all other requests."""
import os, urllib.request, urllib.error
_pool=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
_pool+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
_pool=[k for k in dict.fromkeys(_pool) if k]
if len(_pool)>1:
    _orig=urllib.request.urlopen
    _idx=[0]; _strikes=[0]
    _limit=int(os.environ.get("TTS_POOL_EXHAUST_LIMIT","3"))
    def _urlopen(req,*a,**kw):
        url=getattr(req,"full_url","") or ""
        if "generativelanguage.googleapis.com" not in url:
            return _orig(req,*a,**kw)
        last=None; codes=[]
        for attempt in range(len(_pool)):
            try:
                r=_orig(req,*a,**kw); _strikes[0]=0; return r
            except urllib.error.HTTPError as e:
                if e.code not in (402,403,429):
                    raise
                codes.append(e.code); last=e
                if attempt==len(_pool)-1:
                    break
                _idx[0]=(_idx[0]+1)%len(_pool)
                print(f"TTS rotate shim: HTTP{e.code} -> next pool key slot{_idx[0]}",flush=True)
                headers=dict(req.headers); headers["X-goog-api-key"]=_pool[_idx[0]]
                req=urllib.request.Request(url,data=req.data,headers=headers,method=req.get_method())
        _strikes[0]+=1
        print(f"TTS POOL EXHAUSTED strike {_strikes[0]}/{_limit}: all {len(_pool)} keys {codes}",flush=True)
        if _limit>0 and _strikes[0]>=_limit and os.environ.get("TTS_POOL_EXHAUST_EXIT","1")!="0":
            print("SEND_BACK TTS pool exhausted fail-fast: no backoff retries. Wait quota reset / rotate free keys ($0, never pay). Synthesized groups preserved in run artifact for resume.",flush=True)
            os._exit(3)
        raise last
    urllib.request.urlopen=_urlopen
