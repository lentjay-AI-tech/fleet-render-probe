#!/usr/bin/env python3
"""Real render (not probe). VoiceForge ONLY: pool_status least-used $0,
rotate inside synth on 429/403/402, fail-closed, meta generic_voice
must be False. FIT pieces trimmed exact start/stop, inserted in cue
order at exact 3840x2160. Captions generated word-for-word from script,
1 line bottom FontSize=60. Audio narration only (no SFX track at all),
two-pass loudnorm measured -14 LUFS +-0.5 and TP<=-1 or SEND_BACK.
3 Shorts standalone: own VoiceForge TTS + own pieces, 1080x1920.
Writes manifest.json with final sha256 for fresh 3-judge binding.
Cure 2026-12-30: coverage preflight BEFORE any TTS (pieces seconds vs
script words at a fast 200 wpm ceiling; no loop/reuse/stretch, so an
impossible packet SEND_BACKs without burning the VoiceForge pool);
pre-trimmed FIT files resolved by basename under fit/<EP>/ (packet
file paths are author-machine absolute), sha256 verified, trimmed
only when the file is longer than the cue window; VoiceForge meta
must be the Gemini-3.8-inside engine, edge/flite fallback rejected
even when labeled."""
import datetime,hashlib,json,os,re,subprocess,sys,urllib.request
from pathlib import Path
def run(c): subprocess.run(c,check=True)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def probe(p):
 o=subprocess.check_output(["ffprobe","-v","quiet","-select_streams","v:0","-show_entries","stream=width,height","-of","csv=p=0",str(p)],text=True).strip()
 w,h=o.split(","); return int(w),int(h)
def duration(p):
 return float(subprocess.check_output(["ffprobe","-v","quiet","-show_entries","format=duration","-of","csv=p=0",str(p)],text=True))
def measure_full(p):
 r=subprocess.run(["ffmpeg","-i",str(p),"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
 m=re.findall(r"\{[^{}]*\"input_i\"[^}]*\}",r.stderr,re.S); return json.loads(m[-1])
def measure(p):
 d=measure_full(p); return float(d["input_i"]),float(d["input_tp"])
def loudnorm_af(narr):
 d=measure_full(narr)
 return (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={d['input_i']}:measured_TP={d['input_tp']}"
         f":measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")
def tts(text,voice,out):
 vf=os.environ.get("VOICEFORGE_DIR","")
 if not vf or not (Path(vf)/"voiceforge.py").exists():
  sys.exit("SEND_BACK voiceforge_missing: checkout org voiceforge, VOICEFORGE_DIR unset")
 sys.path.insert(0,vf); import voiceforge
 if hasattr(voiceforge,"pool_status"):
  st=voiceforge.pool_status()
  print(json.dumps({"voiceforge_pool":{"eligible_now":st["eligible_now"],"provisioned":st["provisioned_keys"],"policy":st["policy"],"cost_usd":0}}))
  if st["eligible_now"]<1: sys.exit(f"SEND_BACK voiceforge_pool_empty eligible=0 next_reset_ts={st['next_reset_ts']} no generic fallback")
 else:  # in-repo VoiceForge copy without pool_status: count only
  n=len(voiceforge._gemini_keys())
  print(json.dumps({"voiceforge_pool":{"eligible_now":n,"cost_usd":0,"source":"in-repo copy"}}))
  if n<1: sys.exit("SEND_BACK voiceforge_pool_empty eligible=0 no generic fallback")
 res=voiceforge.synth(text,voice,engine="voiceforge")
 path,meta=res if isinstance(res,tuple) else (res,{})
 if meta.get("generic_voice") or meta.get("edge_tts_used") or meta.get("flite_used") or meta.get("fallback_labeled"):
  sys.exit(f"SEND_BACK generic_voice_meta engine={meta.get('engine')}")
 if "voiceforge-gemini-3.8-inside" not in str(meta.get("engine","")):
  sys.exit(f"SEND_BACK non_voiceforge_engine {meta.get('engine')}")
 run(["ffmpeg","-nostats","-loglevel","error","-y","-i",str(path),"-ar","48000","-ac","2",str(out)])
 return meta
PACKET_DIR=Path(".")
def fetch(piece,work):
 src=piece["source"]
 if src.startswith(("http://","https://")):
  dst=work/(piece["sha256"][:16]+(Path(src.split("?")[0]).suffix or ".mp4"))
  if not dst.exists(): urllib.request.urlretrieve(src,dst)
 else:
  # source is a provenance id (mixkit:/commons:/nasa:/archive.org:);
  # the verified pre-trimmed file travels with the lane. Packet file
  # paths are author-machine absolute, so resolve by basename.
  name=Path(piece.get("file") or src).name
  lane=PACKET_DIR.parent
  cands=[Path(piece["file"])] if piece.get("file") else []
  if os.environ.get("FIT_DIR"): cands.append(Path(os.environ["FIT_DIR"])/name)
  cands += [lane/"fit"/name, PACKET_DIR/name, Path(src)]
  cands += sorted(lane.glob(f"fit/*/{name}"))
  dst=next((c for c in cands if c.exists()),None)
  if dst is None: sys.exit(f"SEND_BACK fit_source_missing cue={piece['cue']} file={name} source={src}")
 if sha(dst)!=piece["sha256"]: sys.exit(f"SEND_BACK fit_hash_mismatch cue={piece['cue']}")
 return dst
def piece_clip(piece,work,w,h,label):
 src=fetch(piece,work); out=work/f"piece-{label}.mp4"
 window=float(piece["end_s"])-float(piece["start_s"]); fdur=duration(src)
 # Pre-trimmed verified file (duration ~= cue window): use it whole;
 # re-applying source start_s would cut it to nothing. Longer source
 # file: trim the exact start/stop window.
 ss,to=(0,fdur) if abs(fdur-window)<=0.6 else (piece["start_s"],piece["end_s"])
 run(["ffmpeg","-nostats","-loglevel","error","-y","-ss",str(ss),"-to",str(to),"-i",str(src),
  "-vf",f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p",
  "-an","-c:v","libx264","-preset","veryfast",str(out)])
 return out
def concat(clips,work,name):
 lst=work/(name+".txt"); lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
 out=work/(name+".mp4")
 run(["ffmpeg","-nostats","-loglevel","error","-y","-f","concat","-safe","0","-i",str(lst),"-c","copy",str(out)])
 return out
def captions_srt(script,dur,path):
 toks=script.split(); chunks=[]; cur=""
 for t in toks:
  if len(cur)+1+len(t)>42 and cur: chunks.append(cur); cur=t
  else: cur=(cur+" "+t).strip()
 if cur: chunks.append(cur)
 total=sum(len(c.split()) for c in chunks); t0=0.0; lines=[]
 def ts(x): return f"{int(x//3600):02d}:{int(x%3600//60):02d}:{x%60:06.3f}".replace(".",",")
 for i,c in enumerate(chunks,1):
  d=dur*len(c.split())/total; lines.append(f"{i}\n{ts(t0)} --> {ts(min(dur,t0+d))}\n{c}\n"); t0+=d
 path.write_text("\n".join(lines)); return len(chunks)
def assemble(video,narr,srt,final,w,h):
 # pass1 measure narration, pass2 linear loudnorm to -14 / TP-1.5 target
 af=loudnorm_af(narr)
 vf=f"subtitles={srt}:force_style='FontSize=60,Alignment=2,MarginV=40,BorderStyle=1,Outline=2'" if srt else "null"
 run(["ffmpeg","-nostats","-loglevel","error","-y","-i",str(video),"-i",str(narr),
  "-vf",vf,"-af",af,"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",
  "-c:a","aac","-b:a","192k","-shortest",str(final)])
 lufs,ftp=measure(final)
 if abs(lufs+14)>0.5 or ftp>-1.0:
  sys.exit(f"SEND_BACK loudness lufs={lufs} tp={ftp} need -14+-0.5 TP<=-1")
 return lufs,ftp
def coverage_preflight(p,out):
 """Fail before TTS if FIT seconds cannot cover narration even at a
 fast 200 wpm (no loop/reuse/stretch). Verifies every piece file +
 sha256 first, so the verdict names the real blocker."""
 work=out/"work"
 def secs(pieces): return round(sum(float(x["end_s"])-float(x["start_s"]) for x in pieces),2)
 for x in p["fit_pieces"]: fetch(x,work)
 for s in p["shorts"]:
  for x in s["pieces"]: fetch(x,work)
 main_words=len(p["script"].split()); main_secs=secs(p["fit_pieces"])
 rec={"episode_id":p["episode_id"],"preflight":"coverage",
  "main":{"words":main_words,"fit_pieces":len(p["fit_pieces"]),"fit_seconds":main_secs,
          "min_narration_seconds_at_200wpm":round(main_words/200*60,1)},
  "shorts":[{"words":len(s["script"].split()),"fit_seconds":secs(s["pieces"]),
             "min_narration_seconds_at_200wpm":round(len(s["script"].split())/200*60,1)}
            for s in p["shorts"]],
  "fit_files_sha256_verified":len(p["fit_pieces"])+sum(len(s["pieces"]) for s in p["shorts"])}
 bad=[]
 if main_secs+0.05<main_words/200*60: bad.append("main")
 bad += [f"short{i+1}" for i,s in enumerate(rec["shorts"])
         if s["fit_seconds"]+0.05<s["min_narration_seconds_at_200wpm"]]
 rec["verdict"]="SEND_BACK" if bad else "COVERAGE_OK"
 rec["blocked"]=bad
 (out/"preflight.json").write_text(json.dumps(rec,indent=1))
 print(json.dumps(rec))
 if bad:
  sys.exit("SEND_BACK fit_coverage_preflight blocked="+",".join(bad)
   +f" main_fit={main_secs}s main_words={main_words} no loop/reuse/stretch; "
   "source more exact FIT pieces or shorten script, then re-dispatch")
 return rec
def render(packet_path,outdir):
 global PACKET_DIR; PACKET_DIR=Path(packet_path).resolve().parent
 p=json.loads(Path(packet_path).read_text()); out=Path(outdir); work=out/"work"
 work.mkdir(parents=True,exist_ok=True)
 coverage_preflight(p,out)
 narr=work/"narration.wav"; meta=tts(p["script"],p["voice_id"],narr); dur=duration(narr)
 clips=[piece_clip(x,work,3840,2160,f"main{i}") for i,x in enumerate(p["fit_pieces"])]
 vid=concat(clips,work,"fit-main")
 if duration(vid)+0.05<dur:
  sys.exit(f"SEND_BACK fit_coverage pieces={duration(vid):.1f}s narration={dur:.1f}s no loop/reuse")
 srt=out/"captions.srt"; ncap=captions_srt(p["script"],dur,srt)
 final=out/f"{p['episode_id']}-4k.mp4"; lufs,tp=assemble(vid,narr,srt,final,3840,2160)
 w,h=probe(final)
 if (w,h)!=(3840,2160): sys.exit(f"SEND_BACK not_exact_4k {w}x{h}")
 shorts=[]
 for i,s in enumerate(p["shorts"],1):
  sn=work/f"short{i}.wav"; tts(s["script"],p["voice_id"],sn); sd=duration(sn)
  sclips=[piece_clip(x,work,1080,1920,f"s{i}-{j}") for j,x in enumerate(s["pieces"])]
  sv=concat(sclips,work,f"fit-short{i}")
  if duration(sv)+0.05<sd: sys.exit(f"SEND_BACK short{i}_fit_coverage")
  ssrt=work/f"short{i}.srt"; captions_srt(s["script"],sd,ssrt)
  sf=out/f"{p['episode_id']}-short{i}.mp4"
  # Shorts captions middle-top 110 inside safe margins
  run(["ffmpeg","-nostats","-loglevel","error","-y","-i",str(sv),"-i",str(sn),
   "-vf",f"subtitles={ssrt}:force_style='FontSize=110,Alignment=8,MarginV=220,BorderStyle=1,Outline=2'",
   "-af",loudnorm_af(sn),"-c:v","libx264","-preset","veryfast",
   "-pix_fmt","yuv420p","-c:a","aac","-shortest",str(sf)])
  sl,stp=measure(sf)
  if abs(sl+14)>0.5 or stp>-1.0: sys.exit(f"SEND_BACK short{i}_loudness {sl} {stp}")
  shorts.append({"file":sf.name,"sha256":sha(sf),"lufs":sl,"tp":stp,"duration_s":round(sd,2)})
 manifest={"episode_id":p["episode_id"],"final":final.name,"final_sha256":sha(final),
  "rendered_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
  "width":w,"height":h,"lufs":lufs,"tp":tp,"duration_s":round(dur,2),
  "captions":{"file":"captions.srt","cues":ncap,"font_size":60,"alignment":"bottom","lines":1,"word_for_word":True},
  "voiceforge":{"engine":meta.get("engine"),"voice_id":p["voice_id"],"generic_voice":False,"cost_usd":0,"pool":"least-used"},
  "fit_pieces":[{"cue":x["cue"],"sha256":x["sha256"],"start_s":x["start_s"],"end_s":x["end_s"],"credit":x["credit"]} for x in p["fit_pieces"]],
  "sfx_between_words":[],"shorts":shorts}
 (out/"manifest.json").write_text(json.dumps(manifest,indent=1))
 print(json.dumps(manifest)); return final
if __name__=="__main__":
 render(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else "out")
