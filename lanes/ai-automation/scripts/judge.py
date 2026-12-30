#!/usr/bin/env python3
"""Fresh 3-judge gate bound to final file sha256. Rebuild = new hash =
old scores invalid. PASS only: 3 distinct judges, judged_at after
render manifest mtime, every judge >90 every part (90=SEND_BACK).

Cure 2026-12-30: judge fills gate90. With --packet <packet.json> the
packet gate90 is written ONLY from real judge scores (min across the
3 judges per part, hash-bound, fresh); a SEND_BACK judge run records
the real failing mins too, so final gates stay SEND_BACK honestly.
No scores are invented here: without a judges file nothing is filled
and gate90 post-render zeros remain pending."""
import hashlib,json,sys
from pathlib import Path
PARTS=["thumbnail","title","script","voice","visuals","captions","audio","edit","metadata","shorts","overall"]
def evaluate(manifest,judges):
 fails=[]
 final_sha=manifest.get("final_sha256")
 if judges.get("final_sha256")!=final_sha: fails.append("stale_hash_rebuild_invalidates_qc")
 if not judges.get("judged_at") or judges["judged_at"]<manifest.get("rendered_at",""):
  fails.append("judge_not_fresh_after_render")
 js=judges.get("judges",[])
 if len(js)!=3 or len({j.get("name") for j in js})!=3: fails.append("need_3_distinct_judges")
 for j in js:
  for part in PARTS:
   if (j.get("scores",{}).get(part) or 0)<=90:
    fails.append(f"{j.get('name')}:{part}={j.get('scores',{}).get(part)}")
 return ("PASS" if not fails else "SEND_BACK"),fails
def fill_gate90(packet,manifest,judges):
 """Return packet copy with gate90 = min judge score per part.
 Refuses (ValueError) on stale hash / not-fresh / not 3 distinct
 judges, so a fill can never launder an invalid judging."""
 v,fails=evaluate(manifest,judges)
 blocking=[f for f in fails if f in ("stale_hash_rebuild_invalidates_qc",
  "judge_not_fresh_after_render","need_3_distinct_judges")]
 if blocking: raise ValueError("SEND_BACK judge fill refused: "+",".join(blocking))
 js=judges["judges"]
 filled={part:min(j["scores"][part] for j in js) for part in PARTS}
 out=dict(packet); out["gate90"]=filled
 out["gate90_judge"]={"final_sha256":manifest["final_sha256"],
  "judged_at":judges["judged_at"],"judges":[j["name"] for j in js],
  "fill":"min_per_part","verdict":v}
 return out
def main():
 args=[a for a in sys.argv[1:] if not a.startswith("--packet")]
 packet_path=next((a.split("=",1)[1] for a in sys.argv[1:] if a.startswith("--packet=")),None)
 out=Path(args[0]); manifest=json.loads((out/"manifest.json").read_text())
 import datetime
 manifest.setdefault("rendered_at",datetime.datetime.fromtimestamp((out/"manifest.json").stat().st_mtime,datetime.timezone.utc).isoformat())
 judges=json.loads(Path(args[1]).read_text())
 v,fails=evaluate(manifest,judges)
 rec={"episode_id":manifest["episode_id"],"final_sha256":manifest["final_sha256"],"verdict":v,"fails":fails,"judges":[j.get("name") for j in judges.get("judges",[])]}
 if packet_path:
  packet=json.loads(Path(packet_path).read_text())
  try:
   filled=fill_gate90(packet,manifest,judges)
   Path(packet_path).write_text(json.dumps(filled,indent=1))
   rec["gate90_filled"]=filled["gate90"]
  except ValueError as e:
   rec["gate90_filled"]=None; rec["fill_refused"]=str(e)
 (out/"judge-verdict.json").write_text(json.dumps(rec,indent=1)); print(json.dumps(rec))
 sys.exit(0 if v=="PASS" else 1)
if __name__=="__main__": main()
