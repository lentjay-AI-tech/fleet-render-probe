#!/usr/bin/env python3
"""CFB Ep44-46 caption fix (Agnès Varda seat, 2026-12-20).
Root cause: burned captions = raw whisper-base transcript (ASR errors:
'rust bell', 'robick's', 'falk', 'manonga hela', 'their' for 'there is').
Fix: delogo old caption band on pre-splice master, burn script-true
size60 1-line-bottom ASS (ASR-aligned timing), splice infomercial at
sentence boundary, loudnorm 2-pass, QC frames, ASR word-match gate on
FINAL audio (large-v3-turbo), shrink CRF28 + 4K. Audio content unchanged
except loudnorm (same as splice pass)."""
import argparse, hashlib, json, os, re, subprocess, sys
def run(cmd, check=True):
    print('$',' '.join(map(str,cmd))[:200], flush=True)
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode and check:
        print(r.stdout[-1500:], r.stderr[-1500:], file=sys.stderr); raise SystemExit(f'FAIL {cmd[0]} rc={r.returncode}')
    return r
def probe(p):
    r=run(['ffprobe','-v','error','-show_entries','format=duration,size','-show_entries','stream=width,height,codec_type','-of','json',p])
    d=json.loads(r.stdout); v=[s for s in d['streams'] if s['codec_type']=='video'][0]
    return dict(duration=float(d['format']['duration']),size=int(d['format']['size']),width=v['width'],height=v['height'])
def loud(p):
    r=subprocess.run(['ffmpeg','-hide_banner','-i',p,'-vn','-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
    m=re.search(r'\{[^{}]*"input_i"[^{}]*\}',r.stderr,re.S)
    if not m: raise SystemExit('loudnorm measure fail '+r.stderr[-800:])
    return json.loads(m.group(0))
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()
ap=argparse.ArgumentParser(); ap.add_argument('--episode',required=True)
ap.add_argument('--insert',type=float,required=True)
ap.add_argument('--master',required=True); ap.add_argument('--infomercial',required=True)
ap.add_argument('--packet-dir',required=True); ap.add_argument('--out-dir',required=True)
a=ap.parse_args(); ep=a.episode; ins=a.insert
os.makedirs(a.out_dir,exist_ok=True); work=os.path.join(a.out_dir,'work'); os.makedirs(work,exist_ok=True)
ass=os.path.join(a.packet_dir,f'ep{ep}-captions-FIXED2-burn.ass')
srt=os.path.join(a.packet_dir,f'ep{ep}-captions-FIXED2-with-infomercial.srt')
for p in (a.master,a.infomercial,ass,srt): assert os.path.exists(p),p
mp=probe(a.master); ip=probe(a.infomercial)
print('master',mp,'infomercial',ip,'insert',ins,flush=True)
assert (mp['width'],mp['height'])==(1920,1080)
# 1) delogo old caption band (y928..1076) + burn fixed ASS, audio copy
ass_e=os.path.abspath(ass).replace(':','\\:').replace("'","\\'")
vf=f"delogo=x=2:y=928:w=1916:h=148,subtitles='{ass_e}'"
reburned=os.path.join(work,'reburned.mp4')
run(['ffmpeg','-hide_banner','-y','-i',a.master,'-vf',vf,'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','copy',reburned])
# 2) splice infomercial at insert: segment encodes + concat (splice_ep.py method)
segs=[]
for name,src,start,dur in [('pre',reburned,0,ins),('info',a.infomercial,0,ip['duration']),('post',reburned,ins,mp['duration']-ins)]:
    out=os.path.join(work,f'seg-{name}.mp4')
    run(['ffmpeg','-hide_banner','-y','-ss',str(start),'-i',src,'-t',str(dur),
         '-vf','scale=1920:1080,fps=30,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','18',
         '-c:a','aac','-b:a','192k','-ar','48000','-ac','2',out])
    segs.append(out)
lst=os.path.join(work,'concat.txt'); open(lst,'w').write(''.join(f"file '{os.path.abspath(s)}'\n" for s in segs))
spliced=os.path.join(work,'spliced.mp4')
run(['ffmpeg','-hide_banner','-y','-f','concat','-safe','0','-i',lst,'-c','copy',spliced])
# 3) loudnorm 2-pass, video copy
meas=loud(spliced); print('loudnorm pass1',meas,flush=True)
af=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
    f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}"
    f":offset={meas['target_offset']}:linear=true")
final=os.path.join(a.out_dir,f'final-ep{ep}-captionfix.mp4')
run(['ffmpeg','-hide_banner','-y','-i',spliced,'-c:v','copy','-af',af,'-c:a','aac','-b:a','192k','-movflags','+faststart',final])
fp=probe(final); fm=loud(final)
print('final',fp,'loud',fm,flush=True)
# 4) QC: blackdetect + silences + frames
r=subprocess.run(['ffmpeg','-hide_banner','-i',final,'-vf','blackdetect=d=1:pix_th=0.05','-an','-f','null','-'],capture_output=True,text=True)
blacks=re.findall(r'black_start:([\d.]+) black_end:([\d.]+)',r.stderr)
r=subprocess.run(['ffmpeg','-hide_banner','-i',final,'-af','silencedetect=noise=-50dB:d=5','-vn','-f','null','-'],capture_output=True,text=True)
sils=re.findall(r'silence_duration: ([\d.]+)',r.stderr)
frames=[]
for label,t in [('start',30),('quarter',600),('insert-minus5',ins-5),('insert-plus5',ins+5),
                ('insert-end-plus5',ins+ip['duration']+5),('mid',fp['duration']/2),('end-minus30',fp['duration']-30)]:
    f=os.path.join(a.out_dir,f'frame-{label}.jpg')
    run(['ffmpeg','-hide_banner','-y','-ss',str(t),'-i',final,'-frames:v','1','-q:v','3',f],check=False)
    if os.path.exists(f): frames.append(os.path.basename(f))
for bi,(bs,be) in enumerate(blacks):
    f=os.path.join(a.out_dir,f'frame-black{bi}-mid.jpg')
    run(['ffmpeg','-hide_banner','-y','-ss',str((float(bs)+float(be))/2),'-i',final,'-frames:v','1','-q:v','3',f],check=False)
    if os.path.exists(f): frames.append(os.path.basename(f))
# 5) ASR word-match gate on final audio
gate={'verdict':'NOT_RUN'}
try:
    import numpy as np
    from faster_whisper import WhisperModel
    sys.path.insert(0,a.packet_dir)
    import word_match_gate as g
    run(['ffmpeg','-hide_banner','-y','-i',final,'-ac','1','-ar','16000','-f','f32le',os.path.join(work,'final.f32')])
    audio=np.fromfile(os.path.join(work,'final.f32'),dtype=np.float32)
    model=None; merr=''
    for repo in ('deepdml/faster-whisper-large-v3-turbo-ct2','Systran/faster-whisper-medium'):
        try:
            model=WhisperModel(repo,device='cpu',compute_type='int8',cpu_threads=4); gate['asr_model']=repo; break
        except Exception as e: merr=f'{repo}: {e}'
    assert model is not None, merr
    segs,_=model.transcribe(audio,word_timestamps=True,language='en',beam_size=1,vad_filter=False)
    asr=[]
    for s in segs:
        for w in (s.words or []):
            for t in g.tokens(w.word): asr.append({'word':t,'start_s':round(w.start,2)})
    cues=[]
    for block in re.split(r'\n\s*\n',open(srt).read().strip()):
        ls=block.strip().splitlines()
        m=re.match(r'(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)',ls[1] if ls[0].strip().isdigit() else ls[0])
        if not m: continue
        gg=list(map(int,m.groups())); st=gg[0]*3600+gg[1]*60+gg[2]+gg[3]/1000
        cues.append({'text':' '.join(ls[2:] if ls[0].strip().isdigit() else ls[1:]),'start_s':st})
    pkg=json.load(open([os.path.join(a.packet_dir,f) for f in os.listdir(a.packet_dir) if f.endswith('-upload-package-with-infomercial.json')][0]))
    job={'title':pkg['title'],'thumbnail_headline':pkg.get('thumb_headline',''),
         'company_name':pkg.get('company_name',''),'bottom':pkg.get('thumb_bottom',''),
         'word_match':{'asr_words':asr,'caption_cues':cues}}
    gate.update(g.check_job(job)); gate['asr_words_n']=len(asr); gate['caption_cues_n']=len(cues)
    json.dump(asr,open(os.path.join(a.out_dir,'asr-final-words.json'),'w'))
except Exception as e:
    gate={'verdict':'ERROR','error':str(e)[:500]}
print('GATE',json.dumps(gate)[:600],flush=True)
json.dump(gate,open(os.path.join(a.out_dir,'word-match-gate.json'),'w'),indent=1)
if gate.get('verdict')!='PASS':
    raise SystemExit(f"WORD-MATCH GATE FAIL verdict={gate.get('verdict')} {str(gate)[:500]}")
pre_checks=dict(duration_ok=abs(fp['duration']-(mp['duration']+ip['duration']))<1.5,
    res_1080p=(fp['width'],fp['height'])==(1920,1080),
    lufs_ok=-15<=float(fm['input_i'])<=-13,tp_ok=float(fm['input_tp'])<=-1.0,
    no_black=not blacks,no_long_silence=not sils)
json.dump(dict(episode=ep,black_segments=[list(map(float,b)) for b in blacks],
    silences_over_5s=[float(x) for x in sils],checks=pre_checks,gate=gate),
    open(os.path.join(a.out_dir,'qc-pre4k.json'),'w'),indent=1)
if not all(pre_checks.values()):
    raise SystemExit(f"QC FAIL pre-4K {pre_checks} black={blacks}")
# 6) shrink CRF28 + 4K (upload route standard)
shrunk=os.path.join(work,'shrunk.mp4')
run(['ffmpeg','-hide_banner','-y','-i',final,'-c:v','libx264','-preset','veryfast','-crf','28','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',shrunk])
final4k=os.path.join(a.out_dir,f'final-ep{ep}-4k.mp4')
run(['ffmpeg','-hide_banner','-y','-i',shrunk,'-vf','scale=3840:2160:force_original_aspect_ratio=decrease:flags=lanczos,pad=3840:2160:(ow-iw)/2:(oh-ih)/2,format=yuv420p',
     '-c:v','libx264','-preset','veryfast','-crf','28','-maxrate','8000k','-bufsize','16000k','-c:a','copy','-movflags','+faststart',final4k])
qc=dict(episode=ep,insert_s=ins,master=mp,infomercial_dur=ip['duration'],final=fp,
        expected_duration=round(mp['duration']+ip['duration'],2),
        lufs=float(fm['input_i']),true_peak_dbtp=float(fm['input_tp']),
        black_segments=[list(map(float,b)) for b in blacks],silences_over_5s=[float(s) for s in sils],
        frames=frames,gate=gate,final_sha256=sha(final),final4k_sha256=sha(final4k),
        final4k=probe(final4k),captions='delogo old band + burn script-true size60 ASS; SRT sidecar fixed2')
qc['checks']=dict(duration_ok=abs(fp['duration']-qc['expected_duration'])<1.5,
    res_1080p=(fp['width'],fp['height'])==(1920,1080),
    lufs_ok=-15<=qc['lufs']<=-13,tp_ok=qc['true_peak_dbtp']<=-1.0,
    no_black=not blacks,no_long_silence=not sils)
qc['qc_pass']=all(qc['checks'].values())
json.dump(qc,open(os.path.join(a.out_dir,'qc.json'),'w'),indent=1)
open(os.path.join(a.out_dir,'final-4k.sha256'),'w').write(qc['final4k_sha256']+'  '+os.path.basename(final4k)+'\n')
print(json.dumps({k:qc[k] for k in ('episode','lufs','true_peak_dbtp','checks','qc_pass','final_sha256','final4k_sha256')}),flush=True)
if not qc['qc_pass']: raise SystemExit(f"QC FAIL {qc['checks']}")
