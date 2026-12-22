import sys,os; sys.path.insert(0,os.path.dirname(__file__))
from voice_gate import evaluate
GOOD={'voice':'Sulafat','provider':'Google Gemini TTS','filler_per_100w':0.6,'script_sha256':'a'*64,
 'wpm':150,'median_sentence_gap_s':0.5,'burst_wpm_p95':185,'wer':0.05,'holes_gt_2p5s':0,'tail_silence_s':0.4,
 'lufs':-14.1,'true_peak':-1.8,'loudnorm_2pass_linear':True,'infomercial_crossfade_ms':80,
 'caption_never_ahead_violations':0,'caption_word_timestamps':True,'final_sha256':'b'*64}
def test_good_passes():
 v=evaluate(GOOD); assert v['verdict']=='PASS' and v['overall_min_part']>90,v
def test_stock_banter_fails():
 v=evaluate(dict(GOOD,stock_notebooklm_banter=True,voice=None,provider='NotebookLM',filler_per_100w=2.2,wpm=175,median_sentence_gap_s=0.0,tail_silence_s=8.0,wer=None))
 assert v['verdict']=='SEND_BACK' and len(v['reasons'])>=5,v
def test_missing_evidence_fails_closed():
 assert evaluate({})['verdict']=='SEND_BACK'
def test_tp_and_holes_fail():
 assert evaluate(dict(GOOD,true_peak=-0.46))['verdict']=='SEND_BACK'
 assert evaluate(dict(GOOD,holes_gt_2p5s=1))['verdict']=='SEND_BACK'
if __name__=='__main__':
 for n,f in sorted(globals().items()):
  if n.startswith('test_'): f(); print(n,'PASS')
