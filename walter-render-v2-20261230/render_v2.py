#!/usr/bin/env python3
"""Walter Murch render v2: 16 unique slots/slug, blurred-fill + uncropped fg,
subtle zoompan alternate in/out 1.0<->1.08, NO hflip, NO eq/hue, hard cuts,
ASS burned as-is, stem-only AAC192k, crf18, faststart, duration = stem.
Usage: render_v2.py <slug> <base_dir> <stem_wav> <ass> <stem_dur> <out_mp4>
base_dir contains cue-table.json and <slug>/slot-00..15.jpg
"""
import subprocess, sys, os, json, math

slug, base, stem, ass, dur, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
cue = json.load(open(os.path.join(base, 'cue-table.json')))[slug]
assert len(cue) == 16, len(cue)
assert len({c['sha256'] for c in cue}) == 16, 'slot shas not unique'
assert all(not c.get('mirrored') for c in cue)

FPS = 30
total_frames = math.floor(dur * FPS)
bounds = [round(c['start'] * FPS) for c in cue] + [total_frames]
frames = [bounds[i + 1] - bounds[i] for i in range(16)]
assert all(f > 0 for f in frames), frames
assert sum(frames) == total_frames

# Canvas 2160x3840 (2x) for smooth zoompan downscale to 1080x1920.
# Foreground fit inside 2000x3556 = canvas/1.08 so max zoom never crops fg.
inputs, fc = [], []
for i, c in enumerate(cue):
    inputs += ['-i', os.path.join(base, c['file'])]
    n = frames[i]
    if i % 2 == 0:  # zoom in 1.00 -> 1.08
        z = f"min(1+0.08*on/{max(n-1,1)},1.08)"
    else:           # zoom out 1.08 -> 1.00
        z = f"max(1.08-0.08*on/{max(n-1,1)},1.0)"
    fc.append(
        f"[{i}:v]split=2[bg{i}][fg{i}];"
        f"[bg{i}]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,gblur=sigma=60[bgc{i}];"
        f"[fg{i}]scale=2000:3556:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,setsar=1[fgs{i}];"
        f"[bgc{i}][fgs{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,"
        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps={FPS},"
        f"setpts=PTS-STARTPTS[v{i}]"
    )
ass_esc = ass.replace('\\', '/').replace(':', '\\:').replace("'", "\\'")
fc.append(''.join(f'[v{i}]' for i in range(16)) +
          f"concat=n=16:v=1:a=0,subtitles='{ass_esc}',format=yuv420p[vout]")
cmd = ['ffmpeg', '-y', '-v', 'error', *inputs, '-i', stem,
       '-filter_complex', ';'.join(fc), '-map', '[vout]', '-map', '16:a',
       '-t', f'{dur:.3f}', '-r', str(FPS),
       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
       '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
       '-movflags', '+faststart', out]
print(json.dumps({'slug': slug, 'total_frames': total_frames, 'slot_frames': frames}))
subprocess.run(cmd, check=True)
print('DONE', out, os.path.getsize(out))
