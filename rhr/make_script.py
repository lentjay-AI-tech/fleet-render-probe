#!/usr/bin/env python3
"""Humanizer: cue-sheet transcript -> single-narrator script.json for revoice.py.
Drops banter back-channel/reaction sentences, strips filler, fixes ASR garbles
(double punctuation, n8n pronunciation, dangling fragments), capitalizes
sentence starts, adds spoken mid+end CTA. No invented facts.
Evidence: cta_spoken. Captions display n8n (revoice maps en-eight-en -> n8n)."""
import hashlib,json,re,sys
man=json.load(open('manifest.json')); cs=json.load(open(man['cue_sheet']))
text=' '.join(c['text'].strip() for c in cs['cues'])
text=re.sub(r'\s+',' ',text)
# --- garble fixes (specific + generic), before sentence split ---
text=re.sub(r'\bbuilding economist pipelines\b','building automated pipelines',text,flags=re.I)
text=re.sub(r'\bthe\.\s+of\b','the',text,flags=re.I)  # "everything from the. of architecture"
text=re.sub(r'\bn8n\b','en-eight-en',text,flags=re.I)  # TTS-clear; captions map back to n8n
text=re.sub(r'([,.!?;:])(?:\s*[,.;:])+',r'\1',text)  # ",," / ",." / ".," -> single
text=re.sub(r'\s+([,.!?;:])',r'\1',text)
# drop standalone interjections + short reaction/dangling sentences (flattened 2-host banter)
INTERJ={'yeah','right','exactly','wow','uh huh','mm hmm','absolutely','totally','for sure','oh wow','interesting','fascinating','okay','ok','yep','nope','hmm','oh','ah','well'}
REACT=re.compile(r"^(it|that|this)( really)? (is|was|has|does|did)( indeed)?[.!?]?$",re.I)
REACT2=re.compile(r"^(that|this)( is|'s) (wild|crazy|amazing|incredible|great|huge|so true)[.!?]?$",re.I)
DANGLE=re.compile(r"\btalking about which is\b",re.I)  # "Today, we aren't talking about which is wild."
sents=re.split(r'(?<=[.!?])\s+',text); kept=[]; dropped=0
for s in sents:
    core=re.sub(r"[^a-z' ]",'',s.lower()).strip()
    if core in INTERJ or (len(core.split())<=2 and core.split() and core.split()[0] in INTERJ) or REACT.match(s.strip()) or REACT2.match(s.strip()) or DANGLE.search(s):
        dropped+=1; continue
    kept.append(s.strip())
text=' '.join(kept)
text=re.sub(r'(?<=[.!?]\s)(Yeah|Exactly|Right|Absolutely|Totally|Wow|Okay|Well|So|Now),?\s+','',text)
text=re.sub(r',\s*(yeah|exactly|right|you know),',',',text,flags=re.I)
text=re.sub(r',\s*(yeah|exactly|right)\s*([.!?])',r'\2',text,flags=re.I)
text=re.sub(r'^(Yeah|Exactly|Right|Absolutely|Totally|Wow|Okay|Well),?\s+','',text)
FILL=[r'\byou know\b',r'\bI mean\b',r'\bbasically\b',r'\bhonestly\b',r'\bliterally\b',
      r'\bkind of\b',r'\bsort of\b',r'\bactually\b',r'\bum+\b',r'\buh+\b',r',\s*like,']
removed=0
for pat in FILL:
    text,n=re.subn(pat,'',text,flags=re.I); removed+=n
text=re.sub(r'([,.!?;:])(?:\s*[,.;:])+',r'\1',text)
text=re.sub(r'\s+([,.!?;:])',r'\1',text); text=re.sub(r'\s+',' ',text).strip()
text=re.sub(r'\b(\w+)( \1\b)+',r'\1',text,flags=re.I)
# capitalize sentence starts (lowercase fragments)
text=re.sub(r'(^|[.!?]\s+)([a-z])',lambda m:m.group(1)+m.group(2).upper(),text)
# --- spoken CTA: mid (if no subscribe in first 60%) + end (subscribe+comment+next/product) ---
MID_CTA="Quick note before we keep going. If this is helping you, subscribe to Rabbit Hole Radio, and drop a comment telling me what you want covered next."
END_CTA="That is the full picture. If you got value from this, subscribe to Rabbit Hole Radio, leave a comment with your biggest takeaway, and check the description for the next video and the product links. I will see you in the next one."
low=text.lower(); cta_mid=False; cta_end=False
if 'subscribe' not in low[:int(len(low)*0.6)]:
    sents=re.split(r'(?<=[.!?])\s+',text); half=len(sents)//2
    sents.insert(half,MID_CTA); text=' '.join(sents); cta_mid=True
if not all(k in text.lower() for k in ('subscribe','comment','next video')):
    text=text.rstrip()+(' ' if text else '')+END_CTA; cta_end=True
cta_spoken=all(k in text.lower() for k in ('subscribe','comment','next video'))
words=text.split(); filler_left=sum(len(re.findall(p,text,flags=re.I)) for p in FILL)
sents=re.split(r'(?<=[.!?])\s+',text); chunks=[]; cur=[]
for s in sents:
    if cur and len(' '.join(cur).split())+len(s.split())>220:
        chunks.append(' '.join(cur)); cur=[]
    cur.append(s)
if cur: chunks.append(' '.join(cur))
out={'voice':'Sulafat','words':len(words),'filler_per_100w':round(filler_left/max(1,len(words))*100,3),
 'script_sha256':hashlib.sha256(text.encode()).hexdigest(),'dropped_interjections':dropped,
 'filler_removed':removed,'cta_spoken':cta_spoken,'cta_mid_added':cta_mid,'cta_end_added':cta_end,
 'humanizer':'Cicely Berry seat: single-narrator, interjections/reaction banter dropped, garbles fixed, spoken CTA',
 'chunks':[{'text':c,'section_break_after':(i%6==5)} for i,c in enumerate(chunks)]}
json.dump(out,open('script.json','w'),indent=1)
print('SCRIPT',json.dumps({k:v for k,v in out.items() if k!='chunks'}),'chunks',len(chunks))
