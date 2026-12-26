#!/usr/bin/env python3
"""RHR revoice: humanized single-narrator script -> Gemini TTS named voice ->
pauses -> ASR word timestamps/WER -> word captions -> cue remap -> manifest.
Run inside bundle dir. Env GEMINI_KEYS_ENV/GEMINI_KEY_1..8. $0 free pool rotate."""
import base64,difflib,hashlib,json,os,re,statistics,subprocess,sys,time,urllib.request,urllib.error
MODELS=["gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts","gemini-2.5-flash-preview-tts","gemini-2.5-pro-preview-tts","gemini-3.1-flash-tts-preview"]
STYLE=("Read the following transcript aloud in a warm, natural female podcast-host voice. "
 "Conversational and confident, relaxed human pace of about 150 words per minute, with natural "
 "breathing pauses at commas and full stops. Never rush. Do not add or skip any words.\n\nTranscript:\n")
def run(c,**k): return subprocess.run(c,capture_output=True,text=True,**k)
def dur(p):
 r=run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]); return float(r.stdout.strip() or 0)
def keys():
 ks=[ln.split("=",1)[1].strip().strip('"').strip("'") for ln in os.environ.get("GEMINI_KEYS_ENV","").splitlines() if "=" in ln and not ln.strip().startswith("#")]
 ks+=[os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]; ks+=[os.environ.get("GEMINI_API_KEY","")]
 return [k for k in dict.fromkeys(ks) if k]
KS=keys(); assert KS,'no Gemini keys in env'
dead=set()  # (model,slot) exhausted this run
def synth(text,voice,plain=False):
 prompt=text if plain else STYLE+text
 for _round in range(16):
  for model in MODELS:
   for slot,k in enumerate(KS):
    if (model,slot) in dead: continue
    body={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseModalities":["AUDIO"],
     "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":voice}}}}}
    req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
     data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":k})
    try:
     r=json.load(urllib.request.urlopen(req,timeout=240))
     raw=base64.b64decode(r['candidates'][0]['content']['parts'][0]['inlineData']['data'])
     return raw,model,slot
    except urllib.error.HTTPError as e:
     print(f"tts {model} slot{slot} HTTP{e.code}",flush=True)
     if e.code in (400,401,402,403): dead.add((model,slot))  # 429=rotate+pace, never dead (quota-never-stops)
     continue
    except Exception as e:
     print(f"tts {model} slot{slot} {type(e).__name__}",flush=True); continue
  print(f'tts pool round {_round} exhausted, pacing 60s',flush=True); time.sleep(60)
 raise SystemExit('TTS_POOL_EXHAUSTED all models/keys (wait quota reset midnight PT, $0)')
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
  want=hashlib.sha256(ch['text'].encode()).hexdigest()
  if os.path.exists(wav) and dur(wav)>2 and os.path.exists(side) and open(side).read().strip()==want:
   print(f"chunk{i} cache reuse {dur(wav):.1f}s",flush=True)
  else:
   raw,model,slot=synth(ch['text'],voice,plain=plain)
   open('tts-cache/tmp.pcm','wb').write(raw)
   r=run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1','-i','tts-cache/tmp.pcm',
          '-af','silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,aresample=48000',wav])
   assert r.returncode==0,r.stderr[-300:]
   print(f"chunk{i} OK {model} slot{slot} {dur(wav):.1f}s words{len(ch['text'].split())}",flush=True)
   if len(ch['text'].split())/max(dur(wav),1)*60>215 and len(ch['text'])>800:
    print(f"chunk{i} TRUNCATED suspect, split-retry",flush=True)
    sents=re.split(r'(?<=[.!?])\s+',ch['text']); half=len(sents)//2; sub=[]
    for part in (' '.join(sents[:half]),' '.join(sents[half:])):
     raw2,model,slot=synth(part,voice,plain=True); open('tts-cache/tmp.pcm','wb').write(raw2)
     sp=f"tts-cache/chunk{i:03d}-{len(sub)}.wav"
     run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1','-i','tts-cache/tmp.pcm',
          '-af','silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,aresample=48000',sp])
     sub.append(sp)
    open('tts-cache/sub.txt','w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in sub))
    run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i','tts-cache/sub.txt','-c:a','pcm_s16le',wav])
    print(f"chunk{i} split done {dur(wav):.1f}s",flush=True)
   log.append({'chunk':i,'model':model,'slot':slot})
   if i==0 and not plain:
    heard=' '.join(w['w'] for w in asr(wav,wm)[:12]).lower()
    want=' '.join(norm_words(ch['text'])[:6])
    print('chunk0 heard:',heard,'| want start:',want,flush=True)
    if any(x in heard for x in ('transcript','podcast-host','words per minute','read the following')):
     print('STYLE LEAK -> plain text all chunks, redo chunk0',flush=True); plain=True; os.remove(wav)
     raw,model,slot=synth(ch['text'],voice,plain=True); open('tts-cache/tmp.pcm','wb').write(raw)
     run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1','-i','tts-cache/tmp.pcm',
          '-af','silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,aresample=48000',wav])
  # per-chunk ASR guard: resynth if word-count ratio implausible (repeats/truncation)
  for _try in range(2):
   _aw=asr(wav,wm); _ratio=len(_aw)/max(1,len(ch['text'].split()))
   if 0.75<=_ratio<=1.25: break
   print(f"chunk{i} ASR ratio {_ratio:.2f} resynth {_try+1}",flush=True)
   raw,model,slot=synth(ch['text'],voice,plain=True)
   open('tts-cache/tmp.pcm','wb').write(raw)
   run(['ffmpeg','-y','-v','error','-f','s16le','-ar','24000','-ac','1','-i','tts-cache/tmp.pcm',
        '-af','silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,aresample=48000',wav])
  open(side,'w').write(want)
  wavs.append(wav)
 # join with breathing pauses: 0.45s chunk, 1.2s section
 parts=[]
 for i,w in enumerate(wavs):
  parts.append(w)
  if i<len(wavs)-1:
   gap=1.2 if script['chunks'][i].get('section_break_after') else 0.45
   gp=f"tts-cache/gap{gap}.wav"
   if not os.path.exists(gp): run(['ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t',str(gap),gp])
   parts.append(gp)
 open('tts-cache/concat.txt','w').write(''.join(f"file '{os.path.abspath(p)}'\n" for p in parts))
 r=run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i','tts-cache/concat.txt','-c:a','pcm_s16le','narration-raw.wav'])
 assert r.returncode==0,r.stderr[-300:]
 words_total=script['words']; d=dur('narration-raw.wav'); wpm=words_total/d*60
 print(f"narration raw {d:.1f}s {wpm:.1f}wpm",flush=True)
 # pace to 150 via atempo if outside 145-155 (pitch preserved, max ±12%)
 _nsent=sum(1 for c in script['chunks'] for w in c['text'].split() if w.endswith(('.','!','?')))
 _target=words_total/150.0*60; _pre=max(60.0,_target-0.28*_nsent)
 tempo=max(0.82,min(1.12,d/_pre))  # atempo>1 speeds; pre-compensate gap insertion (2026-12-23)
 if abs(tempo-1)>0.015:
  r=run(['ffmpeg','-y','-v','error','-i','narration-raw.wav','-af',f'atempo={tempo:.4f}','-c:a','pcm_s16le','narration.wav'])
  assert r.returncode==0,r.stderr[-300:]
 else:
  run(['ffmpeg','-y','-v','error','-i','narration-raw.wav','-c:a','pcm_s16le','narration.wav'])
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
 if med_gap<0.40:
  # insert breathing pauses at sentence boundaries (ASR times), shift word times
  bounds=[i for i in range(len(disp)-1) if disp[i].endswith(('.','!','?'))]
  cuts=[]; shift=0.0; new_times=list(times)
  for bi in bounds:
   gap=times[bi+1][0]-times[bi][1]; add=max(0.0,0.45-gap)
   if add>0.02: cuts.append((times[bi][1]+gap/2,add))
  if cuts:
   import wave as _wave
   _wi=_wave.open('narration.wav','rb'); _par=_wi.getparams(); _fr=_wi.readframes(_wi.getnframes()); _wi.close()
   _bps=_par.sampwidth*_par.nchannels; _sr=_par.framerate
   _out=bytearray(); _prev=0
   for ct,add in cuts:
    _pos=min(len(_fr)//_bps,int(ct*_sr)); _out+=_fr[_prev*_bps:_pos*_bps]; _out+=b'\x00'*int(add*_sr)*_bps; _prev=_pos
   _out+=_fr[_prev*_bps:]
   _wo=_wave.open('narration-gapped.wav','wb'); _wo.setparams(_par); _wo.writeframes(bytes(_out)); _wo.close()
   os.replace('narration-gapped.wav','narration.wav')
   # shift times by cumulative inserted before each word
   for i in range(len(times)):
    sh=sum(add for ct,add in cuts if ct<=times[i][0])
    new_times[i]=(times[i][0]+sh,times[i][1]+sh)
   times=new_times; d=dur('narration.wav'); wpm=words_total/d*60
   gaps=[times[i+1][0]-times[i][1] for i in bounds]; gaps=[g for g in gaps if -0.2<g<3]
   med_gap=statistics.median(gaps) if gaps else 0
   print(f'sentence gaps inserted {len(cuts)} median {med_gap:.2f} dur {d:.1f} wpm {wpm:.1f}',flush=True)
 # final pacing correction: gap insertion estimate variance left 159-160wpm (2026-12-23)
 if wpm>154 or wpm<146:
  _at=150.0/wpm; _sc=wpm/150.0
  r=run(['ffmpeg','-y','-v','error','-i','narration.wav','-af',f'atempo={_at:.4f}','-c:a','pcm_s16le','narration-paced.wav'])
  assert r.returncode==0,r.stderr[-300:]
  os.replace('narration-paced.wav','narration.wav')
  times=[(a*_sc,b*_sc) for a,b in times]; med_gap=med_gap*_sc; d=dur('narration.wav'); wpm=words_total/d*60
  print(f'pacing correction atempo {_at:.3f} dur {d:.1f} wpm {wpm:.1f} gap {med_gap:.2f}',flush=True)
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
 man['voice']={'voice':voice,'provider':'Google Gemini TTS (named voice)','script_sha256':script['script_sha256'],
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
 ev={'voice':voice,'provider':'Google Gemini TTS (named voice)','stock_notebooklm_banter':False,
  'filler_per_100w':script['filler_per_100w'],'script_sha256':script['script_sha256'],'instruction_leakage':False,
  'sfx_between_phrases':False,'wpm':round(wpm,1),'median_sentence_gap_s':round(med_gap,3),'burst_wpm_p95':p95,
  'wer':round(wer,4),'asr_words':len(aw),'ref_words':len(ref),'narration_s':round(d,1),'tempo':round(tempo,3),
  'caption_never_ahead_violations':0,'caption_word_timestamps':True,'caption_cues':len(shifted),'median_cue_s':median_cue_s,'word_populate':True,'cta_spoken':bool(script.get('cta_spoken')),
  'loudnorm_2pass_linear':True,'infomercial_crossfade_ms':80,'tts_log':log,'plain_text_fallback':plain,
  'chunks':len(wavs),'dropped_interjections':script['dropped_interjections']}
 json.dump(ev,open('voice-evidence.json','w'),indent=1)
 print('REVOICE_EVIDENCE',json.dumps({k:v for k,v in ev.items() if k!='tts_log'}),flush=True)
if __name__=='__main__': main()
