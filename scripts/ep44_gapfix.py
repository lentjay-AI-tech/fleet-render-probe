#!/usr/bin/env python3
"""CFB Ep44 gap+caption fix v2: Burtt (audio) + Varda (captions) 2026-12-23.
Cut 61.46s bed-only gap (ASR bounds 2106.29-2167.75, keep 0.35s pause/side),
delogo old burned caption band, burn script-true size60 ASS re-timed by
ASR alignment of FIXED2 caption words, SRT same timing, chapters shift,
description first-line law, full QC. No sentence cut."""
import difflib, hashlib, json, os, re, subprocess, sys
GAP_S, GAP_E, KEEP = 2106.29, 2167.75, 0.35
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
def asr(path):
    run(['ffmpeg','-y','-loglevel','error','-i',path,'-vn','-ac','1','-ar','16000','out/audio16k.wav'])
    from faster_whisper import WhisperModel
    model=WhisperModel('base',device='cpu',compute_type='int8')
    segs,_=model.transcribe('out/audio16k.wav',language='en',vad_filter=False,word_timestamps=True)
    return [{'word':w.word.strip(),'start':round(w.start,2),'end':round(w.end,2)} for s in segs for w in (s.words or [])]
src='work/final.mp4'; os.makedirs('out',exist_ok=True)
meta=probe(src); print('SRC',meta,flush=True)
# --- Varda: align FIXED2 script-true caption words to source ASR times ---
srt_in=[f'work/packet/{f}' for f in os.listdir('work/packet') if f.endswith('FIXED2-with-infomercial.srt')][0]
def parse_srt(p):
    out=[]
    for b in re.split(r'\n\s*\n',open(p).read().strip()):
        ls=b.strip().splitlines()
        mm=re.match(r'(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)',ls[1]); g=list(map(int,mm.groups()))
        out.append((g[0]*3600+g[1]*60+g[2]+g[3]/1000,g[4]*3600+g[5]*60+g[6]+g[7]/1000,' '.join(ls[2:])))
    return out
cues_in=parse_srt(srt_in)
words_src=asr(src)
gaps_src=[(words_src[i+1]['start']-words_src[i]['end'],words_src[i]['end'],words_src[i+1]['start']) for i in range(len(words_src)-1)]
print('SRC max gaps',sorted(gaps_src,reverse=True)[:3],flush=True)
norm=lambda w:re.sub(r'[^a-z0-9]','',w.lower())
cap_words=[]  # (word, cue_idx)
for ci,(st,en,tx) in enumerate(cues_in):
    for w in tx.split(): cap_words.append((w,ci))
asr_t=[norm(w['word']) for w in words_src]; cap_t=[norm(w) for w,_ in cap_words]
sm=difflib.SequenceMatcher(a=cap_t,b=asr_t,autojunk=False)
times=[None]*len(cap_words)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='equal':
        for k in range(i2-i1): times[i1+k]=(words_src[j1+k]['start'],words_src[j1+k]['end'])
# interpolate unaligned between anchors
anchors=[i for i,t in enumerate(times) if t]
for i in range(len(times)):
    if times[i]: continue
    prev=max([a for a in anchors if a<i],default=None); nxt=min([a for a in anchors if a>i],default=None)
    if prev is not None and nxt is not None:
        t0,t1=times[prev][1],times[nxt][0]; frac=(i-prev)/(nxt-prev); t=t0+(t1-t0)*frac
    elif prev is not None: t=times[prev][1]+0.3*(i-prev)
    elif nxt is not None: t=max(0,times[nxt][0]-0.3*(nxt-i))
    else: t=0
    times[i]=(t,t+0.25)
# cue times in ORIGINAL timeline; drop cues fully inside cut, clamp straddlers
cue_times={}
for (w,ci),t in zip(cap_words,times):
    if ci not in cue_times: cue_times[ci]=[t[0],t[1]]
    else: cue_times[ci][1]=max(cue_times[ci][1],t[1])
orig_cues=[]
for ci,(st,en,tx) in enumerate(cues_in):
    a,b=cue_times[ci]
    if b<=CUT_S or a>=CUT_E: orig_cues.append((a,b,tx))
    elif a<CUT_S: orig_cues.append((a,CUT_S,tx))
    elif b>CUT_E: orig_cues.append((CUT_E,b,tx))
# monotonic, no overlap, min duration
fixed=[]
for a,b,tx in orig_cues:
    if fixed and a<fixed[-1][1]: a=fixed[-1][1]
    if b<a+0.35: b=a+0.35
    fixed.append((a,b,tx))
orig_cues=fixed
# ASS: style header from FIXED2 burn ASS, dialogue = aligned cues (original timeline)
ass_in=[f'work/packet/{f}' for f in os.listdir('work/packet') if f.endswith('FIXED2-burn.ass')]
header=[]
if ass_in:
    for ln in open(ass_in[0]):
        if ln.startswith('Dialogue:'): break
        header.append(ln.rstrip('\n'))
if not any('PlayResX' in h for h in header):
    header=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','',
            '[V4+ Styles]','Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
            'Style: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,36,1','',
            '[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
def ass_t(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
style='Default'
for h in header:
    m=re.match(r'Style:\s*([^,]+),',h)
    if m: style=m.group(1).strip()
with open('out/ep44-captions-gapfix.ass','w') as fh:
    fh.write('\n'.join(header)+'\n')
    for a,b,tx in orig_cues:
        fh.write(f"Dialogue: 0,{ass_t(a)},{ass_t(b)},{style},,0,0,0,,{tx}\n")
# SRT in FINAL timeline (shift after cut)
new=[(a,b,tx) if b<=CUT_S else (a-REMOVED,b-REMOVED,tx) for a,b,tx in orig_cues]
f=lambda t:f"{int(t//3600):02d}:{int(t%3600//60):02d}:{int(t%60):02d},{int(round(t%1*1000)):03d}"
open('out/ep44-captions-gapfix.srt','w').write('\n\n'.join(f"{i+1}\n{f(a)} --> {f(b)}\n{tx}" for i,(a,b,tx) in enumerate(new))+'\n')
cap_gap=max((new[i+1][0]-new[i][1],new[i][1],new[i+1][0]) for i in range(len(new)-1))
print(f'cues in={len(cues_in)} out={len(new)} max_cue_gap={cap_gap}',flush=True)
# --- Burtt: segment cut, delogo old band (4K: y1856 h296), burn aligned ASS ---
ass_e=os.path.abspath('out/ep44-captions-gapfix.ass').replace(':','\\:').replace("'","\\'")
segs=[]
for i,(a,b) in enumerate([(0,CUT_S),(CUT_E,meta['duration'])]):
    o=f'out/seg{i}.ts'
    run(['ffmpeg','-y','-loglevel','error','-ss',str(a),'-to',str(b),'-i',src,
         '-vf',f"delogo=x=4:y=1856:w=3832:h=296,subtitles='{ass_e}',setpts=PTS-STARTPTS",
         '-af','asetpts=PTS-STARTPTS','-c:v','libx264','-preset','ultrafast','-crf','30','-pix_fmt','yuv420p','-r','30',
         '-video_track_timescale','30000','-c:a','aac','-b:a','192k','-ar','48000','-f','mpegts',o]); segs.append(o)
open('out/concat.txt','w').write(''.join(f"file '{os.path.abspath(s)}'\n" for s in segs))
run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i','out/concat.txt','-c','copy','-bsf:a','aac_adtstoasc','out/cut.mp4'])
for s in segs: os.remove(s)
m=loud('out/cut.mp4'); print('LOUD cut',m,flush=True)
final='out/final-ep44-gapfix-4k.mp4'
if abs(float(m['input_i'])+14)>0.7 or float(m['input_tp'])>-1.0:
    run(['ffmpeg','-y','-loglevel','error','-i','out/cut.mp4','-c:v','copy',
         '-af',f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
         '-c:a','aac','-b:a','192k','-ar','48000',final]); os.remove('out/cut.mp4')
else:
    os.rename('out/cut.mp4',final)
fm=probe(final); fl=loud(final); print('FINAL',fm,fl,flush=True)
# package
pkg=json.load(open([f'work/packet/{x}' for x in os.listdir('work/packet') if x.endswith('upload-package-with-infomercial.json')][0]))
def sh_ch(s):
    mm=re.match(r'(\d+):(\d\d)\s+(.*)',s)
    if not mm: return s
    t=int(mm.group(1))*60+int(mm.group(2))
    if t>CUT_E: t-=round(REMOVED)
    return f"{t//60}:{t%60:02d} {mm.group(3)}"
pkg['chapters']=[sh_ch(c) for c in pkg.get('chapters',[])]
desc='\n'.join(sh_ch(l) if re.match(r'\d+:\d\d\s',l) else l for l in pkg['description'].splitlines())
desc=re.sub(r'\n*Chapters:\s*\n\s*\nChapters:','\n\nChapters:',desc)
first="Closed for Business — the full case files of dead retailers, new episodes every night at 8PM ET. Subscribe so you never miss one, then grab the free Collapse Scorecard below."
pkg['description']=first+'\n\n'+desc
pkg.pop('publishAt',None); pkg['privacy']='private'
pkg['hold_note']='PRIVATE 12h checker hold from upload; owner hold/swap decision pending; scheduled original HPIbA9Th_aQ untouched'
pkg['replaces_video_ids']=['HPIbA9Th_aQ','Ub_xja-HoG8']
json.dump(pkg,open('out/ep44-upload-package-gapfix.json','w'),indent=1)
# final ASR QC + WER raw/normalized
words=asr(final)
gaps=[{'after_t':words[i]['end'],'gap_s':round(words[i+1]['start']-words[i]['end'],2),
       'before':' '.join(x['word'] for x in words[max(0,i-5):i+1]),'after':' '.join(x['word'] for x in words[i+1:i+7])}
      for i in range(len(words)-1) if words[i+1]['start']-words[i]['end']>2.5]
NUM={'zero':'0','one':'1','two':'2','three':'3','four':'4','five':'5','six':'6','seven':'7','eight':'8','nine':'9','ten':'10',
 'eleven':'11','twelve':'12','thirteen':'13','fourteen':'14','fifteen':'15','sixteen':'16','seventeen':'17','eighteen':'18','nineteen':'19',
 'twenty':'20','thirty':'30','forty':'40','fifty':'50','sixty':'60','seventy':'70','eighty':'80','ninety':'90',
 'hundred':'100','thousand':'1000','million':'1000000','billion':'1000000000','centre':'center','their':'there','its':'it'}
def ntoks(tx,normalize=False):
    out=[]
    for w in tx.split():
        t=norm(w)
        if not t: continue
        if normalize: t=NUM.get(t,t)
        out.append(t)
    return out
def wer(asr_tx,cap_tx,normalize=False):
    a,c=ntoks(asr_tx,normalize),ntoks(cap_tx,normalize)
    sm2=difflib.SequenceMatcher(a=a,b=c,autojunk=False)
    ed=sum(max(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in sm2.get_opcodes() if tag!='equal')
    return round(ed/max(len(c),1),4),ed,len(c)
cap_tx=' '.join(c[2] for c in new); asr_tx=' '.join(w['word'] for w in words)
wer_raw=wer(asr_tx,cap_tx); wer_norm=wer(asr_tx,cap_tx,True)
times=list(range(60,int(fm['duration'])-30,300))+[int(CUT_S-3),int(CUT_S+3)]
for t in times:
    run(['ffmpeg','-y','-loglevel','error','-ss',str(t),'-i',final,'-frames:v','1','-vf','scale=480:270',f'out/frame-{t:05d}.jpg'])
qc={'episode':'44','version':'v2-caption-reburn','source_artifact':17399468200,'src':meta,'final':fm,
 'final_sha256':sha(final),
 'gap_before':{'start':GAP_S,'end':GAP_E,'dur_s':round(GAP_E-GAP_S,2)},
 'cut':{'cut_start':CUT_S,'cut_end':CUT_E,'removed_s':round(REMOVED,2),'pause_kept_s':2*KEEP},
 'lufs':float(fl['input_i']),'true_peak_dbtp':float(fl['input_tp']),
 'asr_words':len(words),'gaps_gt2.5s':gaps,'max_gap_s':max([g['gap_s'] for g in gaps],default=0),
 'captions':{'cues_before':len(cues_in),'cues_after':len(new),'max_cue_gap_s':round(cap_gap[0],2),
             'wer_raw':wer_raw[0],'wer_normalized':wer_norm[0],'wer_edits_raw':wer_raw[1],'cap_words':wer_raw[2]},
 'chapters':pkg['chapters'],'title':pkg['title'],'frames':times}
qc['checks']={'duration_shrunk':bool(abs((meta['duration']-fm['duration'])-REMOVED)<2),
 'no_gap_gt6s':bool(qc['max_gap_s']<6),'lufs_-14pm1':bool(abs(qc['lufs']+14)<=1),
 'tp_le_-1':bool(qc['true_peak_dbtp']<=-1),'4k':bool((fm['width'],fm['height'])==(3840,2160)),
 'cue_gap_lt6s':bool(cap_gap[0]<6)}
qc['qc_pass']=bool(all(qc['checks'].values()))
json.dump(qc,open('out/qc-gapfix.json','w'),indent=1,default=str)
json.dump(words,open('out/asr-words-gapfix.json','w'))
print(json.dumps(qc,indent=1,default=str),flush=True)
if not qc['qc_pass']: raise SystemExit(f"QC FAIL {qc['checks']}")
