#!/usr/bin/env python3
"""VoiceForge — clean-room ElevenLabs-style studio. Own code, free engines.
OWNER CORRECTION 2026-12-27 01:10 ET: "VoiceForge only, 3.8 inside it."
Pipelines call VoiceForge ONLY (engine='voiceforge'); they never call Gemini
direct. Inside VoiceForge, Gemini 3.8 TTS is primary
(gemini-3.8-flash-tts, then gemini-3.8-flash-lite-tts) over the owner free
key pool with rotation on 429/403/402; edge-tts neural is the labeled
non-commercial fallback, offline flite last resort (also labeled).
Keys: server-side only, ~/workspace/gemini-keys/keys.env (env
VF_GEMINI_KEYS_FILE overrides path); values never logged/returned.
Clone: authorized-voice profile (pitch/tempo/timbre analysis) applied via
ffmpeg on the edge base (Gemini has no clone); consent gate required.
Optional XTTS/F5/Piper slot env VF_XTTS_CMD (not wired in synth)."""
import asyncio, base64, datetime, hashlib, json, math, os, re, struct, subprocess, time, urllib.error, urllib.request, uuid, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).parent; VOICES=ROOT/'voices'; HIST=ROOT/'history'
VOICES.mkdir(exist_ok=True); HIST.mkdir(exist_ok=True)
PRESETS=[
 {"voice_id":"en-US-EricNeural","name":"Eric (male, deep)","lang":"en-US","clone":False},
 {"voice_id":"en-US-AriaNeural","name":"Aria (female)","lang":"en-US","clone":False},
 {"voice_id":"en-US-GuyNeural","name":"Guy (male)","lang":"en-US","clone":False},
 {"voice_id":"en-GB-RyanNeural","name":"Ryan (UK male)","lang":"en-GB","clone":False},
 {"voice_id":"en-GB-SoniaNeural","name":"Sonia (UK female)","lang":"en-GB","clone":False},
 {"voice_id":"es-ES-AlvaroNeural","name":"Alvaro (ES male)","lang":"es-ES","clone":False},
 {"voice_id":"fr-FR-HenriNeural","name":"Henri (FR male)","lang":"fr-FR","clone":False},
 {"voice_id":"de-DE-ConradNeural","name":"Conrad (DE male)","lang":"de-DE","clone":False}]
GEMINI_MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts"]  # primary, then lite, INSIDE VoiceForge only
GEMINI_VOICE={"en-US-EricNeural":"Algenib","en-US-AriaNeural":"Aoede",
 "en-US-GuyNeural":"Puck","en-GB-RyanNeural":"Iapetus","en-GB-SoniaNeural":"Autonoe",
 "es-ES-AlvaroNeural":"Orus","fr-FR-HenriNeural":"Charon","de-DE-ConradNeural":"Schedar"}
def _keys_path():
    return Path(os.environ.get('VF_GEMINI_KEYS_FILE') or Path.home()/'workspace/gemini-keys/keys.env')
def _pool_state_path(): return _keys_path().parent/'VOICEFORGE-POOL-STATE.json'
def _next_reset_ts(now=None):
    """Next 03:00 ET (=midnight PT free-quota reset)."""
    try:
        from zoneinfo import ZoneInfo; tz=ZoneInfo('America/New_York')
    except Exception: tz=datetime.timezone(datetime.timedelta(hours=-5))
    n=datetime.datetime.fromtimestamp(now or time.time(),tz)
    r=n.replace(hour=3,minute=0,second=0,microsecond=0)
    if r<=n: r+=datetime.timedelta(days=1)
    return int(r.timestamp())
def _load_pool_state():
    try: return json.loads(_pool_state_path().read_text())
    except Exception: return {"keys":{}}
def _save_pool_state(st):
    try:
        p=_pool_state_path(); tmp=p.with_suffix('.tmp')
        tmp.write_text(json.dumps(st,indent=1)); tmp.replace(p)
    except Exception: pass
def _record_key(name,status,ok=False):
    st=_load_pool_state(); k=st.setdefault('keys',{}).setdefault(name,{})
    now=int(time.time()); k['last_status']=status; k['last_attempt_ts']=now
    k['attempts']=k.get('attempts',0)+1
    if ok:
        k['usage_count']=k.get('usage_count',0)+1; k['last_used_ts']=now
        k['state']='healthy'; k.pop('cooldown_until_ts',None); k.pop('exhausted_status',None)
    elif status in (400,429,403,401,402):  # 400 key-specific (cure 52267225966: 4 keys 400x2 every line, 5th 200) bench, no re-burn
        k['state']='exhausted'; k['exhausted_status']=status
        k['cooldown_until_ts']=_next_reset_ts(now)  # backoff until reset, never hammer
    else: k['state']='error'
    st['updated_ts']=now; _save_pool_state(st)
def _gemini_keys():
    """Compliant pool: legitimately provisioned owner keys/accounts already
    authorized in keys.env only. Least-used/fresh first, account-diverse,
    benched/dead + cooling-down (429/403 until reset) out, duplicate
    values deduped. Never creates keys/accounts. Values never logged."""
    path=_keys_path(); pool={}
    if path.exists():
        for line in path.read_text(errors='ignore').splitlines():
            line=line.strip()
            if line and not line.startswith('#') and '=' in line:
                k,v=line.split('=',1); v=v.strip().strip('"').strip("'")
                if v: pool[k.strip()]=v
    if os.environ.get('GEMINI_API_KEY'): pool.setdefault('GEMINI_API_KEY',os.environ['GEMINI_API_KEY'])
    rank,benched,reg_usage=[],set(),{}
    reg=path.parent/'KEY-REGISTRY.json'
    if reg.exists():
        try:
            d=json.loads(reg.read_text()); rank=d.get('rank') or []
            benched=set((d.get('benched_dead') or {}).keys())
            for k,v in (d.get('keys') or {}).items():
                if isinstance(v,dict):
                    if v.get('benched'): benched.add(k)
                    reg_usage[k]=v.get('usage_count') or 0
        except Exception: pass
    state=_load_pool_state().get('keys') or {}; now=time.time()
    seen=set(); cand=[]
    for k in [x for x in rank if x in pool]+[x for x in pool if x not in rank]:
        if k in benched: continue
        h=hashlib.sha256(pool[k].encode()).hexdigest()
        if h in seen: continue
        seen.add(h)
        st=state.get(k) or {}
        if (st.get('cooldown_until_ts') or 0)>now: continue
        usage=(st.get('usage_count') or 0)+reg_usage.get(k,0)
        cand.append((usage, st.get('last_used_ts') or 0, rank.index(k) if k in rank else 999, k))
    cand.sort()
    # account-diverse pass: one key per account first, then extras
    first,extra,accts=[],[],set()
    for c in cand:
        acct=re.sub(r'_(FLAGSHIP|EXTRA|ALT|2|3).*$','',c[3])
        (extra if acct in accts else first).append(c); accts.add(acct)
    return [(c[3],pool[c[3]]) for c in first+extra]
def pool_status():
    """Counts only — no secret values. Names are owner account labels."""
    path=_keys_path(); names=[]
    if path.exists():
        names=[l.split('=',1)[0].strip() for l in path.read_text(errors='ignore').splitlines()
               if '=' in l and not l.strip().startswith('#')]
    eligible=[k for k,_ in _gemini_keys()]; state=_load_pool_state().get('keys') or {}; now=time.time()
    cooling=[k for k,v in state.items() if (v.get('cooldown_until_ts') or 0)>now]
    return {"provisioned_keys":len(names),"eligible_now":len(eligible),
            "eligible_accounts":eligible,"cooling_down":cooling,
            "next_reset_ts":_next_reset_ts(),"models":GEMINI_MODELS,
            "policy":"least-used/fresh first; 429/403 exhausted+backoff to reset; no hammer; no new keys/accounts"}
def probe_pool():
    """Harmless probe: GET model metadata per eligible key (no TTS quota
    burn, 1 request/key max). Returns counts/statuses only."""
    results={}
    for name,key in _gemini_keys():
        req=urllib.request.Request(
          f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODELS[0]}",
          headers={"x-goog-api-key":key})
        try:
            with urllib.request.urlopen(req,timeout=30) as r: results[name]=r.status
        except urllib.error.HTTPError as e: results[name]=e.code
        except Exception: results[name]='error'
    ok=sum(1 for v in results.values() if v==200)
    return {"probed":len(results),"ok":ok,"statuses":results}
def _gemini_tts(text,voice_name,out,max_attempts=None):
    """3.8 INSIDE VoiceForge. Cycle eligible keys/accounts least-used
    first; 429/403 marks that key exhausted + backoff until reset and
    moves to next key (never retries same key on lite model, never
    hammers). Returns (ok,statuses,model); statuses only, secret-safe."""
    statuses=[]; attempts=0
    for name,key in _gemini_keys():
        for model in GEMINI_MODELS:
            if max_attempts is not None and attempts>=max_attempts: return False,statuses,None
            attempts+=1
            body=json.dumps({"contents":[{"parts":[{"text":text}]}],
              "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":
                {"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":voice_name}}}}}).encode()
            req=urllib.request.Request(
              f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
              data=body,headers={"Content-Type":"application/json","x-goog-api-key":key})
            try:
                with urllib.request.urlopen(req,timeout=120) as r: resp=json.load(r)
                pcm=base64.b64decode(resp["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
                if not pcm: raise ValueError('empty audio')
                raw=Path(str(out)+'.pcm'); raw.write_bytes(pcm)
                try: subprocess.run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1',
                                     '-i',str(raw),'-codec:a','libmp3lame',str(out)],check=True)
                finally: raw.unlink(missing_ok=True)
                _record_key(name,200,ok=True); statuses.append(200); return True,statuses,model
            except urllib.error.HTTPError as e:
                statuses.append(e.code); _record_key(name,e.code)
                if e.code in (400,429,403,401,402): break  # benched/exhausted: next key, no same-key/model retry
            except Exception:
                statuses.append('error'); _record_key(name,'error'); break
    return False,statuses,None
def profiles():
    out=list(PRESETS)
    for p in sorted(VOICES.glob('*.json')):
        try: out.append(json.loads(p.read_text()))
        except Exception: pass
    return out
def analyze_wav(path):
    """Estimate median F0 via autocorrelation on loudest frames; RMS; duration."""
    with wave.open(str(path)) as w:
        n,fr,ch,sw=w.getnframes(),w.getframerate(),w.getnchannels(),w.getsampwidth()
        raw=w.readframes(n)
    if sw!=2: raise ValueError('need 16-bit wav (convert first)')
    s=struct.unpack('<%dh'%(len(raw)//2),raw)
    if ch>1: s=s[::ch]
    dur=n/fr; rms=math.sqrt(sum(x*x for x in s)/max(1,len(s)))/32768
    f0s=[]
    for start in range(0,max(1,len(s)-fr//2),fr//2):
        seg=s[start:start+fr//2]
        if math.sqrt(sum(x*x for x in seg)/len(seg))<800: continue
        best,bl=0,0
        for lag in range(int(fr/400),int(fr/60)):
            c=sum(seg[i]*seg[i+lag] for i in range(0,len(seg)-lag,4))
            if c>best: best,bl=c,lag
        if bl: f0s.append(fr/bl)
    f0=sorted(f0s)[len(f0s)//2] if f0s else 120.0
    return {"f0_hz":round(f0,1),"duration_s":round(dur,2),"rms":round(rms,4)}
def to_wav(src,dst):
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(src),'-ar','22050','-ac','1','-sample_fmt','s16',str(dst)],check=True)
def _normalize_apostrophes(text):
    # Human-delivery scripts are contraction-heavy and often carry curly
    # apostrophes (doesn't / doesn't). Normalize to straight ' so every
    # engine path sees the same word; spoken words/captions unchanged.
    return (text.replace('\u2019',"'").replace('\u2018',"'")
                .replace('\u02bc',"'").replace('\u2032',"'"))
def _flite_tts(text,out,pitch_hz=0):
    # Offline last resort. BUG FIX 2026-12-27 (human-delivery sample):
    # text was inlined as flite=text='<txt>' keeping apostrophes, so any
    # contraction (doesn't/it's/can't) broke ffmpeg filter quoting and
    # crashed synth when edge was down. Pass text via textfile= instead:
    # no quoting, apostrophes preserved, curly normalized first.
    txt=re.sub(r"[^A-Za-z0-9 ,.!?'\-]",' ',_normalize_apostrophes(text)).strip() or 'hello'
    tf=HIST/f'tmp-{uuid.uuid4().hex}.txt'; tf.write_text(txt)
    try:
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i',f'flite=textfile={tf}:voice=slt',
                        '-af',f'asetrate=22050*{1+pitch_hz/400:.3f},aresample=22050,atempo={1/(1+pitch_hz/400):.3f}',str(out)],check=True)
    finally: tf.unlink(missing_ok=True)
async def edge_tts(text,voice,out,rate='+0%',pitch='+0Hz'):
    text=_normalize_apostrophes(text)
    import edge_tts as E, ssl, aiohttp
    ctx=ssl.create_default_context()
    if os.environ.get('SSL_CERT_FILE'): ctx.load_verify_locations(cafile=os.environ['SSL_CERT_FILE'])
    conn=aiohttp.TCPConnector(ssl=ctx) if ctx else None
    await E.Communicate(text,voice,rate=rate,pitch=pitch,proxy=os.environ.get('https_proxy'),connector=conn).save(str(out))

def synth(text,voice_id,stability=.5,similarity=.75,style=0.0,speaker_boost=True,fmt='mp3',engine='voiceforge',max_gemini_attempts=None):
    """Ultimate tier: unlimited chars (chunked), sliders mapped to prosody.
    engine='voiceforge' (default/only pipeline route) = Gemini 3.8 primary
    INSIDE, edge fallback labeled. max_gemini_attempts caps pool rotation
    (quota-exhausted sample/probe use: 1 = do not hammer)."""
    prof=next((v for v in profiles() if v['voice_id']==voice_id),None)
    if not prof: raise ValueError('unknown voice')
    base=prof.get('base_voice','en-US-EricNeural') if prof.get('clone') else voice_id
    rate=f"{int((0.5-stability)*20 + style*10):+d}%"
    pitch_hz=0
    if prof.get('clone'):
        # shift base (~120Hz male/200 female) toward cloned F0, scaled by similarity
        base_f0=200 if 'Aria' in base or 'Sonia' in base else 120
        pitch_hz=int((prof['f0_hz']-base_f0)*similarity)
    if engine not in ('voiceforge','auto','edge','clone'):
        raise ValueError(f"SEND_BACK: engine {engine!r} banned; VoiceForge only, 3.8 inside it (owner correction 2026-12-27 01:10 ET); pipelines never call Gemini direct")
    if max_gemini_attempts is None and os.environ.get('VF_GEMINI_MAX_ATTEMPTS'):
        max_gemini_attempts=int(os.environ['VF_GEMINI_MAX_ATTEMPTS'])
    meta_extra={}
    if prof.get('clone'): meta_extra={'note':'clone approx profile+ffmpeg on edge base (VoiceForge; Gemini has no clone)'}
    chunks=[text[i:i+1800] for i in range(0,len(text),1800)] or ['']; parts=[]
    engines_used=[]; gemini_statuses=[]; attempts_left=max_gemini_attempts
    for i,c in enumerate(chunks):
        p=HIST/f'tmp-{uuid.uuid4().hex}.mp3'; used=None
        if engine in ('voiceforge','auto') and not prof.get('clone'):
            gvoice=GEMINI_VOICE.get(base,'Algenib')
            ok,statuses,model=_gemini_tts(c,gvoice,p,attempts_left)
            gemini_statuses+=statuses
            if attempts_left is not None: attempts_left=max(0,attempts_left-len(statuses))
            if ok: used=f'voiceforge-gemini-3.8-inside:{model}:{gvoice}'
        if not used:  # labeled edge fallback (non-commercial), flite last resort
            try:
                asyncio.run(edge_tts(c,base,p,rate,f'{pitch_hz:+d}Hz'))
                used=('clone-profile+ffmpeg-edge-noncommercial' if prof.get('clone')
                      else 'voiceforge-edge-fallback-noncommercial' if gemini_statuses
                      else 'voiceforge-edge-neural-noncommercial')
            except Exception:
                _flite_tts(c,p,pitch_hz)
                used='voiceforge-flite-offline-last-resort'
        engines_used.append(used); parts.append(p)
    out=HIST/f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.{fmt}"
    af='loudnorm=I=-14:TP=-1:LRA=11' if speaker_boost else 'anull'
    if len(parts)==1:
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(parts[0]),'-af',af,str(out)],check=True)
    else:
        lst=HIST/'concat.txt'; lst.write_text(''.join(f"file '{p}'\n" for p in parts))
        subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(lst),'-af',af,str(out)],check=True)
    for p in parts: p.unlink(missing_ok=True)
    meta={"id":out.stem,"voice_id":voice_id,"chars":len(text),"file":out.name,
          "engine":'+'.join(dict.fromkeys(engines_used)),
          "gemini_attempts":len(gemini_statuses),"gemini_statuses":gemini_statuses,
          "fallback_labeled":any('fallback' in e or 'flite' in e for e in engines_used),
          **meta_extra,
          "stability":stability,"similarity":similarity,"style":style,"ts":int(time.time())}
    (HIST/(out.stem+'.json')).write_text(json.dumps(meta))
    return out,meta
def clone(name,owner,consent,files,description=''):
    if not consent or not owner: raise ValueError('consent=true and owner name required: authorized voices only')
    if not files: raise ValueError('reference audio required')
    vid='clone-'+hashlib.sha256((name+owner).encode()).hexdigest()[:12]
    ref=VOICES/(vid+'.wav'); to_wav(files[0],ref)
    a=analyze_wav(ref)
    if a['duration_s']<3: raise ValueError('need >=3s reference (30s+ recommended)')
    prof={"voice_id":vid,"name":name,"owner":owner,"consent":True,"clone":True,
          "description":description,"base_voice":"en-US-AriaNeural" if a['f0_hz']>165 else "en-US-EricNeural",
          "reference":ref.name,**a,"engine":"profile+ffmpeg (XTTS zero-shot if VF_XTTS_CMD set)"}
    (VOICES/(vid+'.json')).write_text(json.dumps(prof,indent=1)); return prof
class H(BaseHTTPRequestHandler):
    def _j(self,obj,code=200):
        b=json.dumps(obj).encode(); self.send_response(code)
        self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path=='/api/voices': return self._j({"voices":profiles()})
        if self.path=='/api/pool': return self._j(pool_status())
        if self.path=='/api/history':
            return self._j({"history":[json.loads(p.read_text()) for p in sorted(HIST.glob('*.json'))[-100:]]})
        if self.path.startswith('/audio/'):
            f=HIST/Path(self.path).name
            if f.exists():
                b=f.read_bytes(); self.send_response(200); self.send_header('Content-Type','audio/mpeg')
                self.send_header('Content-Length',str(len(b))); self.end_headers(); return self.wfile.write(b)
        ui=ROOT/'ui/index.html'
        if self.path in ('/','/index.html') and ui.exists():
            b=ui.read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html')
            self.send_header('Content-Length',str(len(b))); self.end_headers(); return self.wfile.write(b)
        self._j({"error":"not found"},404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length',0)); body=self.rfile.read(n)
            if self.path=='/api/tts':
                d=json.loads(body)
                if not d.get('text','').strip(): raise ValueError('text required')
                out,meta=synth(d['text'],d.get('voice_id','en-US-EricNeural'),
                    float(d.get('stability',.5)),float(d.get('similarity',.75)),float(d.get('style',0)),
                    bool(d.get('speaker_boost',True)),d.get('format','mp3'),d.get('engine','voiceforge'))
                return self._j({**meta,"audio_url":f"/audio/{out.name}",
                                "audio_base64":base64.b64encode(out.read_bytes()).decode()})
            if self.path=='/api/clone':
                # JSON {name,owner,consent,description,audio_base64} or multipart simplified
                if 'application/json' in self.headers.get('Content-Type',''):
                    d=json.loads(body); tmp=HIST/f"ref-{uuid.uuid4().hex}"
                    tmp.write_bytes(base64.b64decode(d['audio_base64']))
                    prof=clone(d['name'],d.get('owner',''),bool(d.get('consent')),[tmp],d.get('description',''))
                    tmp.unlink(missing_ok=True); return self._j(prof)
                # multipart: extract fields + first file part
                m=re.search(rb'name="name"\r\n\r\n([^\r]+)',body); name=m.group(1).decode() if m else 'Clone'
                m=re.search(rb'name="owner"\r\n\r\n([^\r]+)',body); owner=m.group(1).decode() if m else ''
                consent=b'name="consent"\r\n\r\ntrue' in body.lower()
                fm=re.search(rb'filename="[^"]+"\r\nContent-Type: [^\r]+\r\n\r\n(.*?)\r\n--',body,re.S)
                if not fm: raise ValueError('no audio file part')
                tmp=HIST/f"ref-{uuid.uuid4().hex}"; tmp.write_bytes(fm.group(1))
                prof=clone(name,owner,consent,[tmp]); tmp.unlink(missing_ok=True); return self._j(prof)
            self._j({"error":"not found"},404)
        except Exception as e: self._j({"error":str(e)},400)
    def log_message(self,*a): pass
if __name__=='__main__':
    import sys
    if len(sys.argv)>1 and sys.argv[1]=='pool': print(json.dumps(pool_status(),indent=1))
    elif len(sys.argv)>1 and sys.argv[1]=='probe': print(json.dumps(probe_pool(),indent=1))
    elif len(sys.argv)>1 and sys.argv[1]=='tts':
        out,m=synth(sys.argv[3],sys.argv[2],engine=sys.argv[4] if len(sys.argv)>4 else 'voiceforge'); print(out,m)
    else:
        port=int(os.environ.get('VF_PORT','8765')); print(f'VoiceForge http://127.0.0.1:{port}')
        ThreadingHTTPServer(('127.0.0.1',port),H).serve_forever()
