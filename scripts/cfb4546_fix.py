import re,json,sys,os
ep=sys.argv[1]
srt=open(f'work/packet/ep{ep}-captions-FIXED2-with-infomercial.srt').read()
cuts=[(1527.0,1535.7),(2397.53,2403.03),(2412.81,99999)] if ep=='45' else [(2471.85,2477.97),(2486.75,99999)]
def shift(t):
 s=t
 for a,b in cuts:
  if t>=b: s-=min(b,9999)-a if b<9000 else 0
 return s
def in_cut(s,e):
 return any(s>=a-0.01 and s<b for a,b in cuts)
cues=[]
for blk in srt.strip().split('\n\n'):
 l=blk.splitlines(); m=re.match(r'(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)',l[1])
 s=int(m[1])*3600+int(m[2])*60+float(m[3].replace(',','.')); e=int(m[4])*3600+int(m[5])*60+float(m[6].replace(',','.'))
 txt=' '.join(l[2:])
 if in_cut(s,e): continue
 if e-s>10: e=s+1.5
 txt=re.sub(r'\b(\d{4}s) (twenties|thirties|forties|fifties|sixties|seventies|eighties|nineties)\b',r'\1',txt)
 txt=txt.replace('Volume $10 29','Volume Ten ($29)').replace('Volume 9 29 dollars','Volume Nine ($29)')
 cues.append((shift(s),shift(e),txt))
def ts(t):
 h=int(t//3600); m=int(t%3600//60); s=t%60; return f"{h:02d}:{m:02d}:{s:06.3f}".replace('.',',')
def ats(t):
 h=int(t//3600); m=int(t%3600//60); s=t%60; return f"{h}:{m:02d}:{s:05.2f}"
with open('work/fixed.srt','w') as f:
 for i,(s,e,txt) in enumerate(cues,1): f.write(f"{i}\n{ts(s)} --> {ts(e)}\n{txt}\n\n")
with open('work/fixed.ass','w') as f:
 f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,36,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
 for s,e,txt in cues: f.write(f"Dialogue: 0,{ats(s)},{ats(e)},Default,,0,0,0,,{txt}\n")
# package description fix
import glob
pkgf=glob.glob('work/packet/*-upload-package-with-infomercial.json')[0]
pkg=json.load(open(pkgf)); desc=pkg['description']
desc=desc.replace('Chapters:\n\nChapters:','Chapters:')
if ep=='45':
 # shift chapters after 25:27 by -8.7s in description
 def repl(m):
  t=int(m.group(1))*60+int(m.group(2))
  if t>1527: t-=9
  return f"{t//60}:{t%60:02d} "
 desc=re.sub(r'(?m)^(\d+):(\d{2}) ',repl,desc)
first="Closed for Business tells the true story of the companies America lost, one case file at a time — subscribe for a new episode every night at 8 PM ET."
aff="Listen free with an Audible trial: https://www.amazon.com/hz/audible/arya/mlp?tag=sovereignco05-20\nAs an Amazon Associate I earn from qualifying purchases.\n\n"
if 'audible' not in desc.lower(): desc=desc.replace('\nChapters:',f"\n{aff}Chapters:")
pkg['description']=first+"\n"+desc
pkg['comment_text']=pkg.get('comment_text','')+"\nAudible free trial: https://www.amazon.com/hz/audible/arya/mlp?tag=sovereignco05-20\nAs an Amazon Associate I earn from qualifying purchases."
json.dump(pkg,open('work/package-fixed.json','w'),indent=1)
print(ep,'cues',len(cues),'desc_first',pkg['description'].splitlines()[0])
