#!/usr/bin/env python3
# === 4K UPLOAD GATE (owner 2026-12-13 22:46 EST) — wired the right way: exact 3840x2160/2160x3840 ffprobe-verified, non-4K direct-converts or HOLD, never bypass. Do not remove. ===
import os as _os4k, sys as _sys4k
_sys4k.path.insert(0, _os4k.path.expanduser('~/workspace/pipeline-core'))
# === UPLOAD EVIDENCE GATE INJECTED 2026-12-30 (Brendan Gregg seat) ===
# Fail-closed before token/upload: per-item evidence required (3 sha-bound
# judge files >90 majority, fresh dedupe 0 hits, playlist id+name confirmed;
# pipeline-core/upload_evidence_gate.py). Supply via --upload-evidence=<path>,
# UPLOAD_EVIDENCE_FILE env, config items[].upload_evidence, or sibling
# upload-evidence*.json. No bypass flag. Do not remove.
def _ue_install():
    import os as _o, sys as _s
    _cands = [_o.environ.get("PIPELINE_CORE_DIR"),
              _o.path.expanduser("~/workspace/pipeline-core")]
    _d = _o.path.dirname(_o.path.abspath(__file__))
    while True:
        _cands.append(_o.path.join(_d, "pipeline-core")); _cands.append(_d)
        _p = _o.path.dirname(_d)
        if _p == _d: break
        _d = _p
    for _c in _cands:
        if _c and _o.path.isfile(_o.path.join(_c, "upload_evidence_injector.py")):
            if _c not in _s.path: _s.path.insert(0, _c)
            break
    try:
        import upload_evidence_injector as _uei
        _uei.install(__file__, __name__)
        return
    except SystemExit:
        raise
    except Exception as _e:
        print(f"UPLOAD_EVIDENCE SEND_BACK: gate unavailable ({_e}); "
              "uploads blocked fail-closed", flush=True)
    # Fallback (gate missing, e.g. runner without pipeline-core): block
    # every upload initiation; import/render/no-op stay safe.
    def _block(*_a, **_k):
        print("UPLOAD_EVIDENCE SEND_BACK: upload_evidence_gate not found; "
              "upload refused fail-closed (no bypass)", flush=True)
        raise SystemExit(2)
    _base = _o.path.basename(__file__).lower()
    _noop = any(_a in ("--help", "-h", "--dry-run", "--dry_run", "--check",
                       "--validate", "--list", "--status", "--version")
                for _a in _s.argv[1:])
    if __name__ == "__main__" and not _noop and "upload" in _base and not any(
            _d in _base for _d in ("render", "finish", "bundle", "runner",
                                   "fleetpost", "publish_run")):
        _block()  # pure-upload script can never pass without the gate
    def _is_up(_m, _u):
        _u = str(_u or "")
        return "thumbnails" not in _u and str(_m).upper() in ("POST", "PUT") and \
            ("googleapis.com/upload/youtube" in _u and "/videos" in _u
             or "youtube/v3/videos" in _u and "uploadType" in _u)
    def _patch_on_import(_name, _patch):
        _mod = _s.modules.get(_name)
        if _mod is not None:
            _patch(_mod); return
        import importlib.abc as _ia, importlib.machinery as _im
        class _Hook(_ia.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname != _name: return None
                _s.meta_path.remove(self)
                _spec = _im.PathFinder.find_spec(fullname, path)
                if _spec and _spec.loader:
                    _orig = _spec.loader.exec_module
                    def exec_module(mod, _o=_orig, _p=_patch):
                        _o(mod); _p(mod)
                    _spec.loader.exec_module = exec_module
                return _spec
        _s.meta_path.insert(0, _Hook())
    def _patch_requests(_rq):
        _orig = _rq.sessions.Session.request
        if getattr(_orig, "_ue_guarded", False): return
        def request(self, method, url, **kw):
            if _is_up(method, url): _block()
            return _orig(self, method, url, **kw)
        request._ue_guarded = True
        _rq.sessions.Session.request = request
    def _patch_urllib(_ur):
        _orig = _ur.urlopen
        if getattr(_orig, "_ue_guarded", False): return
        def urlopen(url, data=None, *a, **kw):
            _full = getattr(url, "full_url", url)
            _m = getattr(url, "get_method", lambda: "POST" if data else "GET")()
            if _is_up(_m, _full): _block()
            return _orig(url, data, *a, **kw)
        urlopen._ue_guarded = True
        _ur.urlopen = urlopen
    def _patch_media(_mod):
        _cls = getattr(_mod, "MediaFileUpload", None)
        if _cls is None or getattr(_cls, "_ue_guarded", False): return
        _cls.__init__ = lambda self, *a, **k: _block()
        _cls._ue_guarded = True
    for _n, _p in (("requests", _patch_requests),
                   ("urllib.request", _patch_urllib),
                   ("googleapiclient.http", _patch_media)):
        try: _patch_on_import(_n, _p)
        except Exception: pass
_ue_install()
# === END UPLOAD EVIDENCE GATE INJECTED ===
try:
    import upload_4k_guard as _g4k; _g4k.install()
except Exception:
    if _os4k.path.isdir(_os4k.path.expanduser('~/workspace/pipeline-core')): raise
"""Private + publishAt+12h checker upload, then Studio finish route.
Refuses unless: packet gates PASS, judge-verdict PASS bound to file
sha256, dedupe ledger has no video_id for episode/title/topic.
Records ledger entry after upload. Preflight: names only, no values."""
import hashlib,json,os,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import gates
# Secrets present in lentjay-AI-tech/fleet-render-probe (names only,
# verified 2026-12-30): YT_TOKEN_AIAUTO_JSON (authorized-user JSON).
# Legacy YT_CLIENT_ID/SECRET/REFRESH_TOKEN are NOT present there.
REQUIRED=["YT_TOKEN_AIAUTO_JSON"]
def yt_credentials():
 raw=os.environ.get("YT_TOKEN_AIAUTO_JSON","")
 if raw:
  d=json.loads(raw)
  if isinstance(d,dict) and d.get("refresh_token"):
   return d.get("token"),d["refresh_token"],d.get("client_id"),d.get("client_secret")
 if os.environ.get("YT_REFRESH_TOKEN"):
  return None,os.environ["YT_REFRESH_TOKEN"],os.environ.get("YT_CLIENT_ID"),os.environ.get("YT_CLIENT_SECRET")
 return None,None,None,None
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def studio_packet(packet,video_id,publish_at):
 return {"route":"studio","team":"named Studio team","episode_id":packet["episode_id"],
  "video_id":video_id,"privacy":"private","publish_at":publish_at,
  "steps":["apply thumbnail JPG <2MB","playlist: "+str(packet["studio_finish"]["playlist"]),
   "own chapters, automatic OFF","tags","AI tag YES","end screens: "+str(packet["studio_finish"]["end_screens"])],
  "thumbnail":packet["thumbnail"],"chapters":packet["studio_finish"]["chapters"],
  "tags":packet["tags"],"facebook_promo_after_public":True}
def main():
 packet=json.loads(Path(sys.argv[1]).read_text()); video=sys.argv[2]
 ledger_path=Path(sys.argv[3]) if len(sys.argv)>3 else Path("registry/dedupe-ledger.json")
 ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else {"entries":[]}
 publish_at=(datetime.now(timezone.utc)+timedelta(hours=12)).isoformat().replace("+00:00","Z")
 missing=[] if yt_credentials()[1] else REQUIRED
 if "--preflight" in sys.argv:
  print(json.dumps({"mode":"preflight","upload":"skipped","privacy":"private","publish_after_hours":12,
   "missing_secrets":missing,"studio_finish":studio_packet(packet,None,publish_at)})); return
 v,res=gates.verdict(packet,ledger,phase="final")
 if v!="PASS": sys.exit("SEND_BACK packet final gates: "+",".join(x["gate"] for x in res if not x["pass"]))
 out=Path(video).parent; jv=json.loads((out/"judge-verdict.json").read_text())
 if jv.get("verdict")!="PASS" or jv.get("final_sha256")!=sha(video):
  sys.exit("SEND_BACK judge_not_pass_or_stale_hash")
 if missing: sys.exit(f"SEND_BACK missing secrets (names only): {missing}")
 from google.oauth2.credentials import Credentials
 from googleapiclient.discovery import build
 from googleapiclient.http import MediaFileUpload
 _tok,_ref,_cid,_sec=yt_credentials()
 creds=Credentials(_tok,refresh_token=_ref,client_id=_cid,
  client_secret=_sec,token_uri="https://oauth2.googleapis.com/token")
 yt=build("youtube","v3",credentials=creds)
 body={"snippet":{"title":packet["title"],"description":packet["description"],"tags":packet["tags"],"categoryId":"28"},
  "status":{"privacyStatus":"private","publishAt":publish_at,"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
 resp=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(video,resumable=True)).execute()
 entry={"episode_id":packet["episode_id"],"title":packet["title"],"topic":packet["topic"],
  "video_id":resp["id"],"final_sha256":sha(video),
  "clip_hashes":[x["sha256"] for x in packet["fit_pieces"]],"publish_at":publish_at}
 ledger["entries"].append(entry); ledger_path.write_text(json.dumps(ledger,indent=1))
 sp=studio_packet(packet,resp["id"],publish_at)
 (out/"studio-finish.json").write_text(json.dumps(sp,indent=1))
 print(json.dumps({"video_id":resp["id"],"privacy":"private","publish_at":publish_at,
  "watch":f"https://youtu.be/{resp['id']}","studio_finish":"studio-finish.json","ledger_recorded":True}))
if __name__=="__main__": main()
