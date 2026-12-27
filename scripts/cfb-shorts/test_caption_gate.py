import sys; sys.path.insert(0,'/home/hatch/workspace/master-shorts')
import master_shorts_qc as qc
script="Go Going home tonight the Scorecard costs 50 dollars and Closed for Business never quit Subscribe to Closed for Business"
# old ASR case: drops 'never','home', substitutes, splits Scorecard
asr_words="Go Going tonight the score card costs fifty dollars and Closed for Business quit Subscribe to Closed for Business".split()
asr=[{'w':w,'s':i*0.4,'e':i*0.4+0.35} for i,w in enumerate(asr_words)]
old_cap=' '.join(asr_words)
assert qc.norm_words(old_cap)!=qc.norm_words(script), 'old ASR captions should fail seq'
cap=qc.script_aligned_captions(script,asr)
assert [c['w'] for c in cap]==script.split()
assert qc.norm_words(' '.join(c['w'] for c in cap))==qc.norm_words(script)
assert all(cap[i]['s']<=cap[i+1]['s'] and cap[i]['e']>cap[i]['s'] for i in range(len(cap)-1))
print('T1 old-ASR-drop now seq_match PASS')
try:
    qc.assert_caption_sequence('Go Going home wrong words',script); raise SystemExit('T2 FAIL no raise')
except AssertionError as e:
    assert 'first_diff_opcode' in str(e); print('T2 mismatch fails pre-render PASS:',str(e)[:120])
ass="Dialogue: 0,0:00:00.00,0:00:00.40,KW,,0,0,0,,Go\nDialogue: 0,0:00:00.40,0:00:00.80,KW,,0,0,0,,Going\nDialogue: 0,0:00:00.80,0:00:01.20,KW,,0,0,0,,Going home\n"
assert qc.caption_chunks_from_ass(ass)==['Go','Going home'], qc.caption_chunks_from_ass(ass)
print('T3 prefix-chunk reconstruction PASS')
assert qc.assert_caption_sequence(' '.join(c['w'] for c in cap),script)
print('T4 assert pass-case PASS')
print('TESTS 4/4')
