"""Rotation shim v2 (Nick Bilton/Ken Burns/Ben Burtt, 2026-12-20).
TTS: rewrite bundle *-tts model -> $TTS_WORKING_MODEL (probed flash-first)
before first attempt; on 402/403/429 rotate pool key instantly; 3 full-pool
exhaustions -> exit3 fail-fast (queue-rerun gate upstream, no 180s burn).
STOCK: money 50683573128 bg 31/50<38 exit46 - PEXELS/PIXABAY secrets absent
on this repo (empty env), bundle fell to keyless Openverse+Wikimedia and
parallel-burst 429'd both. Shim throttles stock hosts (1 req/1.1s/host,
serialized), sets descriptive UA (Wikimedia policy), retries 429/5xx with
backoff honoring Retry-After (cap 60s) across Pexels/Pixabay/Openverse/
Wikimedia - whichever source bundle picks gets rotated/backed-off, $0.
No key values logged. Inert elsewhere."""
import os,re,threading,time,urllib.request,urllib.error
_pool=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
_pool+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
_pool=[k for k in dict.fromkeys(_pool) if k]
_STOCK=("api.openverse.org","commons.wikimedia.org","upload.wikimedia.org","api.pexels.com","pixabay.com","images.pexels.com","cdn.pixabay.com")
_UA="fleet-render-probe/2.0 (educational video pipeline; contact via github lentjay-AI-tech)"
_orig=urllib.request.urlopen
_idx=[0]; _strikes=[0]; _limit=int(os.environ.get("TTS_POOL_EXHAUST_LIMIT","3"))
_lock=threading.Lock(); _last={}
def _throttle(host):
 with _lock:
  wait=_last.get(host,0)+1.1-time.time()
  if wait>0: time.sleep(wait)
  _last[host]=time.time()
def _stock(req,a,kw):
 host=urllib.request.urlparse(req.full_url).hostname or ""
 headers=dict(req.headers)
 if not any(k.lower()=="user-agent" for k in headers): headers["User-agent"]=_UA
 req=urllib.request.Request(req.full_url,data=req.data,headers=headers,method=req.get_method())
 for attempt in range(5):
  _throttle(host)
  try: return _orig(req,*a,**kw)
  except urllib.error.HTTPError as e:
   if e.code not in (429,500,502,503,504) or attempt==4: raise
   ra=e.headers.get("Retry-After") if e.headers else None
   delay=min(60,int(ra)) if ra and str(ra).isdigit() else min(60,5*(2**attempt))
   print(f"stock rotate/backoff {host} HTTP{e.code} attempt{attempt+1}/5 sleep{delay}s",flush=True)
   time.sleep(delay)
def _urlopen(req,*a,**kw):
 url=getattr(req,"full_url","") or ""
 host=urllib.request.urlparse(url).hostname or ""
 if any(host==h or host.endswith("."+h) for h in _STOCK): return _stock(req,a,kw)
 if "generativelanguage.googleapis.com" not in url or len(_pool)<=1: return _orig(req,*a,**kw)
 working=os.environ.get("TTS_WORKING_MODEL","")
 if working and "-tts" in url:
  new=re.sub(r"models/[^/:]+",f"models/{working}",url)
  if new!=url:
   headers=dict(req.headers)
   req=urllib.request.Request(new,data=req.data,headers=headers,method=req.get_method()); url=new
 last=None; codes=[]
 for attempt in range(len(_pool)):
  try:
   r=_orig(req,*a,**kw); _strikes[0]=0; return r
  except urllib.error.HTTPError as e:
   if e.code not in (402,403,429): raise
   codes.append(e.code); last=e
   if attempt==len(_pool)-1: break
   _idx[0]=(_idx[0]+1)%len(_pool)
   print(f"TTS rotate shim: HTTP{e.code} -> next pool key slot{_idx[0]}",flush=True)
   headers=dict(req.headers); headers["X-goog-api-key"]=_pool[_idx[0]]
   req=urllib.request.Request(url,data=req.data,headers=headers,method=req.get_method())
 _strikes[0]+=1
 print(f"TTS POOL EXHAUSTED strike {_strikes[0]}/{_limit}: all {len(_pool)} keys {codes}",flush=True)
 if _limit>0 and _strikes[0]>=_limit and os.environ.get("TTS_POOL_EXHAUST_EXIT","1")!="0":
  print("SEND_BACK TTS pool exhausted fail-fast; narration/bg cache artifact preserved for queued rerun resume.",flush=True)
  os._exit(3)
 raise last
urllib.request.urlopen=_urlopen
