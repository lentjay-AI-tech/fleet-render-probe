#!/usr/bin/env python3
import json,os,re,subprocess,sys,time,hashlib,shutil,zipfile
from datetime import datetime,timezone
EP,DK,INTENT,PASS=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]
WS=os.path.expanduser('~/workspace'); B=f'{WS}/new-channel/shorts/{EP}/{DK}'
CFG=json.load(open(f'{B}/config.json'))
# PACKET_PREFLIGHT_V1: fail-closed before TTS/render (caption fix + upscale_4k)
def _preflight():
    checks=[(f'{WS}/new-channel/shorts/{EP}/build_ep52.py',['SCRIPT_ALIGNED_CAPTIONS_V1','assert_caption_sequence_file']),
            (f'{WS}/master-shorts/master_shorts_qc.py',['def script_aligned_captions','CAPTION_SEQ_ASSERT_V1']),
            (f'{WS}/new-channel/shorts/{EP}/qc_ep52.py',["startswith(chunks[-1] + ' ')"]),
            (f'{WS}/pipeline-core/upscale_4k.py',['def convert_video_to_4k'])]
    bad=[]
    for p,marks in checks:
        try: body=open(p).read()
        except OSError: bad.append(f'missing {p}'); continue
        bad += [f'{p} missing {m}' for m in marks if m not in body]
    if bad: print('PACKET_PREFLIGHT_V1 SEND_BACK','; '.join(bad),flush=True); sys.exit(3)
    print('PACKET_PREFLIGHT_V1 PASS',flush=True)
_preflight()
def run(cmd,**kw):
 r=subprocess.run(cmd,capture_output=True,text=True,**kw)
 print(' '.join(str(c) for c in cmd[:4]),r.returncode,flush=True)
 if r.returncode: print(r.stdout[-3000:],r.stderr[-3000:],flush=True); sys.exit(r.returncode)
 return r
kd=f'{WS}/gemini-keys'; os.makedirs(kd,exist_ok=True); lines=[]
for n in ['GEMINI_API_KEY','GEMINI_API_KEY_2','GEMINI_API_KEY_3','GEMINI_API_KEY_4','GEMINI_API_KEY_5']+[f'GEMINI_KEY_{i}' for i in range(1,9)]:
 v=os.environ.get(n)
 if v: lines.append(f'{n}={v}')
for ln in (os.environ.get('GEMINI_KEYS_ENV') or '').splitlines():
 if '=' in ln and not ln.strip().startswith('#'): lines.append(ln.strip())
open(f'{kd}/keys.env','w').write('\n'.join(lines)+'\n'); print('voiceforge key slots:',len(lines),flush=True)
sys.path.insert(0,f'{WS}/voiceforge'); import voiceforge as vf
script=open(f'{B}/script.txt').read().strip()
sents=re.split(r'(?<=[.!?])\s+',script)
groups=[]; cur=''
for s in sents:
 if len(cur)+len(s)>420 and cur: groups.append(cur.strip()); cur=s
 else: cur=(cur+' '+s).strip()
if cur: groups.append(cur.strip())
print('voice groups',len(groups),[len(g.split()) for g in groups],flush=True)
deadline=datetime(2026,12,28,16,30,tzinfo=timezone.utc).timestamp()
parts=[]; vlog=[]
for gi,g in enumerate(groups):
 while True:
  out,meta=vf.synth(g,'en-US-EricNeural',stability=.55,similarity=.75,style=.1,speaker_boost=False,max_gemini_attempts=14)
  print('group',gi,'engine',meta['engine'],'statuses',meta['gemini_statuses'],flush=True)
  if meta['engine'].startswith('voiceforge-gemini-3.8-inside'):
   dst=f'{B}/vf-chunk{gi}.mp3'; shutil.copy(out,dst); parts.append(dst)
   vlog.append({'group':gi,'engine':meta['engine'],'statuses':meta['gemini_statuses']}); break
  try: os.remove(out)
  except OSError: pass
  if time.time()>deadline: print('SEND_BACK voiceforge queue deadline'); sys.exit(3)
  print('QUEUE voiceforge retry in 600s (no generic fallback)',flush=True); time.sleep(600)
lst=f'{B}/vf-concat.txt'; items=[]
for i,p in enumerate(parts):
 items.append(p)
 if i<len(parts)-1:
  sil=f'{B}/vf-sil{i}.wav'; d=[0.42,0.35,0.5,0.38][i%4]
  run(['ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t',str(d),sil]); items.append(sil)
open(lst,'w').write(''.join(f"file '{p}'\n" for p in items))
run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',lst,'-codec:a','libmp3lame','-q:a','2',f'{B}/narration-raw.mp3'])
json.dump({'provider':'VoiceForge','engine':'voiceforge-gemini-3.8-inside','voice':'Algenib (Eric map)','groups':vlog,'human_pauses_s':[0.42,0.35,0.5,0.38],'sfx':'none','cached_non_voiceforge_discarded':True},open(f'{B}/voiceforge-log.json','w'),indent=1)
run([sys.executable,f'{WS}/new-channel/shorts/{EP}/build_ep52.py',EP,DK],cwd=WS)
run([sys.executable,f'{WS}/new-channel/shorts/{EP}/qc_ep52.py',EP,DK],cwd=WS)
sys.path.insert(0,f'{WS}/pipeline-core'); import shrink_gate,resolution_4k_gate as r4k
final=f'{WS}/new-channel/shorts/{EP}/{EP}-short-{DK}-final.mp4'
ev=shrink_gate.shrink_master(final); print('shrink',ev,flush=True)
print('4k',r4k.ensure_4k(ev['master'],dest=final.replace('-final.mp4','-final-4k.mp4'),short=True),flush=True)
from PIL import Image,ImageDraw,ImageFont,ImageEnhance
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
if not os.path.exists(FONT): FONT=f'{WS}/new-channel/shorts/ep52/DejaVuSans-Bold.ttf'
W,H=3840,2160
if EP=='ep52':
 img=Image.open(f'{WS}/new-channel/shorts/ep44/media-generation-create-a-new-youtube-thumbnail-0-fe1f6cfe-1435-466f-b57a-379e153f32a5.webp').convert('RGB').resize((W,H),Image.LANCZOS)
else:
 bg=Image.open(f'{WS}/new-channel/ep53-gold-circle/assets/tier1-commons/gold-circle-morse-rd-1989.jpg').convert('RGB')
 img=bg.crop((420,80,1780,845)).resize((W,H),Image.LANCZOS)
 img=ImageEnhance.Sharpness(ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.15)).enhance(1.2)).enhance(1.3)
 own=Image.open(f'{WS}/new-channel/branding/owner-cutout.png').convert('RGBA')
 own=own.resize((1900,int(1900*own.height/own.width)),Image.LANCZOS); img.paste(own,(W-1850,H-own.height+60),own)
d=ImageDraw.Draw(img)
def fit(text,maxw,start):
 s=start
 while s>40:
  f=ImageFont.truetype(FONT,s)
  if d.textlength(text,font=f)+2*max(6,s//13)<=maxw: return f,s
  s-=10
 return ImageFont.truetype(FONT,s),s
y=70
if EP=='ep53':
 d.rectangle([0,0,W,340],fill=(210,10,20)); f,s=fit('GOLD CIRCLE',3300,250)
 d.text(((W-d.textlength('GOLD CIRCLE',font=f))/2,170-s*0.62),'GOLD CIRCLE',font=f,fill=(255,255,255),stroke_width=max(6,s//18),stroke_fill=(120,0,0)); y=420
for i,line in enumerate(CFG['hook']):
 f,s=fit(line,1950,340)
 d.text((80,y),line,font=f,fill=(255,255,255) if i==0 else (235,20,30),stroke_width=max(8,s//13),stroke_fill=(0,0,0)); y+=int(s*1.18)
comp=CFG['company'].upper()
f1,s1=fit(comp,1950,340); f2,s2=fit('CLOSED FOR BUSINESS',1950,200)
d.text((80,H-80-int(s2*1.25)-int(s1*1.15)),comp,font=f1,fill=(255,255,255),stroke_width=max(8,s1//13),stroke_fill=(0,0,0))
d.text((80,H-80-int(s2*1.25)),'CLOSED FOR BUSINESS',font=f2,fill=(255,255,255),stroke_width=max(6,s2//13),stroke_fill=(0,0,0))
thumb=f'{WS}/new-channel/shorts/{EP}/{EP}-short-{DK}-thumb.jpg'; q=92
while q>55:
 img.save(thumb,quality=q)
 if os.path.getsize(thumb)<=2000000: break
 q-=6
print('thumb',thumb,os.path.getsize(thumb),hashlib.sha256(open(thumb,'rb').read()).hexdigest(),flush=True)
for t in [3,20,40,60,80]:
 run(['ffmpeg','-y','-v','error','-ss',str(t),'-i',final,'-frames:v','1',f'{B}/frame-{t}.jpg'])
outdir=f'{B}/outputs'; os.makedirs(outdir,exist_ok=True)
zpath=f'{outdir}/{INTENT}.zip'
with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED) as z:
 for p,arc in [(final.replace('-final.mp4','-final-4k.mp4'),'final-4k.mp4'),(final,'final-1080.mp4'),(thumb,'thumb.jpg'),
  (f'{B}/qc-results.json','qc-results.json'),(f'{B}/segment.json','segment.json'),(f'{B}/voiceforge-log.json','voiceforge-log.json'),
  (f'{B}/captions.ass','captions.ass'),(f'{B}/words.json','words.json'),(f'{B}/config.json','config.json'),
  (f'{B}/script.txt','script.txt'),(f'{B}/description.txt','description.txt')]+[(f'{B}/frame-{t}.jpg',f'frame-{t}.jpg') for t in [3,20,40,60,80]]:
  z.write(p,arc)
run(['openssl','enc','-aes-256-cbc','-pbkdf2','-pass',f'pass:{PASS}','-in',zpath,'-out',zpath+'.enc'])
os.remove(zpath)
print('OUTPUT_ENC',os.path.getsize(zpath+'.enc'),'sha256_4k',hashlib.sha256(open(final.replace("-final.mp4","-final-4k.mp4"),"rb").read()).hexdigest(),flush=True)
print('PACKET_DONE',EP,DK,flush=True)
