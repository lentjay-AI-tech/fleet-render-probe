import csv, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voiceforge
lo, hi = int(sys.argv[1]), int(sys.argv[2])
os.makedirs('out', exist_ok=True)
rows = list(csv.DictReader(open('queue.csv')))
done = fail = 0; manifest = []
for r in rows:
    n = int(r['queue_order'])
    if not (lo <= n <= hi): continue
    out = f"out/{n:03d}-{r['clip_id']}.mp3"
    try:
        path, meta = voiceforge.synth(r['exact_line'], r['voiceforge_id'])
        data = open(path, 'rb').read(); open(out, 'wb').write(data)
        manifest.append({**{k: r[k] for k in ('queue_order','clip_id','speaker','voiceforge_id','exact_line')},
                         'file': out, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'meta': str(meta)[:300]})
        done += 1; print(f"OK {n} {r['clip_id']} {len(data)}", flush=True)
    except Exception as e:
        fail += 1; print(f"FAIL {n} {r['clip_id']}: {str(e)[:200]}", flush=True)
        manifest.append({'queue_order': n, 'clip_id': r['clip_id'], 'error': str(e)[:300]})
json.dump({'range': [lo, hi], 'done': done, 'fail': fail, 'pool': voiceforge.pool_status(), 'manifest': manifest},
          open('out/manifest.json', 'w'), indent=1)
print(f"DONE {done} FAIL {fail}")
