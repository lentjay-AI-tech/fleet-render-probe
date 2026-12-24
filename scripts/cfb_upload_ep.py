#!/usr/bin/env python3
"""CFB Ep44-46 GitHub-side uploader. Token from env secret only, never printed.
Dedupe exact-title guard. Private+publishAt, thumb, captions, playlist, comment.
Studio-owed: paid promotion, end screen, pin comment."""
import glob, json, os, sys, time
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession

EP = os.environ['EP']; WORK = os.environ.get('WORK', 'work/a')
pkg = json.load(open(glob.glob(f'{WORK}/*-upload-package-with-infomercial.json')[0]))
video = f'{WORK}/final-ep{EP}-4k.mp4'
thumb = glob.glob(f'{WORK}/*-thumbnail-final.jpg')[0]
srt = glob.glob(f'{WORK}/ep{EP}-captions-with-infomercial.srt')[0]
assert pkg['privacy'] == 'private' and pkg['paid_promotion'] is True
assert pkg['ai_disclosure'] is True and pkg['made_for_kids'] is False
print('title:', pkg['title'], '| publishAt:', pkg.get('publishAt'), '| playlist:', pkg['playlist_id'], '| size:', os.path.getsize(video), flush=True)

tok = json.loads(os.environ['YT_TOKEN_CFB_JSON'])
s = AuthorizedSession(Credentials.from_authorized_user_info(tok))
r = s.get('https://www.googleapis.com/youtube/v3/channels', params={'part': 'id,contentDetails', 'mine': 'true'})
print('channels status', r.status_code, r.text[:400] if r.status_code>=300 else '', flush=True)
r.raise_for_status(); ch = r.json()['items'][0]
assert ch['id'] == pkg['channel_id'], f"channel mismatch {ch['id']}"
uploads = ch['contentDetails']['relatedPlaylists']['uploads']; page = None
while True:
    kw = {'part': 'snippet', 'playlistId': uploads, 'maxResults': 50}
    if page: kw['pageToken'] = page
    d = s.get('https://www.googleapis.com/youtube/v3/playlistItems', params=kw).json()
    for it in d.get('items', []):
        if 'kaufmann' in it['snippet']['title'].lower():
            print('dedupe same-company existing (held, untouched):', it['snippet']['resourceId']['videoId'], it['snippet']['title'], flush=True)
        assert it['snippet']['title'] != pkg['title'], f"DUPLICATE exact title: {it['snippet']['resourceId']['videoId']}"
    page = d.get('nextPageToken')
    if not page: break
print('dedupe clean, channel ok', flush=True)

size = os.path.getsize(video)
status = {'privacyStatus': 'private', 'selfDeclaredMadeForKids': False,
          'containsSyntheticMedia': True}
if pkg.get('publishAt'): status['publishAt'] = pkg['publishAt']  # else PRIVATE 12h hold, unscheduled
meta = {'snippet': {'title': pkg['title'], 'description': pkg['description'], 'tags': pkg['tags'],
                    'categoryId': pkg['category_id'], 'defaultLanguage': 'en'},
        'status': status}
r = s.post('https://www.googleapis.com/upload/youtube/v3/videos',
           params={'uploadType': 'resumable', 'part': 'snippet,status'},
           headers={'Content-Type': 'application/json; charset=UTF-8',
                    'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'video/mp4'},
           data=json.dumps(meta))
r.raise_for_status(); loc = r.headers['Location']; vid = None
with open(video, 'rb') as f:
    off = 0
    while off < size:
        data = f.read(16 * 1024 * 1024); end = off + len(data) - 1
        for attempt in range(6):
            try:
                r = s.put(loc, headers={'Content-Length': str(len(data)),
                          'Content-Range': f'bytes {off}-{end}/{size}'}, data=data, timeout=300)
                break
            except Exception as e:
                print('chunk retry', attempt, type(e).__name__, flush=True); time.sleep(15)
        if r.status_code in (200, 201): vid = r.json()['id']; break
        assert r.status_code == 308, r.text[:300]
        off = end + 1
        if off % (160 * 1024 * 1024) < 16 * 1024 * 1024: print(f'{off/size*100:.0f}%', flush=True)
assert vid
print('UPLOAD_COMPLETE', vid, 'https://www.youtube.com/watch?v=' + vid, flush=True)
json.dump({'episode': EP, 'video_id': vid, 'title': pkg['title'], 'publishAt': pkg.get('publishAt')},
          open(f'result-ep{EP}.json', 'w'))

def retry(label, fn):
    for i in range(5):
        r = fn(); print(label, i + 1, r.status_code, flush=True)
        if r.status_code < 300: return r
        if r.status_code in (429, 500, 502, 503) and i < 4: time.sleep([60, 180, 300, 600][i]); continue
        print(label, 'FAILED pending (never re-upload):', r.text[:200]); return r

img = open(thumb, 'rb').read()
retry('thumbnail', lambda: s.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',
      params={'videoId': vid}, headers={'Content-Type': 'image/jpeg'}, data=img))
cap_srt = open(srt, 'rb').read(); b = '----cfbboundary'
cap = json.dumps({'snippet': {'videoId': vid, 'language': 'en', 'name': '', 'isDraft': False}})
body = (f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{cap}\r\n'
        f'--{b}\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + cap_srt + f'\r\n--{b}--'.encode()
retry('captions', lambda: s.post('https://www.googleapis.com/upload/youtube/v3/captions',
      params={'uploadType': 'multipart', 'part': 'snippet'},
      headers={'Content-Type': f'multipart/related; boundary={b}'}, data=body))
retry('playlist', lambda: s.post('https://www.googleapis.com/youtube/v3/playlistItems',
      params={'part': 'snippet'}, json={'snippet': {'playlistId': pkg['playlist_id'],
      'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}))
if pkg.get('comment_text'):
    retry('comment', lambda: s.post('https://www.googleapis.com/youtube/v3/commentThreads',
          params={'part': 'snippet'}, json={'snippet': {'videoId': vid, 'topLevelComment':
          {'snippet': {'textOriginal': pkg['comment_text']}}}}))
# read-back verify
r = s.get('https://www.googleapis.com/youtube/v3/videos', params={'part': 'snippet,status', 'id': vid})
it = r.json()['items'][0]
pl = s.get('https://www.googleapis.com/youtube/v3/playlistItems',
           params={'part': 'snippet', 'playlistId': pkg['playlist_id'], 'videoId': vid, 'maxResults': 5}).json()
in_pl = any(x['snippet']['resourceId']['videoId'] == vid for x in pl.get('items', []))
thumbs = list(it['snippet'].get('thumbnails', {}).keys())
print('VERIFY', json.dumps({'video_id': vid, 'title': it['snippet']['title'],
      'privacy': it['status'].get('privacyStatus'), 'publishAt': it['status'].get('publishAt'),
      'madeForKids': it['status'].get('madeForKids'), 'containsSyntheticMedia': it['status'].get('containsSyntheticMedia'),
      'thumbnails': thumbs, 'in_playlist': in_pl, 'playlist_id': pkg['playlist_id']}), flush=True)
print('STUDIO-OWED: paid promotion YES + end screen playlist/subscribe final20s + pin comment on', vid)
