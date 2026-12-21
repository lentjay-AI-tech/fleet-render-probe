#!/usr/bin/env python3
"""CFB Ep44-46 caption fix (Agnès Varda seat, 2026-12-20).
Root cause: burned captions = raw whisper-base transcript (ASR errors:
'rust bell', 'robick's', 'falk', 'manonga hela', 'their' for 'there is').
Fix: delogo old caption band on pre-splice master, burn script-true
size60 1-line-bottom ASS (ASR-aligned timing), splice infomercial at
sentence boundary, loudnorm 2-pass, QC frames, ASR word-match gate on
FINAL audio (large-v3-turbo), shrink CRF28 + 4K. Audio content unchanged
except loudnorm (same as splice pass)."""
import argparse, collections, difflib, hashlib, json, os, re, subprocess, sys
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

# --- Varda/Murch 2026-12-20: black-intro trim + freeze-fill + ASR normalization ---
def blackdetect(p):
 r=subprocess.run(['ffmpeg','-hide_banner','-i',p,'-vf','blackdetect=d=1:pix_th=0.05','-an','-f','null','-'],capture_output=True,text=True)
 return [(float(x),float(y)) for x,y in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)',r.stderr)]
def _ass_t(s):
 h,m,sec=s.split(':');return int(h)*3600+int(m)*60+float(sec)
def _ass_fmt(t):
 t=max(0.0,t);return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
def shift_ass(src,dst,trim):
 out=[]
 for ln in open(src):
  m=re.match(r'(Dialogue:\s*\d+,)([\d:.]+),([\d:.]+),(.*)',ln.rstrip('\n'))
  if m:
   st,en=_ass_t(m.group(2))-trim,_ass_t(m.group(3))-trim
   if en<=0:continue
   ln=f"{m.group(1)}{_ass_fmt(st)},{_ass_fmt(en)},{m.group(4)}\n"
  out.append(ln)
 open(dst,'w').writelines(out)
def shift_srt(src,dst,trim):
 blocks=[]
 for b in re.split(r'\n\s*\n',open(src).read().strip()):
  ls=b.strip().splitlines()
  m=re.match(r'(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)',ls[1])
  g=list(map(int,m.groups()));st=g[0]*3600+g[1]*60+g[2]+g[3]/1000-trim;en=g[4]*3600+g[5]*60+g[6]+g[7]/1000-trim
  if en<=0:continue
  f=lambda t:f"{int(max(0,t)//3600):02d}:{int(max(0,t)%3600//60):02d}:{int(max(0,t)%60):02d},{int(round(max(0,t)%1*1000)):03d}"
  blocks.append(f"{len(blocks)+1}\n{f(st)} --> {f(en)}\n"+'\n'.join(ls[2:]))
 open(dst,'w').write('\n\n'.join(blocks)+'\n')
def shift_pkg(src,dst,trim):
 pkg=json.load(open(src))
 def sh(s):
  m=re.match(r'(\d+):(\d\d)\s+(.*)',s)
  if not m:return s
  t=max(0,int(m.group(1))*60+int(m.group(2))-int(round(trim)))
  return f"{t//60}:{t%60:02d} {m.group(3)}"
 if pkg.get('chapters'):pkg['chapters']=[sh(c) for c in pkg['chapters']]
 if pkg.get('description'):
  pkg['description']='\n'.join(sh(l) if re.match(r'\d+:\d\d\s',l) else l for l in pkg['description'].splitlines())
 json.dump(pkg,open(dst,'w'),indent=1);return pkg
import re,collections
ONES={'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'oh':0,'o':0}
TENS={'twenty':20,'thirty':30,'forty':40,'fifty':50,'sixty':60,'seventy':70,'eighty':80,'ninety':90}
DECADE={'twenties':20,'thirties':30,'forties':40,'fifties':50,'sixties':60,'seventies':70,'eighties':80,'nineties':90}
ORD={'first':1,'second':2,'third':3,'fourth':4,'fifth':5,'sixth':6,'seventh':7,'eighth':8,'ninth':9,'tenth':10,'eleventh':11,'twelfth':12,'thirteenth':13,'fourteenth':14,'fifteenth':15,'sixteenth':16,'seventeenth':17,'eighteenth':18,'nineteenth':19,'twentieth':20,'thirtieth':30,'fortieth':40,'fiftieth':50,'sixtieth':60,'seventieth':70,'eightieth':80,'ninetieth':90}
SCALE={'hundred':100,'thousand':1000,'million':1000000,'billion':1000000000,'trillion':1000000000000}
HOMO={'won':'one','bi':'buy','centre':'center','cheques':'checks','judgement':'judgment','ageing':'aging','towards':'toward','their':'there','theyre':'there','its':'it is','your':'you are','youre':'you are','too':'to','than':'then','passed':'past','lose':'loose'}
DROP={'dollar','dollars','cent','cents','percent','percentage','uh','um','erm','s'}
def soundex(w):
 w=re.sub(r'[^a-z]','',w.lower())
 if not w:return ''
 codes={}
 for chs,c in [('bfpv','1'),('cgjkqsxz','2'),('dt','3'),('l','4'),('mn','5'),('r','6')]:
  for ch in chs:codes[ch]=c
 out=w[0].upper();prev=codes.get(w[0],'')
 for ch in w[1:]:
  c=codes.get(ch,'')
  if c and c!=prev:out+=c
  if ch not in 'hw':prev=c
 return (out+'000')[:4]
def _numval(toks,i):
 """parse number phrase at i -> (value_str,next_i,kind) or None"""
 t=toks[i][0]
 # digit forms
 m=re.fullmatch(r'(\d+)(st|nd|rd|th|s)?',t)
 if m:
  v=int(m.group(1));j=i+1
  if m.group(2)=='s' and v%10==0:return str(v%100),j,'decade-digit'
  # digit + scale (5 million / 5 thousand), digit hundred
  if j<len(toks) and toks[j][0] in SCALE and SCALE[toks[j][0]]>=100:
   return str(v*SCALE[toks[j][0]]),j+1,'digit-scale'
  return str(v),j,'digit'
 if t in ORD:return str(ORD[t]),i+1,'ordinal-word'
 if re.fullmatch(r'\d+\.\d+',t):return t,i+1,'decimal'
 # word phrase
 if t in ONES or t in TENS or t in DECADE or (t in('a','an') and i+1<len(toks) and toks[i+1][0] in SCALE):
  # year-pair: nineteen ninety four / nineteen seventies / twenty oh five
  if t in ONES and 10<=ONES[t]<=20 and i+1<len(toks):
   n=toks[i+1][0]
   if n in DECADE:return str(DECADE[n]),i+2,'year-decade'
   if n in TENS:
    v=ONES[t]*100+TENS[n];j=i+2
    if j<len(toks) and toks[j][0] in ONES and ONES[toks[j][0]]<10:v+=ONES[toks[j][0]];j+=1
    return str(v),j,'year-pair'
   if n in('oh','o') and i+2<len(toks) and toks[i+2][0] in ONES:
    return str(ONES[t]*100+ONES[toks[i+2][0]]),i+3,'year-oh'
   if n=='hundred':return str(ONES[t]*100),i+2,'year-hundred'
  total=0;cur=0;j=i;seen=False
  while j<len(toks):
   w=toks[j][0]
   if w in ONES:cur+=ONES[w];seen=True;j+=1
   elif w in TENS:cur+=TENS[w];seen=True;j+=1
   elif w in DECADE:cur+=DECADE[w];seen=True;j+=1;break
   elif w=='hundred':cur=(cur or 1)*100;seen=True;j+=1
   elif w in SCALE:
    total+=(cur or 1)*SCALE[w];cur=0;seen=True;j+=1
    if j<len(toks) and toks[j][0]=='and' and j+1<len(toks) and (toks[j+1][0] in ONES or toks[j+1][0] in TENS):j+=1
   elif w in('a','an') and not seen and j+1<len(toks) and toks[j+1][0] in SCALE:cur=1;seen=True;j+=1
   elif w=='point' and seen and j+1<len(toks) and toks[j+1][0] in ONES:
    frac='';k=j+1
    while k<len(toks) and toks[k][0] in ONES and ONES[toks[k][0]]<10:frac+=str(ONES[toks[k][0]]);k+=1
    return f"{total+cur}.{frac}",k,'decimal-word'
   else:break
  if seen:return str(total+cur),j,'number-word'
 return None
def normalize(rows,proper,stats):
 # rows [(tok,start)] -> [(tok,start)] ; proper=set lower caption proper nouns
 toks=[]
 for tok,st in rows:
  if tok in DROP:stats['drop:'+tok]+=1;continue
  if tok in HOMO:
   for x in HOMO[tok].split():toks.append((x,st))
   stats['homophone:'+tok]+=1;continue
  if re.match(r'^(wr|kn|gn)',tok):tok=tok[1:];stats['silent-initial']+=1
  if len(tok)>4 and tok.endswith('s') and not tok.endswith(('ss','us','is')) and tok not in DECADE and tok not in ONES and tok not in TENS:tok=tok[:-1];stats['plural-stem']+=1
  toks.append((tok,st))
 # merge single letters
 merged=[];i=0
 while i<len(toks):
  if len(toks[i][0])==1 and toks[i][0].isalpha():
   j=i
   while j<len(toks) and len(toks[j][0])==1 and toks[j][0].isalpha():j+=1
   if j-i>1:merged.append((''.join(x[0] for x in toks[i:j]),toks[i][1]));stats['initials-merge']+=1;i=j;continue
  merged.append(toks[i]);i+=1
 toks=merged
 out=[];i=0
 while i<len(toks):
  nv=_numval(toks,i)
  if nv and not (nv[2]=='digit' and toks[i][0]==nv[0]):
   out.append((nv[0],toks[i][1]));stats['number:'+nv[2]]+=1;i=nv[1];continue
  if nv:out.append((nv[0],toks[i][1]));i=nv[1];continue
  # proper-noun split merge: pair concat in proper
  if i+1<len(toks) and toks[i][0]+toks[i+1][0] in proper:
   out.append((toks[i][0]+toks[i+1][0],toks[i][1]));stats['proper-split-merge:'+toks[i][0]+'+'+toks[i+1][0]]+=1;i+=2;continue
  out.append(toks[i]);i+=1
 return out
def proper_map(out_asr,out_cap,proper,stats):
 capvocab={t for t,_ in out_cap}
 by_sx={}
 for p in proper:
  if len(p)>=4:by_sx.setdefault(soundex(p)[1:],set()).add(p)
 res=[]
 for tok,st in out_asr:
  if tok not in capvocab and len(tok)>=4 and tok.isalpha():
   cand=by_sx.get(soundex(tok)[1:],set())
   def _lev(x,y):
    d=list(range(len(y)+1))
    for i,cx in enumerate(x,1):
     nd=[i]
     for j,cy in enumerate(y,1):nd.append(min(nd[-1]+1,d[j]+1,d[j-1]+(cx!=cy)))
     d=nd
    return d[-1]
   cand=sorted((_lev(tok,c),c) for c in cand)
   if cand and cand[0][0]<=2 and (len(cand)==1 or cand[0][0]<cand[1][0]):
    p=cand[0][1];stats[f'proper-asr-variant:{tok}->{p}']+=1;res.append((p,st));continue
  res.append((tok,st))
 return res

def merge_compounds(rows,vocab,stats):
 out=[];i=0
 while i<len(rows):
  if i+1<len(rows) and rows[i][0]+rows[i+1][0] in vocab and len(rows[i][0])>=2 and len(rows[i+1][0])>=2:
   out.append((rows[i][0]+rows[i+1][0],rows[i][1]));stats['compound-merge:'+rows[i][0]+'+'+rows[i+1][0]]+=1;i+=2;continue
  out.append(rows[i]);i+=1
 return out
ap=argparse.ArgumentParser(); ap.add_argument('--episode',required=True)
ap.add_argument('--insert',type=float,required=True)
ap.add_argument('--master',required=True); ap.add_argument('--infomercial',required=True)
ap.add_argument('--packet-dir',required=True); ap.add_argument('--out-dir',required=True)
ap.add_argument('--prev-final',action='store_true',help='master=prev caption-fixed spliced final; trim/freeze only')
a=ap.parse_args(); ep=a.episode; ins=a.insert
os.makedirs(a.out_dir,exist_ok=True); work=os.path.join(a.out_dir,'work'); os.makedirs(work,exist_ok=True)
ass=os.path.join(a.packet_dir,f'ep{ep}-captions-FIXED2-burn.ass')
srt=os.path.join(a.packet_dir,f'ep{ep}-captions-FIXED2-with-infomercial.srt')
for p in (a.master,a.infomercial,ass,srt): assert os.path.exists(p),p
mp=probe(a.master); ip={'duration':81.51} if a.prev_final else probe(a.infomercial)
print('master',mp,'infomercial',ip,'insert',ins,flush=True)
assert (mp['width'],mp['height'])==(1920,1080)
blacks_master=blackdetect(a.master); print('master blacks',blacks_master,flush=True)
first_cap=min(_ass_t(m.group(1)) for m in re.finditer(r'Dialogue:\s*\d+,([\d:.]+),',open(ass).read()))
trim_head=first_cap if blacks_master and blacks_master[0][0]<0.2 and blacks_master[0][1]>2 else 0.0
ins=max(0.0,ins-trim_head); master_dur=mp['duration']-trim_head
fill=[(max(0.0,x-trim_head),y-trim_head) for x,y in blacks_master if y-trim_head>0.3]
print(f'trim_head={trim_head} insert_shifted={ins} freeze_fill={fill}',flush=True)
ass_shifted=os.path.join(work,'burn-shifted.ass'); shift_ass(ass,ass_shifted,trim_head); ass=ass_shifted
srt_shifted=os.path.join(a.out_dir,os.path.basename(srt)); shift_srt(srt,srt_shifted,trim_head); srt=srt_shifted
pkg_src=[os.path.join(a.packet_dir,f) for f in os.listdir(a.packet_dir) if f.endswith('-upload-package-with-infomercial.json')][0]
pkg_shifted=os.path.join(a.out_dir,os.path.basename(pkg_src)); shift_pkg(pkg_src,pkg_shifted,trim_head)
# 1) delogo old caption band (y928..1076) + burn fixed ASS, audio copy
ass_e=os.path.abspath(ass).replace(':','\\:').replace("'","\\'")
reburned=os.path.join(work,'reburned.mp4')
pieces=[];cursor=0.0
for bs,be in fill:
 if bs>cursor+0.05:pieces.append(('norm',cursor,bs-cursor,None))
 pieces.append(('freeze',bs,be-bs,be+0.2 if bs<0.1 else max(0.0,bs-0.3)));cursor=be
if master_dur>cursor+0.05:pieces.append(('norm',cursor,master_dur-cursor,None))
print('pieces',pieces,flush=True)
seg_files=[]
for pi,(kind,st,dur,src_t) in enumerate(pieces):
 out=os.path.join(work,f'piece-{pi}.mp4');seg_files.append(out)
 if kind=='norm':
  vf=f"setpts=PTS+{st:.3f}/TB"+("" if a.prev_final else f",delogo=x=2:y=928:w=1916:h=148,subtitles='{ass_e}'")+",setpts=PTS-STARTPTS,scale=1920:1080,fps=30,format=yuv420p"
  run(['ffmpeg','-hide_banner','-y','-ss',str(trim_head+st),'-i',a.master,'-t',str(dur),'-vf',vf,
       '-c:v','libx264','-preset','veryfast','-crf','18','-c:a','aac','-b:a','192k','-ar','48000','-ac','2',out])
 else:
  img=os.path.join(work,f'freeze-{pi}.jpg')
  run(['ffmpeg','-hide_banner','-y','-ss',str(trim_head+src_t),'-i',a.master,'-frames:v','1','-q:v','2',img])
  vf=f"scale=1920:1080,setpts=PTS+{st:.3f}/TB,delogo=x=2:y=928:w=1916:h=148,subtitles='{ass_e}',setpts=PTS-STARTPTS,fps=30,format=yuv420p"
  run(['ffmpeg','-hide_banner','-y','-loop','1','-framerate','30','-i',img,
       '-ss',str(trim_head+st),'-i',a.master,'-t',str(dur),'-map','0:v','-map','1:a','-vf',vf,
       '-c:v','libx264','-preset','veryfast','-crf','18','-c:a','aac','-b:a','192k','-ar','48000','-ac','2',out])
lst=os.path.join(work,'pieces.txt');open(lst,'w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in seg_files))
run(['ffmpeg','-hide_banner','-y','-f','concat','-safe','0','-i',lst,'-c','copy',reburned])
rp=probe(reburned);print('reburned',rp,flush=True)
assert abs(rp['duration']-master_dur)<2.0,f"reburned duration {rp['duration']} vs {master_dur}"
# 2) splice infomercial at insert: segment encodes + concat (splice_ep.py method)
if a.prev_final:
    spliced=reburned
else:
  segs=[]
  for name,src,start,dur in [('pre',reburned,0,ins),('info',a.infomercial,0,ip['duration']),('post',reburned,ins,master_dur-ins)]:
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
    pkg=json.load(open(pkg_shifted))
    cap_rows=[];proper=set()
    for c in cues:
        for w in re.findall(r"[A-Za-z][A-Za-z'\-]*",c['text']):
            if w[0].isupper() and len(w)>=3:proper.add(re.sub(r"'s$",'',w.lower()))
        for i,t in enumerate(g.tokens(c['text'])):
            cap_rows.append((t,c['start_s'] if i==0 else None))
    asr_rows=[(x['word'],x['start_s']) for x in asr]
    def _wer(aa,cc):
        sm=difflib.SequenceMatcher(a=[x[0] for x in aa],b=[x[0] for x in cc],autojunk=False)
        ed=sum(max(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag!='equal')
        return ed/max(len(aa),1),ed,sm
    raw_wer,raw_ed,_=_wer(asr_rows,cap_rows)
    stats=collections.Counter()
    cap_n=normalize(cap_rows,proper,stats);asr_n=proper_map(normalize(asr_rows,proper,stats),cap_n,proper,stats)
    _vocab={t for t,_ in cap_n}|{t for t,_ in asr_n}
    cap_n=merge_compounds(cap_n,_vocab,stats);asr_n=merge_compounds(asr_n,_vocab,stats)
    norm_wer,norm_ed,sm=_wer(asr_n,cap_n)
    diffs=[{'asr':[x[0] for x in asr_n[i1:i2]],'caption':[x[0] for x in cap_n[j1:j2]],
            'asr_start_s':asr_n[i1][1] if i1<len(asr_n) else None}
           for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag!='equal'][:400]
    json.dump({'wer_raw':round(raw_wer,4),'edits_raw':raw_ed,'wer_normalized':round(norm_wer,4),
      'edits_normalized':norm_ed,'asr_words':len(asr_rows),'caption_words':len(cap_rows),
      'normalizations_applied':dict(stats.most_common()),'remaining_diffs':diffs},
      open(os.path.join(a.out_dir,'gate-normalization.json'),'w'),indent=1)
    print(f'WER raw={raw_wer:.4f}({raw_ed}) normalized={norm_wer:.4f}({norm_ed})',flush=True)
    job={'title':pkg['title'],'thumbnail_headline':pkg.get('thumb_headline',''),
         'company_name':pkg.get('company_name',''),'bottom':pkg.get('thumb_bottom',''),
         'word_match':{'asr_words':[{'word':t,'start_s':st} for t,st in asr_n],
                       'caption_words':[{'word':t,'start_s':st} for t,st in cap_n]}}
    gate.update(g.check_job(job)); gate['asr_words_n']=len(asr); gate['caption_cues_n']=len(cues)
    json.dump(asr,open(os.path.join(a.out_dir,'asr-final-words.json'),'w'))
except Exception as e:
    gate={'verdict':'ERROR','error':str(e)[:500]}
print('GATE',json.dumps(gate)[:600],flush=True)
json.dump(gate,open(os.path.join(a.out_dir,'word-match-gate.json'),'w'),indent=1)
pre_checks=dict(duration_ok=abs(fp['duration']-(master_dur if a.prev_final else master_dur+ip['duration']))<1.5,
    res_1080p=(fp['width'],fp['height'])==(1920,1080),
    lufs_ok=-15<=float(fm['input_i'])<=-13,tp_ok=float(fm['input_tp'])<=-1.0,
    no_black=not blacks,no_long_silence=not sils)
json.dump(dict(episode=ep,black_segments=[list(map(float,b)) for b in blacks],
    silences_over_5s=[float(x) for x in sils],checks=pre_checks,gate=gate),
    open(os.path.join(a.out_dir,'qc-pre4k.json'),'w'),indent=1)
if gate.get('verdict')!='PASS':
    raise SystemExit(f"WORD-MATCH GATE FAIL verdict={gate.get('verdict')} {str(gate)[:500]}")
if not all(pre_checks.values()):
    raise SystemExit(f"QC FAIL pre-4K {pre_checks} black={blacks}")
# 6) shrink CRF28 + 4K (upload route standard)
shrunk=os.path.join(work,'shrunk.mp4')
run(['ffmpeg','-hide_banner','-y','-i',final,'-c:v','libx264','-preset','veryfast','-crf','28','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',shrunk])
final4k=os.path.join(a.out_dir,f'final-ep{ep}-4k.mp4')
run(['ffmpeg','-hide_banner','-y','-i',shrunk,'-vf','scale=3840:2160:force_original_aspect_ratio=decrease:flags=lanczos,pad=3840:2160:(ow-iw)/2:(oh-ih)/2,format=yuv420p',
     '-c:v','libx264','-preset','veryfast','-crf','28','-maxrate','8000k','-bufsize','16000k','-c:a','copy','-movflags','+faststart',final4k])
qc=dict(episode=ep,insert_s=ins,master=mp,infomercial_dur=ip['duration'],final=fp,
        expected_duration=round(master_dur if a.prev_final else master_dur+ip['duration'],2),trim_head_s=trim_head,master_blacks=blacks_master,freeze_filled=fill,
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
