#!/usr/bin/env python3
"""Prepare caption-fixed masters for PUBLIC videos (Stoic Day100, CFB Shorts).
No upload/replace: evidence + encrypted fixed master only, pending owner go.
Delogo old caption band, burn fixed ASS, audio copy, QC + ASR gate."""
import argparse, hashlib, json, os, re, subprocess, sys
def run(cmd,check=True):
    print('$',' '.join(map(str,cmd))[:200],flush=True)
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode and check:
        print(r.stdout[-1200:],r.stderr[-1200:],file=sys.stderr); raise SystemExit(f'FAIL rc={r.returncode}')
    return r
def probe(p):
    d=json.loads(run(['ffprobe','-v','error','-show_entries','format=duration,size','-show_entries','stream=width,height,codec_type','-of','json',p]).stdout)
    v=[s for s in d['streams'] if s['codec_type']=='video'][0]
    return dict(duration=float(d['format']['duration']),size=int(d['format']['size']),width=v['width'],height=v['height'])
def loud(p):
    r=subprocess.run(['ffmpeg','-hide_banner','-i',p,'-vn','-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
    m=re.search(r'\{[^{}]*"input_i"[^{}]*\}',r.stderr,re.S); return json.loads(m.group(0)) if m else {}
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()
ap=argparse.ArgumentParser(); ap.add_argument('--label',required=True)
ap.add_argument('--master',required=True); ap.add_argument('--ass',required=True)
ap.add_argument('--srt',required=True); ap.add_argument('--band',required=True,help='x:y:w:h')
ap.add_argument('--packet-dir',required=True); ap.add_argument('--out-dir',required=True)
a=ap.parse_args(); os.makedirs(a.out_dir,exist_ok=True)
mp=probe(a.master); print(a.label,'master',mp,flush=True)
x,y,w,h=a.band.split(':')
ass_e=os.path.abspath(a.ass).replace(':','\\:').replace("'","\\'")
vf=f"delogo=x={x}:y={y}:w={w}:h={h},subtitles='{ass_e}'"
final=os.path.join(a.out_dir,f'final-{a.label}-captionfix.mp4')
run(['ffmpeg','-hide_banner','-y','-i',a.master,'-vf',vf,'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',final])
fp=probe(final); fm=loud(final); print('final',fp,fm,flush=True)
frames=[]
for label,t in [('t10',10),('mid',fp['duration']/2),('end-10',max(0,fp['duration']-10))]:
    f=os.path.join(a.out_dir,f'frame-{a.label}-{label}.jpg')
    run(['ffmpeg','-hide_banner','-y','-ss',str(t),'-i',final,'-frames:v','1','-q:v','3',f],check=False)
    if os.path.exists(f): frames.append(os.path.basename(f))
gate={'verdict':'NOT_RUN'}
try:
    import numpy as np
    from faster_whisper import WhisperModel
    sys.path.insert(0,a.packet_dir); import word_match_gate as g
    f32=os.path.join(a.out_dir,'final.f32')
    run(['ffmpeg','-hide_banner','-y','-i',final,'-ac','1','-ar','16000','-f','f32le',f32])
    audio=np.fromfile(f32,dtype=np.float32); os.remove(f32)
    model=None
    for repo in ('deepdml/faster-whisper-large-v3-turbo-ct2','Systran/faster-whisper-medium'):
        try: model=WhisperModel(repo,device='cpu',compute_type='int8',cpu_threads=4); gate['asr_model']=repo; break
        except Exception as e: gate['model_error']=str(e)[:200]
    assert model is not None
    segs,_=model.transcribe(audio,word_timestamps=True,language='en',beam_size=1,vad_filter=False)
    asr=[]
    for s in segs:
        for wd in (s.words or []):
            for t in g.tokens(wd.word): asr.append({'word':t,'start_s':round(wd.start,2)})
    cues=[]
    for block in re.split(r'\n\s*\n',open(a.srt).read().strip()):
        ls=block.strip().splitlines()
        m=re.match(r'(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)',ls[1] if ls[0].strip().isdigit() else ls[0])
        if not m: continue
        gg=list(map(int,m.groups())); cues.append({'text':' '.join(ls[2:] if ls[0].strip().isdigit() else ls[1:]),
            'start_s':gg[0]*3600+gg[1]*60+gg[2]+gg[3]/1000})
    meta=json.load(open(os.path.join(a.packet_dir,f'meta-{a.label}.json')))
    job={'title':meta['title'],'thumbnail_headline':meta['headline'],
         'company_name':meta.get('company',''),'bottom':meta.get('bottom',''),
         'word_match':{'asr_words':asr,'caption_cues':cues}}
    gate.update(g.check_job(job)); gate['asr_words_n']=len(asr); gate['caption_cues_n']=len(cues)
    json.dump(asr,open(os.path.join(a.out_dir,f'asr-{a.label}-words.json'),'w'))
except Exception as e:
    gate={'verdict':'ERROR','error':str(e)[:500]}
print('GATE',a.label,json.dumps(gate)[:500],flush=True)
qc=dict(label=a.label,master=mp,final=fp,lufs=float(fm.get('input_i',0)),true_peak_dbtp=float(fm.get('input_tp',0)),
        frames=frames,gate=gate,final_sha256=sha(final),
        checks=dict(duration_ok=abs(fp['duration']-mp['duration'])<1.0,
                    lufs_ok=-15<=float(fm.get('input_i',0))<=-13,tp_ok=float(fm.get('input_tp',0))<=-1.0))
qc['qc_pass']=all(qc['checks'].values())
json.dump(qc,open(os.path.join(a.out_dir,f'qc-{a.label}.json'),'w'),indent=1)
print(json.dumps({k:qc[k] for k in ('label','lufs','true_peak_dbtp','checks','qc_pass','final_sha256')}),flush=True)
