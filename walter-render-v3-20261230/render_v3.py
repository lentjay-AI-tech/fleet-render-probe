#!/usr/bin/env python3
"""Walter Murch render v3: 26 motion clips/slug 720x1280 -> 1080x1920/30 lanczos
upscale, trim each clip to exact slot frames, hard cuts, NO hflip/letterbox/eq,
v4 phrase ASS burned, stem-only AAC192k, crf18, faststart, duration = stem.
Usage: render_v3.py <slug> <base_dir> <stem_wav> <ass> <stem_dur> <out_mp4>
base_dir contains cue-table-v2.json and <slug>/slot-00..25.mp4
"""
import subprocess, sys, os, json, math

slug, base, stem, ass, dur, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
cue = json.load(open(os.path.join(base, 'cue-table-v2.json')))[slug]
assert len(cue) == 26, len(cue)
assert len({c['sha256'] for c in cue}) == 26, 'slot shas not unique'
assert all(not c.get('mirrored') for c in cue)
assert all(c['end'] - c['start'] <= 3.501 for c in cue)

FPS = 30
total_frames = math.floor(dur * FPS)
bounds = [round(c['start'] * FPS) for c in cue] + [total_frames]
frames = [bounds[i + 1] - bounds[i] for i in range(26)]
assert all(f > 0 for f in frames), frames
assert sum(frames) == total_frames
# clip must cover its slot frames
for c, n in zip(cue, frames):
    assert c['clip_duration'] * FPS >= n - 1, (c['slot'], c['clip_duration'], n)

inputs, fc = [], []
for i, c in enumerate(cue):
    inputs += ['-i', os.path.join(base, c['file'])]
    n = frames[i]
    fc.append(
        f"[{i}:v]fps={FPS},trim=end_frame={n},setpts=PTS-STARTPTS,"
        f"scale=1080:1920:flags=lanczos,setsar=1[v{i}]"
    )
ass_esc = ass.replace('\\', '/').replace(':', '\\:').replace("'", "\\'")
fc.append(''.join(f'[v{i}]' for i in range(26)) +
          f"concat=n=26:v=1:a=0,subtitles='{ass_esc}',format=yuv420p[vout]")
cmd = ['ffmpeg', '-y', '-v', 'error', *inputs, '-i', stem,
       '-filter_complex', ';'.join(fc), '-map', '[vout]', '-map', '26:a',
       '-t', f'{dur:.3f}', '-r', str(FPS),
       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
       '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
       '-movflags', '+faststart', out]
print(json.dumps({'slug': slug, 'total_frames': total_frames,
                  'bounds': bounds, 'slot_frames': frames}))
subprocess.run(cmd, check=True)
print('DONE', out, os.path.getsize(out))
