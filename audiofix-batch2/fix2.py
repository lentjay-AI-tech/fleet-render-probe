#!/usr/bin/env python3
"""Audio hole/LUFS fix: room-tone bed in digital-zero holes + gain/limiter to -14 LUFS TP<=-1.
Timing untouched (A/V sync + caption word timings preserved). Video stream copied (-an rebuild, single mux)."""
import json, subprocess, sys, os, hashlib, re
import numpy as np

W = os.environ.get('WORK', os.path.expanduser('~/workspace/adfix-work/batch2'))
YT = os.environ.get('YTDLP','/tmp/adfix/venv/bin/yt-dlp')

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[:3]} rc={r.returncode} {r.stderr[-800:]}")
    return r

def measure(path):
    r = subprocess.run(['ffmpeg','-i',path,'-vn','-af','loudnorm=I=-14:TP=-1:LRA=11:print_format=json','-f','null','-'],
                       capture_output=True, text=True)
    m = re.search(r'\{\s*"input_i".*?\}', r.stderr, re.S)
    d = json.loads(m.group(0))
    return float(d['input_i']), float(d['input_tp'])

def holes(path, thresh_db=-60.0, min_s=0.5):
    """10ms windows, max < thresh, merged >=min_s, interior only (edge silence excluded)."""
    r = subprocess.run(['ffmpeg','-v','error','-i',path,'-vn','-ac','1','-ar','16000','-f','s16le','-'],
                       capture_output=True)
    x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)/32768.0
    win = 160
    n = len(x)//win
    peak = np.max(np.abs(x[:n*win].reshape(n,win)), axis=1)
    silent = peak < 10**(thresh_db/20)
    out=[]; i=0
    while i < n:
        if silent[i]:
            j=i
            while j<n and silent[j]: j+=1
            a,b = i*0.01, j*0.01
            if b-a >= min_s and a > 0.3 and b < n*0.01-0.3:
                out.append([round(a,2),round(b,2)])
            i=j
        else: i+=1
    return out, round(n*0.01,2)

CLIENTS=[None,'android_vr','tv','ios','web_safari','mweb']
def yt(args):
    """Root-cause fix 2026-12-22: runner IP bot-check on default client (run 50997311756).
    Try player clients in order; first success wins. No cookies fabricated."""
    last=None
    for c in CLIENTS:
        cmd=[YT,'--no-check-certificates','--js-runtimes','node','--remote-components','ejs:github','-N','4','--no-playlist']
        if c: cmd+=['--extractor-args',f'youtube:player_client={c}']
        try:
            r=run(cmd+args); print('yt client',c or 'default','OK',flush=True); return r
        except Exception as e:
            last=e; print('yt client',c or 'default','fail',str(e)[-160:],flush=True)
    raise last

def fetch(vid):
    base = f'{W}/{vid}'
    if not os.path.exists(base+'.info.json'):
        yt(['--write-auto-subs','--sub-lang','en-orig,en',
             '--sub-format','json3','--skip-download','--write-info-json','--write-thumbnail',
             '--convert-thumbnails','jpg','-o',base+'.%(ext)s',f'https://www.youtube.com/watch?v={vid}'])
    # audio 140 else bestaudio
    if not any(os.path.exists(base+f'.audio.{e}') for e in ('m4a','webm','opus')):
        try: yt(['-f','140','-o',base+'.audio.%(ext)s',f'https://www.youtube.com/watch?v={vid}'])
        except Exception: yt(['-f','bestaudio','-o',base+'.audio.%(ext)s',f'https://www.youtube.com/watch?v={vid}'])
    import glob as _g
    if not _g.glob(base+'.video.*'):
        for f in ('399','398','137','136','bv*[height<=1080][ext=mp4]','bv*[height<=1080]'):
            try:
                yt(['-f',f,'-o',base+'.video.%(ext)s',f'https://www.youtube.com/watch?v={vid}'])
                if _g.glob(base+'.video.*'): break
            except Exception as e: print('fmt',f,'fail',str(e)[:200],flush=True)
    audio = next(base+f'.audio.{e}' for e in ('m4a','webm','opus') if os.path.exists(base+f'.audio.{e}'))
    import glob as _g; vids=sorted(_g.glob(base+'.video.*')); assert vids,'no video format fetched'; return base, audio, vids[0]

def bed_fill(audio, hole_list, gain_db, out_wav):
    """Add lowpassed pink-ish room tone only inside holes, 120ms raised-cosine fades.
    Post-gain bed RMS target -52 dBFS (faint room tone, above -60 hole threshold)."""
    raw = out_wav+'.raw'
    run(['ffmpeg','-v','error','-y','-i',audio,'-ac','2','-ar','48000','-f','s16le',raw])
    x = np.memmap(raw, dtype=np.int16, mode='r+').reshape(-1,2)
    sr=48000; rng=np.random.default_rng(7)
    bed_rms = 10**((-52.0-gain_db)/20)
    for a,b in hole_list:
        i0,i1=int(a*sr),min(int(b*sr),len(x))
        if i1<=i0: continue
        seg = rng.standard_normal((i1-i0,2)).astype(np.float32)
        # 1-pole lowpass x2 (room tone, no hiss)
        from scipy.signal import lfilter
        for _ in range(2):
            seg=lfilter([0.08],[1,-0.92],seg,axis=0).astype(np.float32)
        rms=np.sqrt(np.mean(seg**2))+1e-12
        seg *= bed_rms/rms
        fade=min(int(0.12*sr),(i1-i0)//2)
        env=np.ones(i1-i0,dtype=np.float32)
        if fade>0:
            t=np.linspace(0,np.pi,fade,dtype=np.float32)
            env[:fade]=0.5-0.5*np.cos(t); env[-fade:]=0.5+0.5*np.cos(t)
        x[i0:i1]=np.clip(x[i0:i1].astype(np.float32)+seg*env[:,None]*32767,-32768,32767).astype(np.int16)
    x.flush(); del x
    run(['ffmpeg','-v','error','-y','-f','s16le','-ar','48000','-ac','2','-i',raw,'-c:a','flac',out_wav])
    os.remove(raw)

def srt_from_json3(vid):
    import glob as _g; _c=sorted(_g.glob(f'{W}/{vid}*.json3')); assert _c,'no captions'; cap=json.load(open(_c[0]))
    words=[]
    for e in cap['events']:
        for s in e.get('segs',[]):
            w=s.get('utf8','').strip()
            if w: words.append(((e['tStartMs']+s.get('tOffsetMs',0))/1000,w))
    cues=[]; cur=[]; start=None
    for i,(t,w) in enumerate(words):
        if start is None: start=t
        cur.append(w)
        nxt = words[i+1][0] if i+1<len(words) else t+1.5
        if len(cur)>=7 or w.endswith(('.', '?', '!')) or nxt-t>1.2:
            cues.append((start, max(nxt-0.05, t+0.4), ' '.join(cur))); cur=[]; start=None
    if cur: cues.append((start, start+2, ' '.join(cur)))
    def ts(s):
        h=int(s//3600); m=int(s%3600//60); sec=s%60
        return f'{h:02d}:{m:02d}:{sec:06.3f}'.replace('.',',')
    out='\n'.join(f'{i+1}\n{ts(a)} --> {ts(b)}\n{txt}\n' for i,(a,b,txt) in enumerate(cues))
    open(f'{W}/{vid}.fixed.srt','w').write(out)
    instr=[w for t,w in words if w.lower().strip('.,') in ('cue','sfx','b-roll','voiceover','narration:','[music]')]
    return {'words':len(words),'cues':len(cues),'last_word_t':words[-1][0] if words else None,
            'instruction_tokens':instr[:10],'tail_words':' '.join(w for t,w in words[-80:]),'head_words':' '.join(w for t,w in words[:40])}

def fix(vid):
    base,audio,video = fetch(vid)
    info=json.load(open(base+'.info.json'))
    lufs0,tp0 = measure(audio); h0,dur = holes(audio)
    print(vid,'before LUFS',lufs0,'TP',tp0,'holes',len(h0),round(sum(b-a for a,b in h0),2),'dur',dur,flush=True)
    gain = -14.0 - lufs0
    bed_wav = base+'.bed.flac'
    if not os.path.exists(bed_wav): bed_fill(audio,h0,gain,bed_wav)
    fixed = base+'.fixed.mp4'
    limit=0.84
    for attempt in range(6):
        af=f'volume={gain:.2f}dB,aresample=192000,alimiter=limit={limit:.3f}:attack=2:release=50:level=false,aresample=48000'
        run(['ffmpeg','-v','error','-y','-i',video,'-i',bed_wav,'-map','0:v:0','-map','1:a:0',
             '-c:v','copy','-af',af,'-c:a','aac','-b:a','192k','-ar','48000',
             '-movflags','+faststart','-metadata',f"title={info['title']}",fixed])
        lufs1,tp1 = measure(fixed); h1,dur1 = holes(fixed)
        print(' attempt',attempt,'gain',round(gain,2),'LUFS',lufs1,'TP',tp1,'holes',len(h1),flush=True)
        if abs(lufs1+14.0)<=0.3 and tp1<=-1.0: break
        if tp1>-1.0: limit*=10**((-1.2-tp1)/20)
        gain += (-14.0-lufs1)
    sha=hashlib.sha256(open(fixed,'rb').read()).hexdigest()
    cap=srt_from_json3(vid)
    res={'video_id':vid,'title':info['title'],'channel':info.get('channel'),'channel_id':info.get('channel_id'),
      'duration_s':dur,'before':{'lufs':lufs0,'tp':tp0,'holes':len(h0),'hole_s':round(sum(b-a for a,b in h0),2),'hole_list':h0},
      'after':{'lufs':lufs1,'tp':tp1,'holes':len(h1),'hole_s':round(sum(b-a for a,b in h1),2),'hole_list':h1},
      'gain_db':round(gain,2),'fixed_file':fixed,'sha256':sha,'size_mb':round(os.path.getsize(fixed)/1e6,2),
      'captions':cap,'description':info.get('description'),'tags':info.get('tags'),
      'category':(info.get('categories') or [None])[0]}
    json.dump(res,open(base+'.fix.json','w'),indent=1)
    print(json.dumps({k:res[k] for k in ('video_id','before','after','sha256','size_mb','captions')},indent=1))
    return res

if __name__=='__main__':
    for vid in sys.argv[1:]: fix(vid)
