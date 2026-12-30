#!/usr/bin/env python3
"""Build ep08-master-cure2.mp3 + short1-3-cure2.mp3 on GitHub runner.
Segments already engine-proofed (Gemini 3.8 inside VoiceForge, HTTP 200).
500ms silence-only gaps, NO SFX. Loudnorm -14 LUFS TP<=-1 measured on
encoded mp3; timing JSON with engine per turn."""
import hashlib, json, pathlib, subprocess
ROOT = pathlib.Path.cwd()
SRC = ROOT/'intake/circuit-wire/ep08-cure2-20261230/audio'
OUT = ROOT/'ep08-cure2-master-out'; OUT.mkdir(exist_ok=True)
man = json.loads((SRC/'manifest.json').read_text())
assert len(man) == 18 and all('gemini-3.8-inside' in m['engine'] and 200 in m['statuses'] for m in man)

def dur(p):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration','-of','csv=p=0',str(p)]).decode())
def measure(p):
    r = subprocess.run(['ffmpeg','-nostdin','-i',str(p),'-af',
        'loudnorm=I=-14:TP=-1:LRA=11:print_format=json','-f','null','-'],
        capture_output=True, text=True).stderr
    m = json.loads(r[r.rfind('{'):r.rfind('}')+1])
    return {'lufs': float(m['input_i']), 'tp': float(m['input_tp']),
            'lra': float(m['input_lra']), 'thresh': float(m['input_thresh']),
            'offset': float(m['target_offset']), 'duration_s': round(dur(p),3)}
def loudnorm(src_wav, dst_mp3):
    # two-pass measured linear loudnorm (deterministic), TP -1.5 target
    m0 = measure(src_wav)
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m0['lufs']}:measured_TP={m0['tp']}"
          f":measured_LRA={m0['lra']}:measured_thresh={m0['thresh']}:offset={m0['offset']}:linear=true")
    tmp = OUT/'_norm.wav'
    subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-i',str(src_wav),'-ar','48000',
        '-af',af,'-c:a','pcm_s16le',str(tmp)],check=True)
    subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-i',str(tmp),'-ar','48000',
        '-codec:a','libmp3lame','-b:a','192k',str(dst_mp3)],check=True)
    m = measure(dst_mp3); total_gain = 0.0
    for _ in range(4):
        if -14.4 <= m['lufs'] <= -13.6 and m['tp'] <= -1.05: break
        gain = round(-14.0 - m['lufs'], 2); total_gain = round(total_gain + gain, 2)
        subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-i',str(tmp),'-ar','48000',
            '-af',f'volume={total_gain}dB,alimiter=limit=0.80:level=false',
            '-codec:a','libmp3lame','-b:a','192k',str(dst_mp3)],check=True)
        m = measure(dst_mp3)
    if total_gain: m['post_gain_db'] = total_gain
    tmp.unlink(missing_ok=True)
    return {k: m[k] for k in ('lufs','tp','lra','duration_s') if k in m} | \
           ({'post_gain_db': m['post_gain_db']} if 'post_gain_db' in m else {})

main = [m for m in man if m['kind'] == 'main']
sil = OUT/'silence-500ms.mp3'
subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-f','lavfi','-i',
    'anullsrc=r=48000:cl=mono','-t','0.5','-codec:a','libmp3lame',str(sil)],check=True)
lines = []
for i, s in enumerate(main):
    if i: lines.append(f"file '{sil}'")
    lines.append(f"file '{SRC/s['file']}'")
(OUT/'concat-cure2.txt').write_text('\n'.join(lines)+'\n')
raw = OUT/'_raw.wav'
subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-f','concat','-safe','0',
    '-i',str(OUT/'concat-cure2.txt'),'-ar','48000','-c:a','pcm_s16le',str(raw)],check=True)
mm = loudnorm(raw, OUT/'ep08-master-cure2.mp3'); raw.unlink(missing_ok=True)
t, timing = 0.0, []
for i, s in enumerate(main):
    if i: t += 0.5
    d = round(dur(SRC/s['file']), 3)
    timing.append({**s, 'start_s': round(t,3), 'end_s': round(t+d,3), 'duration_s': d})
    t += d
shorts = {}
for s in [m for m in man if m['kind'] == 'short']:
    wav = OUT/f"_{s['id']}.wav"
    subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-i',str(SRC/s['file']),
        '-ar','48000','-c:a','pcm_s16le',str(wav)],check=True)
    shorts[s['id']] = {**loudnorm(wav, OUT/f"{s['id']}-cure2.mp3"),
                       'engine': s['engine'], 'statuses': s['statuses'],
                       'file': f"{s['id']}-cure2.mp3", 'segment_file': s['file']}
    wav.unlink(missing_ok=True)
result = {'episode': 'THE CIRCUIT WIRE ep08', 'cure': 'cure2',
          'master': 'ep08-master-cure2.mp3', 'master_measure': mm,
          'master_sha256': hashlib.sha256((OUT/'ep08-master-cure2.mp3').read_bytes()).hexdigest(),
          'master_bytes': (OUT/'ep08-master-cure2.mp3').stat().st_size,
          'engine_per_turn': '15/15', 'shorts_engine': '3/3',
          'shorts': shorts, 'timing': timing, 'gaps': '500ms silence only, no SFX'}
(OUT/'cure2-master.json').write_text(json.dumps(result, indent=1))
print(json.dumps({k: result[k] for k in
      ('master_measure','engine_per_turn','shorts','master_sha256','master_bytes')}, indent=1))
assert mm['duration_s'] < 600 and -14.5 <= mm['lufs'] <= -13.5 and mm['tp'] <= -1.0
for v in shorts.values():
    assert -14.5 <= v['lufs'] <= -13.5 and v['tp'] <= -1.0
print('PASS master+shorts loudness/duration')
