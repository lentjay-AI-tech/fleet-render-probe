#!/usr/bin/env python3
"""Queue auto-rerun instead of red render when TTS pool exhausted (2026-12-20).
Sleeps RERUN_DELAY_S (default 600, quota/backoff window), dedupe-checks
queued/in_progress runs of same workflow, dispatches same inputs with
rerun_count+1 (cap 18 ~3h), exits 0 either way with explicit verdict.
Env: GH_TOKEN, GITHUB_REPOSITORY, WORKFLOW_FILE, INPUTS_JSON, RERUN_COUNT."""
import json,os,sys,time,urllib.request
def api(path,method="GET",data=None):
 req=urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
  data=json.dumps(data).encode() if data else None,method=method,
  headers={"Authorization":f"Bearer {os.environ['GH_TOKEN']}","Accept":"application/vnd.github+json","Content-Type":"application/json"})
 with urllib.request.urlopen(req,timeout=60) as r:
  return r.status,(json.load(r) if r.headers.get_content_type()=="application/json" and r.status!=204 else {})
if __name__=="__main__":
 count=int(os.environ.get("RERUN_COUNT","0")); wf=os.environ["WORKFLOW_FILE"]
 if count>=18:
  print(f"RERUN_CAP count={count} pool still dead after 18 queued reruns; SEND_BACK to watchdog, no red render"); sys.exit(0)
 delay=int(os.environ.get("RERUN_DELAY_S","600"))
 print(f"POOL_EXHAUSTED queue auto-rerun {count+1}/18 in {delay}s (quota window), this run exits GREEN",flush=True)
 time.sleep(delay)
 _,runs=api(f"/actions/workflows/{wf}/runs?per_page=20")
 match=os.environ.get("DEDUPE_MATCH","")
 active=[r for r in runs.get("workflow_runs",[]) if r["status"] in ("queued","in_progress") and str(r["id"])!=os.environ.get("GITHUB_RUN_ID","") and (not match or match in (r.get("display_title") or r.get("name") or ""))]
 if active:
  print(f"DEDUPE {len(active)} queued/in_progress {wf} already (e.g. {active[0]['id']}); no duplicate dispatch"); sys.exit(0)
 inputs=json.loads(os.environ.get("INPUTS_JSON","{}")); inputs["rerun_count"]=str(count+1)
 status,_=api(f"/actions/workflows/{wf}/dispatches","POST",{"ref":os.environ.get("GITHUB_REF_NAME","main"),"inputs":inputs})
 print(f"QUEUED_RERUN dispatch HTTP{status} {wf} rerun_count={count+1}")
