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
import argparse, hashlib, json, os, re, subprocess, sys, pathlib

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
    derived_outputs=set()
    if len(p["cmd"])>=4 and any(pathlib.PurePosixPath(str(c)).name=="assemble_narration.py" for c in p["cmd"]):
        derived_outputs.add(str(p["cmd"][-1]))
    for m in PATH_RE.finditer(text):
        raw=m.group(0).rstrip(";,)")
        if raw in derived_outputs: continue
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
    assert p.get("intent_id") and p.get("cmd") and p.get("cwd"), "SEND_BACK malformed packet: intent_id/cmd/cwd required"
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
    # TTS 429 root fix (2026-12-20): all lanes shared 1 GEMINI_API_KEY -> quota 429
    # (Chronos ep06 x3, aiauto). Pool in GEMINI_KEYS_ENV (NAME=value lines); pick one
    # key per intent+attempt so lanes spread across pool and a rerun gets a fresh key.
    # Bundles implementing in-run rotation read GEMINI_KEYS_ENV themselves (aiauto).
    _pool=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
    _pool+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
    _pool=[k for k in dict.fromkeys(_pool) if k]
    if _pool and p.get('tts') is not False:
        sys.path.insert(0,str(pathlib.Path(__file__).parent/"scripts"))
        try:
            from tts_key_probe import choose
            _key,_model,_res=choose(f"{p['intent_id']}:{os.environ.get('GITHUB_RUN_ATTEMPT','1')}")
        except Exception as _e:
            _key,_model,_res=None,None,[str(_e)[:80]]
        if _key:
            os.environ["GEMINI_API_KEY"]=_key
            if _model: os.environ["TTS_WORKING_MODEL"]=_model
            print(f"TTS key pool probe: working key selected from {len(_pool)} model={_model} (value not logged)")
        else:
            print(f"SEND_BACK TTS key pool exhausted, all keys 402/403/429: {_res}. Wait quota reset or add keys; do not burn 30min retrying."); return 3
    env={**os.environ,"HOME":str(home),"HF_HOME":str(rootp/".cache/huggingface"),"HF_HUB_OFFLINE":"0","TRANSFORMERS_OFFLINE":"0","PACKET_ROOT":str(rootp),"PYTHONPATH":str(pathlib.Path(__file__).parent/"scripts"/"tts_rotate_shim")}
    r=subprocess.run(pl["cmd_rewritten"],cwd=pl["cwd_rewritten"],env=env)
    result.update(status="DONE" if r.returncode==0 else "FAILED",exit_code=r.returncode)
    pathlib.Path("packet-result.json").write_text(json.dumps(result,indent=1))
    return r.returncode
if __name__=="__main__": sys.exit(main())
