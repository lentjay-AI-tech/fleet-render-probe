#!/usr/bin/env python3
"""THE CIRCUIT WIRE ep08 VOICE CURE 2 ON GITHUB (Mitchell Hashimoto seat).
Re-voices ONLY the 13 flite-fallback segments (turn06-15 + short1-3).
VoiceForge ONLY, Gemini 3.8 inside, flite/offline fallback DISABLED
fail-closed. A segment counts ONLY if engine proof =
voiceforge-gemini-3.8-inside:* with HTTP 200 recorded; anything else is
deleted and counted FAIL. Keys rotate least-used via VoiceForge pool;
exhausted pool = stop, no hammering, no generic substitute."""
import json, pathlib, subprocess, sys
ROOT = pathlib.Path.cwd()
sys.path.insert(0, str(ROOT/'intake/circuit-wire/ep08-cure2-20261230'))
import voiceforge
assert voiceforge.VF_FLITE_FALLBACK_DISABLED is True
assert not hasattr(voiceforge, '_flite_tts'), 'flite present: SEND_BACK'
Q = json.loads((ROOT/'intake/circuit-wire/ep08-cure2-20261230/cure2b-queue.json').read_text())['items']
OUT = ROOT/'ep08-cure2b-out'; OUT.mkdir(exist_ok=True)

def dur(p):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration','-of','csv=p=0',str(p)]).decode().strip())

print('pool', json.dumps({k: voiceforge.pool_status()[k] for k in
      ('provisioned_keys','eligible_now','eligible_accounts','cooling_down','models')}), flush=True)
segs, failures = [], []
for it in Q:
    f = OUT/f"{it['id']}-{it['sha256_text'][:12]}.mp3"
    try:
        out, meta = voiceforge.synth(it['text'], it['voice_id'], engine='voiceforge',
                                     require_38_inside=True)
        engine, statuses = meta.get('engine') or '', meta.get('gemini_statuses', [])
        if not engine.startswith('voiceforge-gemini-3.8-inside:') or 200 not in statuses:
            pathlib.Path(out).unlink(missing_ok=True)
            raise RuntimeError(f'engine proof failed engine={engine!r} statuses={statuses}')
        pathlib.Path(out).replace(f)
        segs.append({**it, 'file': f.name, 'duration_s': round(dur(f), 3),
                     'engine': engine, 'statuses': statuses})
        print(it['id'], 'OK', segs[-1]['duration_s'], engine, statuses, flush=True)
    except Exception as e:
        failures.append({'id': it['id'], 'error': str(e)[:400]})
        print(it['id'], 'FAIL', str(e)[:300], flush=True)
        # exhausted pool: remaining segments would only hammer dead keys.
        # VoiceForge already rotated every eligible key once for this segment;
        # if pool now shows 0 eligible, stop and preserve successes.
        if voiceforge.pool_status()['eligible_now'] == 0:
            for rest in Q[len(segs)+len(failures):]:
                failures.append({'id': rest['id'], 'error': 'not attempted: pool exhausted (0 eligible), fail-closed stop'})
            print('STOP pool exhausted, preserving', len(segs), 'successes', flush=True)
            break
result = {'voiced': len(segs), 'total': len(Q), 'segments': segs, 'failures': failures,
          'pool_after': {k: voiceforge.pool_status()[k] for k in
                         ('provisioned_keys','eligible_now','eligible_accounts','cooling_down')}}
(OUT/'cure2b-segments.json').write_text(json.dumps(result, indent=1))
print('RESULT voiced', len(segs), '/', len(Q), 'failures', len(failures), flush=True)
sys.exit(0 if len(segs) == len(Q) else 2)
