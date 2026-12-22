#!/usr/bin/env python3
"""Stage A: build candidate pool per beat from Mixkit + Coverr (free license)
and Wikimedia Commons artifacts (PD/CC0/CC-BY only). Download 360p, extract
frames, contact sheets per beat, pool.json. Legitimate lanes only."""
import json, os, re, subprocess, sys, time, hashlib
import urllib.request, urllib.parse

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
OUT = 'pool_out'
os.makedirs(OUT + '/frames', exist_ok=True)
os.makedirs(OUT + '/sheets', exist_ok=True)
briefs = json.load(open('stoic-footage/briefs.json'))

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

pool = {}

# ---- Mixkit + Coverr per non-artifact beat ----
for beat, spec in briefs['beats'].items():
    if spec['artifact']:
        continue
    cands = {}
    for q in spec['queries']:
        # Mixkit
        try:
            html = get(f"https://mixkit.co/free-stock-video/{slugify(q)}/").decode('utf-8', 'ignore')
            for m in re.finditer(r'/free-stock-video/([a-z0-9-]+)-(\d+)/', html):
                slug, vid = m.group(1), m.group(2)
                title = slug.replace('-', ' ')
                if title_ok(title, q):
                    cands.setdefault('mixkit-' + vid, {
                        'source_id': 'mixkit-' + vid, 'lane': 'mixkit', 'title': title,
                        'page': f'https://mixkit.co/free-stock-video/{slug}-{vid}/',
                        'mp4': f'https://assets.mixkit.co/videos/{vid}/{vid}-360.mp4',
                        'license': 'Mixkit Free License (free commercial use, no attribution required; credit recorded anyway)',
                        'credit': f'Mixkit - {title} ({vid})', 'query': q})
        except Exception as e:
            print(beat, 'mixkit', q, 'ERR', e, flush=True)
        time.sleep(1.5)
        # Coverr
        try:
            html = get('https://coverr.co/s?q=' + urllib.parse.quote(q)).decode('utf-8', 'ignore')
            for m in re.finditer(r'cdn\.coverr\.co/videos/(coverr-[a-z0-9-]+)/360p\.mp4', html):
                slug = m.group(1)
                title = slug[len('coverr-'):].replace('-', ' ')
                title = re.sub(r'\s+\d+$', '', title)
                if title_ok(title, q):
                    cands.setdefault(slug, {
                        'source_id': slug, 'lane': 'coverr', 'title': title,
                        'page': 'https://coverr.co/s?q=' + urllib.parse.quote(q),
                        'mp4': f'https://cdn.coverr.co/videos/{slug}/360p.mp4',
                        'license': 'Coverr License (free use incl. commercial; credit recorded anyway)',
                        'credit': f'Coverr - {title}', 'query': q})
        except Exception as e:
            print(beat, 'coverr', q, 'ERR', e, flush=True)
        time.sleep(1.5)
    lst = list(cands.values())[:26]
    pool[beat] = lst
    print(beat, len(lst), flush=True)

# ---- Wikimedia Commons artifacts ----
CATS = {
 'artifact-epictetus': ['Category:Epictetus'],
 'artifact-seneca': ['Category:Seneca the Younger', 'Category:Lucius Annaeus Seneca'],
 'artifact-marcus': ['Category:Marcus Aurelius'],
 'artifact-enchiridion': ['Category:Enchiridion of Epictetus', 'Category:Epictetus'],
 'artifact-manuscript': ['Category:Stoicism', 'Category:Ancient Greek manuscripts'],
}
KEYS = {'artifact-epictetus': ['epictet'], 'artifact-seneca': ['seneca'],
        'artifact-marcus': ['marcus', 'aurelius', 'meditations'],
        'artifact-enchiridion': ['enchiridion', 'epictet', 'encheiridion'],
        'artifact-manuscript': ['stoic', 'manuscript', 'papyrus', 'scroll']}
def commons(cat):
    titles = []
    cont = ''
    for _ in range(4):
        u = ('https://commons.wikimedia.org/w/api.php?action=query&format=json&list=categorymembers'
             '&cmtype=file&cmlimit=100&cmtitle=' + urllib.parse.quote(cat) + cont)
        d = json.loads(get(u))
        titles += [x['title'] for x in d['query']['categorymembers']]
        if 'continue' not in d:
            break
        cont = '&cmcontinue=' + urllib.parse.quote(d['continue']['cmcontinue'])
        time.sleep(1)
    return titles

for beat, cats in CATS.items():
    titles = []
    for cat in cats:
        try:
            titles += commons(cat)
        except Exception as e:
            print(beat, cat, 'ERR', e, flush=True)
    titles = [t for t in dict.fromkeys(titles)
              if re.search(r'\.(jpg|jpeg|png)$', t, re.I)
              and any(k in t.lower() for k in KEYS[beat])]
    cands = []
    for i in range(0, len(titles), 40):
        batch = titles[i:i + 40]
        u = ('https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo'
             '&iiprop=url|extmetadata&iiurlwidth=640&titles=' + urllib.parse.quote('|'.join(batch)))
        try:
            d = json.loads(get(u))
        except Exception as e:
            print(beat, 'imageinfo ERR', e, flush=True)
            continue
        for page in d['query']['pages'].values():
            ii = (page.get('imageinfo') or [{}])[0]
            lic = ((ii.get('extmetadata') or {}).get('LicenseShortName') or {}).get('value', '')
            if not re.match(r'(Public domain|CC0|CC BY( \d\.\d)?$|CC BY \d\.\d)', lic or ''):
                continue
            if 'SA' in lic or 'NC' in lic or 'ND' in lic:
                continue
            artist = re.sub(r'<[^>]+>', '', ((ii.get('extmetadata') or {}).get('Artist') or {}).get('value', ''))[:80]
            title = page['title'].replace('File:', '')
            cands.append({'source_id': 'commons-' + hashlib.sha1(title.encode()).hexdigest()[:10],
                          'lane': 'wikimedia-commons', 'title': title,
                          'page': ii.get('descriptionurl', ''), 'mp4': None,
                          'still': ii.get('thumburl') or ii.get('url'),
                          'license': lic, 'credit': f'Wikimedia Commons - {title} ({lic})' + (f' by {artist}' if artist else ''),
                          'query': beat})
        time.sleep(1)
    pool[beat] = cands[:34]
    print(beat, len(pool[beat]), 'of', len(titles), flush=True)

# ---- download + frames ----
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

for beat, lst in pool.items():
    for c in lst:
        base = f"{OUT}/frames/{beat}__{c['source_id']}"
        try:
            if c.get('mp4'):
                mp4 = base + '.mp4'
                data = get(c['mp4'], timeout=90)
                open(mp4, 'wb').write(data)
                c['mp4_bytes'] = len(data)
                c['mp4_sha256'] = hashlib.sha256(data).hexdigest()
                dur = sh(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {mp4}").stdout.strip()
                c['duration_s'] = float(dur) if dur else None
                for tag, t in [('a', 1.0), ('b', (c['duration_s'] or 6) / 2), ('c', max(1.0, (c['duration_s'] or 6) - 1))]:
                    sh(f"ffmpeg -v error -ss {t:.2f} -i {mp4} -frames:v 1 -vf scale=320:-2 -y {base}_{tag}.jpg")
                os.remove(mp4)
            else:
                data = get(c['still'], timeout=60)
                open(base + '_b.jpg', 'wb').write(data)
                c['still_bytes'] = len(data)
                c['still_sha256'] = hashlib.sha256(data).hexdigest()
                c['duration_s'] = None
            frames = [f for f in [base + '_a.jpg', base + '_b.jpg', base + '_c.jpg'] if os.path.exists(f) and os.path.getsize(f) > 2000]
            c['frames'] = [os.path.basename(f) for f in frames]
            c['frame_sha256'] = {os.path.basename(f): hashlib.sha256(open(f, 'rb').read()).hexdigest() for f in frames}
        except Exception as e:
            c['frames'] = []
            c['error'] = str(e)[:200]
    print(beat, 'framed', sum(1 for c in lst if c.get('frames')), '/', len(lst), flush=True)

json.dump(pool, open(OUT + '/pool.json', 'w'), indent=1)

# ---- contact sheets per beat (mid frame, labeled) ----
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
print('DONE', {b: len(v) for b, v in pool.items()})
