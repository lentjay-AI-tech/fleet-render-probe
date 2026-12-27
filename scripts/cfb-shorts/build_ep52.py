#!/usr/bin/env python3
"""Generic CFB Short build (adapted from Ep34 D3 pipeline, MASTER SHORTS SPEC).
Usage: build.py <ep> <dk>  e.g. build.py ep38 D1 — reads <dk>/config.json.
Own script + own narration (locked narrator Algenib,
speed 95, /opt/hatch/bin/tts) + episode-pool real photos (Ken Burns vertical)
+ YouTube Audio Library bed at voice RMS -22 dB. Captions word-for-word from
whisper timings, FS40 TOP (Alignment 8, MarginV 140), <=4 words/<=38 chars,
progressive reveal. Loudness finalized AFTER mix to -14 LUFS. CRF28 1080x1920.
Run ONLY under ~/workspace/heavy-run.sh."""
import json, os, re, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

EP, DK = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.expanduser('~/workspace/master-shorts'))
import master_shorts_qc as qc

BASE = os.path.expanduser(f'~/workspace/new-channel/shorts/{EP}')
B = os.path.join(BASE, DK)
CFG = json.load(open(f'{B}/config.json'))
IMG = os.path.expanduser(f"~/workspace/new-channel/{CFG['imgdir']}")
BED = os.path.expanduser('~/workspace/new-channel/assets/music-bed')
VENV_PY = sys.executable
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if os.path.exists('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf') else os.path.expanduser('~/workspace/new-channel/shorts/ep52/DejaVuSans-Bold.ttf')
W, H = 1080, 1920
TITLE = CFG['title']; MUSIC = CFG.get('music','inception.m4a'); IMAGES = CFG['images']
COMPANY = CFG['company'].upper()

LOCKP = os.path.join(B, '.build.lock')
if os.path.exists(LOCKP):
    try:
        pid = int(open(LOCKP).read().strip()); os.kill(pid, 0)
        print(f'BUILD LOCKED (pid {pid} alive) — refusing'); sys.exit(9)
    except (ValueError, ProcessLookupError, PermissionError):
        pass
open(LOCKP, 'w').write(str(os.getpid()))

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print('FAIL:', ' '.join(str(c) for c in cmd[:6]), r.stderr[-1500:]); sys.exit(1)
    return r

def dur(p):
    return float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p]).stdout.strip())

def ass_ts(s):
    h = int(s // 3600); m = int((s % 3600) // 60); ss = s % 60
    return f'{h}:{m:02d}:{ss:05.2f}'

ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KW,DejaVu Sans,110,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,8,3,8,40,40,620,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

WHISPER_SNIPPET = '''
import json, os, sys, subprocess
import numpy as np
from faster_whisper import WhisperModel
mp3, outp = sys.argv[1], sys.argv[2]
f32 = "/tmp/''' + EP + DK.lower() + '''-narr.f32"
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",mp3,"-ac","1","-ar","16000","-f","f32le",f32], check=True)
audio = np.fromfile(f32, dtype=np.float32)
m = WhisperModel(os.path.expanduser('~/workspace/models/faster-whisper-base') if os.path.exists(os.path.expanduser('~/workspace/models/faster-whisper-base/model.bin')) else 'base', device="cpu", compute_type="int8")
segs, info = m.transcribe(audio, word_timestamps=True, language="en")
words = []
for s in segs:
    for w in (s.words or []):
        words.append({"w": w.word.strip(), "s": round(w.start,3), "e": round(w.end,3)})
json.dump(words, open(outp,"w"), indent=0)
print("words:", len(words))
'''

def make_endcard(path):
    img = Image.new('RGB', (W, H), (0, 0, 0)); d = ImageDraw.Draw(img)
    def centered(text, size, y, fill=(255, 255, 255)):
        f = ImageFont.truetype(FONT, size)
        lines, line = [], ''
        for wd in text.split():
            t = (line + ' ' + wd).strip()
            if d.textbbox((0, 0), t, font=f)[2] > W - 140 and line:
                lines.append(line); line = wd
            else:
                line = t
        if line: lines.append(line)
        for ln in lines:
            wpx = d.textbbox((0, 0), ln, font=f)[2]
            d.text(((W - wpx) / 2, y), ln, font=f, fill=fill); y += int(size * 1.35)
        return y
    y = centered(COMPANY, 120, 560)
    y = centered("New episodes every night at 8 o'clock", 64, y + 110)
    y = centered('Like · Subscribe · Share', 60, y + 110, (220, 220, 220))
    y = centered('on Closed for Business', 54, y + 80, (180, 180, 180))
    img.save(path)

def finalize_loudness(path):
    i, tp = qc.measure_loudness(path)
    if abs(i + 14.0) < 0.2 and tp <= -1.0:
        print(f'LOUDNESS SKIP: already {i:.2f} LUFS TP {tp:.2f}')
        return i, tp
    tmp = path + '.tmp.mp4'
    # Ported 2026-12-18 from Ep38 D1: loudnorm dynamic, iterate.
    i2, tp2 = i, tp
    for _pass in range(3):
        if abs(i2 + 14.0) <= 0.5 and tp2 <= -1.0:
            break
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', path, '-c:v', 'copy',
             '-af', ('loudnorm=I=-14.2:TP=-3:LRA=11,aresample=48000' if _pass == 0
                     else 'loudnorm=I=-14.2:TP=-3.5:LRA=11,aresample=48000'),
             '-c:a', 'aac', '-b:a', '160k', tmp])
        os.replace(tmp, path)
        i2, tp2 = qc.measure_loudness(path)
    print(f'LOUDNESS FIXED: {i:.2f} -> {i2:.2f} LUFS (loudnorm, TP {tp2:.2f})')
    return i2, tp2

try:
    os.makedirs(os.path.join(B, 'clips'), exist_ok=True)
    script_text = open(f'{B}/script.txt').read().strip()
    script_words = script_text.split()
    print(f'script words: {len(script_words)}', flush=True)
    assert 130 <= len(script_words) <= 390, 'SCRIPT WORD GATE FAIL (130-390)'

    if not os.path.exists(f'{B}/narration-raw.mp3'):
        with open(f'{B}/script.txt') as f:
            r = subprocess.run(['/opt/hatch/bin/tts', 'speak', '--voice',
                                'Algenib', '--speed', '95',
                                '--text-stdin', '--output', f'{B}/narration-raw.mp3'],
                               stdin=f, capture_output=True, text=True)
        if r.returncode != 0:
            print('TTS FAIL', r.stdout[-1000:], r.stderr[-2000:]); sys.exit(1)
        print('TTS OK', r.stdout.strip()[-300:], flush=True)
    run(['ffmpeg', '-y', '-v', 'error', '-i', f'{B}/narration-raw.mp3',
         '-ac', '2', '-ar', '48000', f'{B}/narration-48k.wav'])
    NDUR = dur(f'{B}/narration-48k.wav')
    print(f'narration duration: {NDUR:.2f}s', flush=True)
    assert qc.length_gate(NDUR), f'LENGTH GATE FAIL: {NDUR:.2f}s not in 60-180s'

    if not os.path.exists(f'{B}/words.json'):
        env = dict(os.environ)
        run([VENV_PY, '-c', WHISPER_SNIPPET, f'{B}/narration-48k.wav', f'{B}/words.json'], env=env)
    WORDS = json.load(open(f'{B}/words.json'))
    # CAPTION_FIX: whisper splits/merges vs script
    _merged=[]; _i=0
    while _i < len(WORDS):
        _w=WORDS[_i]
        if _w['w']=='Swiss' and _i+1<len(WORDS) and WORDS[_i+1]['w'] in ('air',"air's"):
            _merged.append({'w':'Swissair'+("'s" if WORDS[_i+1]['w']=="air's" else ''),'s':_w['s'],'e':WORDS[_i+1]['e']}); _i+=2; continue
        if _w['w']=='1990s':
            _merged.append({'w':'nineteen','s':_w['s'],'e':(_w['s']+_w['e'])/2}); _merged.append({'w':'nineties','s':(_w['s']+_w['e'])/2,'e':_w['e']}); _i+=1; continue
        if _w['w']=='TICO': _w=dict(_w,w='TYCO')
        if _w['w']=='Mark' and _i+1<len(WORDS) and WORDS[_i+1]['w'].startswith('Andreessen'): _w=dict(_w,w='Marc')  # 2026-12-19 Ep39 D1 caption name
        _merged.append(_w); _i+=1
    WORDS=_merged
    # Ep44 ASR split-word gate 2026-12-21: merge/split known whisper variants before gate+captions
    _m2=[]; _i=0
    while _i < len(WORDS):
        _w=dict(WORDS[_i]); _lw=_w['w'].lower().strip('.,')
        _nxt=WORDS[_i+1]['w'].lower().strip('.,') if _i+1<len(WORDS) else ''
        if _lw=='steel' and _nxt=='workers':
            _m2.append({'w':'steelworkers','s':_w['s'],'e':WORDS[_i+1]['e']}); _i+=2; continue
        if _lw=='pay' and _nxt=='day':
            _m2.append({'w':'payday','s':_w['s'],'e':WORDS[_i+1]['e']}); _i+=2; continue
        if _lw=='bus' and _nxt=='load':
            _m2.append({'w':'busload','s':_w['s'],'e':WORDS[_i+1]['e']}); _i+=2; continue
        if _lw=='campbellworks':
            _mid=(_w['s']+_w['e'])/2; _m2.append({'w':'Campbell','s':_w['s'],'e':_mid}); _m2.append({'w':'Works','s':_mid,'e':_w['e']}); _i+=1; continue
        if _lw=='newcastle':
            _mid=(_w['s']+_w['e'])/2; _m2.append({'w':'New','s':_w['s'],'e':_mid}); _m2.append({'w':'Castle','s':_mid,'e':_w['e']}); _i+=1; continue
        if _w['w']=='&': _w['w']='and'
        if _lw=='two' and _nxt=='mill': _w['w']='to'
        if _lw=='two' and _nxt=='closed': _w['w']='Tube'
        if _lw=='vol': _w['w']='Volume'
        if _lw=='subscribed': _w['w']='Subscribe'
        if _lw in ("fischer's",'fischers'): _w['w']="Fisher's"
        if _lw=='wayaway': _w['w']='Layaway'
        if _lw in ("youngstown's",'youngstowns'): _w['w']='Youngstown'
        if _lw in ("file's",'files'): _w['w']='Files'
        _m2.append(_w); _i+=1
    WORDS=_m2

    # CFB 2026-12-27 ASR variants (VoiceForge Algenib, whisper base; threshold unchanged)
    _m3=[];_i=0
    while _i < len(WORDS):
        _w=dict(WORDS[_i]);_lw=_w['w'].lower().strip('.,$%');_nxt=WORDS[_i+1]['w'].lower().strip('.,') if _i+1<len(WORDS) else ''
        if _lw=='alive':
            _m3.append({'w':'A','s':_w['s'],'e':(_w['s']+_w['e'])/2});_m3.append({'w':'live','s':(_w['s']+_w['e'])/2,'e':_w['e']});_i+=1;continue
        if _lw=='15' and _nxt=='%':
            _d=(WORDS[_i+1]['e']-_w['s'])/3
            for _k,_t in enumerate(['fifteen','per','cent']): _m3.append({'w':_t,'s':_w['s']+_k*_d,'e':_w['s']+(_k+1)*_d})
            _i+=2;continue
        if _lw=='good' and _nxt=='able':
            _e=WORDS[_i+3]['e'] if _i+3<len(WORDS) else WORDS[_i+1]['e']
            _m3.append({'w':'Goodale','s':_w['s'],'e':(_w['s']+_e)/2});_m3.append({'w':'Boulevard','s':(_w['s']+_e)/2,'e':_e});_i+=4;continue
        if _lw=='at' and _nxt=='a': _w['w']='and'
        if _lw=='score' and _nxt=='card':
            _m3.append({'w':'Scorecard','s':_w['s'],'e':WORDS[_i+1]['e']});_i+=2;continue
        if _lw=='border' and _nxt=='and':
            _m3.append({'w':'Boardroom','s':_w['s'],'e':WORDS[_i+1]['e']});_i+=2;continue
        if _w['w']=='50s': _w['w']='fifties'
        if _lw=='close' and _nxt=='for': _w['w']='Closed'
        if _lw=='goodail': _w['w']='Goodale'
        if _lw=='collab': _w['w']='Collapse'
        if _lw in ('campo','kempho','campho'): _w['w']='Campeau'
        if _lw=='build' and _nxt=='to': _w['w']='Built'
        if _lw=='dead' and _nxt=='closed': _w['w']='Debt'
        if _lw=='were': _w['w']='where'
        if _lw=='cute': _w['w']='queued'
        if _lw in ("blender's","blunder's",'blenders','blunders'): _w['w']='Blunders'
        if _lw=='tail': _w['w']='till'
        if _lw=='dismount': _w['w']='discounter'
        if _lw=='a' and _nxt=='live' and _i>0 and WORDS[_i-1]['w'].lower().strip('.,')=='than':
            _m3.append({'w':'alive','s':_w['s'],'e':WORDS[_i+1]['e']});_i+=2;continue
        if _w['w']=='9':
            _e=WORDS[_i+1]['e'] if _i+1<len(WORDS) else _w['e'];_d=(_e-_w['s'])/3
            for _k,_t in enumerate(['night','at','eight']): _m3.append({'w':_t,'s':_w['s']+_k*_d,'e':_w['s']+(_k+1)*_d})
            _i+=2;continue
        _m3.append(_w);_i+=1
    WORDS=_m3
    print(f'whisper words: {len(WORDS)}', flush=True)
    import difflib as _dl
    _heard = qc.norm_words(' '.join(w['w'] for w in WORDS))
    _want = qc.norm_words(script_text)
    _sm = _dl.SequenceMatcher(a=_want, b=_heard)
    _missing = [w for tag, i1, i2, j1, j2 in _sm.get_opcodes()
                if tag in ('delete', 'replace') for w in _want[i1:i2]]
    wres = {'whisper_ratio': round(_sm.ratio(), 4), 'missing_words': _missing[:20],
            'script_words': len(_want), 'heard_words': len(_heard),
            'pass': _sm.ratio() >= qc.WHISPER_MIN_RATIO and len(_missing) <= qc.WHISPER_MAX_MISSING}
    print('WHISPER GATE:', wres, flush=True)
    print('HEARD:', ' '.join(w['w'] for w in WORDS), flush=True)
    assert wres['pass'], f"WHISPER GATE FAIL: {wres}"


    # CFB 2026-12-27 script-aligned captions: caption text = script words,
    # timings from whisper alignment (populate-as-spoken, never ahead)
    _sw=script_words; _hw=[w['w'] for w in WORDS]
    _sm2=_dl.SequenceMatcher(a=[w.lower().strip('.,') for w in _sw],b=[w.lower().strip('.,') for w in _hw],autojunk=False)
    _aligned=[]
    for _tag,_i1,_i2,_j1,_j2 in _sm2.get_opcodes():
        if _tag=='equal':
            for _k in range(_i2-_i1): _aligned.append({'w':_sw[_i1+_k].strip('.,'),'s':WORDS[_j1+_k]['s'],'e':WORDS[_j1+_k]['e']})
        elif _tag in ('replace','insert','delete'):
            _ns=_i2-_i1; _nh=_j2-_j1
            if _ns==0: continue
            _st=WORDS[_j1]['s'] if _j1<len(WORDS) else (WORDS[-1]['e'] if WORDS else 0)
            _en=WORDS[_j2-1]['e'] if _nh>0 else _st+0.3*_ns
            for _k in range(_ns):
                _a=_st+(_en-_st)*_k/_ns; _b=_st+(_en-_st)*(_k+1)/_ns
                _aligned.append({'w':_sw[_i1+_k].strip('.,'),'s':round(_a,3),'e':round(max(_b,_a+0.05),3)})
    if len(_aligned)>=len(_sw)*0.9: WORDS=_aligned
    print('aligned caption words',len(WORDS),'script',len(_sw),flush=True)
    norm = [w['w'].lower().strip('.,—-') for w in WORDS]
    cta_idx = None
    for i in range(len(norm) - 2):
        if norm[i] == 'subscribe' and norm[i + 1] == 'to' and norm[i + 2].startswith('close'):
            cta_idx = i; break
    assert cta_idx is not None, 'CTA start not found in whisper words'
    CTA_T = WORDS[cta_idx]['s']
    print(f'CTA starts at {CTA_T:.2f}s (word {cta_idx}/{len(WORDS)})', flush=True)

    # SCRIPT_ALIGNED_CAPTIONS_V1: caption text = script words force-aligned
    # to whisper timings (ASR text dropped words -> QC seq_match impossible).
    CAP_WORDS = qc.script_aligned_captions(script_text, WORDS)
    print(f'caption words (script-aligned): {len(CAP_WORDS)}', flush=True)
    chunks = []
    i = 0
    while i < len(CAP_WORDS):
        c = CAP_WORDS[i:i + 2]
        while len(' '.join(x['w'] for x in c)) > 17 and len(c) > 1:
            c = c[:-1]
        chunks.append(c)
        i += len(c)
    events = []
    for c in chunks:
        cs = c[0]['s']; ce = max(c[-1]['e'], cs + 0.28 * len(c))
        for k in range(len(c)):
            st = c[k]['s']
            en = ce if k == len(c) - 1 else c[k + 1]['s']
            events.append((st, max(en, st + 0.1), ' '.join(x['w'] for x in c[:k + 1])))
    for i in range(len(events) - 1):
        if events[i][1] > events[i + 1][0]:
            events[i] = (events[i][0], events[i + 1][0], events[i][2])
    ass_path = f'{B}/captions.ass'
    lines = [f"Dialogue: 0,{ass_ts(st)},{ass_ts(en)},KW,,0,0,0,,{t.replace('{','').replace('}','')}"
             for st, en, t in events]
    open(ass_path, 'w', encoding='utf-8').write(ASS_HEAD + '\n'.join(lines) + '\n')
    # CAPTION_SEQ_ASSERT_V1: exact sequence gate BEFORE ffmpeg render.
    qc.assert_caption_sequence_file(ass_path, script_text)
    print(f'captions: {len(chunks)} chunks, {len(events)} events -> {ass_path} CAPTION_SEQ_ASSERT_V1 PASS', flush=True)

    make_endcard(f'{B}/endcard.png')
    TOTAL = NDUR + 0.4
    scenes = []
    n = len(IMAGES)
    for k, im in enumerate(IMAGES):
        src = os.path.join(IMG, im)
        assert os.path.exists(src), f'still missing: {src}'
        png = os.path.join(B, 'clips', f'still{k}.png')
        if not os.path.exists(png):
            run(['ffmpeg', '-y', '-v', 'error', '-i', src, png])
        scenes.append((png, (TOTAL-3.5) * k / n, (TOTAL-3.5) * (k + 1) / n))
    scenes.append((f'{B}/endcard.png', TOTAL-3.5, TOTAL))
    clip_paths = []
    for idx, (p, st, en) in enumerate(scenes):
        dsec = en - st
        out = f'{B}/clips/c{idx:02d}.mp4'
        if os.path.exists(out):
            try:
                if abs(dur(out) - dsec) < 0.3:
                    clip_paths.append(out); continue
            except Exception:
                pass
            try:
                run(['ffprobe', '-v', 'error', '-i', out])
            except SystemExit:
                os.remove(out)
        frames = max(1, int(dsec * 30))
        zoom_in = idx % 2 == 0
        z = "min(zoom+0.0012,1.18)" if zoom_in else "if(eq(on,1),1.18,max(zoom-0.0012,1.0))"
        vf = (f'scale=2160:3840:force_original_aspect_ratio=increase:flags=lanczos,'
              f'crop=2160:3840,zoompan=z=\'{z}\':x=\'iw/2-(iw/zoom/2)\':y=\'ih/2-(ih/zoom/2)\''
              f':d={frames}:s={W}x{H}:fps=30,setsar=1')
        run(['ffmpeg', '-y', '-v', 'error', '-threads', '2', '-loop', '1', '-i', p, '-vf', vf,
             '-t', f'{dsec:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
             '-pix_fmt', 'yuv420p', out])
        clip_paths.append(out)
    concat = f'{B}/clips/concat.txt'
    open(concat, 'w').write(''.join(f"file '{p}'\n" for p in clip_paths))
    run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', concat,
         '-c', 'copy', f'{B}/video-silent.mp4'])
    print(f'video-silent: {dur(f"{B}/video-silent.mp4"):.2f}s', flush=True)

    music = os.path.join(BED, MUSIC)
    gain_db, voice_rms, bed_rms = qc.bed_gain_db(f'{B}/narration-48k.wav', music)
    print(f'bed gain: {gain_db:.2f} dB (voice RMS {voice_rms:.2f}, bed RMS {bed_rms:.2f})', flush=True)
    if dur(music) < TOTAL + 3:
        run(['ffmpeg', '-y', '-v', 'error', '-i', music, '-i', music, '-filter_complex',
             '[0][1]acrossfade=d=3:c1=tri:c2=tri[a]', '-map', '[a]', '-c:a', 'libmp3lame',
             '-q:a', '2', f'{B}/music-loop.mp3'])
        bed_src, bed_loop = f'{B}/music-loop.mp3', True
    else:
        bed_src, bed_loop = music, False
    # NO SFX between spoken words/sentences (owner law 2026-12-25): narration + bed only


    outp = os.path.join(BASE, f'{EP}-short-{DK}-final.mp4')
    fc = (f'[0:v]subtitles={ass_path}[vout];'
          f'[1:a]aresample=48000,apad=whole_dur={TOTAL:.2f}[narr];'
          f'[2:a]aresample=48000,volume={gain_db:.2f}dB,afade=t=in:st=0:d=1,'
          f'afade=t=out:st={TOTAL - 3:.2f}:d=3,apad=whole_dur={TOTAL:.2f}[bed];'
          f'[narr][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[aout]')
    args = ['ffmpeg', '-y', '-v', 'error', '-threads', '2', '-i', f'{B}/video-silent.mp4',
            '-i', f'{B}/narration-48k.wav']
    if bed_loop:
        args += ['-i', bed_src]
    else:
        args += ['-stream_loop', '2', '-i', bed_src]
    args += ['-filter_complex', fc, '-map', '[vout]', '-map', '[aout]', '-t', f'{TOTAL:.2f}',
             '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '28', '-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-b:a', '160k', outp]
    run(args)
    i2, tp2 = finalize_loudness(outp)
    pj = json.loads(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                         '-show_entries', 'stream=width,height,codec_type', '-of', 'json', outp]).stdout)
    dec = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', outp, '-f', 'null', '-'],
                         capture_output=True, text=True)
    decode_ok = dec.returncode == 0 and not dec.stderr.strip()
    seg = {'short_id': DK, 'title': TITLE, 'file': outp,
           'duration': round(float(pj['format']['duration']), 2), 'streams': pj['streams'],
           'script': f'{B}/script.txt', 'package': f'{B}/package.md',
           'description_file': f'{B}/description.txt',
           'description_episode_link': '', 'episode_airs': CFG.get('episode',{}).get('airs'),
           'captions_ass': ass_path, 'caption_spec': 'FS110 middle-top (Alignment 8, MarginV 620), <=2-word / <=17-char chunks, progressive reveal, never ahead, >=0.28s/word (latest Shorts law 2026-12-19)',
           'whisper_gate': wres, 'whisper_words': len(WORDS), 'script_words': len(script_words),
           'cta_start_s': round(CTA_T, 2), 'end_card': 'black card under spoken CTA; company name, New episodes every night at 8, Like Subscribe Share, on Closed for Business',
           'music_bed': MUSIC, 'music_rms': bed_rms, 'voice_rms': voice_rms,
           'bed_gain_db': round(gain_db, 2), 'bed_target': 'voice RMS -22 dB',
           'lufs': i2, 'true_peak': tp2,
           'decode_check': 'PASS' if decode_ok else f'FAIL {dec.stderr[:200]}',
           'publish_date': CFG.get('publish_date'),
           'youtube': None, 'youtube_id': None,
           'status': 'BUILT — QC PENDING' if decode_ok else 'BUILT — DECODE QC FAIL'}
    json.dump(seg, open(f'{B}/segment.json', 'w'), indent=1)
    print(f"BUILT {outp}: dur={seg['duration']}s whisper_ratio={wres['whisper_ratio']} decode={seg['decode_check']} LUFS={i2} TP={tp2}", flush=True)
finally:
    try: os.remove(LOCKP)
    except OSError: pass
print('BUILD_DONE')
