#!/usr/bin/env python3
import hashlib, json, os, sys, time, urllib.request, urllib.parse, urllib.error
EP, DK = 'ep45', 'D20261221'
BASE = os.path.expanduser(f'~/workspace/new-channel/shorts/{EP}')
B = os.path.join(BASE, DK)
CFG = json.load(open(f'{B}/config.json')); TITLE = CFG['title']
qc = json.load(open(f'{B}/qc-results.json')); assert qc.get('qc_pass')
seg = json.load(open(f'{B}/segment.json'))
desc = open(f'{B}/description.txt').read().strip()
assert 'youtube.com/watch?v=9wmZx55EbIs' in desc
video = os.path.join(BASE, f'{EP}-short-{DK}-final-4k.mp4')
thumb = os.path.join(BASE, f'{EP}-short-{DK}-thumb.jpg')
assert os.path.getsize(thumb) < 2000000
print('thumb sha256', hashlib.sha256(open(thumb,'rb').read()).hexdigest(), 'score 93')
tok = json.loads(os.environ['YT_TOKEN_CFB_JSON'])
data = urllib.parse.urlencode({'client_id': tok['client_id'], 'client_secret': tok['client_secret'],
    'refresh_token': tok['refresh_token'], 'grant_type': 'refresh_token'}).encode()
r = json.load(urllib.request.urlopen(urllib.request.Request(tok.get('token_uri','https://oauth2.googleapis.com/token'), data=data)))
AT = r['access_token']
def req(method, url, body=None, headers=None, raw=None):
    h = {'Authorization': f'Bearer {AT}'}
    if headers: h.update(headers)
    d = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    if body is not None: h['Content-Type'] = 'application/json'
    try:
        resp = urllib.request.urlopen(urllib.request.Request(url, data=d, headers=h, method=method))
        return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
st, _, body = req('GET', 'https://www.googleapis.com/youtube/v3/channels?part=id,snippet,contentDetails&mine=true')
ch = json.loads(body)['items'][0]; print('channel', ch['id'], ch['snippet']['title'])
assert ch['id'] == 'UCqcJIG2GMOYmv3eYwItKdqQ'
pl = ch['contentDetails']['relatedPlaylists']['uploads']
scanned = 0; page = None
while scanned < 150:
    u = f'https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId={pl}&maxResults=50' + (f'&pageToken={page}' if page else '')
    j = json.loads(req('GET', u)[2])
    for it in j.get('items', []):
        scanned += 1
        if it['snippet']['title'] == TITLE:
            print('DUPLICATE BLOCK', it['snippet']['resourceId']['videoId']); sys.exit(2)
    page = j.get('nextPageToken')
    if not page: break
print('duplicate scan PASS', scanned)
size = os.path.getsize(video)
meta = {'snippet': {'title': TITLE, 'description': desc, 'tags': CFG['tags'], 'categoryId': '27', 'defaultLanguage': 'en'},
        'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}}
st, hd, body = req('POST', 'https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
                   meta, {'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'video/mp4'})
print('insert session', st)
if st == 403 and b'quota' in body.lower():
    print('QUOTA_403_STUDIO_ROUTE_REQUIRED'); sys.exit(5)
assert st == 200, body[:300]
loc = hd['Location']; vid = None; offset = 0
with open(video, 'rb') as f:
    while offset < size:
        chunk = f.read(8*1024*1024); end = offset + len(chunk) - 1
        st, hd, body = req('PUT', loc, headers={'Content-Length': str(len(chunk)), 'Content-Range': f'bytes {offset}-{end}/{size}'}, raw=chunk)
        if st in (200, 201): vid = json.loads(body)['id']; break
        assert st == 308, (st, body[:300])
        offset = end + 1
print('UPLOAD_COMPLETE', vid, 'https://www.youtube.com/watch?v=' + vid)
time.sleep(5)
st, _, body = req('POST', f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}&uploadType=media',
                  headers={'Content-Type': 'image/jpeg'}, raw=open(thumb,'rb').read())
print('thumbnails.set', st)
st, _, body = req('GET', 'https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50')
target = next((p for p in json.loads(body).get('items', []) if p['snippet']['title'] == 'Dead Retailers'), None)
print('playlist', bool(target), target['id'] if target else '')
if target:
    st, _, body = req('POST', 'https://www.googleapis.com/youtube/v3/playlistItems?part=snippet',
        {'snippet': {'playlistId': target['id'], 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}})
    print('playlist insert', st)
st, _, body = req('PUT', 'https://www.googleapis.com/youtube/v3/videos?part=status',
    {'id': vid, 'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}})
print('synthetic update', st)
st, _, body = req('GET', f'https://www.googleapis.com/youtube/v3/videos?part=snippet,status,contentDetails&id={vid}')
it = json.loads(body)['items'][0]
print('READBACK', it['snippet']['title'], it['snippet']['channelId'], it['status'], it['contentDetails'].get('duration'),
      'thumbs', list(it['snippet'].get('thumbnails', {}).keys()))
seg['youtube'] = 'https://www.youtube.com/watch?v=' + vid; seg['youtube_id'] = vid
seg['final_verify'] = {'privacy': it['status']['privacyStatus'], 'containsSyntheticMedia': it['status'].get('containsSyntheticMedia'),
                       'madeForKids': it['status'].get('selfDeclaredMadeForKids'), 'duration': it['contentDetails'].get('duration')}
json.dump(seg, open(f'{B}/segment.json', 'w'), indent=1)
print('DONE', seg['youtube'])
