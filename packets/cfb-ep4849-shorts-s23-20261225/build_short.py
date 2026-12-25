#!/usr/bin/env python3
"""CFB standalone Short build. Seats: Paddy Galloway strategy, Ken Burns visuals,
Agnes Varda captions, Ben Burtt audio, Walter Murch editing, Saul Bass thumbnail.
Usage: build_short.py <packet_dir> <ep> <dk>"""
import base64,json,os,re,subprocess,sys,urllib.request,urllib.error,difflib
from PIL import Image,ImageDraw,ImageFont
PK,EP,DK=sys.argv[1],sys.argv[2],sys.argv[3]
B=os.path.join(PK,EP,DK); CFG=json.load(open(f'{B}/config.json'))
script=open(f'{B}/script.txt').read().strip(); words=script.split()
assert 200<=len(words)<=260, len(words)
def run(c,**k):
 r=subprocess.run(c,capture_output=True,text=True,**k)
 if r.returncode: print('FAIL',c[:5],r.stderr[-1200:]); sys.exit(1)
 return r
def dur(p): return float(run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]).stdout)
# TTS Algenib rotation, never oldass/generic
keys=[]
env=os.environ.get('GEMINI_KEYS_ENV','')
for ln in env.splitlines():
 if '=' in ln:
  k,v=ln.split('=',1)
  if v.strip() and 'OLDASS' not in k.upper(): keys.append((k.strip(),v.strip().strip('"').strip("'")))
for i in range(1,9):
 v=os.environ.get(f'GEMINI_KEY_{i}')
 if v: keys.append((f'KEY{i}',v))
seen=set(); keys=[x for x in keys if not (x[1] in seen or seen.add(x[1]))]
print('tts keys',len(keys),flush=True); assert keys
sents=re.split(r'(?<=[.!?])\s+',script); chunks=[];cur=''
for s in sents:
 if len(cur)+len(s)>550 and cur: chunks.append(cur);cur=s
 else: cur=(cur+' '+s).strip()
if cur:chunks.append(cur)
MODELS=["gemini-3.1-flash-tts-preview","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.8-flash-tts"]
wavs=[]
for ci,chunk in enumerate(chunks):
 done=False
 for model in MODELS:
  for slot,key in keys:
   body={"contents":[{"parts":[{"text":chunk}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}
   req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
   try:
    r=json.load(urllib.request.urlopen(req,timeout=180)); raw=base64.b64decode(r['candidates'][0]['content']['parts'][0]['inlineData']['data'])
    open(f'{B}/tts{ci}.pcm','wb').write(raw)
    run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1','-i',f'{B}/tts{ci}.pcm',f'{B}/tts{ci}.wav'])
    cd=dur(f'{B}/tts{ci}.wav')
    if cd < len(chunk)/20:
     print(f'chunk{ci} TRUNCATED {cd:.1f}s for {len(chunk)} chars {model} {slot} rotate',flush=True); continue
    print(f'chunk{ci} OK {model} slot={slot} {cd:.1f}s',flush=True); wavs.append(f'{B}/tts{ci}.wav');done=True;break
   except Exception as e: print(f'chunk{ci} {model} {slot} {type(e).__name__} rotate',flush=True)
  if done:break
 assert done,f'chunk{ci} exhausted'
run(['ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=24000:cl=mono','-t','0.4',f'{B}/gap.wav'])
parts=[]
for i,w in enumerate(wavs):
 if i:parts.append(f'{B}/gap.wav')
 parts.append(w)
open(f'{B}/concat.txt','w').write(''.join(f"file '{os.path.abspath(w)}'\n" for w in parts))
run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',f'{B}/concat.txt','-ac','2','-ar','48000',f'{B}/narration.wav'])
ND=dur(f'{B}/narration.wav'); print('narration',ND,flush=True); assert 60<=ND<=180
# Whisper word timings
import numpy as np
from faster_whisper import WhisperModel
run(['ffmpeg','-y','-v','error','-i',f'{B}/narration.wav','-ac','1','-ar','16000','-f','f32le',f'{B}/narr.f32'])
audio=np.fromfile(f'{B}/narr.f32',dtype=np.float32)
m=WhisperModel("base",device="cpu",compute_type="int8")
segs,_=m.transcribe(audio,word_timestamps=True,language="en")
W=[{"w":w.word.strip(),"s":round(w.start,3),"e":round(w.end,3)} for s in segs for w in (s.words or [])]
def norm(t): return re.findall(r"[a-z0-9']+",t.lower())
want=norm(script); heard=norm(' '.join(x['w'] for x in W))
NUM=set('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion first second third'.split())
EQ={'kaufman':"kaufmann's",'kaufmans':"kaufmann's",'coffements':"kaufmann's",'coffman':"kaufmann's",'horn':"horne's",'horns':"horne's",'air':'airs','bot':'bought'}
filt=lambda L:[EQ.get(w,w) for w in L if not any(c.isdigit() for c in w) and w not in NUM]
ratio=difflib.SequenceMatcher(a=filt(want),b=filt(heard)).ratio()
print('HEARD',' '.join(x['w'] for x in W),flush=True)
print('whisper',len(W),round(ratio,4),flush=True); assert ratio>=0.94
# script-aligned captions FS110 middle-top, <=2 words, populate as spoken
sm=difflib.SequenceMatcher(a=want,b=heard)
ht=[]
for x in W:
 for _ in norm(x['w']): ht.append((x['s'],x['e']))
tok_norm=[norm(t) for t in words]; wi=[]
for ti,ns in enumerate(tok_norm):
 for _ in ns: wi.append(ti)
tt=[None]*len(words)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
 if tag=='equal':
  for k in range(i2-i1):
   if j1+k<len(ht): tt[wi[i1+k]]=ht[j1+k]
last=(0.0,0.3)
for i in range(len(words)):
 if tt[i] is None: tt[i]=last
 else: last=tt[i]
for i in range(len(words)-2,-1,-1):
 if tt[i][0]>tt[i+1][0]: tt[i]=tt[i+1]
def ats(s): return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"
events=[];i=0
while i<len(words):
 c=list(range(i,min(i+2,len(words))))
 while len(' '.join(words[x] for x in c))>17 and len(c)>1: c=c[:-1]
 cs=tt[c[0]][0]; ce=max(tt[c[-1]][1],cs+0.28*len(c))
 for k in range(len(c)):
  st=tt[c[k]][0]; en=ce if k==len(c)-1 else tt[c[k+1]][0]
  events.append((st,max(en,st+0.1),' '.join(words[x] for x in c[:k+1])))
 i+=len(c)
for j in range(len(events)-1):
 if events[j][1]>events[j+1][0]: events[j]=(events[j][0],events[j+1][0],events[j][2])
ass=f"{B}/captions.ass"
head="[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: KW,DejaVu Sans,110,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,8,3,8,40,40,620,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
open(ass,'w').write(head+'\n'.join(f"Dialogue: 0,{ats(s)},{ats(e)},KW,,0,0,0,,{t}" for s,e,t in events)+'\n')
cta=None
for i in range(len(words)-2):
 if norm(words[i])==['tune'] and norm(words[i+1])==['in']: cta=tt[i][0];break
assert cta, 'CTA not found'
TOTAL=ND+0.4
# endcard
img=Image.new('RGB',(1080,1920),(0,0,0)); d=ImageDraw.Draw(img)
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def centered(text,size,y,fill=(255,255,255)):
 f=ImageFont.truetype(FONT,size); lines=[];line=''
 for wd in text.split():
  t=(line+' '+wd).strip()
  if d.textbbox((0,0),t,font=f)[2]>940 and line: lines.append(line);line=wd
  else: line=t
 if line:lines.append(line)
 for ln in lines:
  w=d.textbbox((0,0),ln,font=f)[2]; d.text(((1080-w)/2,y),ln,font=f,fill=fill); y+=int(size*1.35)
 return y
y=centered(CFG['company'].upper(),110,980); y=centered("New episodes every night at 8 o'clock",60,y+110)
y=centered('Like · Subscribe · Share',56,y+110,(220,220,220)); centered('on Closed for Business',50,y+80,(180,180,180))
img.save(f'{B}/endcard.png')
os.makedirs(f'{B}/clips',exist_ok=True)
scenes=[];n=len(CFG['images'])
for k,im in enumerate(CFG['images']):
 src=os.path.join(PK,CFG['imgdir'],im); assert os.path.exists(src),src
 scenes.append((src,cta*k/n,cta*(k+1)/n))
scenes.append((f'{B}/endcard.png',cta,TOTAL))
clips=[]
for idx,(p,st,en) in enumerate(scenes):
 dsec=en-st; out=f'{B}/clips/c{idx:02d}.mp4'; frames=max(1,int(dsec*30))
 z="min(zoom+0.0012,1.18)" if idx%2==0 else "if(eq(on,1),1.18,max(zoom-0.0012,1.0))"
 vf=(f"scale=2160:3840:force_original_aspect_ratio=increase:flags=lanczos,crop=2160:3840,"
     f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,setsar=1")
 run(['ffmpeg','-y','-v','error','-threads','2','-loop','1','-i',p,'-vf',vf,'-t',f'{dsec:.2f}','-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p',out])
 clips.append(out)
open(f'{B}/clips/concat.txt','w').write(''.join(f"file '{os.path.abspath(p)}'\n" for p in clips))
run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',f'{B}/clips/concat.txt','-c','copy',f'{B}/video-silent.mp4'])
# bed at voice RMS -22dB
def rms(p):
 r=subprocess.run(['ffmpeg','-i',p,'-af','astats=metadata=1:reset=0','-f','null','-'],capture_output=True,text=True)
 mm=re.findall(r'RMS level dB: (-?[\d.]+)',r.stderr); return float(mm[-1]) if mm else -30.0
music=os.path.join(PK,CFG['music']); gain=(rms(f'{B}/narration.wav')-22)-rms(music)
print('bed gain',round(gain,2),flush=True)
outp=f'{B}/final.mp4'
fc=(f"[0:v]subtitles={ass}[vout];[1:a]aresample=48000,apad=whole_dur={TOTAL:.2f}[narr];"
    f"[2:a]aresample=48000,volume={gain:.2f}dB,afade=t=in:st=0:d=1,afade=t=out:st={TOTAL-3:.2f}:d=3,apad=whole_dur={TOTAL:.2f}[bed];"
    f"[narr][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[aout]")
run(['ffmpeg','-y','-v','error','-i',f'{B}/video-silent.mp4','-i',f'{B}/narration.wav','-stream_loop','2','-i',music,
     '-filter_complex',fc,'-map','[vout]','-map','[aout]','-t',f'{TOTAL:.2f}','-c:v','libx264','-preset','veryfast','-crf','28','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k',outp])
def loud(p):
 r=subprocess.run(['ffmpeg','-i',p,'-af','loudnorm=print_format=json','-f','null','-'],capture_output=True,text=True)
 j=json.loads(r.stderr[r.stderr.rindex('{'):r.stderr.rindex('}')+1]); return float(j['input_i']),float(j['input_tp'])
for _ in range(3):
 i2,tp=loud(outp)
 if abs(i2+14)<=0.5 and tp<=-1: break
 run(['ffmpeg','-y','-v','error','-i',outp,'-c:v','copy','-af','loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000','-c:a','aac','-b:a','160k',outp+'.tmp.mp4'])
 os.replace(outp+'.tmp.mp4',outp)
i2,tp=loud(outp)
for _ in range(3):
 if tp<=-1.0 and abs(i2+14)<=0.7: break
 af='volume=-2.2dB,alimiter=limit=0.79,aresample=48000' if tp>-1.0 else f'volume={-14-i2:.2f}dB,alimiter=limit=0.84,aresample=48000'
 run(['ffmpeg','-y','-v','error','-i',outp,'-c:v','copy','-af',af,'-c:a','aac','-b:a','160k',outp+'.tmp.mp4'])
 os.replace(outp+'.tmp.mp4',outp); i2,tp=loud(outp)
dec=subprocess.run(['ffmpeg','-v','error','-xerror','-i',outp,'-f','null','-'],capture_output=True,text=True)
run(['ffmpeg','-y','-v','error','-i',outp,'-vf','fps=1/10,scale=270:480,tile=4x3:margin=4:padding=4',f'{B}/contact.jpg'])
qc=dict(title=CFG['title'],duration=round(dur(outp),2),lufs=i2,true_peak=tp,whisper_ratio=round(ratio,4),
 script_words=len(words),caption_events=len(events),cta_start_s=round(cta,2),decode_ok=dec.returncode==0,
 bed_gain_db=round(gain,2),voice='Algenib',standalone=True)
json.dump(qc,open(f'{B}/qc.json','w'),indent=1); print('QC',json.dumps(qc),flush=True)
assert qc['decode_ok'] and abs(i2+14)<=1 and tp<=-0.9
print('BUILD_DONE')
