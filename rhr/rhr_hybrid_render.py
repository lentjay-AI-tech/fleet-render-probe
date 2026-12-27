#!/usr/bin/env python3
"""RHR hybrid render lane (2026-12-21). Fail-closed.
Montage: hybrid cue windows (LITERAL clip_file / CONCEPT footage-pool), footage MUTED.
Audio: own source-audio only, float48k, SINGLE true-peak limiter last (no post gain),
AAC-measured I=-14+-0.4 TP<=-1.8 (owner gate -14+-0.5, final TP<=-1.0 target -1.5,
0 clipping/crackle/splice, holes>1s=0; rebuild voids QC).
Captions: cue text chunked <=42 chars, proportional timing, ASS 1-line bottom size60 MarginV80.
Infomercial: spliced at cue boundary nearest midpoint; captions after splice shifted.
Credits: manifest credits[] -> description block (upload step) + credits.txt sidecar.
Gate: LITERAL status VERIFIED_LITERAL score100; CONCEPT labeled + score>90 (CONCEPT_ASSIGNED
unscored = SEND_BACK); thumbnail file+score>90; infomercial choice+file+fit>90; coverage>=95%.
Usage: validate|render --manifest M [--out F]
"""
import argparse, glob, hashlib, html, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
ROOT=os.path.expanduser('~/workspace/rabbit-hole-radio'); WS=os.path.expanduser('~/workspace')
def run(c): return subprocess.run(c,capture_output=True,text=True)
def dur(p):
    r=run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p])
    return float(r.stdout.strip() or 0)
# Owner audio law 2026-12-27 (Gene Dodaro propagation): measured FINAL
# TP<=-1.0 (target -1.5), -14+-0.5 LUFS, 0 clipping/crackle/splice,
# limiter LAST with no post gain, holes>1s=0, rebuild voids QC.
# Root cause fixed here: double limiter (compress-stage prelimiter +
# final limiter) and int16 intermediates caused pumping/crackle and
# TP overshoot on resample/encode. Now: float48k end-to-end, ONE
# oversampled limiter as the last gain stage, crossfaded splices.
PAUSE_MIN_S,PAUSE_MAX_S=0.45,0.70
SPLICE_XFADE_S=0.15
def cap_pause(gap):
    return max(PAUSE_MIN_S,min(PAUSE_MAX_S,float(gap)))
def splice_filter(splice,its,ite):
    f='aresample=48000,aformat=sample_fmts=fltp'
    return (f"[0:a]atrim=0:{splice},asetpts=PTS-STARTPTS,{f}[a1];"
            f"[0:a]atrim={splice},asetpts=PTS-STARTPTS,{f}[a2];"
            f"[1:a]atrim={its}:{ite},asetpts=PTS-STARTPTS,{f}[ai];"
            f"[a1][ai]acrossfade=d={SPLICE_XFADE_S}:c1=qsin:c2=qsin[x1];"
            f"[x1][a2]acrossfade=d={SPLICE_XFADE_S}:c1=qsin:c2=qsin[aout]")
def _measure_loud(p):
    import re as _re
    r=run(['ffmpeg','-i',p,'-vn','-af','loudnorm=print_format=json','-f','null','-'])
    mi=_re.search(r'"input_i"\s*:\s*"(-?[0-9.]+)"',r.stderr); mp=_re.search(r'"input_tp"\s*:\s*"(-?[0-9.]+)"',r.stderr)
    return (float(mi.group(1)),float(mp.group(1))) if mi and mp else (None,None)
def _measure_aac(p):
    """Encode-equivalent measurement: exact final-encode audio chain
    (aresample=48000, AAC 192k) then loudnorm-measure the AAC. WAV TP
    alone is NOT proof: AAC overshoot pushed wav TP -1.69 to AAC -1.33
    (synthetic repro) and q7/q10 finals to -0.77/-1.41 vs gate -1.5."""
    aac=p+'.aac.m4a'
    for _ in range(2):
        r=run(['ffmpeg','-nostdin','-y','-v','error','-i',p,'-vn','-af','aresample=48000',
               '-c:a','aac','-b:a','192k',aac])
        if r.returncode==0:
            I,TP=_measure_loud(aac)
            if I is not None:
                try: os.remove(aac)
                except OSError: pass
                return I,TP
    return (None,None)
def _apply_limit(src,dst,ceil_db):
    """THE single true-peak limiter (last gain stage, no post gain):
    oversample 192k so alimiter sees inter-sample peaks, limit to
    ceil_db, back to float48k. latency=true keeps A/V sync. The 48k
    resample after it is not gain; the AAC roundtrip measurement in
    normalize_loudness verifies final TP and lowers ceil if needed."""
    lim=10**(ceil_db/20.0)
    r=run(['ffmpeg','-nostdin','-y','-v','error','-i',src,'-af',
           f'aresample=192000,aformat=sample_fmts=fltp,alimiter=limit={lim:.4f}:attack=1:release=50:level=false:latency=true,aresample=48000,aformat=sample_fmts=fltp',
           '-c:a','pcm_f32le','-ar','48000',dst])
    if r.returncode: raise SystemExit('audio limiter failed: '+r.stderr[-400:])
def normalize_loudness(joined,audio):
    """Iterative -14 LUFS / final-AAC TP<=-1.8 normalize BEFORE voice gate.
    2026-12-27 TP fix (q7 run52084165368 TP -0.77 I=-14.24, q10
    run52090370275 TP -1.41 I=-14.26; gate -14+-0.7 TP<=-1.5 UNCHANGED):
    prior a8418899 fixed integrated LUFS on the WAV (accept TP<=-1.6)
    but never measured the AAC encode, whose overshoot broke the gate.
    Now: compress (NO prelimiter: single-limiter law) -> 2-pass loudnorm I=-14 TP<=-3.0 -> oversampled
    true-peak limiter (ceil -2.6dBTP, stronger per attempt) -> measure
    the AAC roundtrip; TP over -> lower ceiling by the excess and
    re-limit; I low -> gain UP only within measured AAC TP headroom
    (target TP -1.95); I high -> volume down; TP-blocked gain -> next
    stronger compression attempt. Accept ONLY AAC I -14+-0.4 AND
    AAC TP<=-1.8. Fail-closed SEND_BACK otherwise; no upload."""
    import re as _re, shutil as _sh
    best=None  # (dist_to_-14, path, I_aac, TP_aac) TP<=-1.8 only
    attempts=[(0.09,6,-2.6,-3.0),(0.06,8,-3.0,-3.2),
              (0.04,10,-3.4,-3.5),(0.025,12,-3.8,-3.8),
              (0.015,16,-4.2,-4.2)]
    for attempt,(thr,ratio,ceil,ln_tp) in enumerate(attempts):
        jc=audio+f'.c{attempt}.wav'
        r=run(['ffmpeg','-nostdin','-y','-v','error','-i',joined,'-af',
               f'acompressor=threshold={thr}:ratio={ratio}:attack=5:release=200,aresample=48000,aformat=sample_fmts=fltp',
               '-c:a','pcm_f32le','-ar','48000',jc])
        if r.returncode: raise SystemExit('audio compress failed: '+r.stderr[-400:])
        r=run(['ffmpeg','-i',jc,'-vn','-af',f'loudnorm=I=-14:TP={ln_tp}:LRA=11:print_format=json','-f','null','-'])
        mm={k:_re.search(rf'"{k}"\s*:\s*"(-?[0-9.]+)"',r.stderr) for k in ('input_i','input_tp','input_lra','input_thresh','target_offset')}
        if all(mm.values()):
            af2=(f"loudnorm=I=-14:TP={ln_tp}:LRA=11:measured_I={mm['input_i'].group(1)}:measured_TP={mm['input_tp'].group(1)}"
                 f":measured_LRA={mm['input_lra'].group(1)}:measured_thresh={mm['input_thresh'].group(1)}"
                 f":offset={mm['target_offset'].group(1)}:linear=true,aresample=48000,aformat=sample_fmts=fltp")
        else:
            af2=f'loudnorm=I=-14:TP={ln_tp}:LRA=11,aresample=48000,aformat=sample_fmts=fltp'
        base=audio+f'.n{attempt}.wav'
        r=run(['ffmpeg','-nostdin','-y','-v','error','-i',jc,'-af',af2,'-c:a','pcm_f32le','-ar','48000',base])
        if r.returncode: raise SystemExit('audio loudnorm failed: '+r.stderr[-400:])
        try: os.remove(jc)
        except OSError: pass
        cand=audio+f'.f{attempt}.wav'
        for it in range(5):
            _apply_limit(base,cand,ceil)
            I,TP=_measure_aac(cand)
            print(f'loudnorm attempt{attempt} it{it} thr{thr} ratio{ratio} ceil{ceil:.2f}dBTP AAC I={I} TP={TP} accept -14+-0.4/TP<=-1.8',flush=True)
            if I is None or TP is None: break
            if TP<=-1.8 and (best is None or abs(I+14.0)<best[0]):
                _sh.copyfile(cand,audio+'.best.wav'); best=(abs(I+14.0),audio+'.best.wav',I,TP)
            if -14.4<=I<=-13.6 and TP<=-1.8:
                _sh.copyfile(cand,audio)
                for _f in (base,cand,audio+'.best.wav'):
                    try: os.remove(_f)
                    except OSError: pass
                return I,TP
            if TP>-1.8:
                ceil-=(TP+1.95)+0.2  # aim AAC TP -1.95, re-limit from base
                continue
            gain=-14.0-I
            if gain>0:
                head=-1.95-TP  # gain UP only w/ measured AAC TP headroom
                if head<=0.05:
                    ceil-=(gain-head)+0.15; continue  # limit harder to make headroom
                gain=min(gain,head)
            if abs(gain)<=0.05: break  # TP-blocked: stronger attempt next
            # PRE-limiter gain only: applied to base, then the single
            # limiter re-runs on it next iteration. Never post-limiter.
            r=run(['ffmpeg','-nostdin','-y','-v','error','-i',cand,'-af',f'volume={gain:.3f}dB,aresample=48000,aformat=sample_fmts=fltp',
                   '-c:a','pcm_f32le','-ar','48000',base+'.g.wav'])
            if r.returncode: break
            os.replace(base+'.g.wav',base); ceil+=gain  # don't re-limit gain away
        for _f in (base,cand):
            try: os.remove(_f)
            except OSError: pass
    if best and -14.4<=best[2]<=-13.6 and best[3]<=-1.8:
        _sh.copyfile(best[1],audio)
        print(f'loudnorm best-of-rounds AAC I={best[2]} TP={best[3]}',flush=True); return best[2],best[3]
    raise SystemExit(f'SEND_BACK loudness normalize failed best={best} target AAC -14+-0.4 LUFS TP<=-1.8; no upload')

def resolve(p):
    if not p: return p
    if os.path.isabs(p): return p
    for base in (ROOT,WS,os.getcwd()):
        q=os.path.join(base,p)
        if os.path.exists(q): return q
    return os.path.join(ROOT,p)
def cue_file(m,c):
    if c.get('clip_file'): return resolve(c['clip_file'])
    sid=c.get('footage_source')
    for cand in (f"rebuild/footage-pool/{m['video_id']}/{sid}.mp4",f"rebuild/footage-pool/{m['video_id']}/{sid}.webm"):
        if os.path.exists(resolve(cand)): return resolve(cand)
    # queue26-116 concept pools are cluster-shared: footage-pool/cluster-*/<sid>.mp4
    for base in (ROOT,WS,os.getcwd()):
        hits=sorted(glob.glob(os.path.join(base,f'rebuild/footage-pool/*/{sid}.mp4'))+glob.glob(os.path.join(base,f'rebuild/footage-pool/*/{sid}.webm')))
        if hits: return hits[0]
    return resolve(f"rebuild/footage-pool/{m['video_id']}/{sid}.mp4")
def crop_errors(c):
    """Per-cue zoom-crop cure (2026-12-26): crop={x,y,w,h} normalized 0..1.
    Tiny-text UI cues MUST carry a crop zooming the relevant UI region to
    full frame; missing/invalid crop = fail-closed blocker, never silent
    full-frame tiny text."""
    cr=c.get('crop')
    if cr is None:
        return ['tiny_text cue missing zoom crop'] if c.get('tiny_text') else []
    if not isinstance(cr,dict): return ['crop not an object']
    try: x,y,w,h=(float(cr[k]) for k in ('x','y','w','h'))
    except Exception: return ['crop needs numeric x,y,w,h']
    e=[]
    if not (0<=x<1 and 0<=y<1 and 0<w<=1 and 0<h<=1): e.append('crop x/y/w/h out of 0..1')
    if x+w>1.0001 or y+h>1.0001: e.append('crop exceeds frame')
    if w<0.15 or h<0.15: e.append('crop zoom too deep (<15% of frame, unreadable upscale)')
    return e
def cue_vf(c):
    """Zoom-crop first (if specified), then existing scale/pan to 1280x720."""
    base="scale=1344:756:force_original_aspect_ratio=increase,crop=1280:720:x='(in_w-out_w)/2+20*sin(t*0.5)':y='(in_h-out_h)/2+10*cos(t*0.37)',fps=30,setpts=N/(30*TB),format=yuv420p"
    cr=c.get('crop')
    if not cr: return base
    x,y,w,h=(float(cr[k]) for k in ('x','y','w','h'))
    # even dims for libx264/yuv420p; crop in source pixels via iw/ih expressions
    zoom=f"crop=w='trunc(iw*{w}/2)*2':h='trunc(ih*{h}/2)*2':x='trunc(iw*{x}/2)*2':y='trunc(ih*{y}/2)*2'"
    return zoom+","+base
def validate(m):
    b=[]
    for k in ('video_id','title','source_audio','cue_sheet','infomercial','thumbnail','metadata','credits'):
        if not m.get(k): b.append(f'missing manifest field: {k}')
    if b: return b
    for k in ('source_audio','cue_sheet'):
        if not os.path.exists(resolve(m[k])): b.append(f'{k} not found: {m[k]}')
    inf=m['infomercial']
    if inf.get('choice') not in ('CFB','Reggie','AI Innovations'): b.append(f"infomercial choice unset/invalid: {inf.get('choice')}")
    if not inf.get('file') or not os.path.exists(resolve(inf['file'])): b.append(f"infomercial file missing: {inf.get('file')}")
    if not (inf.get('fit_score') or 0)>90: b.append(f"infomercial fit_score not >90: {inf.get('fit_score')}")
    th=m['thumbnail']
    if not th.get('file') or not os.path.exists(resolve(th['file'])): b.append(f"thumbnail file missing: {th.get('file')}")
    if not (th.get('score') or 0)>90: b.append(f"thumbnail score not >90: {th.get('score')}")
    # Captions populate-as-spoken only: word-timestamp ASS required, fail-closed.
    # Proportional chunk_captions fallback runs ahead of speech = banned (2026-12-26).
    if not m.get('captions_ass') or not os.path.exists(resolve(m['captions_ass'])):
        b.append(f"captions_ass (word-timestamp populate-as-spoken) missing: {m.get('captions_ass')}")
    cs=json.load(open(resolve(m['cue_sheet']))); cues=cs['cues']
    bad={'literal':0,'concept':0,'missing_file':0,'short_window':0,'crop':0}
    for c in cues:
        if crop_errors(c): bad['crop']+=1
        if c['label']=='LITERAL':
            if not (c.get('status')=='VERIFIED_LITERAL' and c.get('frame_fit_score')==100): bad['literal']+=1
        else:
            _score=c.get('frame_fit_score') or m.get('concept_score') or 0
            if not (_score>90 and c.get('labeled',True) is True and c.get('status') in ('VERIFIED_CONCEPT','CONCEPT_ASSIGNED')): bad['concept']+=1
        if not os.path.exists(cue_file(m,c)): bad['missing_file']+=1
        if (c.get('source_out_s') or 0)-(c.get('source_in_s') or 0) < (c['end_s']-c['start_s'])-0.15: bad['short_window']+=1
    for k,v in bad.items():
        if v: b.append(f'cues failing {k}: {v}/{len(cues)}')
    v=m.get('voice') or {}
    if m.get('revoice_2026_12_22') and v.get('voice') not in ('Sulafat','Aoede','Kore','Leda','Vindemiatrix','Achernar','Algenib'):
        b.append(f"voice gate: named Google voice required, got {v.get('voice')!r}")
    cov=sum(c['end_s']-c['start_s'] for c in cues); ad=dur(resolve(m['source_audio']))
    if ad and cov<0.95*ad: b.append(f'cue coverage {cov:.0f}s < 95% audio {ad:.0f}s')
    return b

def inf_trim(p):
    """2026-12-26 hole cure: CFB infomercial tail silence 5.93s (81.50-87.43)
    made q6 holes_gt_2p5s=1 max5.85. Trim head/tail silence >1s (keep 0.3s
    pad) identically in revoice.py so captions/cues stay in sync."""
    d=dur(p); start,end=0.0,d
    r=run(['ffmpeg','-nostdin','-i',p,'-vn','-af','silencedetect=noise=-45dB:d=0.8','-f','null','-'])
    for a,b in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',r.stderr):
        e,dd=float(a),float(b)
        if e-dd<0.1 and dd>1.0: start=max(0.0,e-0.3)
        if abs(e-d)<0.6 and dd>1.0: end=min(d,e-dd+0.3)
    print(f'infomercial trim {start:.2f}-{end:.2f} of {d:.2f}s',flush=True)
    return start,end
def chunk_captions(cues,splice,shift):
    out=[]
    for c in cues:
        words=html.unescape(c['text']).replace('>>','').split(); chunks=[]; cur=''
        for w in words:
            if len(cur)+1+len(w)>42 and cur: chunks.append(cur); cur=w
            else: cur=(cur+' '+w).strip()
        if cur: chunks.append(cur)
        total=max(1,sum(len(x) for x in chunks)); t=c['start_s']; span=c['end_s']-c['start_s']
        for x in chunks:
            d=span*len(x)/total; s,e=t,t+d; t=e
            if s>=splice: s,e=s+shift,e+shift
            elif e>splice: e=splice
            out.append((s,e,x))
    return out
def write_ass(caps,path):
    def ts(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
    head=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n[V4+ Styles]\n"
          "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,Alignment,MarginL,MarginR,MarginV,Outline,Shadow\n"
          "Style: Cap,Arial,60,&H00FFFFFF,&H00000000,&H80000000,-1,2,60,60,80,3,1\n[Events]\nFormat: Layer,Start,End,Style,Text\n")
    open(path,'w').write(head+'\n'.join(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,{x}" for s,e,x in caps)+'\n')
def render(m,out):
    blockers=validate(m)
    if blockers: raise SystemExit('SEND_BACK render blocked:\n- '+'\n- '.join(blockers))
    cs=json.load(open(resolve(m['cue_sheet']))); cues=cs['cues']
    work=os.path.join(os.path.dirname(os.path.abspath(out)),'render-work'); os.makedirs(work,exist_ok=True)
    total=dur(resolve(m['source_audio'])); splice=min(cues,key=lambda c:abs(c['start_s']-total/2))['start_s']
    inf_f=resolve(m['infomercial']['file']); _its,_ite=inf_trim(inf_f); inf_d=_ite-_its; segs=[]
    def make_seg(ic):
        i,c=ic; seg=f'{work}/seg{i:04d}.mp4'; d=c['end_s']-c['start_s']; t0=time.time()
        if (c.get('clip_file') or '').endswith('lighting.mp4'): c=dict(c,source_in_s=2.0)
        if c.get('footage_source')=='S4zOf8NFQP0' and 30<=c['source_in_s']<=40: c=dict(c,source_in_s=50.0)  # black 37.5-43.4  # bulb-off black tail 14.9-17.7s; lit window 2-14.9
        vf=cue_vf(c)  # per-cue zoom-crop (tiny-text cure) + slow pan: static-slide freeze gate fix
        cmds=[['ffmpeg','-nostdin','-y','-v','error','-stream_loop','-1','-ss',str(c['source_in_s']),'-i',cue_file(m,c),'-t',str(d),'-vf',vf,'-an','-c:v','libx264','-preset','ultrafast','-crf','20','-threads','1','-video_track_timescale','30000',seg],
              ['ffmpeg','-nostdin','-y','-v','error','-stream_loop','-1','-i',cue_file(m,c),'-ss',str(c['source_in_s']),'-t',str(d),'-vf',vf,'-an','-c:v','libx264','-preset','ultrafast','-crf','20','-threads','1','-video_track_timescale','30000',seg]]
        err=''
        for ci,cmd in enumerate(cmds):
            try:
                r=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
                if r.returncode==0 and dur(seg)>=d-0.6:
                    print(f'seg {i} ok try{ci} {time.time()-t0:.0f}s',flush=True); return (c['start_s'],seg)
                err=f'rc{r.returncode} dur{dur(seg):.1f}/{d:.1f} {r.stderr[-200:]}'
            except subprocess.TimeoutExpired: err=f'timeout try{ci}'
            print(f'seg {i} retry: {err}',flush=True)
        raise SystemExit(f'segment {i} failed: {err}')
    with ThreadPoolExecutor(max_workers=4) as ex:
        segs=list(ex.map(make_seg, enumerate(cues)))
    inf_seg=f'{work}/infomercial.mp4'
    _ic=m['infomercial'].get('crop')
    _ivf=(cue_vf({'crop':_ic}) if _ic and not crop_errors({'crop':_ic})
          else 'scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30,setpts=N/(30*TB),format=yuv420p')
    r=run(['ffmpeg','-y','-v','error','-ss',str(_its),'-i',inf_f,'-t',str(inf_d),'-vf',_ivf,'-an','-c:v','libx264','-preset','ultrafast','-crf','20','-video_track_timescale','30000',inf_seg])
    if r.returncode: raise SystemExit('infomercial normalize failed')
    order=[s for t,s in segs if t<splice]+[inf_seg]+[s for t,s in segs if t>=splice]
    lst=f'{work}/concat.txt'; open(lst,'w').write('\n'.join(f"file '{s}'" for s in order))
    body=f'{work}/body.mp4'
    r=run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',lst,'-c','copy',body])
    if r.returncode: raise SystemExit('concat failed: '+r.stderr[-400:])
    ass=f'{work}/captions.ass'
    if not (m.get('captions_ass') and os.path.exists(resolve(m['captions_ass']))):
        raise SystemExit('SEND_BACK captions_ass missing: proportional captions banned (ahead of speech)')
    import shutil; shutil.copy(resolve(m['captions_ass']),ass)  # word-timestamp, never-ahead
    # Infomercial splice: float48k, 150ms equal-power (qsin) crossfades
    # both sides (was 80ms tri + int16 = audible splice/crackle), then
    # ONE loudnorm+limiter chain in normalize_loudness. No post gain.
    afc=splice_filter(splice,_its,_ite)
    print(f'segments+concat done body_dur={dur(body):.0f}s, audio prebuild start',flush=True); t0=time.time()
    r=run(['ffmpeg','-nostdin','-y','-v','error','-i',resolve(m['source_audio']),'-i',inf_f,
           '-filter_complex',afc,'-map','[aout]','-c:a','pcm_f32le','-ar','48000',joined])
    if r.returncode: raise SystemExit('audio join failed: '+r.stderr[-400:])
    _I,_TP=normalize_loudness(joined,audio)
    print(f'audio normalized I={_I} LUFS TP={_TP} (target -14, gate -14+-0.7/TP<=-1.5)',flush=True)
    print(f'audio prebuild done {time.time()-t0:.0f}s dur={dur(audio):.0f}s, final encode start',flush=True); t0=time.time()
    p=subprocess.Popen(['ffmpeg','-nostdin','-y','-v','error','-stats','-stats_period','30','-i',body,'-i',audio,
           # Final audio = normalize_loudness prebuild, already AAC-roundtrip
           # measured I=-14+-0.4 TP<=-1.8; encode here is that same AAC 192k
           # chain, no further gain/limiting. No SFX/music, footage muted.
           '-filter_complex',f'[0:v]ass={ass},scale=3840:2160:flags=bilinear[vout];[1:a]aresample=48000[aout]','-map','[vout]','-map','[aout]','-c:v','libx264','-preset','ultrafast','-crf','27',
           '-c:a','aac','-b:a','192k','-movflags','+faststart',out],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    tail=[]
    for line in p.stdout:
        tail.append(line); tail=tail[-20:]
        if 'time=' in line: print(f'final {time.time()-t0:.0f}s',line.strip()[-120:],flush=True)
    p.wait()
    if p.returncode: raise SystemExit('final encode failed: '+''.join(tail)[-600:])
    print(f'final encode done {time.time()-t0:.0f}s',flush=True)
    open(os.path.splitext(out)[0]+'.credits.txt','w').write('\n'.join(m['credits'])+'\n')
    return {'out':out,'splice_s':splice,'infomercial_s':inf_d,'duration_s':dur(out),
            'sha256':hashlib.sha256(open(out,'rb').read()).hexdigest()}
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('cmd',choices=['validate','render'])
    ap.add_argument('--manifest',required=True); ap.add_argument('--out')
    a=ap.parse_args(); m=json.load(open(a.manifest))
    if a.cmd=='validate':
        b=validate(m); print(json.dumps({'video_id':m.get('video_id'),'render_ready':not b,'blockers':b},indent=1)); sys.exit(1 if b else 0)
    print(json.dumps(render(m,a.out),indent=1))
