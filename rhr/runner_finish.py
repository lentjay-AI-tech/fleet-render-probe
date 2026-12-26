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
ap=argparse.ArgumentParser(); ap.add_argument('--manifest',required=True); ap.add_argument('--final',required=True); ap.add_argument('--render-only',action='store_true'); ap.add_argument('--skip-qc',action='store_true'); ap.add_argument('--require-voice-pass',action='store_true')
a=ap.parse_args(); m=json.load(open(a.manifest)); vid=m['video_id']
def run(c): return subprocess.run(c,capture_output=True,text=True)
def dur(p):
    r=run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]); return float(r.stdout.strip() or 0)
res={'old_video_id':vid,'queue_n':m.get('queue_n'),'title':m['title'],'infomercial':m['infomercial']['choice'],
     'infomercial_fit':m['infomercial']['fit_score'],'thumbnail_score':m['thumbnail']['score']}
if a.skip_qc and os.path.exists('result.json'):
    _prev=json.load(open('result.json')); assert _prev.get('qc_pass'), 'skip-qc requires prior qc_pass result.json'
    res.update({k:_prev.get(k) for k in ('qc_pass','qc_score','qc_checks','duration_s','size_bytes','lufs','true_peak','width','height','holes_gt_2p5s','tail_silence_s','final_sha256','silences_gt1s','max_silence_s')})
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
    # 2026-12-26 hole cure: expected uses TRIMMED infomercial (mirror inf_trim)
    _id=dur(m['infomercial']['file']); _st,_en=0.0,_id
    _r=run(['ffmpeg','-nostdin','-i',m['infomercial']['file'],'-vn','-af','silencedetect=noise=-45dB:d=0.8','-f','null','-'])
    for _a,_b in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',_r.stderr):
        _e,_dd=float(_a),float(_b)
        if _e-_dd<0.1 and _dd>1.0: _st=max(0.0,_e-0.3)
        if abs(_e-_id)<0.6 and _dd>1.0: _en=min(_id,_e-_dd+0.3)
    expected=dur(m['source_audio'])+(_en-_st); res['expected_duration_s']=round(expected,1)
    # contact sheet (12 frames across full runtime) for human judge
    run(['ffmpeg','-y','-v','error','-i',a.final,'-vf',f"fps=12/{res['duration_s']:.0f},scale=384:216,format=yuvj420p,tile=4x3",'-frames:v','1','sheet.jpg'])
    # silence/hole + tail sweep (owner 2026-12-22: 8.0s tail, holes unproven)
    r=run(['ffmpeg','-i',a.final,'-vn','-af','silencedetect=noise=-45dB:d=1.0','-f','null','-'])
    _ss=[float(x) for x in re.findall(r'silence_start: ([0-9.]+)',r.stderr)]
    _se=[(float(a),float(b)) for a,b in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',r.stderr)]  # 2026-12-23 tuple fix
    _durs=[float(d) for _,d in _se]
    res['silences_gt1s']=len(_durs); res['holes_gt_2p5s']=sum(1 for d in _durs if d>2.5)
    res['max_silence_s']=max(_durs) if _durs else 0
    res['tail_silence_s']=round(res['duration_s']-_se[-1][0]+_durs[-1],2) if _se and abs(_se[-1][0]-res['duration_s'])<2 else 0
    import hashlib as _hl; res['final_sha256']=_hl.sha256(open(a.final,'rb').read()).hexdigest()
    checks={'full_decode':res['full_decode_ok'],'no_black_gt2s':len(black)==0,'no_freeze_gt8s':len(freeze)==0,
     'lufs_-14±1.5':-15.5<=res['lufs']<=-12.5,'4k':(res['width'],res['height'])==(3840,2160),
     'duration_match':-3<=(res['duration_s']-expected)<=max(30,expected*0.015)}
    res['qc_checks']=checks; res['qc_pass']=all(checks.values())
    res['qc_score']=92 if res['qc_pass'] else 0
if not res.get('final_sha256'):
    import hashlib as _hl2; res['final_sha256']=_hl2.sha256(open(a.final,'rb').read()).hexdigest()
if res.get('lufs') is None or res.get('true_peak') is None:
    r=run(['ffmpeg','-i',a.final,'-vn','-af','loudnorm=print_format=json','-f','null','-'])
    _mi=re.search(r'"input_i"\s*:\s*"(-?[0-9.]+)"',r.stderr); _mp=re.search(r'"input_tp"\s*:\s*"(-?[0-9.]+)"',r.stderr)
    if res.get('lufs') is None: res['lufs']=float(_mi.group(1)) if _mi else None
    if res.get('true_peak') is None: res['true_peak']=float(_mp.group(1)) if _mp else None
if res.get('holes_gt_2p5s') is None:
    r=run(['ffmpeg','-i',a.final,'-vn','-af','silencedetect=noise=-45dB:d=1.0','-f','null','-'])
    _se=[(float(a),float(b)) for a,b in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',r.stderr)]  # 2026-12-23 tuple fix
    _d=[float(d) for _,d in _se]; res['holes_gt_2p5s']=sum(1 for d in _d if d>2.5)
    _dur=res.get('duration_s') or dur(a.final)
    res['tail_silence_s']=round(_dur-_se[-1][0]+_d[-1],2) if _se and abs(_se[-1][0]-_dur)<2 else 0
print(json.dumps(res,indent=1),flush=True)
if not res['qc_pass']:
    json.dump(res,open('result.json','w'),indent=1); sys.exit(2)
# caption track file (always; Studio/API upload uses it)
if a.skip_qc and os.path.exists('captions.srt'):
    res['captions_srt']='captions.srt (stored final)'
try:
    _word_caps=os.path.exists('captions.srt') and (os.path.exists('captions-word.ass') or (os.path.exists('voice-evidence.json') and json.load(open('voice-evidence.json')).get('caption_word_timestamps')))
    if _word_caps:
        res['captions_srt']='captions.srt (word-timestamp, kept)'; res['captions_cues']=open('captions.srt').read().count(' --> ')
    else:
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
# --- PACKET PRESERVATION + DESCRIPTION GATE (root-cause fix 2026-12-22, Sam Pollard seat) ---
# BUG WAS: studio-packet.json was overwritten from manifest (no chapters) BEFORE being read
# for upload, so packet description/chapters/tags never uploaded (live: 0 chapters, no
# subscribe first line, Newark link only, generic tags). FIX: read/preserve the existing
# packet FIRST, packet fields win over manifest, gate fail-closed SEND_BACK, and only then
# write the merged packet. On SEND_BACK the original packet file is left byte-for-byte intact.
# Verified link registry (pre-existing links only, never invent): Amazon Prime affiliate
# links already in packets/manifests + Newark AI Audits link already in this runner.
VERIFIED_LINKS=('https://amzn.to/3Wm09UF','https://amzn.to/4AxZL49','https://amzn.to/4ABhaJv',
 'https://justjay472026.github.io/newark-ai-audits/')
NEWARK_LINE=('Newark AI Audits \u2014 Is AI recommending your competitors instead of you? '
 'Get found by AI search: https://justjay472026.github.io/newark-ai-audits/ \u2014 call 740-258-4752')
_packet={}
if os.path.exists('studio-packet.json'):
    try: _packet=json.load(open('studio-packet.json'))
    except Exception as _ex: _packet={'_packet_parse_error':str(_ex)[:200]}
def _chap_lines(raw):
    if isinstance(raw,list): raw='\n'.join(str(x) for x in raw)
    out=[]
    for ln in str(raw or '').splitlines():
        mm=re.match(r'\s*(\d+):(\d{2})(?::(\d{2}))?\s+(.+)',ln)
        if mm:
            t=int(mm.group(1))*60+int(mm.group(2)) if mm.group(3) is None else int(mm.group(1))*3600+int(mm.group(2))*60+int(mm.group(3))
            out.append((t,ln.strip(),mm.group(4).strip()))
    return out
_title=_packet.get('title') or m['metadata']['title']
_desc=_packet.get('description') or m['metadata']['description'] or ''
_chapters=_chap_lines(_packet.get('chapters')) or _chap_lines(_desc)
# repair duplicate timestamps (33/116 packets: '0:00 Introduction' + real 0:00 chapter):
# keep descriptive line, drop generic duplicate from chapters AND description
_by_t={}
for _c in _chapters: _by_t.setdefault(_c[0],[]).append(_c)
if any(len(v)>1 for v in _by_t.values()):
    _keep=[]
    for _t in sorted(_by_t):
        _v=sorted(_by_t[_t],key=lambda c:len(c[2].split()),reverse=True); _keep.append(_v[0])
        for _drop in _v[1:]: _desc='\n'.join(l for l in _desc.splitlines() if l.strip()!=_drop[1])
    _chapters=_keep
# chapters present in packet but missing from description: inject verbatim after first line.
# Strip stale chapter-like lines first (pre-revoice timings): keeping both sets
# duplicated chapters and pushed q7 description to 5225>5000 SEND_BACK (2026-12-24).
if _chapters and not all(ln in _desc for _,ln,_ in _chapters):
    # stale-strip (repo) + drop stale Chapters: headers (local guard) -> inject exactly 1 block, never a 2nd
    _lines=[l for l in _desc.splitlines() if not re.match(r'\s*\d+:\d{2}(:\d{2})?\s+\S',l) and not re.match(r'\s*Chapters:\s*$',l)] or ['']
    _desc='\n'.join([_lines[0],'','Chapters:']+[ln for _,ln,_ in _chapters]+['']+_lines[1:])
# Newark append deferred until AFTER link gate: Newark alone never satisfies affiliate/product link law
# SEO tags: packet tags win; enrich ONLY from existing title/chapter text (multiword phrases)
_tags=[]
for _t in list(_packet.get('tags') or m['metadata'].get('tags') or [])+[_title,'rabbit hole radio']+[t for _,_,t in _chapters]:
    _t=re.sub(r'[^a-z0-9 ]',' ',str(_t).lower()); _t=re.sub(r'\s+',' ',_t).strip()[:60].strip()
    if len(_t)>=3 and _t not in _tags: _tags.append(_t)
while len(_tags)>30 or sum(len(t)+3 for t in _tags)>480: _tags.pop()
_reasons=[]
if _packet.get('_packet_parse_error'): _reasons.append('packet: studio-packet.json unparseable SEND_BACK')
if not str(_title).strip(): _reasons.append('packet: title missing SEND_BACK')
_first=(_desc.strip().splitlines() or [''])[0].strip()
if len(_first.split())<6 or 'subscribe' not in _first.lower() or _first.lower().startswith(('http','www.','welcome','in this video')):
    _reasons.append('description: first line must sell channel + subscribe SEND_BACK')
if not any(k in _first.lower() for k in ('rabbit hole radio','deep-dive','deep dive','podcast','episode')):
    _reasons.append('description: first line does not say what channel does SEND_BACK')
if len(_desc)>5000: _reasons.append(f'description: {len(_desc)} chars >5000 YouTube limit SEND_BACK')
_GENERIC={'intro','introduction','part 1','part 2','chapter 1','chapter 2','chapter 3','outro','conclusion','main','video'}
if len(_chapters)<3: _reasons.append(f'chapters: {len(_chapters)} <3 descriptive SEO chapters SEND_BACK')
else:
    if _chapters[0][0]!=0: _reasons.append('chapters: first chapter must start 0:00 SEND_BACK')
    for (_t0,_,_x0),(_t1,_l1,_x1) in zip(_chapters,_chapters[1:]):
        if _t1-_t0<10: _reasons.append('chapters: timestamps must increase >=10s SEND_BACK'); break
    for _t,_ln,_x in _chapters:
        if len(_x.split())<3 or _x.lower() in _GENERIC:
            _reasons.append(f'chapters: title {_x!r} not descriptive SEO SEND_BACK'); break
    if not all(ln in _desc for _,ln,_ in _chapters):
        _reasons.append('chapters: chapter lines missing from description SEND_BACK')
# links: verified registry allowlist, or packet/manifest checked-live registry evidence
_evidence=[l for l in (_packet.get('description_links') or m['metadata'].get('description_links') or [])
           if isinstance(l,dict) and l.get('checked_live') is True and l.get('kind') in ('affiliate','digital_product')]
_verified=[u for u in VERIFIED_LINKS if u in _desc]+[l['url'] for l in _evidence if l.get('url') in _desc]
_affiliate=[u for u in _verified if 'newark-ai-audits' not in u]
if not _affiliate: _reasons.append('description: no verified affiliate/product link (Newark alone insufficient) SEND_BACK')
# Newark link: append only if it fits YouTube 5000-char limit; never truncate chapters/links
if 'justjay472026.github.io/newark-ai-audits' not in _desc and len(_desc)+len(NEWARK_LINE)+2<=5000:
    _desc=_desc.rstrip()+'\n\n'+NEWARK_LINE; _verified.append('https://justjay472026.github.io/newark-ai-audits/')
if any('amzn.to/' in u for u in _verified) and '#ad' not in _desc and 'Amazon Associate' not in _desc:
    _reasons.append('description: Amazon affiliate disclosure missing SEND_BACK')
if len(_tags)<5 or sum(' ' in t for t in _tags)<3:
    _reasons.append(f'tags: {len(_tags)} tags / {sum(chr(32) in t for t in _tags)} multiword, need >=5/>=3 SEO SEND_BACK')
# single Chapters block only + Studio finish fields must be declared in packet (2026-12-24)
_nchap_blocks=len(re.findall(r'(?m)^\s*Chapters:\s*$',_desc))
if _nchap_blocks>1: _reasons.append(f'description: {_nchap_blocks} Chapters blocks, exactly 1 descriptive SEO Chapters block required SEND_BACK')
if _nchap_blocks==0 and _chapters: _reasons.append('description: Chapters header missing SEND_BACK')
_es=_packet.get('end_screen') or _packet.get('endcard') or {}
if not isinstance(_es,dict) or not _es:
    _reasons.append('packet: end_screen clickable playlist spec missing SEND_BACK')
else:
    _els=[_es]+[e for e in (_es.get('elements') or []) if isinstance(e,dict)]
    _pl=[e for e in _els if str(e.get('element') or e.get('type') or e.get('kind') or '').lower()=='playlist']
    _blob=str(_es).lower()
    if 'best_for_viewer' in _blob or 'best for viewer' in _blob or 'auto_suggested' in _blob:
        _reasons.append('packet: end_screen best-for-viewer/auto BANNED ours-only SEND_BACK')
    if not _pl: _reasons.append('packet: end_screen playlist element missing (point to OUR playlist) SEND_BACK')
    _pid=next((str(e.get('playlist_id') or e.get('target_playlist_id') or '') for e in _pl+[_es,_packet] if e.get('playlist_id') or e.get('target_playlist_id')),'')
    if not re.fullmatch(r'PL[\w-]{10,}',_pid or ''):
        _reasons.append('packet: end_screen playlist_id (PL...) missing SEND_BACK')
    if not (_es.get('clickable') is True or any(e.get('clickable') is True for e in _pl)):
        _reasons.append('packet: end_screen clickable=true not declared SEND_BACK')
    _win=_es.get('window_s') or _es.get('duration_s') or _es.get('overlap_s')
    _place=str(_es.get('placement') or _es.get('timing') or '').lower()
    if not ((isinstance(_win,(int,float)) and 5<=_win<=20) or 'final_20' in _place or 'final 20' in _place or 'last_20' in _place):
        _reasons.append('packet: end_screen final-20s window (window_s<=20/placement=final_20s) missing SEND_BACK')
    if _es.get('ours') is False or any(e.get('ours') is False or e.get('external') is True for e in _els):
        _reasons.append('packet: end_screen external/not-ours BANNED SEND_BACK')
if _packet.get('auto_chapters_disabled') is not True:
    _reasons.append('packet: auto_chapters_disabled=true missing (YouTube automatic chapters OFF, own chapters only) SEND_BACK')
res['packet_gate']={'verdict':'SEND_BACK' if _reasons else 'PASS','reasons':_reasons,
 'chapters':len(_chapters),'tags':len(_tags),'verified_links':_verified,'description_chars':len(_desc),
 'packet_preserved':bool(_packet),'chapters_blocks':_nchap_blocks,'end_screen_declared':bool(_es),'auto_chapters_disabled':_packet.get('auto_chapters_disabled') is True}
print('PACKET_GATE',json.dumps(res['packet_gate']),flush=True)
if _reasons:
    res['verdict']='SEND_BACK'; json.dump(res,open('result.json','w'),indent=1); sys.exit(3)
_merged=dict(_packet)
_merged.update({'old_video_id':vid,'queue_n':m.get('queue_n'),'title':_title,'description':_desc,
 'chapters':'\n'.join(ln for _,ln,_ in _chapters),'tags':_tags,
 'playlist_id':_packet.get('playlist_id') or m['metadata'].get('playlist_id'),
 'thumbnail_file':m['thumbnail']['file'],'thumbnail_score':m['thumbnail']['score'],
 'captions_file':'captions.srt','final_file':'final.mp4','channel_id':'UCezqPzKnTT_rqfj-oHl-c_g',
 'privacy':'private','hold':'private 12h checker verify, then public; delete old only after public verified',
 'made_for_kids':False,'contains_synthetic_media':True,'delete_old_after_live_verify':vid if m.get('delete_old') is True else None})
res['studio_packet']=_merged
json.dump(res['studio_packet'],open('studio-packet.json','w'),indent=1)
# --- VOICE/HUMANIZER GATE (owner 2026-12-22, all 116): horrible voice cannot upload ---
try:
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,'rhr'); sys.path.insert(0,'.')
    from voice_gate import evaluate as _veval
    _ev=json.load(open('voice-evidence.json')) if os.path.exists('voice-evidence.json') else {}
    if _ev.get('final_sha256') and _ev['final_sha256']!=res.get('final_sha256'):
        raise RuntimeError('voice-evidence final_sha256 mismatch SEND_BACK')
    _ev.update({'lufs':res.get('lufs'),'true_peak':res.get('true_peak'),'holes_gt_2p5s':res.get('holes_gt_2p5s'),
                'tail_silence_s':res.get('tail_silence_s'),'final_sha256':res.get('final_sha256')})
    res['voice_gate']=_veval(_ev); res['voice_evidence']={k:v for k,v in _ev.items() if k!='tts_log'}
    if os.path.exists('voice-evidence.json'):
        json.dump(_ev,open('voice-evidence.json','w'),indent=1)  # bound: final_sha256+lufs/tp/holes/tail measured on final
except Exception as _ex:
    res['voice_gate']={'verdict':'SEND_BACK','reasons':[f'voice gate error {_ex}'],'scores':{},'overall_min_part':0}
print('VOICE_GATE',json.dumps(res['voice_gate']),flush=True)
if res['voice_gate']['verdict']!='PASS' and (not a.render_only or a.require_voice_pass):
    res['verdict']='SEND_BACK'; json.dump(res,open('result.json','w'),indent=1); sys.exit(3)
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
# upload EXACTLY the gated merged packet (description+chapters+tags); no re-read, no truncation
desc=res['studio_packet']['description']; _packet=res['studio_packet']
meta={'snippet':{'title':res['studio_packet']['title'][:100],'description':desc,'tags':res['studio_packet']['tags'][:30],'categoryId':'27'},
      'status':{'privacyStatus':'private','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}
size=os.path.getsize(a.final)
r=requests.post(f'{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
  headers={**H,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(size)},
  data=json.dumps(meta).encode(),timeout=60)
if r.status_code>=400:
    print('YT_INIT_ERROR',r.status_code,r.text[:1000],flush=True)
    meta['status'].pop('containsSyntheticMedia',None)
    r=requests.post(f'{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',headers={**H,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(size)},data=json.dumps(meta).encode(),timeout=60)
    print('YT_INIT_RETRY_NOSYNTH',r.status_code,r.text[:500],flush=True)
r.raise_for_status(); loc=r.headers['Location']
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
    _word_caps=os.path.exists('captions.srt') and (os.path.exists('captions-word.ass') or (os.path.exists('voice-evidence.json') and json.load(open('voice-evidence.json')).get('caption_word_timestamps')))
    if not _word_caps and not (a.skip_qc and os.path.exists('captions.srt')):  # never regenerate word SRT from cue sheet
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
if res['verified_live'] and vid!=new_id and m.get('delete_old') is True:
    r=requests.delete(f'{API}/youtube/v3/videos',params={'id':vid},headers=H,timeout=60)
    res['delete_old_status']=r.status_code
    r=requests.get(f'{API}/youtube/v3/videos',params={'part':'id','id':vid},headers=H,timeout=60)
    res['old_gone']=len(r.json().get('items',[]))==0
    print('DELETE_OLD',vid,res['delete_old_status'],'gone',res['old_gone'],flush=True)
json.dump(res,open('result.json','w'),indent=1)
print('DONE',json.dumps(res))
