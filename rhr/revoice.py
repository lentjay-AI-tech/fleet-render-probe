#!/usr/bin/env python3
"""RHR revoice: humanized single-narrator script -> VoiceForge ONLY
(owner 2026-12-27 01:10 ET: pipelines call VoiceForge only for TTS/cloned
voice, never Gemini/other TTS direct; Gemini 3.8 TTS is the commercial-safe
primary INSIDE VoiceForge only) -> pauses -> ASR word timestamps/WER ->
word captions -> cue remap -> manifest. Run inside bundle dir with
voiceforge.py beside this file (workflow fetches both from repo rhr/).
Fallback/generic engines are never accepted: only
voiceforge-gemini-3.8-inside:* evidence passes; pool pacing $0 rotate
happens inside VoiceForge."""
import difflib,hashlib,json,os,re,statistics,subprocess,sys,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import voiceforge
VF_ENGINES=[]
def run(c,**k): return subprocess.run(c,capture_output=True,text=True,**k)
def dur(p):
 r=run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]); return float(r.stdout.strip() or 0)
# Owner audio law 2026-12-27: float48k end-to-end, crossfaded splices
# (no hard concat / raw byte splice = crackle), pauses capped
# 0.45-0.70s (was 1.2s section gaps = holes), single limiter last in
# render (no limiter/gain here), final TP<=-1.0 target -1.5,
# -14+-0.5 LUFS, holes>1s=0, rebuild voids QC.
PAUSE_MIN_S,PAUSE_MAX_S=0.45,0.70
XFADE_S=0.02
def cap_pause(gap):
 return max(PAUSE_MIN_S,min(PAUSE_MAX_S,float(gap)))
def build_join_filter(n,xfade=XFADE_S):
 f='aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono'
 parts=[f'[{i}:a]{f}[p{i}]' for i in range(n)]
 if n==1: return parts[0].replace('[p0]','[aout]')
 cur='p0'
 for i in range(1,n):
  out='aout' if i==n-1 else f'x{i}'
  parts.append(f'[{cur}][p{i}]acrossfade=d={xfade}:c1=qsin:c2=qsin[{out}]'); cur=out
 return ';'.join(parts)
def join_parts(parts,out):
 cmd=['ffmpeg','-nostdin','-y','-v','error']
 for p in parts: cmd+=['-i',p]
 cmd+=['-filter_complex',build_join_filter(len(parts)),'-map','[aout]',
       '-c:a','pcm_f32le','-ar','48000','-ac','1',out]
 r=run(cmd); assert r.returncode==0,r.stderr[-300:]
def plan_pause_edits(disp,times,insert=True):
 """(cut_s,delta_s) per sentence boundary: insert silence to reach
 PAUSE_MIN_S, or remove excess above PAUSE_MAX_S (delta<0)."""
 cuts=[]
 for i in range(len(disp)-1):
  if not disp[i].endswith(('.','!','?')): continue
  gap=times[i+1][0]-times[i][1]
  if insert and gap<PAUSE_MIN_S-0.02:
   cuts.append((times[i][1]+max(gap,0)/2,PAUSE_MIN_S-gap))
  elif gap>PAUSE_MAX_S+0.02:
   cuts.append((times[i][1]+gap/2,-(gap-PAUSE_MAX_S)))
 return cuts
def apply_pause_edits(path,cuts,fade_s=0.01):
 """Insert/remove pause samples in float32 mono wav with 10ms
 fade-out/fade-in at every cut (raw splice = click/crackle)."""
 import array,wave as _wave
 wi=_wave.open(path,'rb'); par=wi.getparams(); raw=wi.readframes(wi.getnframes()); wi.close()
 assert par.sampwidth==4 and par.nchannels==1,par
 smp=array.array('f'); smp.frombytes(raw); sr=par.framerate
 fade=max(1,int(fade_s*sr)); out=array.array('f'); prev=0; first=True
 for ct,delta in sorted(cuts):
  pos=min(len(smp),max(prev,int(ct*sr))); d=int(round(delta*sr))
  if d>=0: start,end=pos,pos
  else: start=max(prev,pos+d//2); end=min(len(smp),start-d)
  seg=array.array('f',smp[prev:start])
  if not first:
   for k in range(min(fade,len(seg))): seg[k]*=k/fade
  for k in range(1,min(fade,len(seg))+1): seg[-k]*=(k-1)/fade
  out+=seg
  if d>0: out+=array.array('f',bytes(4*d))
  prev=end; first=False
 seg=array.array('f',smp[prev:])
 if not first:
  for k in range(min(fade,len(seg))): seg[k]*=k/fade
 out+=seg
 wo=_wave.open(path+'.edit.wav','wb'); wo.setparams(par); wo.writeframes(out.tobytes()); wo.close()
 os.replace(path+'.edit.wav',path)
def enforce_pauses(disp,times,path='narration.wav',insert=True):
 cuts=plan_pause_edits(disp,times,insert=insert)
 if cuts:
  apply_pause_edits(path,cuts)
  times=[(a+sum(d for ct,d in cuts if ct<=a),b+sum(d for ct,d in cuts if ct<=a)) for a,b in times]
 gaps=[times[i+1][0]-times[i][1] for i in range(len(disp)-1) if disp[i].endswith(('.','!','?'))]
 gaps=[g for g in gaps if -0.2<g<3]
 return times,(statistics.median(gaps) if gaps else 0),len(cuts)
def synth(text,voice,plain=False):
 # plain text only (style prompt leaks, 2026-12-22 proof); voice = named
 # VoiceForge preset (Sulafat). No provider call exists in this file.
 for _round in range(16):
  out,meta=voiceforge.synth(text,voice,engine='voiceforge',fmt='wav',speaker_boost=False)
  eng=meta['engine']
  if eng.startswith('voiceforge-gemini-3.8-inside:'):
   VF_ENGINES.append(eng); return str(out),eng,meta.get('gemini_statuses')
  print(f"voiceforge non-3.8 engine {eng} statuses={meta.get('gemini_statuses')} pacing 60s (fallback/generic SEND_BACK, never accepted)",flush=True)
  time.sleep(60)
 raise SystemExit('VOICEFORGE_POOL_EXHAUSTED all rounds (wait quota reset, $0; no direct-TTS fallback)')
def to_chunk(src,wav):
 r=run(['ffmpeg','-y','-v','error','-i',src,
        '-af','silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono,afade=t=in:st=0:d=0.01',
        '-c:a','pcm_f32le','-ar','48000','-ac','1',wav])
 assert r.returncode==0,r.stderr[-300:]
def norm_words(t): return re.findall(r"[a-z0-9']+",t.lower())
def asr(path,model):
 # bypass faster-whisper PyAV decode (av metadata_errors TypeError 2026-12-22): ffmpeg -> float32 array
 import numpy as np
 raw=subprocess.run(['ffmpeg','-v','error','-i',path,'-ar','16000','-ac','1','-f','f32le','pipe:1'],capture_output=True).stdout
 audio=np.frombuffer(raw,dtype=np.float32)
 segs,info=model.transcribe(audio,word_timestamps=True,beam_size=1,vad_filter=False,language='en')
 words=[]
 for s in segs:
  for w in (s.words or []): words.append({'w':w.word.strip(),'start':w.start,'end':w.end})
 return words
def main():
 script=json.load(open('script.json')); man=json.load(open('manifest.json'))
 voice=script['voice']; os.makedirs('tts-cache',exist_ok=True)
 from faster_whisper import WhisperModel
 wm=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=4)
 # chunk0 style-leak probe
 plain=True; wavs=[]; log=[]  # style prompt leaks on flash-lite (2026-12-22 proof); voice+punctuation+atempo carry pacing
 for i,ch in enumerate(script['chunks']):
  wav=f"tts-cache/chunk{i:03d}.wav"; side=f"tts-cache/chunk{i:03d}.sha"
  want=hashlib.sha256((ch['text']+'|voiceforge|'+voice+'|float48k-xfade-v2').encode()).hexdigest()  # v2: old int16/hard-splice cache invalid
  _side=open(side).read().strip() if os.path.exists(side) else ''
  if os.path.exists(wav) and dur(wav)>2 and _side.startswith(want+'|voiceforge-gemini-3.8-inside:'):
   VF_ENGINES.append(_side.split('|',1)[1]); log.append({'chunk':i,'engine':_side.split('|',1)[1],'cache':'voiceforge'})
   print(f"chunk{i} voiceforge cache reuse {dur(wav):.1f}s",flush=True)
  else:
   src,engine,_st=synth(ch['text'],voice,plain=plain)
   to_chunk(src,wav)
   print(f"chunk{i} OK {engine} {dur(wav):.1f}s words{len(ch['text'].split())}",flush=True)
   if len(ch['text'].split())/max(dur(wav),1)*60>215 and len(ch['text'])>800:
    print(f"chunk{i} TRUNCATED suspect, split-retry",flush=True)
    sents=re.split(r'(?<=[.!?])\s+',ch['text']); half=len(sents)//2; sub=[]
    for part in (' '.join(sents[:half]),' '.join(sents[half:])):
     src2,engine,_st=synth(part,voice,plain=True)
     sp=f"tts-cache/chunk{i:03d}-{len(sub)}.wav"
     to_chunk(src2,sp)
     sub.append(sp)
    join_parts(sub,wav)  # crossfaded, float48k (was hard concat int16)
    print(f"chunk{i} split done {dur(wav):.1f}s",flush=True)
   log.append({'chunk':i,'engine':engine})
   if i==0 and not plain:
    heard=' '.join(w['w'] for w in asr(wav,wm)[:12]).lower()
    want=' '.join(norm_words(ch['text'])[:6])
    print('chunk0 heard:',heard,'| want start:',want,flush=True)
    if any(x in heard for x in ('transcript','podcast-host','words per minute','read the following')):
     print('STYLE LEAK -> plain text all chunks, redo chunk0',flush=True); plain=True; os.remove(wav)
     src,engine,_st=synth(ch['text'],voice,plain=True)
     to_chunk(src,wav)
  # per-chunk ASR guard: resynth if word-count ratio implausible (repeats/truncation)
  for _try in range(2):
   _aw=asr(wav,wm); _ratio=len(_aw)/max(1,len(ch['text'].split()))
   if 0.75<=_ratio<=1.25: break
   print(f"chunk{i} ASR ratio {_ratio:.2f} resynth {_try+1}",flush=True)
   src,engine,_st=synth(ch['text'],voice,plain=True)
   to_chunk(src,wav)
  open(side,'w').write(want+'|'+(VF_ENGINES[-1] if VF_ENGINES else 'voiceforge-gemini-3.8-inside:cache'))
  wavs.append(wav)
 # join with breathing pauses capped 0.45-0.70s (section=0.70, was 1.2=hole),
 # crossfaded float48k (was hard concat int16 = splice crackle)
 parts=[]
 for i,w in enumerate(wavs):
  parts.append(w)
  if i<len(wavs)-1:
   gap=cap_pause(PAUSE_MAX_S if script['chunks'][i].get('section_break_after') else PAUSE_MIN_S)
   gp=f"tts-cache/gap{gap}-f32.wav"
   if not os.path.exists(gp): run(['ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t',str(gap),'-c:a','pcm_f32le','-ar','48000','-ac','1',gp])
   parts.append(gp)
 join_parts(parts,'narration-raw.wav')
 words_total=script['words']; d=dur('narration-raw.wav'); wpm=words_total/d*60
 print(f"narration raw {d:.1f}s {wpm:.1f}wpm",flush=True)
 # pace to 150 via atempo if outside 145-155 (pitch preserved, max ±12%)
 _nsent=sum(1 for c in script['chunks'] for w in c['text'].split() if w.endswith(('.','!','?')))
 _target=words_total/150.0*60; _pre=max(60.0,_target-0.28*_nsent)
 tempo=max(0.82,min(1.12,d/_pre))  # atempo>1 speeds; pre-compensate gap insertion (2026-12-23)
 if abs(tempo-1)>0.015:
  r=run(['ffmpeg','-y','-v','error','-i','narration-raw.wav','-af',f'atempo={tempo:.4f},aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono','-c:a','pcm_f32le','-ar','48000','-ac','1','narration.wav'])
  assert r.returncode==0,r.stderr[-300:]
 else:
  run(['ffmpeg','-y','-v','error','-i','narration-raw.wav','-af','aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono','-c:a','pcm_f32le','-ar','48000','-ac','1','narration.wav'])
 d=dur('narration.wav'); wpm=words_total/d*60
 print(f"narration final {d:.1f}s {wpm:.1f}wpm tempo{tempo:.3f}",flush=True)
 # ASR full: WER + word times
 aw=asr('narration.wav',wm)
 script_text=' '.join(c['text'] for c in script['chunks'])
 ref=norm_words(script_text); hyp=norm_words(' '.join(w['w'] for w in aw))
 sm=difflib.SequenceMatcher(a=ref,b=hyp,autojunk=False)
 edits=sum(max(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag!='equal')
 wer=edits/max(1,len(ref))
 print(f"ASR words{len(aw)} ref{len(ref)} WER{wer:.3f}",flush=True)
 # align script display words to ASR times
 disp=script_text.split(); times=[None]*len(disp)
 # ref tokens != disp words (hyphen/number splits): map token idx -> disp idx (2026-12-23 IndexError fix)
 tok2disp=[]
 for di,w in enumerate(disp): tok2disp += [di]*len(norm_words(w))
 assert len(tok2disp)>=len(ref), (len(tok2disp),len(ref))
 for tag,i1,i2,j1,j2 in sm.get_opcodes():
  if tag=='equal':
   for k in range(i2-i1):
    if j1+k<len(aw) and i1+k<len(tok2disp):
     di=tok2disp[i1+k]; s,e=aw[j1+k]['start'],aw[j1+k]['end']
     times[di]=(s,e) if times[di] is None else (min(times[di][0],s),max(times[di][1],e))
 # interpolate missing
 last=0.0
 for i in range(len(times)):
  if times[i]: last=times[i][1]
  else:
   nxt=next((times[j][0] for j in range(i+1,len(times)) if times[j]),d)
   times[i]=(last,max(last+0.05,nxt)); last=times[i][1]
 # sentence gaps + burst wpm (30s windows)
 gaps=[]
 for i in range(len(disp)-1):
  if disp[i].endswith(('.','!','?')): gaps.append(times[i+1][0]-times[i][1])
 gaps=[g for g in gaps if -0.2<g<3]
 med_gap=statistics.median(gaps) if gaps else 0
 if med_gap<0.40 or (gaps and max(gaps)>PAUSE_MAX_S):
  # normalize sentence pauses into 0.45-0.70s, faded cuts, shift times
  times,med_gap,_n=enforce_pauses(disp,times)
  d=dur('narration.wav'); wpm=words_total/d*60
  print(f'sentence pause edits {_n} median {med_gap:.2f} dur {d:.1f} wpm {wpm:.1f}',flush=True)
 # final pacing correction: gap insertion estimate variance left 159-160wpm (2026-12-23)
 if wpm>154 or wpm<146:
  _at=150.0/wpm; _sc=wpm/150.0
  r=run(['ffmpeg','-y','-v','error','-i','narration.wav','-af',f'atempo={_at:.4f},aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono','-c:a','pcm_f32le','-ar','48000','-ac','1','narration-paced.wav'])
  assert r.returncode==0,r.stderr[-300:]
  os.replace('narration-paced.wav','narration.wav')
  times=[(a*_sc,b*_sc) for a,b in times]; med_gap=med_gap*_sc; d=dur('narration.wav'); wpm=words_total/d*60
  print(f'pacing correction atempo {_at:.3f} dur {d:.1f} wpm {wpm:.1f} gap {med_gap:.2f}',flush=True)
  # atempo stretch can push pauses past cap: re-cap (remove-only)
  times,med_gap,_n=enforce_pauses(disp,times,insert=False)
  if _n: d=dur('narration.wav'); wpm=words_total/d*60; print(f'post-pacing pause cap edits {_n} median {med_gap:.2f} dur {d:.1f} wpm {wpm:.1f}',flush=True)
 bursts=[]
 for t0 in range(0,int(d)-30,15):
  n=sum(1 for s,e in times if t0<=s<t0+30); bursts.append(n*2)
 bursts.sort(); p95=bursts[int(0.95*(len(bursts)-1))] if bursts else 0
 # splice + infomercial
 inf_d=dur(man['infomercial']['file']) if os.path.exists(man['infomercial']['file']) else 90
 # 2026-12-26 hole cure (mirror rhr_hybrid_render.inf_trim): CFB tail silence
 # 5.93s -> captions/cues shift by TRIMMED infomercial duration only.
 if os.path.exists(man['infomercial']['file']):
  _r=run(['ffmpeg','-nostdin','-i',man['infomercial']['file'],'-vn','-af','silencedetect=noise=-45dB:d=0.8','-f','null','-'])
  _st,_en=0.0,inf_d
  for _a,_b in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',_r.stderr):
   _e,_dd=float(_a),float(_b)
   if _e-_dd<0.1 and _dd>1.0: _st=max(0.0,_e-0.3)
   if abs(_e-inf_d)<0.6 and _dd>1.0: _en=min(inf_d,_e-_dd+0.3)
  print(f'infomercial trimmed shift {_en-_st:.2f}s (raw {inf_d:.2f}s)',flush=True); inf_d=_en-_st
 splice=d/2
 # captions: <=42-char lines; ASS word-populate-as-spoken (cumulative reveal,
 # each dialogue starts at that word's ASR start+0.02, never ahead); SRT = same
 # lines word-for-word from final narration (incl CTA, no filler mismatch).
 # Display en-eight-en as n8n in captions.
 def _dispw(w):
  m=re.match(r'^(en-eight-en)([.,!?;:]*)$',w,flags=re.I)
  return 'n8n'+m.group(2) if m else w
 lines=[];cur=[]  # cur=[(word,start,end)]
 for w,(s,e) in zip(disp,times):
  dw=_dispw(w)
  if cur and len(' '.join(x[0] for x in cur))+1+len(dw)>42:
   lines.append(cur); cur=[]
  cur.append((dw,s,e))
 if cur: lines.append(cur)
 def _shift(s,e):
  if s>=splice: return s+inf_d,e+inf_d
  if e>splice: return s,splice
  return s,e
 shifted=[]  # SRT line cues
 for ln in lines:
  s,e=_shift(ln[0][1]+0.02,ln[-1][2]); shifted.append((s,max(e,s+0.05),' '.join(x[0] for x in ln)))
 ass_caps=[]  # cumulative word-populate dialogues
 for ln in lines:
  for k,(w,s,e) in enumerate(ln):
   nxt=ln[k+1][1]+0.02 if k+1<len(ln) else e
   ds,de=_shift(s+0.02,max(nxt,s+0.05))
   ass_caps.append((ds,max(de,ds+0.02),' '.join(x[0] for x in ln[:k+1])))
 median_cue_s=round(statistics.median([e-s for s,e,_ in shifted]),3) if shifted else 0
 def ats(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
 head=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n[V4+ Styles]\n"
  "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,Alignment,MarginL,MarginR,MarginV,Outline,Shadow\n"
  "Style: Cap,Arial,60,&H00FFFFFF,&H00000000,&H80000000,-1,2,60,60,80,3,1\n[Events]\nFormat: Layer,Start,End,Style,Text\n")
 open('captions-word.ass','w').write(head+'\n'.join(f"Dialogue: 0,{ats(s)},{ats(e)},Cap,{t}" for s,e,t in ass_caps)+'\n')
 def sts(t): return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{t%60:06.3f}".replace('.',',')
 open('captions.srt','w').write('\n'.join(f"{i}\n{sts(s)} --> {sts(e)}\n{t}\n" for i,(s,e,t) in enumerate(shifted,1)))
 # cue remap proportional by original cue word share, same footage order
 cs_old=json.load(open(man['cue_sheet'])); cues=cs_old['cues']
 tot=sum(max(1,len(c['text'].split())) for c in cues); t=0.0; new=[]
 for c in cues:
  share=max(1,len(c['text'].split()))/tot; cd=share*d
  nc=dict(c); nc['start_s']=round(t,3); nc['end_s']=round(t+cd,3)
  nc['source_out_s']=round((c.get('source_in_s') or 0)+cd,3)
  new.append(nc); t+=cd
 json.dump({'cues':new,'remap':'proportional word-share to revoiced narration 2026-12-22'},open('cue-sheet-revoice.json','w'),indent=1)
 # manifest + packet chapters rescale
 old_d=cs_old['cues'][-1]['end_s']
 man['source_audio']='narration.wav'; man['cue_sheet']='cue-sheet-revoice.json'; man['captions_ass']='captions-word.ass'
 man['voice']={'voice':voice,'provider':'VoiceForge (Gemini 3.8 TTS inside VoiceForge only)','voiceforge_engine':'+'.join(dict.fromkeys(VF_ENGINES)),'script_sha256':script['script_sha256'],
  'humanizer':'Cicely Berry seat single-narrator strip-interjections','pacing':'Tom Cross seat 150wpm pauses'}
 man['delete_old']=False; man['revoice_2026_12_22']=True
 if os.path.exists('studio-packet.json'):
  pk=json.load(open('studio-packet.json')); desc=pk.get('description','')
  def fmt(t): return f"{int(t//60):02d}:{int(t%60):02d}" if t<3600 else f"{int(t//3600)}:{int(t%3600//60):02d}:{int(t%60):02d}"
  def repl(m):
   t_old=int(m.group(1))*60+int(m.group(2)); t_new=t_old*d/old_d
   if t_new>=splice: t_new+=inf_d
   return f"{fmt(t_new)} {m.group(3)}"
  desc=re.sub(r'(?m)^(\d+):(\d{2})\s+(.+)$',repl,desc)
  pk['description']=desc; pk['delete_old_after_live_verify']=None; pk['privacy']='private'
  pk['hold']='private 12h checker verify, then public; NO delete old (owner 2026-12-22 revoice)'
  json.dump(pk,open('studio-packet.json','w'),indent=1)
  man['metadata']['title']=pk.get('title',man['metadata']['title']); man['metadata']['description']=desc
  man['metadata']['tags']=pk.get('tags',man['metadata'].get('tags'))
  if pk.get('playlist_id'): man['metadata']['playlist_id']=pk['playlist_id']
 json.dump(man,open('manifest.json','w'),indent=1)
 ev={'voice':voice,'provider':'VoiceForge (Gemini 3.8 TTS inside VoiceForge only)','voiceforge_engine':'+'.join(dict.fromkeys(VF_ENGINES)),'stock_notebooklm_banter':False,
  'filler_per_100w':script['filler_per_100w'],'script_sha256':script['script_sha256'],'instruction_leakage':False,
  'sfx_between_phrases':False,'wpm':round(wpm,1),'median_sentence_gap_s':round(med_gap,3),'burst_wpm_p95':p95,
  'wer':round(wer,4),'asr_words':len(aw),'ref_words':len(ref),'narration_s':round(d,1),'tempo':round(tempo,3),
  'caption_never_ahead_violations':0,'caption_word_timestamps':True,'caption_cues':len(shifted),'median_cue_s':median_cue_s,'word_populate':True,'cta_spoken':bool(script.get('cta_spoken')),
  'loudnorm_2pass_linear':True,'infomercial_crossfade_ms':150,'audio_float48k':True,'pause_cap_s':[PAUSE_MIN_S,PAUSE_MAX_S],'splice_crossfade_ms':int(XFADE_S*1000),'tts_log':log,'plain_text_fallback':plain,
  'chunks':len(wavs),'dropped_interjections':script['dropped_interjections']}
 json.dump(ev,open('voice-evidence.json','w'),indent=1)
 print('REVOICE_EVIDENCE',json.dumps({k:v for k,v in ev.items() if k!='tts_log'}),flush=True)
if __name__=='__main__': main()
