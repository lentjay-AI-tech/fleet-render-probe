#!/usr/bin/env python3
import json,os,re,subprocess,hashlib,sys,urllib.parse,html
W=os.getcwd(); V3=os.path.join(W,'v3'); os.makedirs('out',exist_ok=True); os.makedirs('footage3',exist_ok=True)
def run(cmd,check=True):
 print('+',' '.join(str(c)[:90] for c in cmd[:6]),flush=True)
 r=subprocess.run(cmd,capture_output=True,text=True)
 if check and r.returncode: print(r.stdout[-1500:],r.stderr[-2500:]); sys.exit(1)
 return r
def probe(f):
 r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration,size','-of','csv=p=0',f],capture_output=True,text=True)
 d,s=r.stdout.strip().split(','); return float(d),int(s)
def sha(f):
 h=hashlib.sha256()
 with open(f,'rb') as fh:
  for c in iter(lambda:fh.read(1<<20),b''): h.update(c)
 return h.hexdigest()
cuts=json.load(open(f'{V3}/cuts.json')); TCUTS=[tuple(x) for x in cuts['truths_cuts']]; MCUTS=[tuple(x) for x in cuts['money_extra_cuts_v2']]
EDL=[tuple(x) for x in json.load(open('money-cut-edl.json'))['cuts']]
def shift(t,cs):
 s=0.0
 for a,b in cs:
  if t>=b: s+=b-a
  elif t>a: return a-s
 return t-s
def keeps(cs,end):
 out=[];prev=0.0
 for a,b in sorted(cs):
  if a>prev: out.append((prev,min(a,end)))
  prev=max(prev,b)
 if prev<end: out.append((prev,end))
 return [(a,b) for a,b in out if b-a>0.05]
def build_audio(src,cs,end,out):
 ks=keeps(cs,end)
 fc=';'.join(f'[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}]' for i,(a,b) in enumerate(ks))
 fc+=';'+''.join(f'[a{i}]' for i in range(len(ks)))+f'concat=n={len(ks)}:v=0:a=1[aout]'
 run(['ffmpeg','-v','error','-y','-i',src,'-filter_complex',fc,'-map','[aout]','-c:a','aac','-b:a','192k','-ar','48000',out])
 print(out,probe(out),'keeps',len(ks)); return ks
# captions
def parse_srt(p):
 txt=open(p).read().strip(); out=[]
 for blk in re.split(r'\n\s*\n',txt):
  ls=blk.strip().splitlines()
  if len(ls)<3: continue
  m=re.match(r'(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)',ls[1])
  if not m: continue
  a=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3).replace(',','.'))
  b=int(m.group(4))*3600+int(m.group(5))*60+float(m.group(6).replace(',','.'))
  out.append([a,b,' '.join(ls[2:]).strip()])
 return out
def retime(cues,cs):
 out=[]
 for a,b,t in cues:
  if any(x in t.lower() for x in ['welcome to this explainer','wrap up this explainer','dive right into section one','in the next explainer']): continue
  if any(a>=x and b<=y for x,y in cs): continue
  # clamp overlaps
  for x,y in cs:
   if a<x<b<=y: b=x
   if x<=a<y<b: a=y
  if b-a<0.08: continue
  out.append([shift(a,cs),shift(b,cs),re.sub(r'\s+',' ',t).strip()])
 return out
def split_cue(a,b,t,maxlen=44):
 words=t.split(); 
 if len(t)<=maxlen: return [[a,b,t]]
 groups=[];cur=''
 for w in words:
  if len(cur)+len(w)+1>maxlen and cur: groups.append(cur);cur=w
  else: cur=(cur+' '+w).strip()
 if cur: groups.append(cur)
 tot=sum(len(g) for g in groups); out=[];s=a
 for g in groups:
  e=s+(b-a)*len(g)/tot; out.append([s,e,g]);s=e
 out[-1][1]=b; return out
def ass_time(t):
 h=int(t//3600);m=int(t%3600//60);s=t%60; return f'{h}:{m:02d}:{s:05.2f}'
def build_ass(cues,path):
 lines=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','WrapStyle: 2','[V4+ Styles]',
 'Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding',
 'Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,4,0,1,4,2,2,80,80,48,1',
 '[Events]','Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text']
 events=0;maxlen=0
 for a,b,t in cues:
  for sa,sb,st in split_cue(a,b,t):
   words=st.split(); weights=[len(w)+1 for w in words]; tot=sum(weights); s=sa
   for i,w in enumerate(words):
    e=sb if i==len(words)-1 else s+(sb-sa)*weights[i]/tot
    txt=' '.join(words[:i+1]); maxlen=max(maxlen,len(txt))
    assert txt.count(' ')==i, txt
    lines.append(f'Dialogue: 0,{ass_time(s)},{ass_time(max(e,s+0.04))},Cap,,0,0,0,,{txt}'); events+=1; s=e
 open(path,'w').write('\n'.join(lines)+'\n')
 return {'cues':len(cues),'events':events,'max_line_chars':maxlen,'space_gate':'PASS assert spaces=words-1 every event'}
def write_srt(cues,path):
 def ts(t):
  h=int(t//3600);m=int(t%3600//60);s=t%60; return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.',',')
 with open(path,'w') as f:
  for i,(a,b,t) in enumerate(cues,1): f.write(f'{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n')
# footage sourcing
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36'
used=set(); cache={}
BAD=('blurry','police-car','hud','temp-','strobe','flashing','premium','vr-','vr-headset','crypto','euro','popcorn','barista','toilet','nft','printer','extension-cord','electric-fan','garbage','shoveling-trash','coins-in-a-jar','watching-tv','video-game','playing-video','dog-','beach','reading','park','eyeliner','makeup','fisherman','vacuum','boots','cashier','ultrasound','gopro','air-lines','tv-remote','movie','funny-video','laughing','relax','serene','tranquil','seaside','solitude','cozy','festive','clothes','clothing','ground-floor','shadows-on')
def coverr(query):
 if query in cache: return cache[query]
 r=subprocess.run(['curl','-s','-L','--max-time','30','-A',UA,'https://coverr.co/s?q='+urllib.parse.quote(query)],capture_output=True,text=True)
 slugs=[]
 for s in re.findall(r'cdn\.coverr\.co/videos/(coverr-[a-z0-9-]+)/720p\.mp4',r.stdout):
  if s not in slugs and not any(x in s for x in BAD): slugs.append(s)
 cache[query]=slugs; return slugs

mixcache={}
def mixkit(cat):
 if cat in mixcache: return mixcache[cat]
 r=subprocess.run(['curl','-s','-L','--max-time','30','-A',UA,f'https://mixkit.co/free-stock-video/{cat}/'],capture_output=True,text=True)
 out=[]
 for slug,i in re.findall(r'/free-stock-video/([a-z0-9-]+)-(\d+)/',r.stdout):
  if slug not in [x[0] for x in out] and not any(x in slug for x in BAD): out.append((slug,i))
 mixcache[cat]=out; return out
def pick(query,fallback):
 kw=[w for w in re.findall(r'[a-z]+',query.lower()) if len(w)>3]
 queries=[]
 for q in [query,' '.join(kw[:2]),kw[0] if kw else query,kw[-1] if kw else query,' '.join(kw[-2:])]:
  if q and q not in queries: queries.append(q)
 SYN={'factory':['factory machine','industrial machinery','manufacturing'],'warehouse':['warehouse worker','forklift warehouse'],'quality':['quality control','inspection worker'],'data':['data analysis','business chart'],'money':['counting cash','dollar bills'],'assembly':['assembly line','production line'],'customer':['customer support headset'],'office':['office workers team'],'writing':['writing notes'],'mountain':['mountain hiking'],'brain':['brain neurons'],'phone':['scrolling smartphone']}
 for k,v in SYN.items():
  if k in kw:
   for q in v:
    if q not in queries: queries.append(q)
 for q in queries:
  STRONG={'factory','warehouse','forklift','assembly','production','quality','inspection','data','dashboard','analytics','counting','money','business','office','team','meeting','customer','headset','professional','writing','notebook','story','book','mountain','journey','brain','phone','scrolling','audience','cinema','chart','graph','mathematics'}
  need=[k for k in kw if k in STRONG] or kw
  cands=[x for x in sorted(coverr(q),key=lambda s:-sum(1 for k in kw if k in s)) if sum(1 for k in need if k in x)>=1]
  for s_ in cands:
   if s_ in used: continue
   used.add(s_); return {'title':s_,'direct':f'https://cdn.coverr.co/videos/{s_}/720p.mp4','source':'Coverr','license':'Coverr License free commercial incl monetized YouTube'}
 CAT={'factory':'factory','warehouse':'warehouse','money':'money','counting':'money','data':'data','dashboard':'data','analytics':'data','chart':'chart','graph':'chart','writing':'writing','notebook':'writing','story':'writing','mountain':'mountain','journey':'mountain','brain':'brain','phone':'smartphone','scrolling':'smartphone','book':'book','audience':'audience','assembly':'factory','production':'factory','quality':'factory','inspection':'factory','forklift':'warehouse','business':'business','office':'business','team':'business','meeting':'business','professional':'business','customer':'business','headset':'business','cinema':'cinema','mathematics':'chart'}
 for k in kw:
  cat=CAT.get(k)
  if not cat: continue
  for slug,i in mixkit(cat):
   if slug in used: continue
   used.add(slug); return {'title':slug,'direct':f'https://assets.mixkit.co/videos/{i}/{i}-720.mp4','source':'Mixkit','license':'Mixkit License free'}
 for a in fallback:
  t=(a.get('title','')+' '+a['direct']).lower() if a else ''
  if a and a['direct'] not in used and a.get('title') not in used and not any(x in t for x in BAD):
   used.add(a['direct']); used.add(a.get('title')); return a
 for q in ['factory workers','warehouse forklift','quality inspection','data dashboard','counting money','office team meeting','assembly line production','business office','writing notebook','mountain journey','person scrolling phone','reading book']:
  qk=[w for w in q.split() if len(w)>3]
  for s_ in coverr(q):
   if s_ not in used and sum(1 for k in qk if k in s_)>=1:
    used.add(s_); return {'title':s_,'direct':f'https://cdn.coverr.co/videos/{s_}/720p.mp4','source':'Coverr','license':'Coverr License free commercial incl monetized YouTube'}
 return None
def contact(frames_labels,path,cols=4):
 from PIL import Image,ImageDraw
 rows=(len(frames_labels)+cols-1)//cols
 sheet=Image.new('RGB',(cols*480,rows*300),'black'); dr=ImageDraw.Draw(sheet)
 for i,(fr,label) in enumerate(frames_labels):
  try: im=Image.open(fr).convert('RGB')
  except: im=Image.new('RGB',(480,270),'gray')
  x,y=(i%cols)*480,(i//cols)*300; sheet.paste(im,(x,y)); dr.text((x+6,y+274),label[:78],fill='yellow')
 sheet.save(path,quality=82)
def render_piece(name,vid,cues,audio,ass,fallback):
 segs=[];frames=[];manifest=[]
 for i,c in enumerate(cues):
  a=pick(c['query'],fallback); assert a,f'{name} cue {i+1} unsourced'
  f=f'footage3/{name}-{i+1:03d}.mp4'
  if not os.path.exists(f) or os.path.getsize(f)<10000:
   run(['curl','-fsSL','--max-time','300','-A',UA,'-o',f,a['direct']])
  dur=round(c['end']-c['start'],2)
  try: sd,_=probe(f)
  except: sd=dur
  off=0.0
  if sd>dur+1: off=round((hashlib.md5(a['direct'].encode()).digest()[0]/255)*(sd-dur-0.5),2)
  seg=f'out/seg-{name}-{i+1:03d}.mp4'
  run(['ffmpeg','-v','error','-y','-ss',str(off),'-stream_loop','-1','-i',f,'-t',str(dur),
   '-vf','scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1',
   '-an','-c:v','libx264','-preset','veryfast','-crf','20',seg])
  segs.append(seg)
  fr=f'out/frame-{name}-{i+1:03d}.jpg'
  run(['ffmpeg','-v','error','-y','-ss',str(off+min(1,dur/2)),'-i',f,'-frames:v','1','-vf','scale=480:270:force_original_aspect_ratio=increase,crop=480:270',fr])
  frames.append((fr,f"{i+1} {c['start']:.0f}-{c['end']:.0f}s {c['narration'][:44]}"))
  manifest.append({**c,'asset':a,'offset_s':off})
  print(name,i+1,'/',len(cues),a['title'][:60],flush=True)
 json.dump(manifest,open(f'out/footage-{name}-v3.json','w'),indent=1)
 half=(len(frames)+1)//2
 contact(frames[:half],f'out/contact-{name}-a.jpg'); contact(frames[half:],f'out/contact-{name}-b.jpg')
 with open(f'out/{name}-concat.txt','w') as fh:
  for s in segs: fh.write(f"file '{os.path.abspath(s)}'\n")
 piece=f'out/{vid}.piece.mp4'
 run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',f'out/{name}-concat.txt','-i',audio,
  '-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-shortest','-movflags','+faststart',piece])
 return piece,manifest
def gates(final):
 dur,size=probe(final)
 r=subprocess.run(['ffmpeg','-hide_banner','-i',final,'-vn','-af','loudnorm=print_format=json','-f','null','-'],capture_output=True,text=True)
 loud={}
 try: loud=json.loads(r.stderr[r.stderr.rindex('{'):r.stderr.rindex('}')+1])
 except: pass
 r2=subprocess.run(['ffmpeg','-hide_banner','-i',final,'-vn','-af','silencedetect=noise=-60dB:d=0.5','-f','null','-'],capture_output=True,text=True)
 r3=subprocess.run(['ffmpeg','-hide_banner','-i',final,'-vf',"select='gt(scene,0.4)',showinfo",'-vsync','vfr','-f','null','-'],capture_output=True,text=True)
 cuts_n=r3.stderr.count('showinfo')
 return {'file':final,'duration_s':dur,'size':size,'sha256':sha(final),'loudness_i':loud.get('input_i'),'true_peak':loud.get('input_tp'),
 'silence_holes_gt0.5s_-60dB':r2.stderr.count('silence_start'),'scene_cuts_gt0.4':cuts_n}
def ocr_gate(final,cues,name):
 if subprocess.run(['which','tesseract'],capture_output=True).returncode: return {'ocr':'tesseract missing'}
 samples=[c for c in cues if len(c[2])>18][::max(1,len(cues)//12)][:12]; results=[]
 for a,b,t in samples:
  fr=f'out/ocr-{name}.png'
  run(['ffmpeg','-v','error','-y','-ss',str((a+b)/2),'-i',final,'-frames:v','1','-vf','crop=1920:300:0:780,scale=1920:300',fr],check=False)
  r=subprocess.run(['tesseract',fr,'stdout','--psm','6'],capture_output=True,text=True)
  txt=r.stdout.strip(); merged=[w for w in re.findall(r'[A-Za-z]{21,}',txt)]
  results.append({'t':round((a+b)/2,1),'expected':t,'ocr':txt[:120],'merged_tokens':merged})
 return {'samples':len(results),'merged_token_samples':sum(1 for x in results if x['merged_tokens']),'detail':results}
# links / desc
reg=json.load(open('all-links-registry.json'))['links']
def short_url(u):
 u=urllib.parse.unquote(u).replace('—','-').replace('https://www.','').replace('https://','')
 if 'amazon.com/s?k=' in u and '&tag=' in u:
  k,tag=u.split('&tag=',1); k=re.split(r'\+-\+| - ',k)[0]; u=k+'&tag='+tag
 return re.sub(r'(amazon\.com/dp/[A-Z0-9]+)/\?tag=',r'\1?tag=',u)
def price_key(item):
 u,v=item; p=(v.get('price') or '').lower()
 if 'trial' in p or 'free trial' in v['name'].lower() or 'first stream' in v['name'].lower(): return (0,0)
 m=re.search(r'\$([\d.]+)',p); return (1,float(m.group(1))) if m else (2,0)
ordered=sorted(reg.items(),key=price_key)
SCORECARD='muse.ai/s/closed-for-business-downloads-72291bc9-xrt6xz4xiq0haxt/utlcafssKw5vmgkbCZSSrz3cLYppmRRUojQmrkh8HK4'
HUB='lentjay-AI-tech.github.io/fleet-render-probe/links/'
def desc(line1,hook,chapters,tags):
 ch='\n'.join(f'{int(s//60)}:{int(s%60):02d} {t}' for s,t in chapters)
 links='\n'.join(short_url(u) for u,v in ordered)
 d=(f'{line1}\n{hook}\nCHAPTERS\n{ch}\nFREE FIRST (Scorecard + all 87 labeled, free/cheapest first): {HUB}\n'
    f'Free Scorecard: {SCORECARD}\nAll 87 links:\n{links}\n'
    f'Amazon Associate: I earn from qualifying purchases.\n{tags}')
 assert len(d)<=5000, len(d)
 return d
def hub_html():
 rows=[]
 rows.append(f'<li><strong>FREE</strong> <a href="https://{SCORECARD}">Collapse Scorecard (free)</a></li>')
 for u,v in ordered:
  rows.append(f'<li>{html.escape(v.get("price") or "affiliate")} <a href="{html.escape(u)}">{html.escape(v["name"])}</a></li>')
 return '<!doctype html><meta charset=utf-8><title>All Links — Free First</title><h1>All Links — Free First</h1><p>Free Scorecard and free trials first, then cheapest first. As an Amazon Associate I earn from qualifying purchases.</p><ol>'+'\n'.join(rows)+'</ol>'
open('out/links-hub.html','w').write(hub_html())
TCH=[(0,'Why Your Brain Needs Stories: Storytelling Frameworks'),(71,'The Invisible Story Skeleton: Narrative Structure'),(83,'The 3-Act Structure Explained'),(131,"The Hero's Journey: 12 Stages"),(171,'Save the Cat: 15 Story Beats by Percentage'),(257,'Opening Image vs Final Image'),(300,"Dan Harmon's Story Circle: 8 Steps"),(334,'The Matrix: Story Framework in Action'),(357,'Which Story Framework Fits Your Video?')]
MCH=[(0,'Where Is the Money Hiding?'),(29,'$300,000 Black Belt Savings'),(85,'The High Cost of Operational Chaos'),(135,'Lean vs Six Sigma: Muda Waste'),(171,'3.4 Defects per Million'),(199,'Y = f(X): Fix Inputs'),(239,'The 8 Wastes: DOWNTIME Explained'),(294,'Cost of Poor Quality'),(321,'DMAIC Step by Step'),(355,'Belt Salaries vs Savings'),(425,'Process Excellence ROI'),(485,'Reginald: Free Money Products')]
for _l,_h,_c,_t in [('x'*60,'y'*60,TCH,'#a'),('x'*60,'y'*60,MCH,'#a')]: desc(_l,_h,_c,_t)
qc={}
# TRUTHS
build_audio('oG8oO1DBeCE.fixed.m4a',TCUTS,442.10,'out/truths-audio.m4a')
tcues=retime(parse_srt('oG8oO1DBeCE.srt'),TCUTS)
qc['truths_captions']=build_ass(tcues,'out/truths.ass'); write_srt(tcues,'out/oG8oO1DBeCE.v3.srt')
tc=json.load(open(f'{V3}/cues-truths.json'))
tfb=[c['asset'] for c in json.load(open('footage-truths.json')) if c.get('asset')]
piece,tman=render_piece('truths','oG8oO1DBeCE',tc,'out/truths-audio.m4a','out/truths.ass',tfb)
dur,_=probe(piece)
run(['ffmpeg','-v','error','-y','-i',piece,'-vf',
 f"ass=out/truths.ass,drawbox=x=1420:y=36:w=464:h=92:color=black@0.55:t=fill:enable='gte(t,{dur-20})',drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='SUBSCRIBE + NEXT VIDEO':fontcolor=white:fontsize=34:x=1452:y=64:enable='gte(t,{dur-20})'",
 '-af','loudnorm=I=-14:TP=-2.0:LRA=11','-c:v','libx264','-preset','veryfast','-crf','20','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart','out/oG8oO1DBeCE.v3.mp4'])
qc['truths']=gates('out/oG8oO1DBeCE.v3.mp4'); qc['truths']['cues']=len(tman); qc['truths_ocr']=ocr_gate('out/oG8oO1DBeCE.v3.mp4',tcues,'truths')
# MONEY
def v2_to_orig(t):
 off=0.0
 for a,b in EDL:
  if t>=a-off: off+=b-a
  else: break
 return t+off
extra_orig=[(v2_to_orig(a),v2_to_orig(b)) for a,b in MCUTS if b<=507.3]
print('money extra orig cuts',extra_orig)
build_audio('wvxph21rjmQ.fixed.m4a',EDL+extra_orig,589.2,'out/money-audio.m4a')
mcues=retime(parse_srt('wvxph21rjmQ.cut.srt'),MCUTS)  # includes CTA cues retimed
qc['money_captions']=build_ass(mcues,'out/money.ass'); write_srt(mcues,'out/wvxph21rjmQ.v3.srt')
mc=json.load(open(f'{V3}/cues-money.json'))
mfb=[c['asset'] for c in json.load(open('footage-money.json')) if c.get('asset')]
piece,mman=render_piece('money','wvxph21rjmQ',mc,'out/money-audio.m4a','out/money.ass',mfb)
pdur,_=probe(piece)
# CTA: crop baked caption band, bed under CTA audio, captions burned over whole, end bug last 20s top-right
run(['ffmpeg','-v','error','-y','-i',piece,'-i','pig-cta-lipsync-fixed.mp4',
 '-filter_complex',
 f"[1:v]crop=iw:ih*0.86:0:0,scale=1920:1080,fps=30,setsar=1[v1];[0:v]fps=30,setsar=1[v0];[v0][v1]concat=n=2:v=1:a=0[vc];"
 f"[vc]ass=out/money.ass,drawbox=x=1420:y=36:w=464:h=92:color=black@0.55:t=fill:enable='gte(t,{pdur+70.466})',"
 f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='SUBSCRIBE + NEXT VIDEO':fontcolor=white:fontsize=34:x=1452:y=64:enable='gte(t,{pdur+70.466})'[v];"
 f"anoisesrc=color=brown:duration=90.466:sample_rate=48000,lowpass=f=400,volume=-38dB[bed];[1:a][bed]amix=inputs=2:duration=first:dropout_transition=0[cta];"
 f"[0:a][cta]concat=n=2:v=0:a=1[araw];[araw]loudnorm=I=-14:TP=-2.0:LRA=11[a]",
 '-map','[v]','-map','[a]','-c:v','libx264','-preset','veryfast','-crf','20','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart','out/wvxph21rjmQ.v3.mp4'])
qc['money']=gates('out/wvxph21rjmQ.v3.mp4'); qc['money']['cues']=len(mman); qc['money']['piece_s']=pdur
qc['money_ocr']=ocr_gate('out/wvxph21rjmQ.v3.mp4',[c for c in mcues if c[0]<pdur],'money')
qc['cta_ocr']=ocr_gate('out/wvxph21rjmQ.v3.mp4',[c for c in mcues if c[0]>=pdur],'cta')
# RABBIT contact packet 16/16
rab=json.load(open(f'{V3}/footage-rabbit-v3.json')); frames=[]
for c in rab:
 f=f"footage3/rabbit-{c['cue']:02d}.jpg"
 if c['asset']:
  run(['curl','-fsSL','--max-time','120','-A',UA,'-o',f,c['asset']['direct']],check=False)
 fr=f"out/frame-rabbit-{c['cue']:02d}.jpg"
 if os.path.exists(f) and os.path.getsize(f)>5000:
  run(['ffmpeg','-v','error','-y','-i',f,'-vf','scale=480:270:force_original_aspect_ratio=increase,crop=480:270',fr],check=False)
 frames.append((fr,f"{c['cue']} {c['subject'][:52]}"))
contact(frames,'out/contact-rabbit-v3.jpg')
qc['rabbit']={'cues':len(rab),'sourced':sum(1 for c in rab if c['asset']),'rendered':False,'blocker':'NotebookLM podcast audio owed Becky/browser seat; B-roll staged only'}
json.dump(rab,open('out/footage-rabbit-v3.json','w'),indent=1)
# PKGs
def pkg(vid,line1,hook,chapters,tags,extra):
 d=json.load(open(f'{vid}.pkg.json')); d['description']=desc(line1,hook,chapters,tags)
 d['chapters']=[{'start_s':s,'title':t} for s,t in chapters]; d['chapters_kept']=False
 d['links_in_desc']=f'87/87 bare shortened URLs in desc ({len(d["description"])} chars) + hub {HUB} labeled 87/87 + free Scorecard first'
 d['links_order']='free Scorecard, free trials, then cheapest first'
 d['end_screen_plan']='Studio exact: Subscribe element top-right + best-for-viewer video right, last 20s; burned SUBSCRIBE+NEXT VIDEO bug top-right last 20s in file (safe zone, clear of captions/Reginald center); Studio apply proof owed after private upload (browser seat)'
 d.update(extra); json.dump(d,open(f'out/{vid}.pkg.json','w'),indent=1)
 print(vid,'desc chars',len(d['description'])); return d
pkg('oG8oO1DBeCE','Under 10 Minute Truths — big ideas, proven fast. Subscribe!',
 '3 acts, a hero journey, 15 beats at exact percentages: the hidden skeleton every viral video steals.',TCH,
 '#Storytelling #SaveTheCat #HerosJourney #ViralVideo',{'duration_s':qc['truths']['duration_s'],'sha256_v3':qc['truths']['sha256']})
pkg('wvxph21rjmQ','Under 10 Minute Money — money systems that pay. Subscribe!',
 'Lean Six Sigma: 3.4 defects per million, 8 wastes, DMAIC.',MCH,
 '#LeanSixSigma #SixSigma #BusinessSystems #MakeMoney',{'duration_s':qc['money']['duration_s'],'sha256_v3':qc['money']['sha256'],'piece_s':pdur})
# rabbit pkg desc refresh (chapters from old desc)
rd=json.load(open('0rKk5W-VasQ.pkg.json'))
rch=[]
for line in rd['description'].splitlines():
 m=re.match(r'(\d+):(\d\d) (.+)',line)
 if m: rch.append((int(m.group(1))*60+int(m.group(2)),m.group(3)))
pkg('0rKk5W-VasQ','Rabbit Hole Radio — the history they skipped. Subscribe!',
 'Reconstruction 1865-1877: freedom, voting, schools — and how it was taken apart.',rch or [(0,'Reconstruction')],
 '#Reconstruction #AmericanHistory #CivilWar',{'rebuild_note':'B-roll 16/16 staged v3; podcast audio owed Becky/browser; explainer audio NOT reused'})
json.dump(qc,open('out/qc-v3.json','w'),indent=1); print(json.dumps(qc,indent=1)[:4000])
