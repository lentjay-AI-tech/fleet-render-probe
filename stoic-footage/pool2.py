#!/usr/bin/env python3
"""Stage A2: top-up thin beats + artifact stills (slow, descriptive UA) + IA pages.
Merges into pool_out/pool.json downloaded from pool release."""
import json, os, re, subprocess, time, hashlib
import urllib.request, urllib.parse

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
WUA = {'User-Agent': 'StoicFootageSourcing/1.0 (fleet-render-probe; contact via github lentjay-AI-tech) python-urllib'}
OUT = 'pool_out'
os.makedirs(OUT + '/frames', exist_ok=True)
os.makedirs(OUT + '/sheets', exist_ok=True)
pool = json.load(open(OUT + '/pool.json'))

REJECT = re.compile(r'premium|female|woman|women|girl|topless|shirtless|girlfriend|teenage|teenager|\bkid\b|child|baby|devil|war paint|prosthetic|marijuana|weed|cigarette|\bjoint\b|christmas|valentine|popcorn|bikini|swimsuit|kissing|\bmom\b|daughter|green screen|hacker|lingerie|nude', re.I)
ALLOW = {'family-talk': re.compile(r'woman|wife|mother|couple', re.I),
         'doctor-rest': re.compile(r'woman', re.I)}
def rejected(beat, title):
    if beat in ALLOW and ALLOW[beat].search(title) and not re.search(r'premium|topless|shirtless|girl|teenage|child', title, re.I):
        return False
    return bool(REJECT.search(title))

def get(url, headers=UA, timeout=40):
    req = urllib.request.Request(url, headers=headers)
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
'graveyard': ['cemetery tombstone', 'graveyard fog', 'old tombstones cemetery', 'grave flowers cemetery'],
'carry-weight': ['man carrying sack', 'worker carrying boxes', 'man lifting heavy box', 'man carrying backpack'],
'doctor-rest': ['doctor patient office', 'man doctor consultation', 'injured man resting'],
'stage': ['theater stage audience', 'empty stage spotlight', 'actor theater stage'],
'chains': ['metal chains close up', 'rusty chains', 'old chain links'],
'wardrobe': ['man getting dressed', 'clothes rack shirts', 'man buttoning shirt'],
'looking-man': ['man mirror reflection', 'man looking out window'],
'anger-man': ['frustrated man office', 'man arguing shouting', 'angry businessman desk'],
'drop-paper': ['throwing paper trash bin', 'crumpled paper ball', 'paper shredder office', 'man throwing away paper'],
'plain-meal': ['man eating simple meal', 'bowl of rice table', 'bread table meal', 'man drinking coffee morning'],
'breathing-man': ['man breathing fresh air', 'meditation breathing'],
'hands-work': ['hands repairing door', 'man fixing hinge', 'hands building wood'],
'fortress': ['castle fortress aerial', 'stone castle walls'],
'conversation': ['two men talking coffee', 'men talking table'],
'family-talk': ['father son conversation', 'family dinner table'],
'cliff-waves': ['ocean waves crashing rocks'],
'iron-gate': ['old iron gate', 'castle gate doors'],
'traffic-commute': ['traffic jam city cars'],
'cold-shower': ['man shower water head'],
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
                if sid not in have and title_ok(title, q) and not rejected(beat, title):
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
                if slug not in have and title_ok(title, q) and not rejected(beat, title):
                    have.add(slug)
                    added.append({'source_id': slug, 'lane': 'coverr', 'title': title,
                                  'page': 'https://coverr.co/s?q=' + urllib.parse.quote(q),
                                  'mp4': f'https://cdn.coverr.co/videos/{slug}/360p.mp4',
                                  'license': 'Coverr License (free use incl. commercial; credit recorded anyway)',
                                  'credit': f'Coverr - {title}', 'query': q})
        except Exception as e:
            print(beat, 'coverr', q, 'ERR', e, flush=True)
        time.sleep(1.5)
    pool.setdefault(beat, []).extend(added[:22])
    print(beat, 'added', len(added[:22]), 'total', len(pool[beat]), flush=True)

# ---- artifacts: slow Commons still fetch for existing + IA pages ----
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

for beat in [b for b in pool if b.startswith('artifact-')]:
    for c in pool[beat]:
        if c.get('frames'):
            continue
        base = f"{OUT}/frames/{beat}__{c['source_id']}"
        for attempt in range(3):
            try:
                data = get(c['still'], headers=WUA, timeout=60)
                if len(data) < 3000:
                    raise ValueError('small')
                open(base + '_b.jpg', 'wb').write(data)
                c['still_bytes'] = len(data)
                c['still_sha256'] = hashlib.sha256(data).hexdigest()
                c['frames'] = [os.path.basename(base + '_b.jpg')]
                c['frame_sha256'] = {c['frames'][0]: c['still_sha256']}
                c.pop('error', None)
                break
            except Exception as e:
                c['error'] = str(e)[:160]
                time.sleep(4 * (attempt + 1))
        time.sleep(2.5)
    print(beat, 'framed', sum(1 for c in pool[beat] if c.get('frames')), '/', len(pool[beat]), flush=True)

# IA page images for Seneca / Marcus / Epictetus / manuscript (PD texts)
IA = {'artifact-seneca': 'title:(seneca) AND mediatype:texts AND date:[1500 TO 1928]',
      'artifact-marcus': 'title:(marcus aurelius) AND mediatype:texts AND date:[1500 TO 1928]',
      'artifact-epictetus': 'title:(epictetus) AND mediatype:texts AND date:[1500 TO 1928]',
      'artifact-enchiridion': 'title:(enchiridion) AND mediatype:texts AND date:[1500 TO 1928]',
      'artifact-manuscript': 'title:(stoic) AND mediatype:texts AND date:[1500 TO 1928]'}
for beat, q in IA.items():
    have = {c['source_id'] for c in pool.get(beat, [])}
    try:
        u = ('https://archive.org/advancedsearch.php?q=' + urllib.parse.quote(q) +
             '&fl[]=identifier,title,date&rows=30&output=json')
        docs = json.loads(get(u, headers=WUA))['response']['docs']
    except Exception as e:
        print(beat, 'IA ERR', e, flush=True)
        continue
    added = 0
    for d in docs:
        if added >= 16:
            break
        for page in (5, 9):
            sid = f"ia-{d['identifier']}-p{page}"
            if sid in have:
                continue
            url = f"https://archive.org/download/{d['identifier']}/page/n{page}.jpg"
            base = f"{OUT}/frames/{beat}__{sid}"
            try:
                data = get(url, headers=WUA, timeout=60)
                if len(data) < 8000:
                    continue
                open(base + '_b.jpg', 'wb').write(data)
                pool.setdefault(beat, []).append({
                    'source_id': sid, 'lane': 'internet-archive', 'title': f"{d.get('title','')} ({d.get('date','')}) p.{page}",
                    'page': f"https://archive.org/details/{d['identifier']}", 'mp4': None, 'still': url,
                    'license': 'Public domain text (pre-1929 edition via Internet Archive)',
                    'credit': f"Internet Archive - {d.get('title','')} ({d['identifier']}) page {page}",
                    'query': beat, 'still_bytes': len(data),
                    'still_sha256': hashlib.sha256(data).hexdigest(),
                    'frames': [os.path.basename(base + '_b.jpg')],
                    'frame_sha256': {os.path.basename(base + '_b.jpg'): hashlib.sha256(data).hexdigest()},
                    'duration_s': None})
                added += 1
            except Exception as e:
                print(beat, sid, 'ERR', str(e)[:80], flush=True)
            time.sleep(1.5)
    print(beat, 'IA added', added, 'total', len(pool.get(beat, [])), flush=True)

# ---- frame new video candidates ----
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
print('DONE2', {b: sum(1 for c in v if c.get('frames')) for b, v in pool.items()})
