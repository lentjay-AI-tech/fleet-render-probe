#!/usr/bin/env python3
"""ASR word-for-word gate: transcribe 29 voice wavs, diff vs chunks.json."""
import glob, json, re, sys
from faster_whisper import WhisperModel
def norm(s):
    s=s.lower().replace("-"," ")
    s=re.sub(r"[^a-z0-9 ]"," ",s)
    return s.split()
chunks=json.load(open("religious/rel-e01/chunks.json"))
model=WhisperModel("base",device="cpu",compute_type="int8")
rows=[]; tot_exp=tot_match=0
for i,text in enumerate(chunks,1):
    segs,_=model.transcribe(f"voice/scene{i:02d}.wav",language="en",beam_size=5)
    heard=" ".join(s.text for s in segs)
    exp,got=norm(text),norm(heard)
    # LCS word match
    dp=[[0]*(len(got)+1) for _ in range(len(exp)+1)]
    for a in range(len(exp)):
        for b in range(len(got)):
            dp[a+1][b+1]=dp[a][b]+1 if exp[a]==got[b] else max(dp[a][b+1],dp[a+1][b])
    match=dp[-1][-1]; tot_exp+=len(exp); tot_match+=match
    rows.append({"scene":i,"expected":len(exp),"heard":len(got),"match":match,
                 "pct":round(100*match/len(exp),1),"transcript":heard.strip()})
    print(f"scene{i:02d} match {match}/{len(exp)} {rows[-1]['pct']}%",flush=True)
pct=round(100*tot_match/tot_exp,2)
print(f"ASR TOTAL {tot_match}/{tot_exp} {pct}%")
json.dump({"total_match":tot_match,"total_expected":tot_exp,"pct":pct,"scenes":rows},
          open("asr-report.json","w"),indent=1)
