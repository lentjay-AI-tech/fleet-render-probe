#!/usr/bin/env python3
"""CFB Ep44 gap fix: Ben Burtt (audio) + Agnes Varda (captions) 2026-12-23.
Cut 61.56s bed-only narration gap 2110.32-2171.88 (keep 0.35s pause each side),
shift SRT/chapters, description first-line law, full QC evidence. No sentence cut:
script lines either side are consecutive (narration.txt:79)."""
import difflib, hashlib, json, os, re, subprocess, sys
GAP_S, GAP_E, KEEP = 2106.29, 2167.75, 0.35  # ASR word bounds run51348169478; sweep cue bounds 2110.32-2171.88
CUT_S, CUT_E = GAP_S+KEEP, GAP_E-KEEP
REMOVED = CUT_E-CUT_S
def run(cmd):
    print('$',' '.join(map(str,cmd))[:220],flush=True)
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: print(r.stdout[-1200:],r.stderr[-1200:],file=sys.stderr); raise SystemExit(f'FAIL {cmd[0]}')
    return r
def probe(p):
    d=json.loads(run(['ffprobe','-v','error','-show_entries','format=duration,size','-show_entries','stream=width,height,codec_type','-of','json',p]).stdout)
    v=[s for s in d['streams'] if s['codec_type']=='video'][0]
    return dict(duration=float(d['format']['duration']),size=int(d['format']['size']),width=v['width'],height=v['height'])
def loud(p):
    r=subprocess.run(['ffmpeg','-hide_banner','-i',p,'-vn','-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
    m=re.search(r'\{[^{}]*"input_i"[^{}]*\}',r.stderr,re.S); return json.loads(m.group(0))
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()
src='work/final.mp4'; os.makedirs('out',exist_ok=True)
meta=probe(src); print('SRC',meta,flush=True)
# verify gap is bed-only: RMS dB in gap middle vs speech either side
def rms_db(a,b):
    r=subprocess.run(['ffmpeg','-hide_banner','-ss',str(a),'-to',str(b),'-i',src,'-vn','-af','volumedetect','-f','null','-'],capture_output=True,text=True)
    m=re.search(r'mean_volume:\s*(-?[\d.]+) dB',r.stderr); return float(m.group(1)) if m else None
gap_db=rms_db(GAP_S+5,GAP_E-5); pre_db=rms_db(GAP_S-15,GAP_S-2); post_db=rms_db(GAP_E+2,GAP_E+15)
print(f'RMS gap={gap_db} pre={pre_db} post={post_db}',flush=True)
# bed is loud (RMS gap~-17.8 ~= speech); bed-only proven by ASR word gap 61.46s run51348169478 + SRT cue gap, not RMS
# segment re-encode (root fix vs splice truncation), 4K CRF28
segs=[]
for i,(a,b) in enumerate([(0,CUT_S),(CUT_E,meta['duration'])]):
    o=f'out/seg{i}.ts'
    run(['ffmpeg','-y','-loglevel','error','-ss',str(a),'-to',str(b),'-i',src,
         '-vf','setpts=PTS-STARTPTS','-af','asetpts=PTS-STARTPTS','-c:v','libx264','-preset','ultrafast','-crf','30','-pix_fmt','yuv420p','-r','30','-video_track_timescale','30000',
         '-c:a','aac','-b:a','192k','-ar','48000','-f','mpegts',o]); segs.append(o)
open('out/concat.txt','w').write(''.join(f"file '{os.path.abspath(s)}'\n" for s in segs))
run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i','out/concat.txt','-c','copy','-bsf:a','aac_adtstoasc','out/cut.mp4'])
for s in segs: os.remove(s)
m=loud('out/cut.mp4'); print('LOUD cut',m,flush=True)
final='out/final-ep44-gapfix-4k.mp4'
if abs(float(m['input_i'])+14)>0.7 or float(m['input_tp'])>-1.0:
    run(['ffmpeg','-y','-loglevel','error','-i','out/cut.mp4','-c:v','copy',
         '-af',f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
         '-c:a','aac','-b:a','192k','-ar','48000',final])
else:
    os.rename('out/cut.mp4',final)
if os.path.exists('out/cut.mp4'): os.remove('out/cut.mp4')
fm=probe(final); fl=loud(final); print('FINAL',fm,fl,flush=True)
# SRT shift (Varda): cues after cut move earlier; none inside gap expected
srt_in=[f'work/packet/{f}' for f in os.listdir('work/packet') if f.endswith('FIXED2-with-infomercial.srt')][0]
def parse_srt(p):
    out=[]
    for b in re.split(r'\n\s*\n',open(p).read().strip()):
        ls=b.strip().splitlines()
        mm=re.match(r'(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)',ls[1]); g=list(map(int,mm.groups()))
        out.append((g[0]*3600+g[1]*60+g[2]+g[3]/1000,g[4]*3600+g[5]*60+g[6]+g[7]/1000,' '.join(ls[2:])))
    return out
cues=parse_srt(srt_in); inside=[c for c in cues if CUT_S<c[0]<CUT_E]
new=[]
for st,en,tx in cues:
    if en<=CUT_S: new.append((st,en,tx))
    elif st>=CUT_E: new.append((st-REMOVED,en-REMOVED,tx))
    elif st<CUT_S<en: new.append((st,CUT_S,tx))
f=lambda t:f"{int(t//3600):02d}:{int(t%3600//60):02d}:{int(t%60):02d},{int(round(t%1*1000)):03d}"
open('out/ep44-captions-gapfix.srt','w').write('\n\n'.join(f"{i+1}\n{f(st)} --> {f(en)}\n{tx}" for i,(st,en,tx) in enumerate(new))+'\n')
cap_gap=max((new[i+1][0]-new[i][1],new[i][1],new[i+1][0]) for i in range(len(new)-1))
# package: chapters shift, first-line law, private hold (no publishAt)
pkg=json.load(open([f'work/packet/{x}' for x in os.listdir('work/packet') if x.endswith('upload-package-with-infomercial.json')][0]))
def sh_ch(s):
    mm=re.match(r'(\d+):(\d\d)\s+(.*)',s)
    if not mm: return s
    t=int(mm.group(1))*60+int(mm.group(2))
    if t>CUT_E: t-=round(REMOVED)
    return f"{t//60}:{t%60:02d} {mm.group(3)}"
pkg['chapters']=[sh_ch(c) for c in pkg.get('chapters',[])]
lines=pkg['description'].splitlines()
lines=['\n'.join(sh_ch(l) if re.match(r'\d+:\d\d\s',l) else l for l in lines)]
desc=lines[0]
desc=re.sub(r'\n*Chapters:\s*\n\s*\nChapters:','\n\nChapters:',desc)
first="Closed for Business — the full case files of dead retailers, new episodes every night at 8PM ET. Subscribe so you never miss one, then grab the free Collapse Scorecard below."
pkg['description']=first+'\n\n'+desc
pkg.pop('publishAt',None); pkg['privacy']='private'
pkg['hold_note']='PRIVATE 12h checker hold from upload; owner hold/swap decision pending; scheduled original HPIbA9Th_aQ untouched'
pkg['replaces_video_ids']=['HPIbA9Th_aQ','Ub_xja-HoG8']
json.dump(pkg,open('out/ep44-upload-package-gapfix.json','w'),indent=1)
# ASR full-length (Burtt/Varda evidence) + WER vs SRT
run(['ffmpeg','-y','-loglevel','error','-i',final,'-vn','-ac','1','-ar','16000','out/audio16k.wav'])
from faster_whisper import WhisperModel
model=WhisperModel('base',device='cpu',compute_type='int8')
segs_asr,_=model.transcribe('out/audio16k.wav',language='en',vad_filter=False,word_timestamps=True)
words=[{'word':w.word.strip(),'start':round(w.start,2),'end':round(w.end,2)} for s in segs_asr for w in (s.words or [])]
gaps=[{'after_t':words[i]['end'],'gap_s':round(words[i+1]['start']-words[i]['end'],2),
       'before':' '.join(x['word'] for x in words[max(0,i-5):i+1]),'after':' '.join(x['word'] for x in words[i+1:i+7])}
      for i in range(len(words)-1) if words[i+1]['start']-words[i]['end']>2.5]
norm=lambda tx:[re.sub(r'[^a-z0-9]','',w.lower()) for w in tx.split() if re.sub(r'[^a-z0-9]','',w.lower())]
asr_t=norm(' '.join(w['word'] for w in words)); cap_t=norm(' '.join(c[2] for c in new))
sm=difflib.SequenceMatcher(a=asr_t,b=cap_t,autojunk=False)
edits=sum(max(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag!='equal')
wer=edits/max(len(cap_t),1)
# frames: every 300s + cut point, contact sheet
times=list(range(60,int(fm['duration'])-30,300))+[int(CUT_S-3),int(CUT_S+3)]
for t in times:
    run(['ffmpeg','-y','-loglevel','error','-ss',str(t),'-i',final,'-frames:v','1','-vf','scale=480:270',f'out/frame-{t:05d}.jpg'])
run(['ffmpeg','-y','-loglevel','error','-pattern_type','glob','-i','out/frame-*.jpg','-filter_complex',f'tile=3x{(len(times)+2)//3}:margin=4:padding=4','-frames:v','1','out/contact-sheet.jpg'])
qc={'episode':'44','source_artifact':17399468200,'src':meta,'final':fm,'final_sha256':sha(final),
 'gap_before':{'start':GAP_S,'end':GAP_E,'dur_s':round(GAP_E-GAP_S,2),'rms_db':gap_db,'pre_db':pre_db,'post_db':post_db},
 'cut':{'cut_start':CUT_S,'cut_end':CUT_E,'removed_s':round(REMOVED,2),'pause_kept_s':2*KEEP},
 'lufs':float(fl['input_i']),'true_peak_dbtp':float(fl['input_tp']),
 'asr_words':len(words),'gaps_gt2.5s':gaps,'max_gap_s':max([g['gap_s'] for g in gaps],default=0),
 'captions':{'cues_before':len(cues),'cues_after':len(new),'cues_inside_gap':len(inside),
             'max_cue_gap_s':round(cap_gap[0],2),'wer_raw_vs_srt':round(wer,4),'wer_edits':edits,'cap_words':len(cap_t)},
 'chapters':pkg['chapters'],'title':pkg['title']}
qc['checks']={'duration_shrunk_by_removed':abs((meta['duration']-fm['duration'])-REMOVED)<2,
 'no_gap_gt5s':qc['max_gap_s']<5,'lufs_-14pm1':abs(qc['lufs']+14)<=1,'tp_le_-1':qc['true_peak_dbtp']<=-1,
 'cues_inside_gap_0':len(inside)==0,'4k':(fm['width'],fm['height'])==(3840,2160)}
qc['qc_pass']=all(qc['checks'].values())
json.dump(qc,open('out/qc-gapfix.json','w'),indent=1)
json.dump(words,open('out/asr-words-gapfix.json','w'))
print(json.dumps(qc,indent=1),flush=True)
if not qc['qc_pass']: raise SystemExit(f"QC FAIL {qc['checks']}")
