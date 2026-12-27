#!/usr/bin/env python3
"""RHR voice/humanizer gate (owner 2026-12-22: voiceover horrible, fix it).
Fail-closed: no upload without evidence bound to final sha256 proving
VoiceForge-voiced named voice (owner 2026-12-27 01:10 ET: VoiceForge only,
Gemini 3.8 inside it; direct/other TTS + generic/fallback = SEND_BACK),
humanized single-narrator script, pacing/pauses, WER, holes,
tail, loudness. Applies to ALL 116 RHR uploads via runner_finish.py."""
NAMED_GOOGLE_VOICES={'Sulafat','Aoede','Kore','Leda','Vindemiatrix','Achernar','Despina','Erinome',
 'Gacrux','Laomedeia','Pulcherrima','Algenib','Charon','Fenrir','Orus','Puck','Zephyr','Autonoe',
 'Callirrhoe','Enceladus','Iapetus','Umbriel','Algieba','Schedar','Achird','Zubenelgenubi','Sadachbia','Sadaltager','Rasalgethi'}
def _score(cond,good,ok): return good if cond else ok
def evaluate(ev):
 r=[]; s={}
 if ev.get('voice') not in NAMED_GOOGLE_VOICES: r.append(f"voice: {ev.get('voice')!r} not named voice SEND_BACK")
 if 'voiceforge' not in str(ev.get('provider','')).lower():
  r.append('provider: not VoiceForge SEND_BACK (direct/other TTS banned)')
 _eng=str(ev.get('voiceforge_engine',''))
 if not _eng.startswith('voiceforge-gemini-3.8-inside:') or not _eng.rstrip().endswith(':'+str(ev.get('voice'))):
  r.append(f'engine: {_eng!r} not voiceforge-gemini-3.8-inside:<model>:{ev.get("voice")} SEND_BACK')
 if any(x in _eng.lower() for x in ('fallback','flite','edge','noncommercial','generic')):
  r.append('engine: fallback/generic voice SEND_BACK')
 if ev.get('stock_notebooklm_banter'): r.append('voice: stock NotebookLM banter SEND_BACK')
 s['voice']=96 if not r else 40
 f=ev.get('filler_per_100w'); 
 if f is None or f>1.0: r.append(f'humanizer: filler {f}/100w >1.0 SEND_BACK')
 if not ev.get('script_sha256'): r.append('humanizer: script hash missing SEND_BACK')
 if ev.get('instruction_leakage'): r.append('humanizer: instruction/markdown read aloud SEND_BACK')
 s['humanizer']=95 if f is not None and f<=0.7 else (92 if f is not None and f<=1.0 else 50)
 w=ev.get('wpm'); g=ev.get('median_sentence_gap_s')
 if w is None or not 140<=w<=160: r.append(f'pacing: {w} wpm outside 140-160 SEND_BACK')
 if g is None or not 0.35<=g<=0.85: r.append(f'pacing: median sentence gap {g}s outside 0.35-0.85 SEND_BACK')
 if (ev.get('burst_wpm_p95') or 999)>210: r.append(f"pacing: burst p95 {ev.get('burst_wpm_p95')}wpm >210 SEND_BACK")
 s['pacing']=96 if w and 145<=w<=155 and g and 0.4<=g<=0.8 else (92 if w and 140<=w<=160 else 50)
 wer=ev.get('wer')
 if wer is None or wer>0.12: r.append(f'wer: {wer} >0.12 or unproven SEND_BACK')
 s['wer']=97 if wer is not None and wer<=0.06 else (94 if wer is not None and wer<=0.09 else (91 if wer is not None and wer<=0.12 else 50))
 holes=ev.get('holes_gt_2p5s'); tail=ev.get('tail_silence_s')
 if holes is None or holes>0: r.append(f'holes: {holes} silences >2.5s SEND_BACK')
 if tail is None or tail>1.0: r.append(f'tail: {tail}s tail silence >1.0 SEND_BACK')
 if ev.get('sfx_between_phrases'): r.append('audio: SFX between phrases SEND_BACK')
 s['holes']=96 if holes==0 and tail is not None and tail<=0.6 else (92 if holes==0 else 50)
 lu=ev.get('lufs'); tp=ev.get('true_peak')
 if lu is None or not -14.7<=lu<=-13.3: r.append(f'loudness: {lu} LUFS not -14±0.7 SEND_BACK')
 if tp is None or tp>-1.5: r.append(f'loudness: TP {tp} > -1.5 SEND_BACK')
 if not ev.get('loudnorm_2pass_linear'): r.append('loudness: not 2-pass linear same-chain SEND_BACK')
 if not ev.get('infomercial_crossfade_ms') or not 50<=ev['infomercial_crossfade_ms']<=100:
  r.append('loudness: infomercial crossfade not 50-100ms SEND_BACK')
 s['loudness']=96 if lu is not None and -14.4<=lu<=-13.6 and tp is not None and tp<=-1.5 else (92 if lu is not None and -14.7<=lu<=-13.3 else 50)
 if ev.get('caption_never_ahead_violations') is None or ev['caption_never_ahead_violations']>0:
  r.append(f"captions: never-ahead violations {ev.get('caption_never_ahead_violations')} SEND_BACK")
 if not ev.get('caption_word_timestamps'): r.append('captions: no word timestamps SEND_BACK')
 s['captions']=95 if ev.get('caption_never_ahead_violations')==0 and ev.get('caption_word_timestamps') else 50
 if not ev.get('final_sha256'): r.append('binding: final sha256 missing SEND_BACK')
 overall=min(s.values()) if s else 0
 return {'verdict':'PASS' if not r and overall>90 else 'SEND_BACK','reasons':r,'scores':s,'overall_min_part':overall,
         'judge':'Ren Klyce seat (independent of voice picker Cicely Berry/Tom Cross)','gate':'rhr-voice-humanizer-v2-voiceforge-only'}
