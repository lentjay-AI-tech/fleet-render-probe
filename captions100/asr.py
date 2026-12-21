import json,os,re,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import word_match_gate as g
from faster_whisper import WhisperModel
PROMPTS={"REL-E01":"Hokkaido Betsukai Nemuro Sanriku Shikotan Kuril Matthew USGS JMA UTC kilometres seismograph epicentre municipalities advisory prophecy Scripture Exodus",
"REL-S3-03":"Elijah Jezebel Carmel Horeb Baal Elisha Gethsemane APA chatbot Scripture prophecy"}
model=WhisperModel("medium.en",device="cpu",compute_type="int8",cpu_threads=4)
os.makedirs("captions100/out",exist_ok=True)
import sys as _s
_items=[(k,v) for k,v in PROMPTS.items() if len(_s.argv)<2 or k==_s.argv[1]]
for ep,prompt in _items:
 segments,info=model.transcribe(f"captions100/{ep}.mp3",beam_size=5,word_timestamps=True,initial_prompt=prompt,language="en",vad_filter=False,temperature=0)
 words=[]
 for seg in segments:
  for w in seg.words or []:
   words.append({"word":w.word.strip(),"start_s":round(w.start,3),"end_s":round(w.end,3),"prob":round(w.probability,3)})
 json.dump(words,open(f"captions100/out/{ep}-asr-medium.json","w"))
 srt=open(f"captions100/{ep}.srt").read().strip().split("\n\n"); cues=[" ".join(b.splitlines()[2:]) for b in srt]
 raw=[]; cue_of=[]
 for ci,text in enumerate(cues):
  for tok in g._raw_tokens(text): raw.append(tok); cue_of.append(ci)
 cap=[(t,cue_of[a]) for t,a,b in g._normalize_spans(raw)]
 asr=g._normalize_timed(g._timed_words(words))
 a=[t for t,_ in asr]; c=[t for t,_ in cap]; n,m=len(a),len(c)
 prev=list(range(m+1)); back=[]
 for i in range(1,n+1):
  cur=[i]+[0]*m; brow=bytearray(m+1)
  for j in range(1,m+1):
   sub=prev[j-1]+(a[i-1]!=c[j-1]); dele=prev[j]+1; ins=cur[j-1]+1
   if sub<=dele and sub<=ins: cur[j]=sub; brow[j]=0
   elif dele<=ins: cur[j]=dele; brow[j]=1
   else: cur[j]=ins; brow[j]=2
  back.append(brow); prev=cur
 edits=prev[m]; ops=[]; cue_start={}; i,j=n,m
 while i>0 and j>0:
  b=back[i-1][j]
  if b==0:
   if a[i-1]!=c[j-1]: ops.append(("SUB",a[i-1],c[j-1],asr[i-1][1]," ".join(c[max(0,j-6):j+5])))
   st=asr[i-1][1]
   if st is not None: cue_start[cap[j-1][1]]=min(cue_start.get(cap[j-1][1],1e9),st); i-=1; j-=1
  elif b==1: ops.append(("ASR-ONLY",a[i-1],"",asr[i-1][1]," ".join(c[max(0,j-5):j+5]))); i-=1
  else: ops.append(("CAP-ONLY","",c[j-1],None," ".join(c[max(0,j-6):j+5]))); j-=1
 ops.reverse(); starts=[]; last=0.0
 for ci in range(len(cues)):
  if ci in cue_start: last=cue_start[ci]
  starts.append(last)
 def ts(x): return f"{int(x//3600):02d}:{int(x%3600//60):02d}:{x%60:06.3f}".replace(".",",")
 out=[]
 for ci,text in enumerate(cues):
  st=starts[ci]; en=starts[ci+1] if ci+1<len(cues) else st+2.5
  if en<=st: en=st+0.4
  out.append(f"{ci+1}\n{ts(st)} --> {ts(en)}\n{text}\n")
 open(f"captions100/out/{ep}-retimed.srt","w").write("\n".join(out))
 reasons=g.caption_reasons({"asr_words":words,"caption_cues":[{"text":cues[ci],"start_s":starts[ci]} for ci in range(len(cues))]})
 res={"ep":ep,"model":"medium.en","asr_tokens":n,"cap_tokens":m,"edits":edits,"match_pct":round(100*(1-edits/max(n,1)),2),"cues":len(cues),"cue_starts_aligned":len(cue_start),"gate_reasons":reasons,"residuals":[{"type":o[0],"asr":o[1],"caption":o[2],"t_s":o[3],"context":o[4]} for o in ops]}
 json.dump(res,open(f"captions100/out/{ep}-gate.json","w"),indent=1)
 print(ep,json.dumps(res)[:2000],flush=True)
