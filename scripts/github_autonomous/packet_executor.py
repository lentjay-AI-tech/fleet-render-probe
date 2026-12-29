#!/usr/bin/env python3
"""Packet executor (Linus Torvalds seat, 2026-12-17).
Executes ONE dispatch packet (intent_id/cmd/cwd) on a GitHub runner.
Root cause fixed: autonomous-all-pipelines only accepts all-21|slug, so
11/11 packets in .github-dispatch-queue were 0/11 dispatchable.
Fail-closed: any referenced asset/script missing after fetch => SEND_BACK
(exit 3) listing exact missing paths. Never fakes output.
Path rewrite: /home/hatch/workspace/ -> $PACKET_ROOT (default ./packet-workspace),
/home/hatch/workspace/.fwenv/bin/python -> sys.executable.
Secrets: names only, read from env (GEMINI_API_KEY PIXABAY_API_KEY PEXELS_API_KEY
COVERR_API_KEY GOOGLE_DRIVE_ACCESS_TOKEN PACKET_ASSET_BUNDLE_URL). No values logged.
"""
import argparse, hashlib, json, os, re, subprocess, sys, pathlib, zipfile

LOCAL_PREFIX="/home/hatch/workspace/"
# Chain order law: Day95 pillar3 render -> whisper -> gates. Lower runs first.
CHAIN_ORDER={"pillar3-render-pillar3":10,"pillar3-whisperqc-pillar3":20,"pillar3-gates-pillar3":30}
def chain_key(p): return (CHAIN_ORDER.get(p.get("label",""),50), p.get("created",0), p["intent_id"])
def pipeline_of(cwd):
    parts=pathlib.PurePosixPath(cwd).parts
    if "stoic-siblings" in parts: return parts[parts.index("stoic-siblings")+1]
    return pathlib.PurePosixPath(cwd).name  # e.g. stoic-day95-build, new-channel
def disambiguation(p):  # sibling-narrqc-main x2 differ only by cwd/pipeline
    return {"intent_id":p["intent_id"],"label":p["label"],"pipeline":pipeline_of(p["cwd"]),"cwd":p["cwd"],
            "key":f'{p["label"]}@{pipeline_of(p["cwd"])}#{p["intent_id"]}'}
OUTPUT_BASENAMES={"narration-qc.json","whisper-diff.json"}
def rewrite(s, root):
    s=s.replace(LOCAL_PREFIX+".fwenv/bin/python", sys.executable)
    s=s.replace(LOCAL_PREFIX+"youtube-tokens/venv/bin/python", sys.executable)
    if s=="/home/hatch": return str(pathlib.Path(root).parent)
    return s.replace(LOCAL_PREFIX, root.rstrip("/")+"/")
PATH_RE=re.compile(r"(?:/home/hatch/workspace/[^\s'\"]+|(?:work|shorts|clips|assets)/[^\s'\"]+)")

def derived_outputs(p):
    """Files the cmd CREATES by argv contract (assemble_narration.py
    plan audio_dir OUT). Same narrow rule as referenced_paths."""
    if len(p.get("cmd") or [])>=4 and any(pathlib.PurePosixPath(str(c)).name=="assemble_narration.py" for c in p["cmd"]):
        return [str(p["cmd"][-1])]
    return []
def declared_outputs(p):
    return [str(o) for o in (p.get("outputs") or [])
            if not str(o).endswith(".enc")]
def collect_outputs(p, cwd_rewritten):
    """Output-return (2026-12-28 Varda): DONE on runner != landed
    locally. Zip declared+derived outputs into
    <cwd>/outputs/result.zip.enc (existing convention: plain zip,
    auth-gated artifact, public-bound content; workflow uploads
    packet-workspace/**/outputs/*.enc). Arcnames are cwd-relative so
    consumer places them back under packet cwd. Cmds that already
    wrote result.zip.enc themselves (SRW renders) are left untouched.
    Returns (returned_list, missing_list)."""
    cwd=pathlib.Path(cwd_rewritten); targets=[]
    for rel in declared_outputs(p)+derived_outputs(p):
        if rel not in targets: targets.append(rel)
    enc=cwd/"outputs"/"result.zip.enc"
    if not targets:
        if enc.is_file() and enc.stat().st_size>0:
            return [{"path":"outputs/result.zip.enc","size":enc.stat().st_size,"self_written":True}],[]
        return [],[]
    missing=[]; found=[]
    for rel in targets:
        f=pathlib.Path(rel) if pathlib.PurePosixPath(rel).is_absolute() else cwd/rel
        if not f.is_file() or f.stat().st_size==0: missing.append(rel)
        else: found.append((rel,f))
    if missing: return [],missing
    enc.parent.mkdir(parents=True,exist_ok=True)
    manifest=[]
    with zipfile.ZipFile(enc,"w",zipfile.ZIP_DEFLATED) as z:
        for rel,f in found:
            arc=rel if not pathlib.PurePosixPath(rel).is_absolute() else f.name
            z.write(f,arc)
            manifest.append({"path":arc,"size":f.stat().st_size,
                             "sha256":hashlib.sha256(f.read_bytes()).hexdigest()})
        z.writestr("outputs-manifest.json",json.dumps(
            {"intent_id":p["intent_id"],"outputs":manifest},indent=1))
    return manifest,[]
def referenced_paths(p, root):
    """All file/dir paths the cmd touches, rewritten to runner paths. Redirect targets excluded (outputs)."""
    text=" ".join(p["cmd"]); out=set()
    # assemble_narration.py argv contract: plan_file audio_dir OUT
    # (plan_file, audio_dir, out = sys.argv[1], sys.argv[2], sys.argv[3]) --
    # final token is the file the cmd CREATES. Its packets carry no
    # outputs[] declaration, so the check SEND_BACKed its own output
    # (stoic-focus ep02 run 52238529063; tsf day99/100/103 same shape).
    # Narrow exemption: only this script, only its final token; every
    # other referenced path (plan, audio dir, script) stays required.
    derived=set(derived_outputs(p))
    for m in PATH_RE.finditer(text):
        raw=m.group(0).rstrip(";,)")
        if raw in derived: continue
        before=text[:m.start()].rstrip()
        if before.endswith(">") or before.endswith("--out") or before.endswith("--workdir"): continue
        if pathlib.PurePosixPath(raw).name in OUTPUT_BASENAMES: continue
        if raw in p.get("outputs",[]) or pathlib.PurePosixPath(raw).name in [pathlib.PurePosixPath(o).name for o in p.get("outputs",[])]: continue
        if raw.startswith("/"): out.add(rewrite(raw,root))
        else: out.add(str(pathlib.Path(rewrite(p["cwd"],root))/raw))
    return sorted(out)
def plan(p, root):
    cmd=[rewrite(c,root) for c in p["cmd"]]
    return {**disambiguation(p),"lane":p.get("lane"),"chain_order":CHAIN_ORDER.get(p.get("label",""),50),
            "cmd_rewritten":cmd,"cwd_rewritten":rewrite(p["cwd"],root),
            "referenced_paths":referenced_paths(p,root)}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--packet"); ap.add_argument("--packet-json")
    ap.add_argument("--root",default=os.environ.get("PACKET_ROOT","packet-workspace"))
    ap.add_argument("--dry-run",action="store_true"); ap.add_argument("--plan-dir",help="plan/sort all packets in dir")
    a=ap.parse_args(); root=str(pathlib.Path(a.root).resolve()) if not a.dry_run else a.root
    if a.plan_dir:
        pk=[json.load(open(f)) for f in sorted(pathlib.Path(a.plan_dir).glob("*.json"))]
        pk.sort(key=chain_key)
        print(json.dumps({"count":f"{len(pk)}/{len(pk)}","order":[plan(p,root)["key"] for p in pk],
                          "plans":[plan(p,root) for p in pk]},indent=1)); return 0
    p=json.loads(a.packet_json) if a.packet_json else json.load(open(a.packet))
    # Prevention gate (2026-12-29 secrets-proof runs 52474195379/52474437076):
    # label is required by disambiguation()/plan(); validate ALL fields up
    # front and SEND_BACK naming exact missing fields, never KeyError crash.
    _missing=[k for k in ("intent_id","label","cwd") if not isinstance(p.get(k),str) or not p[k].strip()]
    if not isinstance(p.get("cmd"),list) or not p["cmd"]: _missing.append("cmd(non-empty argv list)")
    if _missing:
        print("SEND_BACK malformed packet: missing/invalid "+", ".join(_missing)+" (required: intent_id,label,cmd,cwd)")
        pathlib.Path("packet-result.json").write_text(json.dumps({"status":"SEND_BACK","missing_fields":_missing},indent=1))
        return 3
    pl=plan(p,root); print(json.dumps(pl,indent=1))
    if a.dry_run: print(f"DRY-RUN OK {pl['key']}"); return 0
    # Fetch step already ran in workflow (artifact/Drive/bundle -> $PACKET_ROOT).
    # Verify fail-closed: every referenced path must exist; outputs excluded above.
    missing=[x for x in pl["referenced_paths"] if not pathlib.Path(x).exists()]
    # cmd[0] interpreter/script itself also required
    if pl["cmd_rewritten"] and "/" in pl["cmd_rewritten"][0] and not pathlib.Path(pl["cmd_rewritten"][0]).exists():
        missing.append(pl["cmd_rewritten"][0])
    result={"intent_id":p["intent_id"],"key":pl["key"]}
    if missing:
        result.update(status="SEND_BACK",missing_assets=sorted(set(missing)),
          fix="Upload asset bundle preserving workspace-relative paths (artifact packet-assets-<intent_id> or PACKET_ASSET_BUNDLE_URL / Drive GOOGLE_DRIVE_ACCESS_TOKEN), then re-dispatch same intent_id.")
        pathlib.Path("packet-result.json").write_text(json.dumps(result,indent=1))
        print("SEND_BACK missing assets:\n"+"\n".join(sorted(set(missing)))); return 3
    pathlib.Path(pl["cwd_rewritten"]).mkdir(parents=True,exist_ok=True)
    # CFB/home-path fix: ~/workspace/... in bundled scripts resolves via HOME shim;
    # venv python symlinked to runner python; local whisper model path -> "base" (HF download);
    # absolute /home/hatch/workspace/ in small text assets (bedplan.json etc) -> bundle root.
    rootp=pathlib.Path(root); home=rootp/".home"; home.mkdir(exist_ok=True)
    link=home/"workspace"
    if not link.exists(): link.symlink_to(rootp, target_is_directory=True)
    for rel in ["youtube-tokens/venv/bin/python",".fwenv/bin/python"]:
        vp=rootp/rel; vp.parent.mkdir(parents=True,exist_ok=True)
        if not vp.exists(): vp.symlink_to(sys.executable)
    for f in rootp.rglob("*"):
        if f.is_file() and f.suffix in {".py",".sh",".json",".ass",".txt"} and f.stat().st_size<2_000_000:
            try: t=f.read_text(errors="strict")
            except Exception: continue
            nt=t.replace("/home/hatch/workspace/models/faster-whisper-base","base")
            nt=nt.replace("/home/hatch/workspace/youtube-tokens/venv/lib",str(rootp))
            nt=nt.replace(LOCAL_PREFIX, str(rootp)+"/")
            nt=re.sub(r"HF_HUB_OFFLINE([^0-9]{1,4})1", r"HF_HUB_OFFLINE\g<1>0", nt)
            nt=nt.replace('"HF_HUB_OFFLINE","1"','"HF_HUB_OFFLINE","0"').replace("'HF_HUB_OFFLINE','1'","'HF_HUB_OFFLINE','0'")
            if nt!=t: f.write_text(nt)
    env={**os.environ,"HOME":str(home),"HF_HOME":str(rootp/".cache/huggingface"),"HF_HUB_OFFLINE":"0","TRANSFORMERS_OFFLINE":"0","PACKET_ROOT":str(rootp)}
    r=subprocess.run(pl["cmd_rewritten"],cwd=pl["cwd_rewritten"],env=env)
    result.update(status="DONE" if r.returncode==0 else "FAILED",exit_code=r.returncode)
    if r.returncode==0:
        returned,missing_out=collect_outputs(p,pl["cwd_rewritten"])
        result["outputs_returned"]=returned
        if missing_out:  # fail-closed: rc0 without its output is not DONE
            result.update(status="SEND_BACK_OUTPUT_MISSING",
                          missing_outputs=missing_out)
            pathlib.Path("packet-result.json").write_text(json.dumps(result,indent=1))
            print("SEND_BACK declared/derived outputs missing after rc0:",missing_out)
            return 4
    pathlib.Path("packet-result.json").write_text(json.dumps(result,indent=1))
    return r.returncode
if __name__=="__main__": sys.exit(main())
