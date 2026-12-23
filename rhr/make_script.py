#!/usr/bin/env python3
"""Humanizer: cue-sheet transcript -> single-narrator script.json for revoice.py.
Drops pure interjections, strips filler, chunks at sentence boundaries.
Evidence fields consumed by revoice.py/voice_gate.py. No invented content."""
import hashlib,json,re,sys
man=json.load(open('manifest.json')); cs=json.load(open(man['cue_sheet']))
text=' '.join(c['text'].strip() for c in cs['cues'])
text=re.sub(r'\s+',' ',text)
# drop standalone interjection sentences (banter back-channel)
INTERJ={'yeah','right','exactly','wow','uh huh','mm hmm','absolutely','totally','for sure','oh wow','interesting','fascinating','okay','ok','yep','nope','hmm','oh','ah','well'}
sents=re.split(r'(?<=[.!?])\s+',text); kept=[]; dropped=0
for s in sents:
    core=re.sub(r'[^a-z ]','',s.lower()).strip()
    if core in INTERJ or (len(core.split())<=2 and core.split() and core.split()[0] in INTERJ):
        dropped+=1; continue
    kept.append(s.strip())
text=' '.join(kept)
text=re.sub(r'(?<=[.!?]\s)(Yeah|Exactly|Right|Absolutely|Totally|Wow|Okay|Well|So|Now),?\s+','',text)
text=re.sub(r',\s*(yeah|exactly|right|you know),',',',text,flags=re.I)
text=re.sub(r'^(Yeah|Exactly|Right|Absolutely|Totally|Wow|Okay|Well),?\s+','',text)
# strip filler phrases (counted for evidence)
FILL=[r'\byou know\b',r'\bI mean\b',r'\bbasically\b',r'\bhonestly\b',r'\bliterally\b',
      r'\bkind of\b',r'\bsort of\b',r'\bactually\b',r'\bum+\b',r'\buh+\b',r',\s*like,']
removed=0
for pat in FILL:
    text,n=re.subn(pat,'',text,flags=re.I); removed+=n
text=re.sub(r'\s+([,.!?;:])',r'\1',text); text=re.sub(r'\s+',' ',text)
text=re.sub(r'\b(\w+)( \1\b)+',r'\1',text,flags=re.I)  # stutter repeats
words=text.split(); filler_left=sum(len(re.findall(p,text,flags=re.I)) for p in FILL)
# chunk ~200w at sentence boundaries; section break every 6 chunks
sents=re.split(r'(?<=[.!?])\s+',text); chunks=[]; cur=[]
for s in sents:
    if cur and len(' '.join(cur).split())+len(s.split())>220:
        chunks.append(' '.join(cur)); cur=[]
    cur.append(s)
if cur: chunks.append(' '.join(cur))
out={'voice':'Sulafat','words':len(words),'filler_per_100w':round(filler_left/max(1,len(words))*100,3),
 'script_sha256':hashlib.sha256(text.encode()).hexdigest(),'dropped_interjections':dropped,
 'filler_removed':removed,'humanizer':'Cicely Berry seat: single-narrator, interjections dropped, filler stripped',
 'chunks':[{'text':c,'section_break_after':(i%6==5)} for i,c in enumerate(chunks)]}
json.dump(out,open('script.json','w'),indent=1)
print('SCRIPT',json.dumps({k:v for k,v in out.items() if k!='chunks'}),'chunks',len(chunks))
