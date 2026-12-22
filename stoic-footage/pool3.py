#!/usr/bin/env python3
"""Stage A3 micro top-up: anger/carry/waiting/chains/house/sleep/office."""
import json, os, re, subprocess, time, hashlib
import urllib.request, urllib.parse
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
OUT = 'pool_out'
pool = json.load(open(OUT + '/pool.json'))
REJECT = re.compile(r'premium|female|\bwoman\b|women|\bgirl\b|topless|shirtless|girlfriend|teenage|teenager|\bkid\b|child|baby|devil|war paint|prosthetic|marijuana|weed|cigarette|christmas|valentine|popcorn|bikini|swimsuit|kissing|mom|daughter|green screen|hacker|couple|pregnant|dentist|selfie|vinyl|bonnet|golden gate', re.I)
def get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()
def slugify(q):
    return re.sub(r'[^a-z0-9]+', '-', q.lower()).strip('-')
STOP = set('man men a the of in on at with and or his her alone'.split())
def title_ok(title, query):
    tw = set(re.findall(r'[a-z]+', title.lower()))
    qw = [w for w in re.findall(r'[a-z]+', query.lower()) if w not in STOP]
    return any(w in tw or any(t.startswith(w[:5]) for t in tw) for w in qw) if qw else True
TOPUP = {
'anger-man': ['frustrated man', 'man arguing', 'angry businessman', 'man shouting phone', 'stressed man desk'],
'carry-weight': ['man carrying boxes', 'man carrying sack', 'worker carrying load', 'man carrying backpack mountain', 'man lifting box'],
'waiting-man': ['man waiting station', 'man waiting bench park', 'man sitting waiting room'],
'chains': ['chain fence gate', 'padlock chain gate', 'metal chain close', 'rusty chain fence'],
'house-interior': ['man sitting living room', 'man kitchen home morning', 'man house window'],
'sleep-wake': ['man waking up alarm', 'man sleeping bed night', 'man getting out of bed'],
'office-work': ['businessman office meeting', 'man working desk office', 'office meeting men'],
'cold-shower': ['shower head water', 'waterfall man standing'],
'stage': ['concert stage audience', 'theatre stage curtains'],
}
for beat, queries in TOPUP.items():
    have = {c['source_id'] for c in pool.get(beat, [])}
    added = []
    for q in queries:
        try:
            html = get(f"https://mixkit.co/free-stock-video/{slugify(q)}/").decode('utf-8', 'ignore')
            for m in re.finditer(r'/free-stock-video/([a-z0-9-]+)-(\d+)/', html):
                slug, vid = m.group(1), m.group(2)
                title = slug.replace('-', ' ')
                sid = 'mixkit-' + vid
                if sid not in have and title_ok(title, q) and not REJECT.search(title):
                    have.add(sid)
                    added.append({'source_id': sid, 'lane': 'mixkit', 'title': title,
                                  'page': f'https://mixkit.co/free-stock-video/{slug}-{vid}/',
                                  'mp4': f'https://assets.mixkit.co/videos/{vid}/{vid}-360.mp4',
                                  'license': 'Mixkit Free License (free commercial use, no attribution required; credit recorded anyway)',
                                  'credit': f'Mixkit - {title} ({vid})', 'query': q})
        except Exception as e:
            print(beat, 'mixkit', q, 'ERR', e, flush=True)
        time.sleep(1.5)
        try:
            html = get('https://coverr.co/s?q=' + urllib.parse.quote(q)).decode('utf-8', 'ignore')
            for m in re.finditer(r'cdn\.coverr\.co/videos/(coverr-[a-z0-9-]+)/360p\.mp4', html):
                slug = m.group(1)
                title = re.sub(r'\s+\d+$', '', slug[len('coverr-'):].replace('-', ' '))
                if slug not in have and title_ok(title, q) and not REJECT.search(title):
                    have.add(slug)
                    added.append({'source_id': slug, 'lane': 'coverr', 'title': title,
                                  'page': 'https://coverr.co/s?q=' + urllib.parse.quote(q),
                                  'mp4': f'https://cdn.coverr.co/videos/{slug}/360p.mp4',
                                  'license': 'Coverr License (free use incl. commercial; credit recorded anyway)',
                                  'credit': f'Coverr - {title}', 'query': q})
        except Exception as e:
            print(beat, 'coverr', q, 'ERR', e, flush=True)
        time.sleep(1.5)
    pool.setdefault(beat, []).extend(added[:24])
    print(beat, 'added', len(added[:24]), flush=True)

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)
for beat, lst in pool.items():
    for c in lst:
        if c.get('frames') or not c.get('mp4'):
            continue
        base = f"{OUT}/frames/{beat}__{c['source_id']}"
        try:
            data = get(c['mp4'], timeout=90)
            open(base + '.mp4', 'wb').write(data)
            c['mp4_bytes'] = len(data)
            c['mp4_sha256'] = hashlib.sha256(data).hexdigest()
            dur = sh(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {base}.mp4").stdout.strip()
            c['duration_s'] = float(dur) if dur else None
            for tag, t in [('a', 1.0), ('b', (c['duration_s'] or 6) / 2), ('c', max(1.0, (c['duration_s'] or 6) - 1))]:
                sh(f"ffmpeg -v error -ss {t:.2f} -i {base}.mp4 -frames:v 1 -vf scale=320:-2 -y {base}_{tag}.jpg")
            os.remove(base + '.mp4')
            frames = [f for f in [base + '_a.jpg', base + '_b.jpg', base + '_c.jpg']
                      if os.path.exists(f) and os.path.getsize(f) > 2000]
            c['frames'] = [os.path.basename(f) for f in frames]
            c['frame_sha256'] = {os.path.basename(f): hashlib.sha256(open(f, 'rb').read()).hexdigest() for f in frames}
        except Exception as e:
            c['frames'] = []
            c['error'] = str(e)[:200]
    print(beat, 'framed', sum(1 for c in lst if c.get('frames')), '/', len(lst), flush=True)
json.dump(pool, open(OUT + '/pool.json', 'w'), indent=1)
from PIL import Image, ImageDraw
for beat, lst in pool.items():
    items = [c for c in lst if c.get('frames')]
    if not items:
        continue
    cols, tw, th = 5, 320, 200
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * tw, rows * th), 'black')
    dr = ImageDraw.Draw(sheet)
    for i, c in enumerate(items):
        f = f"{OUT}/frames/{beat}__{c['source_id']}_b.jpg"
        if not os.path.exists(f):
            f = f"{OUT}/frames/{c['frames'][0]}"
        if not os.path.exists(f):
            continue
        try:
            im = Image.open(f).convert('RGB')
            im.thumbnail((tw, th - 28))
            x, y = (i % cols) * tw, (i // cols) * th
            sheet.paste(im, (x, y))
            dr.rectangle([x, y + th - 28, x + tw, y + th], fill='black')
            dr.text((x + 3, y + th - 26), f"{i} {c['source_id'][:26]}", fill='yellow')
            dr.text((x + 3, y + th - 14), c['title'][:52], fill='white')
        except Exception:
            pass
    sheet.save(f'{OUT}/sheets/{beat}.jpg', quality=72)
print('DONE3')
