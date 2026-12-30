#!/usr/bin/env python3
"""Packet gates, fail-closed SEND_BACK. Gene Dodaro seat 2026-12-29.
Thumbnail>90 before script; dedupe ledger; FIT exact pieces fit>90
credited hash-deduped; captions word-for-word 1-line bottom 60;
VoiceForge-only least-used $0 rotate 429/403/402, no generic voice;
no SFX between words; 3 standalone Shorts sentence boundaries;
gate90 >90 every part (90=SEND_BACK); exact 4K; -14 LUFS TP<=-1;
private+12h checker; Studio finish packet.

Gate90 phase cure 2026-12-30 (E97 circularity): voice/visuals/
captions/audio/edit/overall cannot be judged before a render exists,
so requiring them >90 pre-render made render unreachable (19/20, only
gate90 zeros). Two phases, scores never faked:
- phase="pre_render": gate90 passes as PENDING iff every pre-render
  part (thumbnail/title/script/metadata/shorts) is >90 and every
  post-render part is still 0/None (unjudged) or >90. A post-render
  part scored 1..90 is a real judged fail and SEND_BACKs. Verdict
  PRE_RENDER_PASS = other 19 gates pass, render may proceed.
- phase="final": all 11 parts >90, no pending. Only final PASS may
  upload. scripts/judge.py fills gate90 from the fresh 3 judges
  (min per part, hash-bound) after render; until then zeros stay.
"""
import json,re,sys
from pathlib import Path
PARTS=["thumbnail","title","script","voice","visuals","captions","audio","edit","metadata","shorts","overall"]
PRE_RENDER_PARTS=["thumbnail","title","script","metadata","shorts"]
POST_RENDER_PARTS=["voice","visuals","captions","audio","edit","overall"]
GENERIC={"","generic","default","edge","flite","tts-default"}
def words(s): return re.findall(r"[A-Za-z0-9']+",(s or "").lower())
def norm(s): return " ".join(words(s))
def check(p,ledger,phase="pre_render"):
 if phase not in ("pre_render","final"): raise ValueError(f"unknown phase {phase!r}")
 r=[]
 def gate(n,ok,d="",pending=False): r.append({"gate":n,"pass":bool(ok),"pending":bool(pending),"detail":str(d)})
 th=p.get("thumbnail",{})
 gate("thumbnail_gt90",(th.get("score") or 0)>90,f"score={th.get('score')}")
 gate("thumbnail_before_script",bool(th.get("approved_at")) and bool(p.get("script_started_at")) and th["approved_at"]<p["script_started_at"],f"thumb={th.get('approved_at')} script={p.get('script_started_at')}")
 gate("thumbnail_studio_jpg_lt2mb",str(th.get("file","")).lower().endswith((".jpg",".jpeg")) and 0<(th.get("bytes") or 0)<2000000,f"file={th.get('file')} bytes={th.get('bytes')}")
 e=ledger.get("entries",[])
 gate("dedupe_ledger_no_repeat",norm(p.get("title")) not in {norm(x.get("title")) for x in e} and norm(p.get("topic")) not in {norm(x.get("topic")) for x in e} and p.get("episode_id") not in {x.get("episode_id") for x in e if x.get("video_id")},f"episode={p.get('episode_id')} ledger={len(e)}")
 gate("script_present",len(words(p.get("script")))>=100,f"words={len(words(p.get('script')))}")
 gate("captions_word_for_word",words(p.get("script"))==words(p.get("captions_text")),f"script={len(words(p.get('script')))} captions={len(words(p.get('captions_text')))}")
 cap=p.get("captions",{})
 gate("captions_1line_bottom_60",cap.get("font_size")==60 and cap.get("alignment")=="bottom" and cap.get("lines")==1,cap)
 gate("tts_voiceforge_only",p.get("tts_engine")=="voiceforge",p.get("tts_engine"))
 gate("voice_named_not_generic",bool(p.get("voice_id")) and norm(p.get("voice_id")).replace(" ","-") not in GENERIC,p.get("voice_id"))
 vf=p.get("voiceforge",{})
 gate("voiceforge_rotate_least_used_0usd",vf.get("pool")=="least-used" and vf.get("rotate_on")==[429,403,402] and vf.get("cost_usd")==0,vf)
 gate("no_sfx_between_words",p.get("sfx_between_words")==[],p.get("sfx_between_words"))
 pieces=p.get("fit_pieces",[]); hashes=[x.get("sha256") for x in pieces]
 ledger_clips={h for x in e for h in x.get("clip_hashes",[])}
 def pok(x): return bool(x.get("cue")) and bool(x.get("source")) and isinstance(x.get("start_s"),(int,float)) and isinstance(x.get("end_s"),(int,float)) and x["end_s"]>x["start_s"] and (x.get("fit_score") or 0)>90 and bool(x.get("credit")) and bool(re.fullmatch(r"[0-9a-f]{64}",x.get("sha256") or ""))
 gate("fit_pieces_exact_gt90_credited",len(pieces)>=1 and all(pok(x) for x in pieces),f"pieces={len(pieces)} bad={[x.get('cue') for x in pieces if not pok(x)]}")
 gate("fit_no_reused_clip_hash",len(hashes)==len(set(hashes)) and not(set(hashes)&ledger_clips),f"hashes={len(hashes)} unique={len(set(hashes))}")
 shorts=p.get("shorts",[])
 def sok(s):
  t=(s.get("script") or "").strip()
  return len(words(t))>=40 and t[:1].isupper() and t.endswith((".","!","?")) and s.get("standalone") is True and bool(s.get("pieces"))
 gate("exactly_3_standalone_shorts_sentence_boundaries",len(shorts)==3 and all(sok(s) for s in shorts),f"shorts={len(shorts)} words={[len(words(s.get('script'))) for s in shorts]}")
 sc=p.get("gate90",{})
 if phase=="final":
  gate("gate90_every_part_gt90",all((sc.get(k) or 0)>90 for k in PARTS),
       "phase=final "+",".join(f"{k}={sc.get(k)}" for k in PARTS))
 else:
  pre_ok=all((sc.get(k) or 0)>90 for k in PRE_RENDER_PARTS)
  judged_fail=[k for k in POST_RENDER_PARTS if sc.get(k) and sc[k]<=90]
  pending_parts=[k for k in POST_RENDER_PARTS if not sc.get(k)]
  gate("gate90_every_part_gt90",pre_ok and not judged_fail,
       "phase=pre_render "+",".join(f"{k}={sc.get(k)}" for k in PARTS)
       +f" pending_post_render={pending_parts} judged_fail={judged_fail}",
       pending=bool(pending_parts) and pre_ok and not judged_fail)
 rd=p.get("render",{})
 gate("exact_4k",rd.get("width")==3840 and rd.get("height")==2160,rd)
 gate("loudness_-14lufs_tp_le_-1",rd.get("target_lufs")==-14 and (rd.get("target_tp") or 0)<=-1,f"lufs={rd.get('target_lufs')} tp={rd.get('target_tp')}")
 up=p.get("upload",{})
 gate("upload_private_plus12h_checker",up.get("privacy")=="private" and up.get("publish_after_hours")==12,up)
 st=p.get("studio_finish",{})
 gate("studio_finish_packet",st.get("route")=="studio" and bool(st.get("playlist")) and st.get("ai_tag") is True and bool(st.get("end_screens")) and bool(st.get("chapters")) and bool(p.get("tags")),st)
 gate("cta_present",bool((p.get("cta") or "").strip()))
 return r
def verdict(p,ledger,phase="pre_render"):
 """PRE_RENDER_PASS (render may proceed, gate90 post-render pending),
 PASS (final, all >90, upload may proceed), or SEND_BACK."""
 r=check(p,ledger,phase)
 if not all(x["pass"] for x in r): return "SEND_BACK",r
 if any(x["pending"] for x in r): return "PRE_RENDER_PASS",r
 return "PASS",r
def summary(p,ledger,phase="pre_render"):
 v,r=verdict(p,ledger,phase)
 return {"episode_id":p.get("episode_id"),"phase":phase,"verdict":v,
  "passed":sum(x["pass"] and not x["pending"] for x in r),"total":len(r),
  "pending":[x["gate"] for x in r if x["pending"]],
  "failed":[x["gate"] for x in r if not x["pass"]]}
def main():
 args=[a for a in sys.argv[1:] if not a.startswith("--phase")]
 phase=next((a.split("=",1)[1] for a in sys.argv[1:] if a.startswith("--phase=")),"pre_render")
 p=json.loads(Path(args[0]).read_text())
 led=json.loads(Path(args[1]).read_text()) if len(args)>1 else {"entries":[]}
 v,r=verdict(p,led,phase)
 for x in r: print(("PENDING " if x["pending"] else "PASS " if x["pass"] else "FAIL SEND_BACK ")+x["gate"]+" "+x["detail"])
 print(json.dumps(summary(p,led,phase)))
 sys.exit(0 if v in ("PASS","PRE_RENDER_PASS") else 1)
if __name__=="__main__": main()
