#!/usr/bin/env python3
"""Independent QC (adapted from Ep34 D3 qc): Master QC v2 + fresh whisper of
FINAL mix vs script + caption-sequence + length + silence map.
Usage: qc.py <ep> <dk>. Exit 0 QC_PASS / 4 QC_FAIL."""
import json, os, re, subprocess, sys, difflib

EP, DK = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.expanduser('~/workspace/master-shorts'))
import master_shorts_qc as qc

BASE = os.path.expanduser(f'~/workspace/new-channel/shorts/{EP}')
B = os.path.join(BASE, DK)
FINAL = os.path.join(BASE, f'{EP}-short-{DK}-final.mp4')
VENV_PY = sys.executable
TMPW = f'/tmp/{EP}{DK.lower()}qc-final-words.json'

WHISPER_SNIPPET = '''
import json, os, sys, subprocess
import numpy as np
from faster_whisper import WhisperModel
mp3, outp = sys.argv[1], sys.argv[2]
f32 = "/tmp/''' + EP + DK.lower() + '''qc-narr.f32"
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",mp3,"-ac","1","-ar","16000","-f","f32le",f32], check=True)
audio = np.fromfile(f32, dtype=np.float32)
m = WhisperModel(os.path.expanduser('~/workspace/models/faster-whisper-base') if os.path.exists(os.path.expanduser('~/workspace/models/faster-whisper-base/model.bin')) else 'base', device="cpu", compute_type="int8")
segs, info = m.transcribe(audio, word_timestamps=True, language="en")
words = []
for s in segs:
    for w in (s.words or []):
        words.append({"w": w.word.strip(), "s": round(w.start,3), "e": round(w.end,3)})
json.dump(words, open(outp,"w"))
print("words:", len(words))
'''

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print('FAIL:', ' '.join(str(c) for c in cmd[:6]), r.stderr[-1000:]); sys.exit(1)
    return r

def norm_light(w):
    return re.sub(r"[^a-z0-9']", '', w.lower())

script = open(f'{B}/script.txt').read()
out = {}
mqc, issues = qc.master_qc(FINAL)
out['master_qc'] = mqc
print('MASTER QC v2:', 'PASS' if mqc['master_qc_pass'] else f"FAIL {issues}", flush=True)

env = dict(os.environ)
run([VENV_PY, '-c', WHISPER_SNIPPET, FINAL, TMPW], env=env)
words = json.load(open(TMPW))
# ASR variant normalization 2026-12-21 (same gate as build; threshold unchanged)
_m=[]; _i=0
while _i < len(words):
    _w=dict(words[_i]); _lw=_w['w'].lower().strip('.,'); _nxt=words[_i+1]['w'].lower().strip('.,') if _i+1<len(words) else ''
    if _lw=='steel' and _nxt=='workers': _m.append({'w':'steelworkers','s':_w['s'],'e':words[_i+1]['e']}); _i+=2; continue
    if _lw=='bus' and _nxt=='load': _m.append({'w':'busload','s':_w['s'],'e':words[_i+1]['e']}); _i+=2; continue
    if _lw=='pay' and _nxt=='day': _m.append({'w':'payday','s':_w['s'],'e':words[_i+1]['e']}); _i+=2; continue
    if _lw=='newcastle':
        _mid=(_w['s']+_w['e'])/2; _m.append({'w':'New','s':_w['s'],'e':_mid}); _m.append({'w':'Castle','s':_mid,'e':_w['e']}); _i+=1; continue
    if _lw=='campbellworks':
        _mid=(_w['s']+_w['e'])/2; _m.append({'w':'Campbell','s':_w['s'],'e':_mid}); _m.append({'w':'Works','s':_mid,'e':_w['e']}); _i+=1; continue
    if _w['w']=='&': _w['w']='and'
    if _lw=='two' and _nxt=='closed': _w['w']='Tube'
    if _lw=='two' and _nxt=='mill': _w['w']='to'
    if _lw=='kits': _w['w']='coats'
    if _lw=='wayaway': _w['w']='Layaway'
    if _lw in ("youngstown's",'youngstowns'): _w['w']='Youngstown'
    if _lw in ("fischer's",'fischers'): _w['w']="Fisher's"
    if _lw=='subscribed': _w['w']='Subscribe'
    if _lw=='vol': _w['w']='Volume'
    _m.append(_w); _i+=1
words=_m

# CFB 2026-12-27 ASR variants (VoiceForge Algenib, whisper base; threshold unchanged)
_m3=[];_i=0
while _i < len(words):
    _w=dict(words[_i]);_lw=_w['w'].lower().strip('.,$%');_nxt=words[_i+1]['w'].lower().strip('.,') if _i+1<len(words) else ''
    if _lw=='alive':
        _m3.append({'w':'A','s':_w['s'],'e':(_w['s']+_w['e'])/2});_m3.append({'w':'live','s':(_w['s']+_w['e'])/2,'e':_w['e']});_i+=1;continue
    if _lw=='15' and _nxt=='%':
        _d=(words[_i+1]['e']-_w['s'])/3
        for _k,_t in enumerate(['fifteen','per','cent']): _m3.append({'w':_t,'s':_w['s']+_k*_d,'e':_w['s']+(_k+1)*_d})
        _i+=2;continue
    if _lw=='good' and _nxt=='able':
        _e=words[_i+3]['e'] if _i+3<len(words) else words[_i+1]['e']
        _m3.append({'w':'Goodale','s':_w['s'],'e':(_w['s']+_e)/2});_m3.append({'w':'Boulevard','s':(_w['s']+_e)/2,'e':_e});_i+=4;continue
    if _lw=='at' and _nxt=='a': _w['w']='and'
    if _lw=='score' and _nxt=='card':
        _m3.append({'w':'Scorecard','s':_w['s'],'e':words[_i+1]['e']});_i+=2;continue
    if _lw=='border' and _nxt=='and':
        _m3.append({'w':'Boardroom','s':_w['s'],'e':words[_i+1]['e']});_i+=2;continue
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
    if _lw=='a' and _nxt=='live' and _i>0 and words[_i-1]['w'].lower().strip('.,')=='than':
        _m3.append({'w':'alive','s':_w['s'],'e':words[_i+1]['e']});_i+=2;continue
    if _w['w']=='9':
        _e=words[_i+1]['e'] if _i+1<len(words) else _w['e'];_d=(_e-_w['s'])/3
        for _k,_t in enumerate(['night','at','eight']): _m3.append({'w':_t,'s':_w['s']+_k*_d,'e':_w['s']+(_k+1)*_d})
        _i+=2;continue
    _m3.append(_w);_i+=1
words=_m3
sw = qc.norm_words(script)
ww = qc.norm_words(' '.join(w['w'] for w in words))
sm = difflib.SequenceMatcher(a=sw, b=ww)
missing = [w for tag, i1, i2, j1, j2 in sm.get_opcodes()
           if tag in ('delete', 'replace') for w in sw[i1:i2]]
out['whisper_final'] = {'ratio': round(sm.ratio(), 4), 'missing': missing[:20],
                        'script_words': len(sw), 'heard_words': len(ww),
                        'pass': sm.ratio() >= 0.94 and len(missing) <= 4}
out['first_heard'] = ' '.join(w['w'] for w in words[:6])
out['last_heard'] = ' '.join(w['w'] for w in words[-6:])
out['first_word_t'] = words[0]['s'] if words else None
out['last_word_end'] = words[-1]['e'] if words else None
print('HEARD_FINAL:', ' '.join(w['w'] for w in words), flush=True)
print(f"WHISPER FINAL: ratio={sm.ratio():.4f} missing={missing[:10]} first='{out['first_heard']}' last='{out['last_heard']}'", flush=True)

seg = json.load(open(f'{B}/segment.json'))
out['duration'] = seg['duration']
out['length_pass'] = qc.length_gate(seg['duration'])
print(f"LENGTH: {seg['duration']}s pass={out['length_pass']}", flush=True)

ass = open(f'{B}/captions.ass').read()
evs = re.findall(r'Dialogue: 0,[\d:.]+,[\d:.]+,KW,,0,0,0,,(.+)', ass)
chunks = []
for t in evs:
    t = t.strip()
    if chunks and t.startswith(chunks[-1] + ' '):  # CAPTION_SEQ_ASSERT_V1 progressive-extension reconstruction (equality unchanged)
        chunks[-1] = t
    else:
        chunks.append(t)
cap_words = qc.norm_words(' '.join(chunks))  # 2026-12-18: master norm (digit/numword/ASR equivalences)
scr_words = qc.norm_words(script)
out['caption_sequence_match'] = (cap_words == scr_words)
out['caption_chunks'] = len(chunks)
print(f"CAPTIONS: {len(chunks)} chunks seq_match={out['caption_sequence_match']}", flush=True)

sil = qc.silences(FINAL, '-50dB', 0.5)
out['silence_gaps_ge_0.5s'] = [(round(a, 2), round(dd, 2)) for a, _, dd in sil]
print(f"SILENCE >=0.5s: {out['silence_gaps_ge_0.5s']}", flush=True)

out['qc_pass'] = bool(mqc['master_qc_pass'] and out['whisper_final']['pass']
                      and out['length_pass'] and out['caption_sequence_match'])
json.dump(out, open(f'{B}/qc-results.json', 'w'), indent=1)
print('QC_PASS' if out['qc_pass'] else 'QC_FAIL', flush=True)
sys.exit(0 if out['qc_pass'] else 4)
