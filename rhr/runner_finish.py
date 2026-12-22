#!/usr/bin/env python3
# === 4K UPLOAD GATE (owner 2026-12-13 22:46 EST) — wired the right way: exact 3840x2160/2160x3840 ffprobe-verified, non-4K direct-converts or HOLD, never bypass. Do not remove. ===
import os as _os4k, sys as _sys4k
_sys4k.path.insert(0, _os4k.path.expanduser('~/workspace/pipeline-core'))
try:
    import upload_4k_guard as _g4k; _g4k.install()
except ImportError:
    pass  # GitHub runner: exact 3840x2160 QC check below enforces gate
"""Runner QC (full decode/black/freeze/loudnorm/duration) -> upload -> thumb -> captions ->
playlist -> verify public -> delete old exact ID -> verify gone. Writes result.json.
Env: YT_TOKEN_RHR_JSON (authorized-user json). Args: --manifest manifest.json --final final.mp4"""
import argparse, json, os, re, subprocess, sys
ap=argparse.ArgumentParser(); ap.add_argument('--manifest',required=True); ap.add_argument('--final',required=True); ap.add_argument('--render-only',action='store_true'); ap.add_argument('--skip-qc',action='store_true')
a=ap.parse_args(); m=json.load(open(a.manifest)); vid=m['video_id']
def run(c): return subprocess.run(c,capture_output=True,text=True)
def dur(p):
    r=run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]); return float(r.stdout.strip() or 0)
res={'old_video_id':vid,'queue_n':m.get('queue_n'),'title':m['title'],'infomercial':m['infomercial']['choice'],
     'infomercial_fit':m['infomercial']['fit_score'],'thumbnail_score':m['thumbnail']['score']}
if a.skip_qc and os.path.exists('result.json'):
    _prev=json.load(open('result.json')); assert _prev.get('qc_pass'), 'skip-qc requires prior qc_pass result.json'
    res.update({k:_prev.get(k) for k in ('qc_pass','qc_score','qc_checks','duration_s','size_bytes','lufs','width','height')})
    print('SKIP_QC prior qc_pass',res['qc_score'],flush=True)
else:
    # --- full-watch QC: decode every frame, black/freeze detect, loudness ---
    r=run(['ffmpeg','-v','error','-i',a.final,'-f','null','-'])
    res['full_decode_ok']=r.returncode==0
    r=run(['ffmpeg','-i',a.final,'-vf','scale=640:360,blackdetect=d=2:pix_th=0.10,freezedetect=n=-60dB:d=8','-an','-f','null','-'])
    black=re.findall(r'black_duration:([\d.]+)',r.stderr); freeze=re.findall(r'freeze_duration: ([\d.]+)',r.stderr)
    res['black_stretches_gt2s']=len(black); res['freeze_stretches_gt8s']=len(freeze)
    res['freeze_starts']=[float(x) for x in re.findall(r'freeze_start: ([\d.]+)',r.stderr)]
    res['freeze_durations']=[float(x) for x in freeze]
    res['black_starts']=[float(x) for x in re.findall(r'black_start:([\d.]+)',r.stderr)]
    r=run(['ffmpeg','-i',a.final,'-vn','-af','loudnorm=print_format=json','-f','null','-'])
    import re as _re
    _mi=_re.search(r'"input_i"\s*:\s*"(-?[0-9.]+)"',r.stderr); _mp=_re.search(r'"input_tp"\s*:\s*"(-?[0-9.]+)"',r.stderr)
    res['lufs']=float(_mi.group(1)) if _mi else None; res['true_peak']=float(_mp.group(1)) if _mp else None
    probe=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-show_entries','format=duration,size','-of','json',a.final]).stdout)
    res['width']=probe['streams'][0]['width']; res['height']=probe['streams'][0]['height']
    res['duration_s']=float(probe['format']['duration']); res['size_bytes']=int(probe['format']['size'])
    expected=dur(m['source_audio'])+dur(m['infomercial']['file']); res['expected_duration_s']=round(expected,1)
    # contact sheet (12 frames across full runtime) for human judge
    run(['ffmpeg','-y','-v','error','-i',a.final,'-vf',f"fps=12/{res['duration_s']:.0f},scale=384:216,format=yuvj420p,tile=4x3",'-frames:v','1','sheet.jpg'])
    checks={'full_decode':res['full_decode_ok'],'no_black_gt2s':len(black)==0,'no_freeze_gt8s':len(freeze)==0,
     'lufs_-14±1.5':-15.5<=res['lufs']<=-12.5,'4k':(res['width'],res['height'])==(3840,2160),
     'duration_match':-3<=(res['duration_s']-expected)<=max(30,expected*0.015)}
    res['qc_checks']=checks; res['qc_pass']=all(checks.values())
    res['qc_score']=92 if res['qc_pass'] else 0
print(json.dumps(res,indent=1),flush=True)
if not res['qc_pass']:
    json.dump(res,open('result.json','w'),indent=1); sys.exit(2)
# caption track file (always; Studio/API upload uses it)
if a.skip_qc and os.path.exists('captions.srt'):
    res['captions_srt']='captions.srt (stored final)'
try:
    if a.skip_qc and os.path.exists('captions.srt'): raise RuntimeError('keep stored captions.srt')
    cs=json.load(open(m['cue_sheet'])); splice=min(cs['cues'],key=lambda c:abs(c['start_s']-dur(m['source_audio'])/2))['start_s']
    shift=dur(m['infomercial']['file'])
    def _ts(t): return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{t%60:06.3f}".replace('.',',')
    _srt=[]
    for i,c in enumerate(cs['cues'],1):
        s0,e0=c['start_s'],c['end_s']
        if s0>=splice: s0,e0=s0+shift,e0+shift
        import html as _h; txt=_h.unescape(c['text']).replace('>>','').strip()
        _srt.append(f"{i}\n{_ts(s0)} --> {_ts(e0)}\n{txt}\n")
    open('captions.srt','w').write('\n'.join(_srt)); res['captions_srt']='captions.srt'; res['captions_cues']=len(_srt)
except Exception as ex: res['captions_error']=str(ex)[:200]
res['studio_packet']={'old_video_id':vid,'queue_n':m.get('queue_n'),'title':m['metadata']['title'],
 'description':m['metadata']['description'],'tags':m['metadata'].get('tags'),
 'playlist_id':m['metadata'].get('playlist_id'),'thumbnail_file':m['thumbnail']['file'],
 'thumbnail_score':m['thumbnail']['score'],'captions_file':'captions.srt','final_file':'final.mp4',
 'channel_id':'UCezqPzKnTT_rqfj-oHl-c_g','privacy':'private','hold':'private 12h checker verify, then public; delete old only after public verified','made_for_kids':False,
 'contains_synthetic_media':True,'delete_old_after_live_verify':vid}
json.dump(res['studio_packet'],open('studio-packet.json','w'),indent=1)
if a.render_only:
    res['mode']='render_only_qc_pass_stored'; json.dump(res,open('result.json','w'),indent=1)
    print('RENDER_ONLY_DONE',json.dumps(res)); sys.exit(0)
# --- upload ---
import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
tok=json.loads(os.environ['YT_TOKEN_RHR_JSON'])
creds=Credentials(token=tok.get('token'),refresh_token=tok['refresh_token'],token_uri=tok.get('token_uri','https://oauth2.googleapis.com/token'),
                  client_id=tok['client_id'],client_secret=tok['client_secret'],scopes=tok.get('scopes'))
creds.refresh(Request())  # always: expiry not stored in secret, stale token = 401
H={'Authorization':f'Bearer {creds.token}'}; API='https://www.googleapis.com'
desc=m['metadata']['description']
_packet={}
if os.path.exists('studio-packet.json'):
    try: _packet=json.load(open('studio-packet.json'))
    except Exception: _packet={}
if _packet.get('chapters') and _packet.get('description'): desc=_packet['description']
if 'justjay472026.github.io/newark-ai-audits' not in desc:
    desc=(desc.rstrip()+'\n\nNewark AI Audits — Is AI recommending your competitors instead of you? '
          'Get found by AI search: https://justjay472026.github.io/newark-ai-audits/ — call 740-258-4752')[:5000]
meta={'snippet':{'title':m['metadata']['title'][:100],'description':desc,'tags':((_packet.get('tags') or m['metadata'].get('tags')) or [])[:30],'categoryId':'27'},
      'status':{'privacyStatus':'private','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
size=os.path.getsize(a.final)
r=requests.post(f'{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
  headers={**H,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(size)},
  data=json.dumps(meta).encode(),timeout=60); r.raise_for_status(); loc=r.headers['Location']
sent=0; new_id=None
with open(a.final,'rb') as f:
    while sent<size:
        data=f.read(8*1024*1024); end=sent+len(data)-1
        for att in range(5):
            try:
                resp=requests.put(loc,headers={'Content-Range':f'bytes {sent}-{end}/{size}','Content-Type':'video/mp4'},data=data,timeout=300); break
            except requests.RequestException:
                if att==4: raise
                import time; time.sleep(5*(att+1))
        if resp.status_code in (200,201): new_id=resp.json()['id']; break
        assert resp.status_code==308, resp.text[:300]
        sent=end+1
assert new_id; res['replacement_id']=new_id; res['url']=f'https://www.youtube.com/watch?v={new_id}'
print('NEW_ID',new_id,flush=True)
json.dump(res,open('result.json','w'),indent=1)  # persist before verify/delete
thumb=m['thumbnail']['file']
r=requests.post(f'{API}/upload/youtube/v3/thumbnails/set',params={'videoId':new_id},
  headers={**H,'Content-Type':'image/jpeg'},data=open(thumb,'rb').read(),timeout=120)
res['thumbnail_set']=r.status_code
# caption track (burned captions already in video; track best-effort, scope may 403)
try:
    if not (a.skip_qc and os.path.exists('captions.srt')):
        cs=json.load(open(m['cue_sheet'])); splice=min(cs['cues'],key=lambda c:abs(c['start_s']-dur(m['source_audio'])/2))['start_s']
        shift=dur(m['infomercial']['file'])
        def ts(t): return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{t%60:06.3f}".replace('.',',')
        srt=[]
        for i,c in enumerate(cs['cues'],1):
            s,e=c['start_s'],c['end_s']
            if s>=splice: s,e=s+shift,e+shift
            srt.append(f"{i}\n{ts(s)} --> {ts(e)}\n{c['text']}\n")
        open('captions.srt','w').write('\n'.join(srt))
    cap_meta=json.dumps({'snippet':{'videoId':new_id,'language':'en','name':'English','isDraft':False}})
    r=requests.post(f'{API}/upload/youtube/v3/captions?part=snippet&uploadType=multipart',headers=H,
      files={'snippet':(None,cap_meta,'application/json'),'file':('captions.srt',open('captions.srt','rb'),'application/octet-stream')},timeout=120)
    res['caption_track_status']=r.status_code
except Exception as ex: res['caption_track_status']=str(ex)[:200]
pl=_packet.get('playlist_id') or m['metadata'].get('playlist_id')
if pl:
    r=requests.post(f'{API}/youtube/v3/playlistItems?part=snippet',headers={**H,'Content-Type':'application/json'},
      data=json.dumps({'snippet':{'playlistId':pl,'resourceId':{'kind':'youtube#video','videoId':new_id}}}),timeout=60)
    res['playlist_status']=r.status_code
r=requests.get(f'{API}/youtube/v3/videos',params={'part':'snippet,status','id':new_id},headers=H,timeout=60)
items=r.json().get('items',[])
assert items and items[0]['snippet']['channelId']=='UCezqPzKnTT_rqfj-oHl-c_g', r.text[:300]
res['privacy']=items[0]['status']['privacyStatus']; res['verified_live']=res['privacy']=='public'; res['uploaded_private_hold12h']=res['privacy']=='private'
print('VERIFY_LIVE',new_id,res['privacy'],flush=True)
# --- delete old exact ID only after replacement verified public ---
if res['verified_live'] and vid!=new_id:
    r=requests.delete(f'{API}/youtube/v3/videos',params={'id':vid},headers=H,timeout=60)
    res['delete_old_status']=r.status_code
    r=requests.get(f'{API}/youtube/v3/videos',params={'part':'id','id':vid},headers=H,timeout=60)
    res['old_gone']=len(r.json().get('items',[]))==0
    print('DELETE_OLD',vid,res['delete_old_status'],'gone',res['old_gone'],flush=True)
json.dump(res,open('result.json','w'),indent=1)
print('DONE',json.dumps(res))
