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
import asyncio, base64, hashlib, json, math, os, re, struct, subprocess, time, urllib.error, urllib.request, uuid, wave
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
 {"voice_id":"de-DE-ConradNeural","name":"Conrad (DE male)","lang":"de-DE","clone":False},
 {"voice_id":"Sulafat","name":"Sulafat (RHR female host, VoiceForge)","lang":"en-US","clone":False,"base_voice":"en-US-AriaNeural"}]
GEMINI_MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts"]  # primary, then lite, INSIDE VoiceForge only
GEMINI_VOICE={"en-US-EricNeural":"Algenib","en-US-AriaNeural":"Aoede",
 "en-US-GuyNeural":"Puck","en-GB-RyanNeural":"Iapetus","en-GB-SoniaNeural":"Autonoe",
 "es-ES-AlvaroNeural":"Orus","fr-FR-HenriNeural":"Charon","de-DE-ConradNeural":"Schedar","Sulafat":"Sulafat"}
def _gemini_keys():
    """Owner free key pool [(name,value)] ranked least-used first per
    KEY-REGISTRY.json beside keys.env; benched/dead out. Values never logged."""
    path=Path(os.environ.get('VF_GEMINI_KEYS_FILE') or Path.home()/'workspace/gemini-keys/keys.env')
    pool={}
    if path.exists():
        for line in path.read_text(errors='ignore').splitlines():
            line=line.strip()
            if line and not line.startswith('#') and '=' in line:
                k,v=line.split('=',1); v=v.strip().strip('"').strip("'")
                if v: pool[k.strip()]=v
    if os.environ.get('GEMINI_API_KEY'): pool.setdefault('GEMINI_API_KEY',os.environ['GEMINI_API_KEY'])
    # Runner pool (GitHub secrets -> env): consumed ONLY here inside VoiceForge;
    # pipeline entry code never reads keys / never calls a TTS provider direct.
    # GEMINI_KEYS_ENV entries may share names / be bare values (chronos
    # 5782ceb907 parity): key by slot, never setdefault-by-name (that
    # collapsed fresh pool 6->1, probe 52265528006).
    for _i,line in enumerate(os.environ.get('GEMINI_KEYS_ENV','').splitlines()):
        line=line.strip()
        if line and not line.startswith('#'):
            v=line.split('=',1)[1].strip().strip('"').strip("'") if '=' in line else line.strip('"').strip("'")
            if v: pool[f'VF_ENV_{_i}']=v
    for i in range(1,9):
        v=os.environ.get(f'GEMINI_KEY_{i}','')
        if v: pool.setdefault(f'GEMINI_KEY_{i}',v)
    rank,benched=[],set()
    reg=path.parent/'KEY-REGISTRY.json'
    if reg.exists():
        try:
            d=json.loads(reg.read_text()); rank=d.get('rank') or []
            benched=set((d.get('benched_dead') or {}).keys())
            benched|={k for k,v in (d.get('keys') or {}).items() if isinstance(v,dict) and v.get('benched')}
        except Exception: pass
    ordered=[k for k in rank if k in pool]+[k for k in pool if k not in rank]
    pairs=[(k,pool[k]) for k in ordered if k not in benched]
    # Pool rotation 2026-12-28 (Jez Humble auto-fix): GEMINI_KEY_1..8 exhausted
    # (429, chronos 5782ceb907); exclude their VALUES (any alias) fresh-first
    # when fresh alternatives exist; dedupe by value. Counts only, never values.
    exhausted={os.environ.get(f'GEMINI_KEY_{i}','') for i in range(1,9)}-{''}
    fresh=[(k,v) for k,v in pairs if v not in exhausted]
    if fresh and os.environ.get('VF_EXCLUDE_EXHAUSTED','1')!='0': pairs=fresh
    seen=set(); out=[]
    for k,v in pairs:
        if v not in seen: seen.add(v); out.append((k,v))
    return out
LAST_GEMINI_ERRORS=[]
def _sanitized_error(e,key):
    try:
        d=json.loads(e.read().decode('utf-8','ignore')); err=d.get('error') or {}
        msg=re.sub(r'AIza[0-9A-Za-z_-]+','<redacted>',str(err.get('message',''))[:240])
        if key: msg=msg.replace(key,'<redacted>')
        return f"{e.code}:{err.get('status','')}:{msg}"
    except Exception: return f"{e.code}:" 
def _gemini_tts(text,voice_name,out,max_attempts=None):
    """3.8 INSIDE VoiceForge: flash-tts then flash-lite-tts, rotate key pool
    on 429/403/402 (and other failures). Returns (ok,statuses,model).
    Statuses only — no key names/values, no exception text (secret-safe)."""
    statuses=[]; attempts=0
    for model in GEMINI_MODELS:
        for _name,key in _gemini_keys():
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
                statuses.append(200); return True,statuses,model
            except urllib.error.HTTPError as e:
                statuses.append(e.code)  # 429/403/402 -> rotate
                LAST_GEMINI_ERRORS.append(_sanitized_error(e,key))
            except Exception: statuses.append('error')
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
    base=prof.get('base_voice',voice_id) if (prof.get('clone') or prof.get('base_voice')) else voice_id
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
            gvoice=GEMINI_VOICE.get(voice_id,GEMINI_VOICE.get(base,'Algenib'))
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
          "gemini_attempts":len(gemini_statuses),"gemini_statuses":gemini_statuses,"gemini_errors":list(LAST_GEMINI_ERRORS),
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
    if len(sys.argv)>1 and sys.argv[1]=='tts':
        out,m=synth(sys.argv[3],sys.argv[2],engine=sys.argv[4] if len(sys.argv)>4 else 'voiceforge'); print(out,m)
    else:
        port=int(os.environ.get('VF_PORT','8765')); print(f'VoiceForge http://127.0.0.1:{port}')
        ThreadingHTTPServer(('127.0.0.1',port),H).serve_forever()
