#!/usr/bin/env python3
"""Dispatch episodes only on pre-render gates, else SEND_BACK hold
(no render, no upload). Cure 2026-12-30: PRE_RENDER_PASS (other 19
gates pass, gate90 post-render parts pending zeros) renders; final
gate90 is filled by the fresh 3 judges after render, never faked.
--check-only prints verdicts; --episode E97 limits to one episode
(workflow render route); default all E93/E96/E97/E121.
Exit 0 iff every dispatched episode is PASS/PRE_RENDER_PASS and, in
render mode, every render returned 0."""
import json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import gates
EPISODES=["E93","E96","E97","E121"]
def main():
 base=Path(__file__).parent.parent
 ledger=json.loads((base/"registry/dedupe-ledger.json").read_text())
 check_only="--check-only" in sys.argv
 episodes=[a.split("=",1)[1].upper() for a in sys.argv[1:] if a.startswith("--episode=")]
 if "--episode" in sys.argv:
  episodes=[sys.argv[sys.argv.index("--episode")+1].upper()]
 episodes=episodes or EPISODES
 results=[]; ok=True
 for ep in episodes:
  pf=base/f"packets/{ep.lower()}.json"
  if not pf.exists():
   results.append({"episode_id":ep,"verdict":"SEND_BACK","failed":["packet_missing"]}); ok=False; continue
  p=json.loads(pf.read_text())
  rec=gates.summary(p,ledger,phase="pre_render")
  if rec["verdict"] in ("PASS","PRE_RENDER_PASS") and not check_only:
   r=subprocess.run([sys.executable,str(base/"scripts/render.py"),str(pf),str(base/f"out/{ep}")])
   rec["render_rc"]=r.returncode
   rec["next"]=("fresh 3-judge >90 every part on final hash fills gate90 "
                "(judge.py --packet), then final gates PASS, upload private+12h + Studio finish")
   if r.returncode!=0: ok=False
  elif rec["verdict"]=="SEND_BACK":
   rec["next"]="SEND_BACK hold: fix failed gates, re-dispatch; no render/upload"; ok=False
  else:
   rec["next"]="pre-render PASS: render may proceed; gate90 post-render pending judge"
  results.append(rec); print(json.dumps(rec))
 print(json.dumps({"episodes":results,
  "pre_render_pass":sum(r["verdict"] in ("PASS","PRE_RENDER_PASS") for r in results),
  "total":len(results)}))
 sys.exit(0 if ok else 1)
if __name__=="__main__": main()
