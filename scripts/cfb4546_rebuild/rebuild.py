#!/usr/bin/env python3
"""CFB Ep45/46 cue-by-cue rebuild. Seats: Ken Burns footage, Walter Murch editing,
Agnes Varda captions, Ben Burtt audio. Judge (Thelma Schoonmaker) external.
Correct segment order by construction: sentence cues in script order, real
archive footage assigned per cue, owner infomercial mid-episode, captions
populate-as-spoken from whisper word timings, -14 LUFS."""
import os, re, json, sys, subprocess, difflib, hashlib, math, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_gate import HOOK_TOPICS, is_hook_storefront, hook_verdict  # loop25/29
from gap_retranscribe import find_word_gaps, clip_window, splice_gap_words  # loop28 run51794293153
from keypool import KeyPool, AllKeysUnavailable
from opening_gate import (T2_QUESTION, GATE_SUFFIX, render_vf, midpoint_offset, snap_insert, offset_variants, asset_scan_offsets, exterior_bonus,
    t2_piece, t2_source_time, cue_piece, rank_candidates, first_yes, partition_bad)
# loop25: ONE least-used $0 key pool for tts/vision/gate (was fixed order
# per call site, _gate separate weaker path). Indices logged, never keys.
KEYPOOL = KeyPool([os.environ.get(f"GEMINI_KEY_{i}","") for i in range(1,9)]
                  + [os.environ.get("GEMINI_API_KEY","")])
def gemini_call(model, body):
    def _call(_i, k):
        req = urllib.request.Request(
          f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key="+k,
          data=body, headers={"Content-Type":"application/json"})
        return json.load(urllib.request.urlopen(req, timeout=180))
    return KEYPOOL.run(_call)
EP = os.environ["EP"]; B = f"scripts/cfb4546_rebuild/bundle{EP}"; W = "work"; EV = "ev"
os.makedirs(W, exist_ok=True); os.makedirs(EV, exist_ok=True)
def run(cmd, **kw):
    print("+", " ".join(map(str, cmd))[:220], flush=True)
    return subprocess.run(cmd, check=True, **kw)
def dur(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]))
def norm(s): return re.sub(r"[^a-z0-9]+"," ",s.lower()).split()  # loop16: newline/punct must separate, not join words (caption WER 1.43% root)
def _clamp_cues(items):
    # Varda loop24 (run51730835005 dead gap 4.76s cue34): hold caption
    # through inter-cue pause until next cue starts. Start never moves
    # earlier (populate-as-spoken, never ahead), text word-for-word.
    # 6s cap bounds speech span only; hold extension exempt (cap after
    # hold truncated e1 and manufactured the gap). Raw pause >8s is a
    # missing narration chunk, not a pause: fail closed, gate kept.
    out=[]; _prev_e=0.0; _max_delay=0.0
    for i,(s0,e0,t0,_tag) in enumerate(items):
        nxt=items[i+1][0] if i+1<len(items) else None
        s1=max(s0,_prev_e)  # delay only, never ahead of speech
        if _tag=="nar": _max_delay=max(_max_delay,s1-s0)
        e1=min(e0,nxt) if (nxt is not None and nxt>s1) else e0
        e1=min(max(e1,s1+0.4),s1+6.0)
        if nxt is not None and nxt>e1:
            assert nxt-e0<=8.0, f"narration dead-air {nxt-e0:.2f}s at cue {i} (missing chunk, not a pause)"
            e1=nxt  # hold through pause, no dead screen
        out.append((s1,e1,t0,_tag)); _prev_e=e1
    return out,_max_delay
# regression self-test at startup (fail in seconds, not after 986 segs):
# cue34 shape 4.76s gap must fill; starts unchanged; 89s hole must raise.
_t,_=_clamp_cues([[0.0,2.0,"a","nar"],[6.76,8.0,"b","nar"]])
assert _t[0][0]==0.0 and _t[1][0]-_t[0][1]<=2.0, "caption gap regression"
try:
    _clamp_cues([[0.0,2.0,"a","nar"],[91.0,93.0,"b","nar"]]); raise SystemExit("dead-air gate regression")
except AssertionError: pass

# ---------- parse packet srt: infomercial window + CTA start ----------
srt = open(f"{W}/packet/ep{EP}-captions-FIXED2-with-infomercial.srt").read()
cues = []
for blk in srt.strip().split("\n\n"):
    l = blk.splitlines()
    if len(l) < 3: continue
    m = re.match(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)", l[1])
    if not m: continue
    s = int(m[1])*3600+int(m[2])*60+float(m[3].replace(",","."))
    e = int(m[4])*3600+int(m[5])*60+float(m[6].replace(",","."))
    cues.append((s, e, " ".join(l[2:])))
ins_i = next(i for i,c in enumerate(cues) if "Every CLOSED sign" in c[2])
ins_start = cues[ins_i][0] - 0.3
res_i = next(i for i in range(ins_i, len(cues)) if "thinking of buying" in cues[i][2])
ins_end = cues[res_i+1][0] - 0.3
cta_i = next(i for i,c in enumerate(cues) if "dossier closes" in c[2] or "dossier opens" in c[2])
cta_start = cues[cta_i][0] - 0.2
inf_cues = [(s-ins_start, e-ins_start, t) for s,e,t in cues[ins_i:res_i+1]]
print("ins", ins_start, ins_end, "cta", cta_start, "inf cues", len(inf_cues), flush=True)
def find_seg(needle, back=2, fwd=2):
    i = next(i for i,c in enumerate(cues) if needle in c[2])
    return cues[max(0,i-back)][0], cues[min(len(cues)-1,i+fwd)][1], i
sub_a, sub_b, _ = find_seg("Wednesdays and Saturdays", back=1, fwd=1)
buy_a, buy_b, _ = find_seg("still being set up", back=2, fwd=1)
print("stale segs subscribe", sub_a, sub_b, "buylink", buy_a, buy_b, flush=True)

# loop24: packet SRT timestamps drift +3-4s vs final.mp4 audio (run
# 51730835005 heard: subscribe packet 88.58 vs actual 84.94, inf 1196.1 vs
# 1193.3, cta 2463.9 vs ~2460.3) -> every splice window late: old-segment
# head kept + revoice appended (duplicate subscribe/buylink/cta, inf head
# leak, resume heads cut), caption dead gap 4.76s at cue34 after full
# render. Refine each splice boundary from actual final-audio word timings
# (whisper on window clips) before assembly; fail closed early if an
# anchor phrase is not heard. Packet times are only search centres now.
run(["ffmpeg","-y","-v","error","-i",f"{W}/final.mp4","-vn","-ac","2","-ar","48000","-c:a","pcm_s16le",f"{W}/final-audio.wav"])
from faster_whisper import WhisperModel
model = WhisperModel("medium", device="cpu", compute_type="int8")
def _anchor_words(t0, t1):
    t0 = max(0.0, t0)
    run(["ffmpeg","-y","-v","error","-ss",str(t0),"-to",str(t1),"-i",f"{W}/final-audio.wav",
         "-ac","1","-ar","16000","-c:a","pcm_s16le",f"{W}/anchor.wav"])
    _segs,_ = model.transcribe(f"{W}/anchor.wav", word_timestamps=True, language="en", beam_size=5,
        condition_on_previous_text=False,
        initial_prompt="Thrift Drug Murphy's Closed for Business Wednesdays Saturdays subscribe dossier buy link")
    return [{"w":w.word.strip(),"s":round(w.start+t0,2),"e":round(w.end+t0,2)}
            for sg in _segs for w in (sg.words or [])]
def _find(words, phrase, start=0):
    p = phrase.split()
    for i in range(start, len(words)-len(p)+1):
        if [(norm(words[i+k]["w"]) or [""])[0] for k in range(len(p))] == p: return i
    return -1
def _bound(words, i):  # midpoint of the silence before words[i]
    return round((words[i-1]["e"]+words[i]["s"])/2, 3) if i > 0 else words[i]["s"]
def _refine(name, t0, t1, start_phrases, end_phrases):
    words = _anchor_words(t0, t1); si = ei = -1; elen = 0
    for sp in start_phrases:
        si = _find(words, sp)
        if si >= 0: break
    if si >= 0:
        for ep in end_phrases:
            ei = _find(words, ep, si); elen = len(ep.split())
            if ei >= 0: break
    if si < 0 or ei < 0 or ei+elen >= len(words):
        raise SystemExit(f"loop24 anchor {name} not heard si={si} ei={ei} "
                         f"words={' '.join(w['w'] for w in words)[:400]}")
    a, b = _bound(words, si), _bound(words, ei+elen)
    print(f"loop24 anchor {name} -> {a} {b} heard "
          f"{' '.join(w['w'] for w in words[si:ei+elen])[:120]}", flush=True)
    return a, b
sub_a, sub_b = _refine("subscribe", sub_a-14, sub_b+14,
    ["subscribe to closed"],
    ["wednesdays and saturdays at eight", "wednesdays and saturdays at 8"])
buy_a, buy_b = _refine("buylink", buy_a-14, buy_b+16,
    ["the buy link for the case files"], ["moment it is live"])
# cta: window runs to EOF; boundary is before "The <name> dossier opens/closes"
_cta_words = _anchor_words(cta_start-14, cta_start+16)
_di = max(_find(_cta_words, "dossier opens"), _find(_cta_words, "dossier closes"))
# "The Thrift Drug dossier" (46) / "The Murphy's dossier" (45): nearest
# preceding "the" within 3 words starts the CTA sentence
_ti = max([i for i in range(max(0,_di-3), _di)
           if (norm(_cta_words[i]["w"]) or [""])[0] == "the"], default=-1)
if _di < 0 or _ti < 0:
    raise SystemExit(f"loop24 anchor cta not heard di={_di} ti={_ti} "
                     f"words={' '.join(w['w'] for w in _cta_words)[:400]}")
cta_start = _bound(_cta_words, _ti)
print(f"loop24 anchor cta -> {cta_start}", flush=True)
# infomercial: boundary before its first line; end = start + source duration
_ins_words = _anchor_words(ins_start-14, ins_start+14)
_ii = _find(_ins_words, "every closed sign")
if _ii < 0:
    raise SystemExit(f"loop24 anchor inf not heard "
                     f"words={' '.join(w['w'] for w in _ins_words)[:400]}")
ins_start = _bound(_ins_words, _ii)
ins_end = round(ins_start + dur(f"{W}/infomercial.mp4"), 3)
print(f"loop24 anchor inf -> {ins_start} {ins_end}", flush=True)

# ---------- revoice (Google Gemini TTS, Algenib) ----------
REVOICE = {
 "45": [("subscribe", "Subscribe to Closed for Business. A new case file every night at eight o'clock, Eastern."),
        ("buylink", "Every buy link is live in the description right now."),
        ("cut", "What it no longer was, by the early nineteen eighties, was independent in any sense that mattered. It was a collection of valuable things: stores, leases, a discount division, a famous name, waiting for a buyer to do the arithmetic."),
        ("cta", "The Murphy's dossier closes Collapse Case Files, Volume Nine, twenty-nine dollars. The Boardroom Blunders checklist is nineteen, and the bundle is thirty-nine. Every buy link is live in the description right now. Next time on Closed for Business: Thrift Drug, Pittsburgh's drugstore, on every corner for sixty years, until the name itself vanished. New episodes every night at eight o'clock, Eastern. Subscribe, and I will see you at eight.")],
 "46": [("subscribe", "Subscribe to Closed for Business. A new case file every night at eight o'clock, Eastern."),
        ("buylink", "Every buy link is live in the description right now."),
        ("cta", "The Thrift Drug dossier opens Collapse Case Files, Volume Ten, twenty-nine dollars. The Boardroom Blunders checklist is nineteen, and the bundle is thirty-nine. Every buy link is live in the description right now. Next time on Closed for Business: Phar-Mor, the Youngstown drug giant that sold it cheaper than anyone, because the books were cooked. New episodes every night at eight o'clock, Eastern. Subscribe, and I will see you at eight.")],
}
def tts(text, out):
    body = json.dumps({"contents":[{"parts":[{"text": text}]}],
        "generationConfig":{"responseModalities":["AUDIO"],
        "speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}).encode()
    import base64
    try:
        r = gemini_call("gemini-2.5-flash-preview-tts", body)
    except Exception as ex:
        raise SystemExit(f"TTS failed all keys (least-used pool): {str(ex)[:160]}")
    pcm = base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    open(out+".pcm","wb").write(pcm)
    run(["ffmpeg","-y","-v","error","-f","s16le","-ar","24000","-ac","1","-i",out+".pcm",
         "-af","aresample=48000,atempo=0.97","-c:a","pcm_s16le",out])
    print("tts ok", out, round(dur(out),1), flush=True)
rv = {}
for name, text in REVOICE[EP]:
    rv[name] = f"{W}/rv-{name}.wav"
    bundled = f"{B}/rv-{name}.mp3"
    if os.path.exists(bundled):
        # loop18: compress internal revoice pauses >0.7s (86.46->90.76 dead gap root)
        run(["ffmpeg","-y","-v","error","-i",bundled,"-af","aresample=48000,silenceremove=stop_periods=-1:stop_duration=0.7:stop_threshold=-42dB","-ac","2","-c:a","pcm_s16le",rv[name]])
        print("bundled revoice", name, round(dur(rv[name]),1), flush=True)
    else:
        tts(text, rv[name])

# ---------- narration audio assembly (Murch): correct order, no infomercial, fixed CTA ----------
run(["ffmpeg","-y","-v","error","-i",f"{W}/final.mp4","-vn","-ac","2","-ar","48000","-c:a","pcm_s16le",f"{W}/final-audio.wav"])
replacements = [(sub_a, sub_b, rv["subscribe"]), (buy_a, buy_b, rv["buylink"])]
if EP == "45": replacements.append((1531.6, 1540.0, rv["cut"]))
replacements.sort()
segs = []; cursor = 0.0
events = [(ins_start, ins_end, None)] + replacements + [(cta_start, 10**9, rv["cta"])]
for a, b, f in sorted(events):
    if a > cursor: segs.append(("src", cursor, a))
    if f: segs.append(("file", f, None))
    cursor = max(cursor, b)
print("audio segs", segs, flush=True)
parts = []
for i,(kind,a,b) in enumerate(segs):
    out = f"{W}/apart{i}.wav"
    if kind == "src":
        run(["ffmpeg","-y","-v","error","-ss",str(a),"-to",str(b),"-i",f"{W}/final-audio.wav",
             "-af","aresample=48000","-ac","2","-c:a","pcm_s16le",out])
    else:
        run(["ffmpeg","-y","-v","error","-i",a,"-af","aresample=48000,apad=pad_dur=0.35","-ac","2","-c:a","pcm_s16le",out])
    parts.append(out)
with open(f"{W}/aparts.txt","w") as f:
    for p in parts: f.write(f"file '{os.path.abspath(p)}'\n")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{W}/aparts.txt","-c:a","pcm_s16le",f"{W}/narration.wav"])
ND = dur(f"{W}/narration.wav")
# loop24: insert point in narration timeline = refined ins_start plus net
# shift from the subscribe replacement before it (revoice+pad vs removed)
insert_at = round(ins_start + dur(rv["subscribe"]) + 0.35 - (sub_b-sub_a), 3)
print("narration dur", ND, "insert_at", insert_at, flush=True)

# ---------- fixed script text ----------
script = open(f"{B}/script.txt").read()
tail_old = script[script.rfind("The Murphy's dossier"):] if EP=="45" else script[script.rfind("The Thrift Drug dossier"):]
script_fixed = script[:len(script)-len(tail_old)] + dict(REVOICE[EP])["cta"] + "\n"
script_fixed = re.sub(r"Subscribe to Closed for Business[^.]*Wednesdays and Saturdays[^.]*\.",
  "Subscribe to Closed for Business. A new case file every night at eight o'clock, Eastern.", script_fixed)
script_fixed = script_fixed.replace(
  "The buy link for the case files is still being set up and will be in the description the moment it is live.",
  "Every buy link is live in the description right now.")
assert "Wednesdays and Saturdays" not in script_fixed and "still being set up" not in script_fixed
open(f"{EV}/script-fixed.txt","w").write(script_fixed)

# ---------- whisper word timings + alignment (Varda) ----------
# loop24: whisper model already loaded for anchor refinement above
wsegs, _ = model.transcribe(f"{W}/narration.wav", word_timestamps=True, language="en", beam_size=5, condition_on_previous_text=False, initial_prompt="Thrift Drug Eckerd J.C. Penney Hoffman Helfant Sewickley Bellevue Pittsburgh Phar-Mor Kerr Fay Rite Aid Walgreens CVS soda fountain pharmacist prescription drugstore neighborhood")
words = [{"w":w.word.strip(),"s":round(w.start,2),"e":round(w.end,2)} for s in wsegs for w in (s.words or [])]
# loop28 (51794293153): full-file whisper dropped the whole 27.36s spliced
# CTA segment (2375.46 -> 2402.82, dossier 0/0; rv-cta present 28.98s) --
# ASR dropout, not missing audio. Re-transcribe every word-gap >4s as a
# targeted padded clip and splice recovered words BEFORE alignment/cues.
# Gates below unchanged fail-closed: still-nothing or duplicate recovered
# CTA trips the same count==1 assert. vad_filter guards silence hallucination.
for _gap in find_word_gaps(words, narration_dur=ND):
    _t0, _t1 = clip_window(_gap, ND)
    run(["ffmpeg","-y","-v","error","-ss",str(_t0),"-to",str(_t1),"-i",f"{W}/narration.wav",
         "-ac","1","-ar","16000","-c:a","pcm_s16le",f"{W}/gap.wav"])
    _gsegs,_ = model.transcribe(f"{W}/gap.wav", word_timestamps=True, language="en", beam_size=5,
        condition_on_previous_text=False, vad_filter=True,
        initial_prompt="Thrift Drug Murphy's Closed for Business dossier opens dossier closes Collapse Case Files buy link description subscribe Phar-Mor Eastern")
    _clip = [{"w":w.word.strip(),"s":round(w.start+_t0,2),"e":round(w.end+_t0,2)}
             for sg in _gsegs for w in (sg.words or [])]
    words, _rec = splice_gap_words(words, _gap, _clip)
    print(f"loop28 gap {_gap[0]:.2f}->{_gap[1]:.2f} ({_gap[1]-_gap[0]:.2f}s) "
          f"re-transcribed clip {_t0:.2f}->{_t1:.2f} recovered {_rec} words", flush=True)
json.dump(words, open(f"{EV}/whisper-words.json","w"))
sw = []  # script words with char offsets
for m in re.finditer(r"\S+", script_fixed): sw.append({"w":m.group(),"s":None,"e":None,"pos":m.start()})
a = [norm(x["w"])[0] if norm(x["w"]) else "" for x in sw]
b = [norm(x["w"])[0] if norm(x["w"]) else "" for x in words]
sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag == "equal":
        for k in range(i2-i1):
            sw[i1+k]["s"] = words[j1+k]["s"]; sw[i1+k]["e"] = words[j1+k]["e"]
# interpolate missing: distribute evenly across the gap (loop12: old code gave
# every missing word the same s/e = degenerate overlapping cues)
_i = 0
while _i < len(sw):
    if sw[_i]["s"] is not None: _i += 1; continue
    _j = _i
    while _j < len(sw) and sw[_j]["s"] is None: _j += 1
    _start = sw[_i-1]["e"] if _i else 0.0
    _end = sw[_j]["s"] if _j < len(sw) else ND
    if _end <= _start: _end = _start + 0.05*(_j-_i)
    _step = (_end-_start)/(_j-_i)
    for _k in range(_i,_j):
        sw[_k]["s"] = _start + _step*(_k-_i); sw[_k]["e"] = _start + _step*(_k-_i+1)
    _i = _j
# monotonic starts, non-degenerate, word end never past next word start
_prev_s = 0.0
for x in sw:
    x["s"] = max(x["s"], _prev_s); x["e"] = max(x["e"], x["s"]+0.05); _prev_s = x["s"]
for _i in range(len(sw)-1):
    if sw[_i]["e"] > sw[_i+1]["s"] > sw[_i]["s"]: sw[_i]["e"] = sw[_i+1]["s"]
def wer(ref, hyp):
    r, h = norm(ref), norm(hyp); d = list(range(len(h)+1))
    for i,rv_ in enumerate(r,1):
        prev, d[0] = d[0], i
        for j,hv in enumerate(h,1):
            cur = d[j]; d[j] = min(d[j]+1, d[j-1]+1, prev+(rv_!=hv)); prev = cur
    return d[len(h)]/max(1,len(r))
def wer_norm(t):
    t = t.lower()
    for a,b in [("neighbourhoods","neighborhood"),("neighbourhood","neighborhood"),("neighbours","neighbor"),
      ("drug stores","drugstore"),("drug store","drugstore"),("penny","penney"),("right aid","rite aid"),
      ("care drug","kerr drug"),("catalogue","catalog"),("industrialised","industrialized"),
      ("modernised","modernized"),("organised","organized"),("recognised","recognized"),
      ("labour","labor"),("centre","center"),("there's","there is"),("it's","it is"),("that's","that is"),
      ("didn't","did not"),("doesn't","does not"),("wasn't","was not"),("isn't","is not"),("o'clock","oclock"),("jcpenney","jc penney"),("j c penney","jc penney")]:
        t=t.replace(a,b)
    NUM=set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion first second third fourth fifth sixth seventh eighth ninth tenth twenties thirties forties fifties sixties seventies eighties nineties".split())
    # collapse spaced initials: "j c penney" == "jc penney" (loop12)
    _out=[]; _run=""
    for w in (w for w in norm(t) if not w.isdigit() and w not in NUM):
        if len(w)==1 and w.isalpha(): _run+=w; continue
        if _run: _out.append(_run); _run=""
        _out.append(w)
    if _run: _out.append(_run)
    return " ".join(_out)
_ref = wer_norm(script_fixed).split(); _hyp = wer_norm(" ".join(w["w"] for w in words)).split()
WER = wer(" ".join(_ref), " ".join(_hyp))
_sm = difflib.SequenceMatcher(a=_ref, b=_hyp, autojunk=False)
DELETIONS = sum(i2-i1 for tag,i1,i2,j1,j2 in _sm.get_opcodes() if tag=="delete")
SUBS = sum(min(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in _sm.get_opcodes() if tag=="replace")
DEL_RATE = DELETIONS/max(1,len(_ref))
print("words script/heard", len(sw), len(words), "WER", round(WER,4),
      "deletions", DELETIONS, "/", len(_ref), round(DEL_RATE,4), flush=True)
_SUBS=sum(min(i2-i1,j2-j1) for tag,i1,i2,j1,j2 in _sm.get_opcodes() if tag=="replace")
_INS=sum(j2-j1 for tag,i1,i2,j1,j2 in _sm.get_opcodes() if tag in ("insert","replace"))-_SUBS
json.dump({"wer":round(WER,4),"deletions":DELETIONS,"ref_words":len(_ref),
           "hyp_words":len(_hyp),"substitutions":_SUBS,"insertions":max(0,_INS),
           "deletion_rate":round(DEL_RATE,4),"model":"whisper-medium",
           "normalization":"lowercase/punct-strip, numbers stripped, spelling variants, spaced initials collapsed (j c penney=jc penney)"},
          open(f"{EV}/asr.json","w"), indent=1)
print("WER-NORM proof ref",len(_ref),"hyp",len(_hyp),"subs",_SUBS,"ins",max(0,_INS),"del",DELETIONS, flush=True)

# sentence cues
# protect initials (loop12: "J. C. Penney" split into degenerate J./C. cues)
_prot = re.sub(r"\b([A-Z])\.(?=\s*[A-Z]\.\s|\s+[A-Z][a-z])", r"\1<dot>", script_fixed.replace("\n"," "))
sentences = [x.replace("<dot>",".") for x in re.split(r"(?<=[.!?])\s+", _prot)]
cues_out = []; wi = 0
for sent in sentences:
    n = len(sent.split())
    if n == 0: continue
    chunk = sw[wi:wi+n]; wi += n
    if not chunk: continue
    cues_out.append({"text":sent.strip(),"s":chunk[0]["s"],"e":chunk[-1]["e"],"words":chunk})
# merge short, split long by words (<=9s, <=14 words for 1-line captions)
final_cues = []
for c in cues_out:
    if final_cues and c["e"]-c["s"] < 1.6 and final_cues[-1]["e"]-final_cues[-1]["s"] < 7:
        p = final_cues[-1]; p["text"] += " " + c["text"]; p["e"] = c["e"]; p["words"] += c["words"]
    else: final_cues.append(c)
split_cues = []
for c in final_cues:
    ws = c["words"]; i = 0
    while i < len(ws):
        j = i
        while j < len(ws) and j-i < 7 and ws[j]["e"]-ws[i]["s"] < 6.0 and (j-i<2 or len(" ".join(x["w"] for x in ws[i:j+1]))<=55): j += 1  # loop18 <=55 chars
        if j == i: j = i+1
        # never end a cue on initials (J. C. | Penney) or a degenerate <0.35s stub
        while j < len(ws) and (re.fullmatch(r"(?:[A-Z]\.)+", ws[j-1]["w"])
                               or ws[j-1]["e"]-ws[i]["s"] < 0.8
                               or len(ws)-j == 1): j += 1  # loop18: no 0.05s 1-word flash tail
        part = ws[i:j]
        split_cues.append({"text":" ".join(x["w"] for x in part),"s":part[0]["s"],"e":part[-1]["e"],"words":part})
        i = j
print("cues", len(split_cues), flush=True)

# loop24 prevention gate: stale/duplicate audio leakage + unholdable caption
# gaps fail here, before pool/vision/render burn (51730835005 failed after
# 986 segs rendered). Narration must hold no stale lines / inf head and
# exactly one dossier CTA.
_heard = " ".join(norm(" ".join(w["w"] for w in words)))
for _stale in ("wednesdays", "still being set up", "every closed sign"):
    assert _stale not in _heard, f"loop24 stale audio leaked into narration: {_stale}"
# loop27: whisper CPU variance (51794293153 del147 vs 51787419475 del55,
# same audio) can hear opens->open / closes->close; count the CTA phrase
# stem-tolerant, still exactly one, never zero/two.
_dossier_cta = len(re.findall(r"\bdossier (?:opens|open|closes|close)\b", _heard))
print("loop27 dossier CTA heard count", _dossier_cta, flush=True)
assert _dossier_cta == 1, \
    f"loop24 duplicate/missing dossier CTA in narration count={_dossier_cta} tail={_heard[-300:]}"
_gaps0 = [split_cues[i+1]["s"]-split_cues[i]["e"] for i in range(len(split_cues)-1)]
assert max(_gaps0) <= 8.0, \
    f"loop24 caption dead gap {max(_gaps0):.2f}s at cue {_gaps0.index(max(_gaps0))} (pre-render gate)"
print("loop24 pre-render gate leakage 0 max_cue_gap", round(max(_gaps0),2), flush=True)

# ---------- footage pool: real archive footage (Burns) ----------
QUERIES = {
 "45": ["five and dime store","variety store","main street america 1950","steel mill pennsylvania",
   "lunch counter diner","department store shopping","discount store shopping","cash register retail",
   "candy store counter","small town main street","shopping mall","retail store closing",
   "christmas shopping store","steel factory workers","river town","general store interior",
   "toy store children","clothing store shopping","grocery store 1950","empty storefront","streetcar trolley town","train station small town","christmas store window","school children street","church small town","bank main street","warehouse loading dock"],
 "46": ["drugstore pharmacy","pharmacist prescription counter","soda fountain","pittsburgh pennsylvania",
   "corner store neighborhood","department store shopping","medicine bottles pharmacy",
   "main street america 1950","shopping mall","store sign","suburban shopping center",
   "cash register retail","christmas shopping store","small town pharmacy","grocery store 1950",
   "empty storefront","hospital pharmacy","beauty counter cosmetics","candy store counter","city street traffic 1960","white coat pharmacist","prescription files","store sign crew ladder","hospital medicine","neighborhood street houses","bus street corner","bank building merger","office meeting businessmen"],
}[EP]
STOP = set("the a an and or of to in on for with was were is are it its that this from by as at be had has have not but who they their them then than so such into over under after before when where which while about would could there here what all one two first".split())
SYN = {"pharmacists":"pharmacy","pharmacist":"pharmacy","prescriptions":"prescription","stores":"store",
"shops":"store","shopping":"store","shoppers":"store","counters":"counter","signs":"sign","streets":"street",
"towns":"town","workers":"worker","mills":"mill","steel":"factory","prices":"price","cheap":"price",
"discount":"price","bargain":"price","customers":"customer","families":"family","children":"child",
"teenagers":"teenager","grandchildren":"family","neighbours":"neighborhood","neighbourhoods":"neighborhood",
"corners":"corner","aisles":"aisle","shelves":"shelf","bottles":"bottle","pills":"medicine",
"medicine":"pharmacy","drugstore":"pharmacy","drugstores":"pharmacy","retail":"store","merchandise":"goods",
"windows":"window","doors":"door","closed":"closing","closing":"closed","empty":"closing","gone":"closing",
"vanished":"closing","erased":"sign","renamed":"sign","name":"sign","names":"sign","habit":"customer",
"trust":"customer","certainty":"customer","continuity":"customer","memory":"customer","remember":"customer",
"decades":"years","century":"years","war":"soldiers","drafted":"soldiers","automobile":"car","cars":"car",
"highway":"road","trolley":"streetcar","rail":"train","river":"rivers","rivers":"river","town":"street",
"main":"street","downtown":"street","flagship":"store","empire":"store","chain":"store","division":"store",
"leases":"building","building":"storefront","headquarters":"building","office":"building","manager":"worker",
"managers":"worker","career":"worker","wage":"worker","job":"worker","christmas":"holiday","candy":"sweets",
"lunch":"diner","counter":"diner","fountain":"soda","soda":"fountain","toy":"toys","toys":"toy",
"clothing":"clothes","dress":"clothes","shoes":"clothes","grocery":"groceries","food":"groceries","merger":"office","acquisition":"office","acquired":"office","bought":"store","purchase":"store","sold":"store","profit":"office","margin":"office","revenue":"office","bankruptcy":"closing","liquidated":"closing","fountain":"counter","phosphate":"soda","teenager":"customer","prescription":"pharmacy","pharmacist":"pharmacy","penney":"store","eckerd":"pharmacy","rite":"pharmacy","walgreens":"pharmacy","cvs":"pharmacy"}
def keywords(s):
    out=set()
    for w in norm(s):
        if len(w)>3 and w not in STOP:
            out.add(w)
            if w in SYN: out.add(SYN[w])
            if w.endswith("s"): out.add(w[:-1])
    return out
pool = []
os.makedirs(f"{W}/pool", exist_ok=True)
wl_path = next((f"{B}/{n}" for n in ("whitelist3.json","whitelist2.json","whitelist.json") if os.path.exists(f"{B}/{n}")), f"{B}/whitelist.json")
wl = json.load(open(wl_path)) if os.path.exists(wl_path) else None
def fetch_clip(ident, query, title=""):
    try:
        meta = json.load(urllib.request.urlopen(f"https://archive.org/metadata/{ident}", timeout=30))
        files = [f for f in meta.get("files",[]) if f["name"].lower().endswith(".mp4")
                 and 800_000 < int(f.get("size",0)) < 260_000_000]  # loop25c: Litchfield drug store 2.7MB / Vista stock 160MB were size-rejected
        if not files: print("no mp4", ident); return None
        f0 = min(files, key=lambda f: int(f["size"]))
        out = f"{W}/pool/{ident}.mp4"
        if not os.path.exists(out):
            urllib.request.urlretrieve(f"https://archive.org/download/{ident}/{urllib.parse.quote(f0['name'])}", out)
        dd = dur(out)
        _vs = subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=codec_type","-of","csv=p=0",out],capture_output=True,text=True).stdout.strip()
        try:
            _vd = float(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=duration","-of","csv=p=0",out],text=True).strip())
            if _vd > 0: dd = min(dd, _vd)
        except Exception: pass
        if dd < 15 or _vs != "video": os.remove(out); print("no video stream", ident); return None
        m = meta.get("metadata",{})
        text = f"{m.get('title','')} {m.get('description','')} {m.get('subject','')} {query} {title}"
        print("pool", ident, round(dd), query, flush=True)
        return {"id":ident,"path":out,"dur":dd,"kw":keywords(text),"query":query,
                "title":str(m.get("title",title))[:120],"uses":0,"last":-99,
                "topic": wl.get(ident) if wl else None}
    except Exception as ex:
        print("pool fail", ident, str(ex)[:100]); return None
if wl:
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as ex:
        for c in ex.map(lambda kv: fetch_clip(kv[0], kv[1]), list(wl.items())):
            if c: pool.append(c)
else:
    for q in QUERIES:
        try:
            url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
              {"q":f'({q}) AND mediatype:movies',"fl[]":"identifier,title,description,subject",
               "rows":"10","output":"json"})
            docs = json.load(urllib.request.urlopen(url, timeout=30))["response"]["docs"]
        except Exception as ex:
            print("search fail", q, str(ex)[:100]); continue
        got = 0
        for d in docs:
            if got >= 4 or len(pool) >= 72: break
            if any(x["id"] == d["identifier"] for x in pool): continue
            c = fetch_clip(d["identifier"], q, str(d.get("title","")))
            if c: pool.append(c); got += 1
BAN46=set(); WINDOW_BAN46={}
if EP=="46":
    # whole-asset bans (loop11): wrong-brand / wrong-type sources, never usable
    BAN46={"prescription-for-percy-1954","YourName1960","EatforHe1954","Health_Check_-_Choosing_over-the-counter_medicines","VisittoS1963","AreYouPo1947",
           "Brooklyn_Center_Best_Buy_Store_Closing","youtube-Q5Jc3_rnLYI","Century21964","American1958","IntheSub1957",
           "american_fashion_dept_1","CityTheP1939","DynamicA1956_2","TownThe1945","BigDeliv1951","0545_City_The","WhosBoss1950","Usingthe1947","OnceUpon1956","YoungMan1952","YoungMan1952_2","Wordtoth1955","RelaxedW1957","Chevrole1937","SixthCha1949","HabitPat1954","1955Chev1955","DetroitC1965","InMyMerr1932","HowtoBeW1949","FromtheG1954","Careofth1949","DuPontIMpulsePayOff_202307","18894allthedifferenceintheworldvwr","ClassicT1948","ClassicT1948_2","ClassicT1948_3","ClassicT1948_5","CheckAnd1962","GoodEati1951","GoodTabl1951","ThisisCo1961","Foundati1951","ItsEvery1954","MakeMine1948","Revoluti1958","ArrangingThe","xd-10404b-vintage-pharmacy-drug-film-vwr","Designfo1956","Americas1955","Achievem1955","Bookedfo1960","American1958_2"}
    # window bans: factory/smoke/grave segment windows only, rest of asset usable.
    # Indices are 60s windows over usable range [10%,88%] of duration, from loop10
    # vision evidence (factory frames); vision loop also bans such windows live.
    # loop22: pool windows are 30s, so a 60s ban index b covers 30s w in {2b,2b+1}
    # i.e. skip w when w//2 is banned.
    WINDOW_BAN46={"Shopping1957":{5,9,11},"FromDawn1937_2":{0,3,4,7},"CityTheP1939_2":set(),"201472_Royal_Collection_011062":{5},"Houseint1954":{5},"CheckAnd1962":{1},"YourFami1948":{6},"American1953":{5},"OntheRun1956":{5},"DayCalle1955_2":{5},"FromDawn1937_3":{2},"xd-35284-food-and-drugs-vwr":{0},"PatheNew1950":{0},"StoryofS1930":{0},"StoryWit1950":{11},"American1962_2":{3,5},"SpotNews1937":{3},"Challeng1944":{5,7,8}}
    pool=[x for x in pool if x["id"] not in BAN46]
    _badbrand=("blockbuster","circuit city","best buy","geek squad","rainbow foods","united science",
               "walgreens","rite aid","walmart","kmart","sears","revco","eckerd","phar-mor","gravestone","cemetery")
    pool=[x for x in pool if not any(b in x["title"].lower() for b in _badbrand)]
    # expand each asset into distinct 30s segment windows (loop22: doubles the
    # distinct-segment pool vs 60s); reuse cap is per window, asset cap separate
    _windows=[]
    for p in pool:
        _lo=p["dur"]*0.10; _hi=p["dur"]*0.88
        for w in range(max(1,int((_hi-_lo)//30))):
            if w//2 in WINDOW_BAN46.get(p["id"],set()): continue
            _ws,_we=_lo+w*30,min(_hi,_lo+(w+1)*30)
            if _we-_ws < 20: continue  # loop22: midpoint segment must fit inside window (short-asset partial)
            q=dict(p); q.update({"win":w,"window_id":f"{p['id']}#{w}",
                "win_start":round(_ws,2),"win_end":round(_we,2),"uses":0,"last":-99})
            _windows.append(q)
    pool=_windows
else:
    for p in pool: p.update({"win":0,"window_id":p["id"],"win_start":None,"win_end":None})
print("pool size", len(pool), flush=True)
assert len(pool) >= (69 if EP=="46" else 18), f"footage pool too small {len(pool)}"
if EP=="46":
    # loop22 capacity proof, fail-closed: asset cap25 AND window cap15 both bind,
    # so capacity = sum over assets min(25, 15*windows_of_asset) must cover cues
    assert not any(p["id"] in BAN46 for p in pool), "banned asset in pool"
    _nw={}
    for p in pool: _nw[p["id"]]=_nw.get(p["id"],0)+1
    _capacity46=sum(min(25,15*n) for n in _nw.values())
    assert _capacity46 >= len(split_cues), f"capacity proof FAIL asset25/window15 capacity {_capacity46} < cues {len(split_cues)} windows={len(pool)} assets={len(_nw)}"
    print(f"EP46 CAPACITY PROOF pre-clip windows={len(pool)} assets={len(_nw)} cues={len(split_cues)} asset_cap=25 window_cap=15 capacity={_capacity46}", flush=True)


# ---------- loop15: local CLIP frame scoring (Burns, $0, non-Gemini) ----------
# Score 1 mid-window frame per pool window vs good/bad scene prompts; assignment
# prefers windows whose actual frame looks like retail/pharmacy/street/office and
# avoids talking-head/cartoon/title-card/kitchen/factory frames. Fail-open.
if EP == "46":
    try:
        import torch
        from PIL import Image as _PILImage
        from transformers import CLIPModel, CLIPProcessor
        _model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32"); _model.eval()
        _proc = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
        def _clip_feat(_o,_attr):  # loop17b: transformers returns BaseModelOutputWithPooling, pooler_output may be None
            for _a in (_attr,"pooler_output","text_embeds","image_embeds"):
                _v=getattr(_o,_a,None)
                if _v is not None: return _v
            return _o
        _good = ["a drugstore or pharmacy interior with shelves and counter","a retail store interior with customers shopping",
                 "a storefront on a city street","a vintage American main street with shops","an office with people working at desks",
                 "a soda fountain or diner counter","store shelves with products","a closed store with a sign"]
        _bad = ["a talking head interview closeup","a cartoon or animation","a title card with text","a kitchen or cooking scene",
                "factory machinery","a person sick in bed","an empty field or landscape","a gravestone or cemetery",
                "a living room or bedroom interior","a boat on water","an abstract graphic or map"]
        # loop25: generic _good counts office/interior as good, so hook pick
        # by generic clip chose archive/telephone-office frames (run51743615775
        # cue0/1). clip_store = storefront-exterior sim minus anti-hook sim.
        _store = ["a level legible drugstore storefront filling the frame",
                  "a pharmacy storefront exterior with readable sign",
                  "a retail shopfront exterior on a main street"]
        _anti = ["a man on a telephone in an office","a man working in an archive",
                 "a store interior with shelves and counter","a crowd on a city street",
                 "cars and street traffic","a talking head interview closeup"]
        with torch.no_grad():
            _tg = _model.get_text_features(**_proc(text=_good, return_tensors="pt", padding=True)); _tg = _clip_feat(_tg,"text_embeds"); _tg = _tg/_tg.norm(dim=-1, keepdim=True)
            _tb = _model.get_text_features(**_proc(text=_bad, return_tensors="pt", padding=True)); _tb = _clip_feat(_tb,"text_embeds"); _tb = _tb/_tb.norm(dim=-1, keepdim=True)
            _ts = _model.get_text_features(**_proc(text=_store, return_tensors="pt", padding=True)); _ts = _clip_feat(_ts,"text_embeds"); _ts = _ts/_ts.norm(dim=-1, keepdim=True)
            _ta = _model.get_text_features(**_proc(text=_anti, return_tensors="pt", padding=True)); _ta = _clip_feat(_ta,"text_embeds"); _ta = _ta/_ta.norm(dim=-1, keepdim=True)
        os.makedirs(f"{W}/clipframes", exist_ok=True)
        def _win_frame(p):
            fp = f"{W}/clipframes/{p['window_id'].replace('/','_').replace('#','_')}.jpg"
            if os.path.exists(fp) and os.path.getsize(fp) > 0: return fp
            lo = p["win_start"] if p.get("win_start") is not None else p["dur"]*0.12
            hi = p["win_end"] if p.get("win_end") is not None else p["dur"]*0.85
            r = subprocess.run(["ffmpeg","-y","-v","error","-ss",str((lo+hi)/2),"-i",p["path"],"-an",
                                "-vf","scale=384:216","-frames:v","1","-q:v","5",fp], capture_output=True)
            return fp if (r.returncode == 0 and os.path.exists(fp) and os.path.getsize(fp) > 0) else None
        from concurrent.futures import ThreadPoolExecutor as _TPE
        with _TPE(max_workers=8) as _ex: _fps = list(_ex.map(_win_frame, pool))
        _imgs, _idx = [], []
        for _i, _fp in enumerate(_fps):
            if _fp:
                try: _imgs.append(_PILImage.open(_fp).convert("RGB")); _idx.append(_i)
                except Exception: pass
        with torch.no_grad():
            for _b in range(0, len(_imgs), 64):
                _f = _model.get_image_features(**_proc(images=_imgs[_b:_b+64], return_tensors="pt")); _f = _clip_feat(_f,"image_embeds"); _f = _f/_f.norm(dim=-1, keepdim=True)
                _g = (_f @ _tg.T).max(dim=1).values.tolist(); _bd = (_f @ _tb.T).max(dim=1).values.tolist()
                _sf = (_f @ _ts.T).max(dim=1).values.tolist(); _an = (_f @ _ta.T).max(dim=1).values.tolist()
                for _k, _i in enumerate(_idx[_b:_b+64]):
                    pool[_i]["clip"] = round(float(_g[_k] - _bd[_k]), 4)
                    pool[_i]["clip_store"] = round(float(_sf[_k] - _an[_k]), 4)  # loop25
        _scored = [p for p in pool if "clip" in p]
        _keep_pos = [p for p in pool if p.get("clip", 0) > 0]  # loop22 strict keep
        _keep = [p for p in pool if p.get("clip", 0) > -0.06]  # loop18 pool depth
        def _cap46(_pl):
            _n={}
            for _p in _pl: _n[_p["id"]]=_n.get(_p["id"],0)+1
            return sum(min(25,15*_v) for _v in _n.values())
        print(f"CLIP scored {len(_scored)}/{len(pool)} keep_pos {len(_keep_pos)} keep {len(_keep)} capacity_pos {_cap46(_keep_pos)} capacity_keep {_cap46(_keep)} cues {len(split_cues)}", flush=True)
        # loop22: CLIP keep>0 only if >=200 windows survive AND asset25/window15
        # capacity proof still covers every cue; else loop18 keep, else full pool
        # loop25c (51764631863): generic keep_pos prune starved opening
        # preflight to 28 eligible (all interiors). Union top hook-topic
        # clip_store windows + named-exterior windows regardless of
        # generic clip; capacity proof below still binds.
        _hook_all = sorted((p for p in pool if p.get("topic") in HOOK_TOPICS),
                           key=lambda p: -p.get("clip_store", 0))[:160]
        _named = [p for p in pool if p.get("topic") in HOOK_TOPICS and
                  __import__("re").search(r"storefront|shopfront|drug.?store|grocery.?store|store.?clos|empty.?store|main.?street.?merchant|supermarkets.?drug",
                                          f"{p.get('id','')} {p.get('title','')}", __import__("re").I)]
        _union = {p["window_id"]: p for p in _keep_pos + _hook_all + _named}
        print(f"EP46 CLIP union keep_pos {len(_keep_pos)} hook_top {len(_hook_all)} named {len(_named)} union {len(_union)}", flush=True)
        if len(_keep_pos) >= 200 and _cap46(_keep_pos) >= len(split_cues): pool = list(_union.values())
        elif len(_keep) >= 120 and _cap46(_keep) >= len(split_cues): pool = _keep
        assert _cap46(pool) >= len(split_cues), f"capacity proof FAIL post-clip capacity {_cap46(pool)} < cues {len(split_cues)} windows={len(pool)}"
        print(f"EP46 CAPACITY PROOF post-clip windows={len(pool)} assets={len(set(p['id'] for p in pool))} cues={len(split_cues)} asset_cap=25 window_cap=15 capacity={_cap46(pool)}", flush=True)
        json.dump({p["window_id"]: p.get("clip") for p in pool}, open(f"{EV}/clip-scores.json","w"))
        json.dump({p["window_id"]: p.get("clip_store") for p in pool}, open(f"{EV}/clip-store-scores.json","w"))  # loop25
    except Exception as _ex:
        print("CLIP unavailable, fail-open:", str(_ex)[:200], flush=True)

BLOCK = ["bodycam","police","sweet potato","pumpkin","jackhammer","hotel","military","war combat","prison","drug addiction","narcotics","overdose"]
CHAPTER_TOPICS = [(0,"store"),(87,"customer"),(120,"pharmacy"),(247,"street"),(300,"counter"),(451,"street"),(552,"store"),(680,"counter"),(793,"office"),(901,"store"),(1051,"office"),(1191,"store"),(1413,"office"),(1703,"store"),(1913,"closing"),(2158,"customer"),(2209,"store")]
def chapter_topic(t):
    cur="store"
    for ct,topic in CHAPTER_TOPICS:
        if t>=ct: cur=topic
    return cur
TOPIC_KW={"pharmacy":{"pharmacy","prescription","medicine","drugstore","bottle","counter"},"medicine":{"medicine","pharmacy","bottle"},"shelf":{"shelf","store","goods","aisle"},"store":{"store","shopping","customer","sign","price","goods"},"counter":{"counter","diner","soda","fountain","customer"},"street":{"street","town","neighborhood","corner","car","suburbs"},"suburbs":{"suburbs","street","neighborhood","car","family"},"office":{"office","building","worker","bank","sign"},"boardroom":{"office","building","worker"},"sign":{"sign","name","store","closing"},"customer":{"customer","family","store","counter"},"closing":{"closing","sign","empty","store","name"}}
ASSET_PRIOR46={"StoryWit1950":18,"American1962_2":10,"xd-35284-food-and-drugs-vwr":12,"YourThri1948":8,"FromDawn1937_3":14,"PatheNew1950":16,"StoryofS1930":14,"Challeng1944":12,"SpotNews1937":14,"YourFami1948":10,"Houseint1954":12,"GoodTabl1951":10}  # loop14 bad-rate priors
assign = []; asset_uses = {}
ASSET_CAP46 = 25  # loop18: per-ASSET cap (gate cap25), window cap15 separate
cap = 15 if EP=="46" else max(16, int(len(split_cues)/max(1,len(pool))*1.05)+1)
print("use cap",cap,flush=True)
for ci,c in enumerate(split_cues):
    ck = keywords(c["text"]); ct = chapter_topic(c["s"]); best = None
    for p in pool:
        if any(x in p["title"].lower() for x in BLOCK): continue
        if EP=="46" and ci < 15 and p.get("topic") not in ("pharmacy","store","closing","shelf"): continue
        if p["uses"] >= cap: continue
        if EP=="46" and asset_uses.get(p["id"],0) >= ASSET_CAP46: continue
        if assign and p["id"] == assign[-1]["asset"]: continue
        overlap = len(ck & p["kw"])
        topic_hit = bool(p.get("topic") and (p["topic"] in ck or TOPIC_KW.get(p["topic"],set()) & ck))
        is_fit = overlap >= 1 or topic_hit or p.get("topic")==ct
        score = overlap*9 + (30 if topic_hit else 0) + (35 if p.get("topic")==ct and (topic_hit or overlap) else 12 if p.get("topic")==ct else 0) - (28 if ct in ("office","closing","counter") and p.get("topic")==ct and not topic_hit and not overlap else 0) - p["uses"]*2.2 - asset_uses.get(p["id"],0)*2.0 + p.get("clip",0)*900 - ASSET_PRIOR46.get(p["id"],0)  # loop20: CLIP 220 was swamped by topic65; run51695865059 ev fit97% clip>=.025 vs 53% clip<-.025
        if not is_fit: score -= 60
        if ci - p["last"] < 14: score -= 18
        if best is None or score > best[0]: best = (score, p, overlap, topic_hit)
    if best is None:
        assert EP!="46", f"cap15 exhausted at cue {ci} pool {len(pool)}"
        p = min(pool, key=lambda x:x["uses"]); best=(0,p,len(ck&p["kw"]),False)
    score, p, overlap, topic_hit = best
    p["uses"] += 1; p["last"] = ci; asset_uses[p["id"]] = asset_uses.get(p["id"],0)+1
    assign.append({"cue":ci,"s":round(c["s"],2),"e":round(c["e"],2),"text":c["text"][:140],
                   "asset":p["id"],"window_id":p["window_id"],"win":p["win"],
                   "win_start":p["win_start"],"win_end":p["win_end"],
                   "title":p["title"],"query":p["query"],"overlap":overlap,
                   "chapter_topic":ct,"asset_topic":p.get("topic"),
                   "metadata_fit": overlap >= 1 or topic_hit or p.get("topic")==ct,
                   "fit": overlap >= 1 or topic_hit or p.get("topic")==ct})
if EP=="46":
    # loop25 hook: cues0-2 = clip_store-best (storefront-exterior, not generic
    # clip which ranked office/archive good, run51743615775) windows,
    # distinct assets, no adjacent repeat, asset cap25. Loop17 forced
    # Royal/ToMarket gave tilted car/street frame-2 (hook88) - retired.
    _hook_used=set()
    for ci in range(3):
        _cand=[x for x in pool if x.get("topic") in HOOK_TOPICS
               and x["uses"]<cap and asset_uses.get(x["id"],0)<ASSET_CAP46
               and x["window_id"] not in _hook_used
               and (ci==0 or x["id"]!=assign[ci-1]["asset"])
               and (ci==2 or x["id"]!=assign[ci+1]["asset"])]
        assert _cand, f"hook pool exhausted cue {ci}"
        _new=max(_cand,key=lambda x:(x.get("clip_store",0),x.get("clip",0),-x["uses"],-asset_uses.get(x["id"],0)))  # loop25
        _old=next(x for x in pool if x["window_id"]==assign[ci]["window_id"])
        if _old is not _new:
            _old["uses"]-=1; asset_uses[_old["id"]]=asset_uses.get(_old["id"],1)-1
            _new["uses"]+=1; asset_uses[_new["id"]]=asset_uses.get(_new["id"],0)+1
        _hook_used.add(_new["window_id"])
        assign[ci].update({"asset":_new["id"],"window_id":_new["window_id"],"win":_new["win"],
            "win_start":_new["win_start"],"win_end":_new["win_end"],"title":_new["title"],
            "query":_new["query"],"asset_topic":_new.get("topic"),"fit":True,"metadata_fit":True,"forced_opening":True})
    assert len({assign[i]["window_id"] for i in range(3)})==3
    assert all(assign[i]["asset"]!=assign[i+1]["asset"] for i in range(2))
    print("EP46 HOOK cues0-2",[assign[i]["window_id"] for i in range(3)],
          "clip_store",[next(x.get("clip_store") for x in pool if x["window_id"]==assign[i]["window_id"]) for i in range(3)],flush=True)  # loop25
if EP=="46":
    _wc={}
    for a in assign: _wc[a["window_id"]] = _wc.get(a["window_id"],0)+1
    assert len(_wc) >= 69, f"distinct windows {len(_wc)} < 69 for {len(assign)} cues"
    assert max(_wc.values()) <= 15, f"window cap exceeded {max(_wc.values())} > 15"
    _ac0={}
    for a in assign: _ac0[a["asset"]] = _ac0.get(a["asset"],0)+1
    assert max(_ac0.values()) <= ASSET_CAP46, f"asset cap exceeded {max(_ac0.values())} > {ASSET_CAP46}"
    assert all(assign[i]["asset"]!=assign[i+1]["asset"] for i in range(len(assign)-1)), "adjacent repeat pre-vision"
    assert not any(a["asset"] in BAN46 for a in assign), "banned asset assigned"
    print(f"EP46 CAP PROOF pre-vision cues={len(assign)} distinct_windows={len(_wc)} max_per_window={max(_wc.values())} window_cap=15 max_per_asset={max(_ac0.values())} asset_cap={ASSET_CAP46} adjacent=0", flush=True)
# ---------- loop25 opening-FIT preflight (Burns/Murch): exact t=2 frame,
# BEFORE vision/render. Hook cues were CLIP-only generic, vision judged a
# midpoint squash, pin evaporated in reassign, t2 gate fired post-render.
PINNED = {}; _pin_excluded = set(); PINNED_OFFSET = {}; _OPENING_SEEN = {}  # loop25c/d
def _opening_ask(p, ci, piece_start, piece_end, offset=None, t_ask=2.0):  # loop27
    import base64 as _b64o
    if offset is not None:
        src_t = offset + (t_ask - piece_start)
    else:
        _off = midpoint_offset(p["win_start"], p["win_end"], piece_end - piece_start, p["dur"])
        src_t = _off + (t_ask - piece_start)  # loop27 exact frame at t_ask
    fp = f"{EV}/opening-{p['window_id'].replace('/','_').replace('#','_')}.jpg"
    # exact rendered frame: same scale/crop/eq chain as render, gate downscale
    r = subprocess.run(["ffmpeg","-y","-v","error","-ss",str(round(src_t,3)),"-i",p["path"],
                        "-an","-vf",render_vf(piece_end-piece_start)+",scale=768:432",
                        "-frames:v","1","-q:v","4",fp], capture_output=True)
    if r.returncode != 0 or not (os.path.exists(fp) and os.path.getsize(fp) > 0):
        print("opening frame invalid", p["window_id"], round(src_t,2), flush=True); return False
    body = json.dumps({"contents":[{"parts":[{"text":T2_QUESTION+GATE_SUFFIX},
        {"inlineData":{"mimeType":"image/jpeg","data":_b64o.b64encode(open(fp,"rb").read()).decode()}}]}],
        "generationConfig":{"temperature":0,"responseMimeType":"application/json"}}).encode()
    try:
        resp = gemini_call("gemini-3.5-flash-lite", body)
        v = json.loads(resp["candidates"][0]["content"]["parts"][0]["text"])
    except AllKeysUnavailable as ex:
        raise SystemExit(f"opening preflight vision unavailable (fail-closed): {ex}")
    _OPENING_SEEN[p["window_id"]] = str(v.get("seen",""))
    print("opening candidate", p["window_id"], "src_t", round(src_t,2),
          "yes", bool(v.get("yes")), str(v.get("seen",""))[:60], flush=True)
    return bool(v.get("yes"))
def _pin_opening(exclude=(), target_ci=None):
    # loop27 (51787419475 fit983/985 cues0/2 banned): pin ALL hook cues
    # 0/1/2 exact-frame pre-vision, not only t=2 cue. Non-t2 hook cues
    # must pass at vision-midpoint AND piece-midpoint frames.
    _t2ci, _t2ps, _t2pe = t2_piece(split_cues)
    ci = _t2ci if target_ci is None else target_ci
    ps, pe = cue_piece(split_cues, ci)
    PINNED_OFFSET.pop(ci, None)  # loop25c rerun clears stale pin
    _other_pinned = {w for j, w in PINNED.items() if j != ci}
    cands = rank_candidates(pool, ci, assign, asset_uses, cap, ASSET_CAP46,
                            exclude=set(exclude) | _pin_excluded | _other_pinned, limit=96)
    _seg = max(0.8, assign[ci]["e"] - assign[ci]["s"])
    _t_asks = [2.0] if ci == _t2ci else sorted({round(ps + min(pe - ps, _seg) / 2, 3),
                                                 round((ps + pe) / 2, 3)})
    def _ask_hook(p, offset=None):
        return all(_opening_ask(p, ci, ps, pe, offset=offset, t_ask=_t) for _t in _t_asks)
    print(f"EP46 OPENING preflight cue={ci} piece={ps:.2f}-{pe:.2f} candidates={[c['window_id'] for c in cands]}", flush=True)
    winner = first_yes(cands, lambda p: _ask_hook(p))  # loop27
    _win_offset = None
    if winner is None:  # loop25c pass2: offset variants, top48, exact gate
        for _p in cands[:48]:
            for _off in offset_variants(_p["win_start"], _p["win_end"], pe - ps, _p["dur"]):
                print("opening variant", _p["window_id"], "offset", _off, flush=True)
                if _ask_hook(_p, offset=_off):
                    winner, _win_offset = _p, _off; break
            if winner is not None: break
    if winner is None:  # loop25d pass3: full-asset scan, close/named first
        _close = [c for c in cands if __import__("re").search(
            r"storefront|store sign|front of (a |the )?store|store window|shopfront",
            _OPENING_SEEN.get(c["window_id"], ""), __import__("re").I)]
        _named = [c for c in cands if exterior_bonus(c) > 0]
        _seen_assets, _scan, _asks = set(), [], 0
        for _c in _close + _named + cands:
            if _c["id"] in _seen_assets: continue
            _seen_assets.add(_c["id"]); _scan.append(_c)
            if len(_scan) >= 20: break
        print(f"EP46 OPENING pass3 scan assets={[c['id'] for c in _scan]}", flush=True)
        for _p in _scan:
            for _off in asset_scan_offsets(_p["dur"], pe - ps):
                if _asks >= 240: break
                _asks += 1
                if _ask_hook(_p, offset=_off):
                    winner, _win_offset = _p, _off; break
            if winner is not None or _asks >= 240: break
        print(f"EP46 OPENING pass3 asks={_asks} winner={winner['window_id'] if winner else None}", flush=True)
    if winner is None:
        raise SystemExit(f"OPENING GATE FAIL FAST cue {ci}: no hook candidate passed "
                         f"exact hook storefront gate t={_t_asks} in top {len(cands)} CLIP order "
                         f"(excluded={sorted(_pin_excluded)}) - no vision/render burn")
    if assign[ci]["window_id"] != winner["window_id"]:
        _old = next(x for x in pool if x["window_id"]==assign[ci]["window_id"])
        _old["uses"] -= 1; asset_uses[_old["id"]] = asset_uses.get(_old["id"],1)-1
        winner["uses"] += 1; asset_uses[winner["id"]] = asset_uses.get(winner["id"],0)+1
        assign[ci].update({"asset":winner["id"],"window_id":winner["window_id"],"win":winner["win"],
            "win_start":winner["win_start"],"win_end":winner["win_end"],"title":winner["title"],
            "query":winner["query"],"asset_topic":winner.get("topic"),"fit":True,"metadata_fit":True})
    # loop25d steal repair: cap-blind pin may push window/asset over
    # cap; swap later non-hook cues to least-used eligible windows.
    _guard = 0
    while (winner["uses"] > cap or asset_uses.get(winner["id"], 0) > ASSET_CAP46) and _guard < 4:
        _guard += 1
        _victims = [j for j in range(15, len(assign))
                    if assign[j]["window_id"] == winner["window_id"]] or \
                   [j for j in range(15, len(assign)) if assign[j]["asset"] == winner["id"]]
        assert _victims, f"pin cap repair: no victim cue for {winner['window_id']}"
        _j = _victims[-1]
        _alts = [p for p in pool if p["uses"] < cap
                 and asset_uses.get(p["id"], 0) < ASSET_CAP46
                 and p["id"] not in (assign[_j-1]["asset"], assign[_j+1]["asset"] if _j+1 < len(assign) else None)
                 and p["id"] != winner["id"]]
        assert _alts, "pin cap repair: no alternative window"
        _alt = max(_alts, key=lambda p: (p.get("clip", 0), -p["uses"]))
        _oldj = next(x for x in pool if x["window_id"] == assign[_j]["window_id"])
        _oldj["uses"] -= 1; asset_uses[_oldj["id"]] = asset_uses.get(_oldj["id"], 1) - 1
        _alt["uses"] += 1; asset_uses[_alt["id"]] = asset_uses.get(_alt["id"], 0) + 1
        assign[_j].update({"asset": _alt["id"], "window_id": _alt["window_id"], "win": _alt["win"],
            "win_start": _alt["win_start"], "win_end": _alt["win_end"], "title": _alt["title"],
            "query": _alt["query"], "asset_topic": _alt.get("topic")})
        print(f"EP46 PIN CAP REPAIR cue {_j} -> {_alt['window_id']} winner_uses={winner['uses']} asset_uses={asset_uses.get(winner['id'],0)}", flush=True)
    assign[ci]["pinned_opening"] = True; PINNED[ci] = winner["window_id"]
    if _win_offset is not None:
        PINNED_OFFSET[ci] = _win_offset; assign[ci]["pinned_offset"] = _win_offset
        print("EP46 OPENING PINNED OFFSET", ci, _win_offset, flush=True)
    assert assign[ci-1]["asset"] != assign[ci]["asset"] if ci else True
    assert assign[ci]["asset"] != assign[ci+1]["asset"]
    print("EP46 OPENING PINNED", ci, winner["window_id"], flush=True)
    return ci
if EP=="46":
    # loop26b: pool opening gate failed top12/28/37/44 (51760169589/
    # 51764631863/51769308170/51773844827, all interior/document/golf).
    # Inject proven real 1952 Thrift Drugs storefront photo (533 Liberty
    # Ave, legible fascia) as slow pan segment, candidate #1; exact t=2
    # gate still verifies fail-closed before vision/render.
    _still_src=f"{B}/thrift-peak-1952.jpg"; _still_mp4=f"{W}/pool/thrift-peak-1952.mp4"
    if os.path.exists(_still_src) and not any(p["window_id"]=="thrift-peak-1952#0" for p in pool):
        run(["ffmpeg","-y","-v","error","-loop","1","-i",_still_src,"-t","36","-r","30",
             "-vf","scale=2560:1920,crop=1920:1080:x='(iw-ow)/2':y='max(0,(ih-oh)/2-t*3)',format=yuv420p",
             "-an","-c:v","libx264","-preset","veryfast","-crf","19",_still_mp4])
        pool.append({"id":"thrift-peak-1952","path":_still_mp4,"dur":36.0,
            "kw":keywords("thrift drug storefront pharmacy sign pittsburgh store"),
            "query":"store","title":"Thrift Drugs Pharmacy and Luncheonette 533 Liberty Ave Pittsburgh 1952 archival photo",
            "uses":0,"last":-99,"topic":"store","win":0,
            "window_id":"thrift-peak-1952#0","win_start":0.0,"win_end":30.0,
            "clip":-0.5,"clip_store":1.0})
        print("EP46 OPENING still injected thrift-peak-1952#0",flush=True)
    _pin_opening(); _pin_opening(target_ci=0); _pin_opening(target_ci=2)  # loop27 all hook cues
fit_n = sum(1 for x in assign if x["fit"])
json.dump(assign, open(f"{EV}/cue-assignments.json","w"), indent=1)
print(f"FIT {fit_n}/{len(assign)}", flush=True)


def seg_offset(asset_id, ci, pdur, seg_len, win=0, win_start=None, win_end=None):
    pdur = max(0.1, float(pdur or 0.1)); seg_len = max(0.1, min(float(seg_len or 0.1), pdur))
    bound = max(0.0, pdur - seg_len)  # hard clamp: offset+segment never past asset EOF
    if win_start is not None and win_end is not None:
        lo = float(win_start); hi = float(win_end) - seg_len
    else:
        lo = pdur*0.12; hi = pdur*0.85 - seg_len
    lo = min(max(lo, 0.0), bound); hi = min(max(hi, lo), bound)
    if EP=="46" and ci in PINNED_OFFSET:  # loop25c exact pinned segment
        return min(max(PINNED_OFFSET[ci], 0.0), bound)
    if EP=="46" and win_start is not None and win_end is not None:
        # loop22 midpoint segment; loop25 math lives in opening_gate so the
        # t=2 preflight frame == rendered frame by construction.
        return midpoint_offset(win_start, win_end, seg_len, pdur)
    h = int(hashlib.md5(f"{asset_id}:{ci}:{win}".encode()).hexdigest()[:8],16)
    return min(bound, lo + (h % 10000)/10000.0 * max(0.0, hi-lo))
# ---------- vision frame-check per cue (Burns footage seat, Ep46 loop6) ----------
# Sample the actual frame that will render for each cue, grid 5x5, Gemini vision
# verdict vs narration text. Reject/reassign mismatches + bad types (cartoon,
# talking-head interview, unrelated closeup, blank). Honest FIT = vision fit.
VISION = {"checked":0,"fit":0,"rounds":0,"mismatches":[],"incomplete":False}
if os.environ.get("VISION_CHECK") == "1":
    import base64, time
    from concurrent.futures import ThreadPoolExecutor
    def pool_by_window(a): return next(x for x in pool if x["window_id"]==a.get("window_id",a["asset"]))
    def cue_frame(ci):
        a = assign[ci]; p = pool_by_window(a); seg = max(0.8, a["e"]-a["s"])
        pdur = max(0.1, float(p.get("dur") or 0.1))
        off = seg_offset(p["id"], ci, pdur, seg, a.get("win",0), a.get("win_start"), a.get("win_end")) + seg/2
        fp = f"{W}/vframes/{ci:04d}.jpg"; os.makedirs(f"{W}/vframes", exist_ok=True)
        # clamped candidates only (< video EOF); stale frame from a prior
        # assignment/round must never be judged as this cue's frame
        cands = []
        # loop22 EP46: midpoint frame only; a fallback offset would judge a
        # frame that never renders. Extraction failure = frame_invalid/ban.
        for _o in ((off,) if EP=="46" else (off, pdur*0.5, pdur*0.3, pdur*0.15, 0.5)):
            _o = round(min(max(_o, 0.0), max(0.0, pdur-0.1)), 3)
            if _o not in cands: cands.append(_o)
        for _o in cands:
            try: os.remove(fp)
            except OSError: pass
            r = subprocess.run(["ffmpeg","-y","-v","error","-ss",str(_o),"-i",p["path"],
                            "-an","-vf","scale=384:216","-frames:v","1","-q:v","5",fp],
                           check=False, capture_output=True, text=True)
            if r.returncode == 0 and os.path.exists(fp) and os.path.getsize(fp) > 0:
                return fp
        try: os.remove(fp)
        except OSError: pass
        print("vframe invalid cue", ci, p["id"], "dur", round(pdur,2), "tried", cands, flush=True)
        return None
    def gemini_grid(grid_path, items):
        listing = "\n".join(f"{n}. cue {ci}: \"{assign[ci]['text']}\" (chapter topic: {assign[ci]['chapter_topic']})"
                            for n,ci in enumerate(items))
        prompt = ("You are a strict footage QC judge for a documentary about a Pittsburgh drugstore chain. "
          "The image is a 5x5 grid, cells numbered 0-24 left-to-right, top-to-bottom, each cell labeled with its number. "
          "For each numbered cell, compare the frame to its narration cue below. "
          "verdict 'bad' if the frame is a cartoon/animation, a talking-head interview, blank/black, a title card, "
          "or an unrelated closeup (coffee cup, person sick in bed, unrelated product/food/animal) unless the cue is about that. "
          "verdict 'mismatch' if the real scene shown does not plausibly illustrate the cue subject or its chapter setting "
          "(pharmacy/drugstore/store/street/office/sign/closing/customer). Era retail/street/pharmacy/office B-roll matching the chapter setting is 'fit'. "
          "'bad' for ANY legible named retail chain signage other than Thrift Drug (Blockbuster, Circuit City, Best Buy, Rainbow, United Science, Walgreens, CVS, Rite Aid, Eckerd, Walmart, Kmart, Sears), gravestone/cemetery, industrial smoke/skyline filler, factory machinery, "
          "house-only/lawn-only for store cues, cartoon, talking-head interview, title card, blank/black, playground/classroom unless cue is about that. "
          "HOOK RULE: cues 0, 1 and 2 are 'bad' unless the frame clearly shows a level, legible storefront or "
          "drugstore/store frontage filling the frame; interior, office, telephone, archive, crowd/street-traffic, "
          "tilted, soft-signage or closeup hook frames are 'bad' even if they match the chapter setting, and a "
          "passing hook 'seen' must include the word storefront. "
          "Return ONLY a JSON array: [{\"i\":number,\"v\":\"fit|mismatch|bad\",\"seen\":\"3-6 words\"}] for every cell.\n" + listing)
        body = json.dumps({"contents":[{"parts":[{"text":prompt},
            {"inlineData":{"mimeType":"image/jpeg","data":base64.b64encode(open(grid_path,"rb").read()).decode()}}]}],
            "generationConfig":{"temperature":0,"responseMimeType":"application/json"}}).encode()
        # loop25 shared least-used pool: rotate on 429/dead, all cooling =
        # return None -> cues requeue unchecked, never hammer, never ban.
        try:
            r = gemini_call("gemini-3.5-flash-lite", body)
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(txt)
        except Exception as ex:
            print("vision grid unavailable", str(ex)[:140], flush=True); return None
        if isinstance(parsed, dict):
            parsed = next((v for v in parsed.values() if isinstance(v, list)), [parsed])
        out = {}
        for x in parsed if isinstance(parsed, list) else []:
            if not isinstance(x, dict): continue
            try: _i = int(x.get("i"))
            except (TypeError, ValueError): continue
            if 0 <= _i < len(items) and x.get("v") is not None:
                out[_i] = {"v": x.get("v"), "seen": str(x.get("seen",""))}
        return out or None
    def vision_round(cue_ids):
        from PIL import Image, ImageDraw
        with ThreadPoolExecutor(max_workers=8) as ex: frames = list(ex.map(cue_frame, cue_ids))
        invalid = {ci for ci,fp in zip(cue_ids, frames) if not fp}
        verdicts = {}
        for g in range(0, len(cue_ids), 25):
            items = cue_ids[g:g+25]
            grid = Image.new("RGB",(1920,1080),(0,0,0)); dr = ImageDraw.Draw(grid)
            for n,ci in enumerate(items):
                fp = f"{W}/vframes/{ci:04d}.jpg"
                if ci not in invalid and os.path.exists(fp) and os.path.getsize(fp) > 0:
                    try:
                        with Image.open(fp) as _im: grid.paste(_im.convert("RGB").resize((384,216)), ((n%5)*384,(n//5)*216))
                    except Exception:
                        invalid.add(ci); print("vframe corrupt cue", ci, flush=True)
                dr.rectangle([(n%5)*384,(n//5)*216,(n%5)*384+44,(n//5)*216+26], fill=(255,0,0))
                dr.text(((n%5)*384+6,(n//5)*216+6), str(n), fill=(255,255,255))
            gp = f"{EV}/vision-grid-{g//25:03d}.jpg"; grid.save(gp, quality=82)
            res = gemini_grid(gp, items) if len(invalid.intersection(items)) < len(items) else None
            for n,ci in enumerate(items):
                if ci in invalid:
                    verdicts[ci] = {"v":"unchecked","seen":"frame_invalid"}; VISION["incomplete"] = True; continue
                raw = res.get(n) if isinstance(res, dict) else None
                if not isinstance(raw, dict) or raw.get("v") is None:
                    verdicts[ci] = {"v":"unchecked","seen":"api fail" if res is None else "missing verdict"}
                    VISION["incomplete"] = True
                else:
                    verdicts[ci] = {"v":raw.get("v"), "seen":str(raw.get("seen",""))}
            print("vision grid", g//25, "fit", sum(1 for ci in items if str(verdicts.get(ci,{}).get("v","")).lower()=="fit"),
                  "/", len(items), "unchecked", sum(1 for ci in items if verdicts.get(ci,{}).get("v")=="unchecked"), flush=True)
        return verdicts
    banned = {ci:set() for ci in range(len(assign))}; banned_cue_windows = {ci:set() for ci in range(len(assign))}; banned_windows = set(); asset_strikes={}; banned_assets=set()  # loop17b
    fit_windows=set(); bad_windows=set(); asset_bad={}; hook_fit_windows=set()  # loop25 proven storefront windows  # loop19 proven windows; loop21 per-asset bad count (all mismatch/bad, not only bad-class strikes)
    BADCLASS46=re.compile(r"talking|interview|cartoon|animated|animation|title card|text overlay|blank|black screen|dark frame|kitchen|cooking|dining|living room|bedroom|eating|factory|machinery|industrial|grave|cemetery|map graphic|document|certificate|form graphic|abstract|classroom|chalkboard|explosion|telephone",re.I)  # loop21: explosion/telephone seen bad cues528/719 run51703324233
    pending = list(range(len(assign)))
    for rnd in range(32):  # loop26: was 20 (loop25 run fit981/984, 3 bad at round20 break); loop21: was 12; run51703324233 tail 3 bad at round12 break-before-reassign = guaranteed assert fail. Extra rounds only run while bad/requeue remain (tail grids are 1x25)
        VISION["rounds"] = rnd+1
        verdicts = vision_round(pending)
        bad = []; requeue = []; frame_invalid = set()
        for ci in pending:
            raw = verdicts.get(ci)
            if not isinstance(raw, dict): raw = {"v":"unchecked","seen":"malformed verdict"}
            v = str(raw.get("v") or "unchecked").strip().lower()
            v = {"fits":"fit","fitting":"fit","ok":"fit","good":"fit","mismatched":"mismatch","badfit":"bad"}.get(v,v)
            if v not in ("fit","mismatch","bad","unchecked"): v="unchecked"
            _seen = str(raw.get("seen",""))
            # loop25 deterministic hook override (run51743615775): generic
            # vision called 'man on telephone in office' fit at cue1/t=2 and
            # BADCLASS only fired on mismatch/bad, so the storefront gate
            # failed only AFTER render. Hook fit requires affirmative
            # storefront seen; anything else is bad + window-banned below.
            if EP=="46" and hook_verdict(ci, v, _seen) != v:  # loop29: pinned cues NOT exempt (51796893095 cue2 interior fit)
                print(f"EP46 HOOK OVERRIDE cue {ci} fit->bad seen={_seen!r} window={assign[ci]['window_id']} pinned={ci in PINNED}", flush=True)
                v="bad"
            verdicts[ci] = {"v":v,"seen":_seen}; assign[ci]["vision"] = v; assign[ci]["vision_seen"] = _seen
            if v=="fit":
                fit_windows.add(assign[ci]["window_id"])  # loop19 proven-good segment
                if EP=="46" and is_hook_storefront(_seen): hook_fit_windows.add(assign[ci]["window_id"])  # loop26: ANY cue storefront-fit proves window (was ci<3 only; cue1 starved: sole hook window asset-adjacent to cues0/2)
            elif v=="bad": bad_windows.add(assign[ci]["window_id"])  # loop19 proven bad-type segment: never reassign anyone into it
            if v == "unchecked" and _seen == "frame_invalid":
                frame_invalid.add(ci); bad.append(ci)  # skip/reassign: this window yields no valid frame
                banned_windows.add(assign[ci]["window_id"])
            elif v == "unchecked":
                requeue.append(ci)  # api/missing verdict: requeue as-is, never ban/reassign on no evidence
            elif v in ("mismatch","bad"):
                bad.append(ci); asset_bad[assign[ci]["asset"]]=asset_bad.get(assign[ci]["asset"],0)+1  # loop21
                if (EP=="46" and ci<3) or BADCLASS46.search(_seen) or re.search(r"smoke|tombstone|graveyard|circuit city|blockbuster|best buy|geek squad|walgreens|rite aid|revco|eckerd|phar-mor|walmart|kmart|sears|rainbow|united science", _seen.lower()):
                    banned_windows.add(assign[ci]["window_id"])  # window-ban bad-class segment
                    _a=assign[ci]["asset"]; asset_strikes[_a]=asset_strikes.get(_a,0)+1
                    if asset_strikes[_a]>=3: banned_assets.add(_a)  # loop17 pool preservation  # repeat bad-class asset: ban whole asset
        # loop22: fit sharers STAY. With the deterministic midpoint segment a
        # fit sharer was proven fit on the exact frame that renders, so
        # evacuating it (loop21) only destroys proven fit and capacity. A
        # banned window blocks only NEW assignments (every reassign tier
        # hard-excludes banned_windows); non-fit sharers are already in bad.
        _fit_sharers=[ci for ci in range(len(assign)) if EP=="46" and assign[ci]["window_id"] in banned_windows and assign[ci].get("vision")=="fit" and ci not in bad] if EP=="46" else []
        if _fit_sharers:
            print(f"EP46 banned-window fit sharers stay {len(_fit_sharers)} cues {_fit_sharers[:20]} (banned = no new assignments)", flush=True)
        print(f"vision round {rnd+1}: checked {len(pending)} bad {len(bad)} requeue_unchecked {len(requeue)} frame_invalid {len(frame_invalid)}", flush=True)
        # loop25 pin protection: pinned opening cue never enters generic
        # reassign tiers; rerun exact-t2 candidate loop excluding it.
        _pinned_bad, bad = partition_bad(bad, PINNED)
        _pin_reassigned = []
        for ci in _pinned_bad:
            _pin_excluded.add(PINNED[ci]); banned_windows.add(PINNED[ci])
            print(f"EP46 PINNED cue {ci} vision-bad {PINNED[ci]}: rerun opening loop excl {sorted(_pin_excluded)}", flush=True)
            _pin_opening(target_ci=ci)  # loop27
            assign[ci]["vision"] = "unchecked"; assign[ci]["vision_seen"] = "pinned rerun"
            _pin_reassigned.append(ci)
        if EP=="46": print(f"EP46 REASSIGN CAPACITY strike_assets={len(banned_assets)} fit_windows={len(fit_windows)} bad_windows={len(bad_windows)} banned_windows={len(banned_windows)}", flush=True)  # loop19
        VISION.update({"checked":sum(1 for a in assign if a.get("vision") in ("fit","mismatch","bad")),
                       "fit":sum(1 for a in assign if a.get("vision")=="fit"),"rounds":rnd+1,
                       "bad_round":len(bad),"requeue_unchecked":len(requeue),"frame_invalid":len(frame_invalid),
                       "banned_windows":len(banned_windows),
                       "banned_windows_assigned":sum(1 for a in assign if a["window_id"] in banned_windows and a.get("vision")!="fit"),  # loop22 non-fit only; fit sharers stay
                       "banned_windows_assigned_fit":sum(1 for a in assign if a["window_id"] in banned_windows and a.get("vision")=="fit"),
                       "mismatches":[{"cue":a["cue"],"asset":a["asset"],"window_id":a["window_id"],"v":a.get("vision"),"seen":a.get("vision_seen","")} for a in assign if a.get("vision") in ("mismatch","bad")][:80],
                       # loop18: strike asset = no NEW assignments; its already
                       # vision-fit windows stay. banned_assets (final, below)
                       # = strike assets with 0 assignments. No inconsistency.
                       "strike_assets_no_new":sorted(banned_assets),
                       "strike_assets_still_assigned_cues":sum(1 for a in assign if a["asset"] in banned_assets)})
        json.dump(VISION, open(f"{EV}/vision-check.json","w"), indent=1)  # loop17b interim evidence
        json.dump(assign, open(f"{EV}/cue-assignments.json","w"), indent=1)
        if (not bad and not requeue and not _pin_reassigned) or rnd == 31: break  # loop26 rounds32; loop25 pinned recheck
        # reassign bad cues: next-best metadata fit, not banned, not adjacent-equal, cap-aware
        reassigned = []
        _vacated = {}; _order = list(bad)
        if EP=="46" and bad:
            # loop22 vacate-all-bad FIRST: every bad cue releases its window/asset
            # slot before any reassign, so bad neighbours neither block adjacent0
            # nor hold cap15/cap25 slots the hardest cues need. Fit cues untouched.
            for ci in bad:
                _old = pool_by_window(assign[ci]); _vacated[ci] = dict(assign[ci])
                _old["uses"] -= 1; asset_uses[assign[ci]["asset"]] = asset_uses.get(assign[ci]["asset"],1)-1
                banned_cue_windows[ci].add(assign[ci]["window_id"])
                assign[ci].update({"asset":None,"window_id":None,"win":None,"win_start":None,"win_end":None})
            # loop23 counter resync (run51724871556): recount asset/window uses
            # from assign itself after vacate, so no increment path can drift
            # from the assignments the pre-render gate recounts.
            asset_uses.clear()
            for p in pool: p["uses"] = 0
            for a in assign:
                if a["asset"] is None: continue
                asset_uses[a["asset"]] = asset_uses.get(a["asset"],0)+1
                pool_by_window(a)["uses"] += 1
            assert all(v <= ASSET_CAP46 for v in asset_uses.values()), f"asset cap exceeded after vacate round {rnd+1}: {sorted(asset_uses.items(),key=lambda x:-x[1])[:3]}"
            assert all(p["uses"] <= cap for p in pool), f"window cap exceeded after vacate round {rnd+1}"
            # loop22 capacity proof after vacate (necessary condition, fail-closed):
            # bad cues can only land in non-banned windows under window cap15 and
            # asset cap25; adjacent0/per-cue bans only shrink this further.
            _win_slots=sum(max(0,cap-p["uses"]) for p in pool if p["window_id"] not in banned_windows)
            _asset_slots=sum(max(0,ASSET_CAP46-asset_uses.get(a,0)) for a in {p["id"] for p in pool})
            _fit_slots=sum(max(0,cap-p["uses"]) for p in pool if p["window_id"] in fit_windows and p["window_id"] not in bad_windows and p["window_id"] not in banned_windows)
            print(f"EP46 CAPACITY PROOF round={rnd+1} bad_vacated={len(bad)} window_slots={_win_slots} asset_slots={_asset_slots} proven_fit_slots={_fit_slots} fit_windows={len(fit_windows)} banned_windows={len(banned_windows)} gates asset25/window15/adjacent0", flush=True)
            assert min(_win_slots,_asset_slots) >= len(bad), f"capacity proof FAIL round {rnd+1}: bad={len(bad)} window_slots={_win_slots} asset_slots={_asset_slots} proven_fit_slots={_fit_slots} (deepen pool, fail-closed)"
            # loop22 hardest first: fewest proven-fit same-topic candidates, then
            # fewest candidates at all, then bad before mismatch, then cue order.
            # Scarce-topic cues claim proven slots before easy cues consume them.
            def _hard46(ci):
                _ct=assign[ci]["chapter_topic"]; _same=0; _any=0
                for p in pool:
                    if p["window_id"] in banned_windows or p["window_id"] in banned_cue_windows[ci]: continue
                    if p["uses"] >= cap or asset_uses.get(p["id"],0) >= ASSET_CAP46: continue
                    if ci>0 and assign[ci-1]["asset"]==p["id"]: continue
                    if ci+1<len(assign) and assign[ci+1]["asset"]==p["id"]: continue
                    _any+=1
                    if p["window_id"] in fit_windows and p["window_id"] not in bad_windows and p.get("topic")==_ct: _same+=1
                return (_same,_any,0 if _vacated[ci].get("vision")=="bad" else 1,ci)
            _order = sorted(bad, key=_hard46)
            print(f"EP46 REASSIGN hardest-first order {_order[:20]}", flush=True)
        for ci in _order:
            # loop18: hook cues reassign too (hook criteria in _reassign_best topic filter ci<15)
            _cur = _vacated.get(ci, assign[ci]); _cur_asset = _cur["asset"]; _cur_window = _cur["window_id"]
            _old = pool_by_window(_cur)
            if rnd < 2 and _cur_asset not in banned_assets and not BADCLASS46.search(str(_cur.get("vision_seen",""))) and (_cur_window not in banned_windows or ci in frame_invalid) and (EP!="46" or ci not in _vacated or asset_uses.get(_cur_asset,0) < ASSET_CAP46):
                # segment-window deepen: same asset, different distinct window, cap-aware;
                # loop22 never-bad + CLIP>=0 only (midpoint frame is the judged frame)
                # loop23 asset-cap gate (run51724871556 root cause): vacate-all
                # freed this asset's bad slots, hardest-first tiers refilled it
                # to cap25, then this same-asset tier incremented unchecked to
                # 29 (Shopping1957) / 26 / 26 and died pre-render after vision
                # 983/983. At cap, fall through to capped _reassign_best tiers.
                _alt = [p for p in pool if p["id"]==_cur_asset and p["window_id"]!=_cur_window
                        and p["window_id"] not in banned_windows and p["window_id"] not in bad_windows
                        and p["window_id"] not in banned_cue_windows[ci] and p["uses"] < cap and p.get("clip",0) >= 0
                        and (ci>=3 or p.get("topic") in HOOK_TOPICS)]  # loop25 hook topic hard
                if _alt and (ci==0 or assign[ci-1]["asset"]!=_cur_asset) and (ci+1>=len(assign) or assign[ci+1]["asset"]!=_cur_asset):
                    _new = max(_alt, key=lambda x:((x["window_id"] in hook_fit_windows) if ci<3 else (x["window_id"] in fit_windows), (x["window_id"] not in bad_windows), x.get("clip_store",0) if ci<3 else x.get("clip",0), -x["uses"]))  # loop25 hook: proven-storefront, then clip_store
                    banned_cue_windows[ci].add(_cur_window); _new["uses"] += 1
                    if ci in _vacated: asset_uses[_new["id"]] = asset_uses.get(_new["id"],0)+1
                    else: _old["uses"] -= 1
                    assign[ci].update({"asset":_new["id"],"win":_new["win"],"window_id":_new["window_id"],"fit":False,
                                       "win_start":_new["win_start"],"win_end":_new["win_end"],
                                       "title":_new["title"],"query":_new["query"],"asset_topic":_new.get("topic")})
                    reassigned.append(ci); continue
            banned[ci].add(_cur_asset); banned_cue_windows[ci].add(_cur_window)  # loop17b: global ban only bad-class/frame_invalid above
            if ci not in _vacated:
                _old["uses"] -= 1; asset_uses[_cur_asset] = asset_uses.get(_cur_asset,1)-1
            # loop17b tiered search: relax soft prefs only; cap15 + bad-class window bans hard in all tiers
            def _reassign_best(_asset_cap,_allow_adjacent,_allow_banned_assets,_allow_cue_asset,_topic_filter,_proven_fit_only=False,_tail=False,_same_topic=False,_never_bad=False):
                _ck = keywords(assign[ci]["text"]); _ct = assign[ci]["chapter_topic"]; _best=None
                for p in pool:
                    if p["window_id"] in banned_windows or p["window_id"] in banned_cue_windows[ci]: continue  # loop20: bad_windows NOT hard-excluded: bad verdict is cue+offset-specific (49 windows both fit+bad in run51695865059 ev); hard ban left <=121/371 windows. Bad-class windows stay hard-banned via banned_windows; per-cue ban hard; reassigned cue rechecked next round
                    if _proven_fit_only and p["window_id"] not in fit_windows: continue  # loop19 strike tier: proven-fit windows only
                    if _never_bad and p["window_id"] in bad_windows: continue  # loop22 proven tier: never judged bad
                    if _same_topic and ci<3 and p.get("topic") not in HOOK_TOPICS: continue  # loop25 hook topics, not chapter store-only
                    if _same_topic and ci>=3 and p.get("topic") != _ct: continue  # loop22 proven-fit SAME topic as chapter
                    if ci<3 and p["window_id"] in bad_windows: continue  # loop25 hook never-bad hard, every tier
                    if _tail and (p["window_id"] not in fit_windows or p["window_id"] in bad_windows or p.get("clip",0) < 0 or p.get("topic") not in ("pharmacy","store","shelf","customer","closing","counter","sign")): continue  # loop21 tail exploit: proven-fit, never-bad, CLIP>=0, retail topic only
                    if not _allow_cue_asset and p["id"] in banned[ci]: continue
                    if not _allow_banned_assets and p["id"] in banned_assets: continue
                    if EP=="46" and asset_uses.get(p["id"],0) >= _asset_cap: continue
                    if not _allow_adjacent and ci>0 and assign[ci-1]["asset"]==p["id"]: continue
                    if not _allow_adjacent and ci+1<len(assign) and assign[ci+1]["asset"]==p["id"]: continue
                    if p["uses"] >= cap: continue
                    if EP=="46" and ci < 3 and p.get("topic") not in HOOK_TOPICS: continue  # loop25 hook topic hard in EVERY tier (cue2 street-crowd root)
                    if _topic_filter and EP=="46" and ci < 15 and p.get("topic") not in HOOK_TOPICS: continue
                    overlap = len(_ck & p["kw"])
                    topic_hit = bool(p.get("topic") and (p["topic"] in _ck or TOPIC_KW.get(p["topic"],set()) & _ck))
                    score = (300 if ci<3 and p["window_id"] in hook_fit_windows else 0) + (p.get("clip_store",0)*2000 if ci<3 else 0) + overlap*9 + (30 if topic_hit else 0) + (35 if p.get("topic")==_ct and (topic_hit or overlap) else 12 if p.get("topic")==_ct else 0) - (28 if _ct in ("office","closing","counter") and p.get("topic")==_ct and not topic_hit and not overlap else 0) - p["uses"]*2.2 - asset_uses.get(p["id"],0)*2.0 + p.get("clip",0)*900 - ASSET_PRIOR46.get(p["id"],0) + (120 if p["window_id"] in fit_windows else 0) - (80 if p["window_id"] in bad_windows else 0) - (40 if p["id"] in banned_assets else 0) - asset_strikes.get(p["id"],0)*8 - min(asset_bad.get(p["id"],0),10)*10  # loop20 CLIP900/proven-fit120/bad-window-80 soft; loop21 asset bad-count penalty (Houseint1954/StoryWit1950 repeat-bad tail)
                    if _best is None or score>_best[0]: _best=(score,p,overlap,topic_hit)
                return _best
            def _donor_steal46():
                # loop26 donor cap-relief steal (late tail only, caller-gated):
                # proven-fit/storefront windows the tail needs are cap-full
                # (window15/asset25, loop25 ev: 15 windows at15, 24 assets
                # at25) held by fit donor cues. Move one fit donor to another
                # proven-fit never-bad window with slack (donor rechecked next
                # round, old window per-cue banned for donor = no ping-pong);
                # tail takes donor slot, window/asset counts net unchanged,
                # so cap15/cap25/adjacent0/banned gates all still hold.
                _retail=("pharmacy","store","shelf","customer","closing","counter","sign")
                _ck = keywords(assign[ci]["text"]); _pick=None
                for p in pool:
                    if p["window_id"] in banned_windows or p["window_id"] in banned_cue_windows[ci] or p["window_id"] in bad_windows: continue
                    if ci<3:
                        if p["window_id"] not in hook_fit_windows or p.get("topic") not in HOOK_TOPICS: continue
                    elif p["window_id"] not in fit_windows or p.get("topic") not in _retail or p.get("clip",0) < 0: continue
                    if p["uses"] < cap and asset_uses.get(p["id"],0) < ASSET_CAP46: continue  # steal only cap-blocked slots
                    if ci>0 and assign[ci-1]["asset"]==p["id"]: continue
                    if ci+1<len(assign) and assign[ci+1]["asset"]==p["id"]: continue
                    for di in range(3,len(assign)):
                        _d=assign[di]
                        if di in bad or di in reassigned or di in PINNED or abs(di-ci)<=1: continue
                        if _d.get("vision")!="fit" or _d["window_id"]!=p["window_id"]: continue
                        _dk=keywords(_d["text"])
                        for q in pool:
                            if q["window_id"]==p["window_id"] or q["window_id"] not in fit_windows: continue
                            if q["window_id"] in banned_windows or q["window_id"] in bad_windows or q["window_id"] in banned_cue_windows[di]: continue
                            if q.get("clip",0) < 0 or (q.get("topic") not in _retail and q.get("topic")!=_d["chapter_topic"]): continue
                            if q["uses"] >= cap: continue
                            if asset_uses.get(q["id"],0) >= ASSET_CAP46: continue  # donor+tail net: q asset +1 (tail joins p asset, donor leaves it)
                            if di>0 and assign[di-1]["asset"]==q["id"]: continue
                            if di+1<len(assign) and assign[di+1]["asset"]==q["id"]: continue
                            _score=(p.get("clip_store",0)*2000 if ci<3 else p.get("clip",0)*900)+len(_ck&p["kw"])*9+q.get("clip",0)*900+len(_dk&q["kw"])*9+(35 if q.get("topic")==_d["chapter_topic"] else 0)-q["uses"]*2.2-asset_uses.get(q["id"],0)*2.0
                            if _pick is None or _score>_pick[0]: _pick=(_score,p,di,q)
                if _pick is None: return None
                _score,p,di,q=_pick; _d=assign[di]
                p["uses"]-=1; asset_uses[p["id"]]=asset_uses.get(p["id"],1)-1  # donor out; best-handling below adds tail back (net 0)
                q["uses"]+=1; asset_uses[q["id"]]=asset_uses.get(q["id"],0)+1
                banned_cue_windows[di].add(p["window_id"])
                _d.update({"asset":q["id"],"window_id":q["window_id"],"win":q["win"],"win_start":q["win_start"],"win_end":q["win_end"],
                           "title":q["title"],"query":q["query"],"asset_topic":q.get("topic"),"fit":False,
                           "vision":"unchecked","vision_seen":f"loop26 donor steal for cue {ci}"})
                reassigned.append(di)  # donor rechecked next round
                print(f"EP46 DONOR STEAL round={rnd+1} tail_cue={ci} window={p['window_id']} donor_cue={di} donor_to={q['window_id']}", flush=True)
                _ov=len(_ck&p["kw"])
                return (_score,p,_ov,bool(p.get("topic") and (p["topic"] in _ck or TOPIC_KW.get(p["topic"],set()) & _ck)))
            # loop20 HARD in every tier: asset<=25, window<=15, adjacent0, no
            # banned (bad-class) window, per-cue ban. Run51695865059 round2:
            # strike=39/65 assets -> non-strike capacity 26*25=650 < 983 cues;
            # bad_windows=250/371 hard-excluded -> exhausted cue257. Strike
            # heuristic + cue-specific bad verdicts must not shrink pool below
            # feasible: tiers prefer non-strike, then strike via proven-fit,
            # then strike via any non-banned window (scored -40-8/strike,
            # bad-window -80). Vision recheck next round is the gate.
            # loop21 tail-first: run51703324233 rounds10-12 stuck 3 bad on
            # clip-negative suburbs/closing windows (Houseint1954#4/#8 clip
            # -0.035, StoryWit1950#3 -0.021) because tier1 preferred any
            # unexplored non-strike window over proven-fit strike windows.
            # Late/small tail: proven-fit+never-bad+CLIP>=0+retail first
            # (strike heuristic yields to window evidence; hard gates --
            # asset<=25/window<=15/adjacent0/banned-window/per-cue -- unchanged,
            # recheck next round). Falls through to loop20 tiers if none.
            # loop22 first tier every round: proven-fit, never-bad, same-topic
            # windows (hard gates asset25/window15/adjacent0/banned/per-cue in
            # every tier; strike assets allowed here, window evidence wins).
            # Falls through to loop21 tail / loop20 tiers only if none exists.
            best = _reassign_best(ASSET_CAP46,False,True,True,True,_proven_fit_only=True,_same_topic=True,_never_bad=True) if EP=="46" else None
            if not best: best = _reassign_best(ASSET_CAP46,False,True,True,False,_tail=True) if EP=="46" and (rnd>=4 or len(bad)<=30) else None
            if EP=="46" and not best and (rnd>=4 or len(bad)<=30): best = _donor_steal46()  # loop26 late-tail cap-relief before unproven tiers
            if not best: best = _reassign_best(ASSET_CAP46,False,False,False,True)
            if EP=="46" and not best: best = _reassign_best(ASSET_CAP46,False,False,True,False)
            if EP=="46" and not best: best = _reassign_best(ASSET_CAP46,False,True,True,False,_proven_fit_only=True)
            if EP=="46" and not best: best = _reassign_best(ASSET_CAP46,False,True,True,False)
            assert EP!="46" or best, f"vision reassign exhausted at cue {ci} (assetcap25/windowcap15/adjacent/banned-window fail-closed, deepen pool) strike_assets={len(banned_assets)} fit_windows={len(fit_windows)} bad_windows={len(bad_windows)} banned_windows={len(banned_windows)} pool_windows={len(pool)}"
            if best:
                _,p,overlap,topic_hit = best; p["uses"]+=1; asset_uses[p["id"]] = asset_uses.get(p["id"],0)+1
                assign[ci].update({"asset":p["id"],"window_id":p["window_id"],"win":p["win"],
                                   "win_start":p["win_start"],"win_end":p["win_end"],
                                   "title":p["title"],"query":p["query"],"overlap":overlap,
                                   "asset_topic":p.get("topic"),"metadata_fit":overlap>=1 or topic_hit or p.get("topic")==assign[ci]["chapter_topic"],"fit":False})
                reassigned.append(ci)
        if EP=="46" and bad:
            # loop23 prevention gate: recount final assignments this round and
            # require counters to match exactly; fail in-round, never after
            # vision/infomercial at the pre-render assert (run51724871556).
            from collections import Counter as _C23
            _ac23=_C23(a["asset"] for a in assign if a["asset"] is not None)
            _wc23=_C23(a["window_id"] for a in assign if a["window_id"] is not None)
            assert max(_ac23.values()) <= ASSET_CAP46, f"asset cap exceeded round {rnd+1}: {_ac23.most_common(3)} > {ASSET_CAP46}"
            assert max(_wc23.values()) <= cap, f"window cap exceeded round {rnd+1}: {_wc23.most_common(3)} > {cap}"
            assert {k:v for k,v in asset_uses.items() if v} == dict(_ac23), f"asset_uses drift round {rnd+1}"
            assert all(p["uses"] == _wc23.get(p["window_id"],0) for p in pool), f"window uses drift round {rnd+1}"
            print(f"EP46 CAP PROOF round={rnd+1} reassigned={len(reassigned)} max_per_asset={max(_ac23.values())}/{ASSET_CAP46} max_per_window={max(_wc23.values())}/{cap} counters=recount", flush=True)
        # only reassigned cues + unchecked requeues go to next round; unreassigned
        # bad (forced opening / exhausted) stays as its verdict for the gate below
        pending = list(dict.fromkeys(reassigned + _pin_reassigned + requeue))
        if not pending: break
    VISION["checked"] = sum(1 for a in assign if a.get("vision") in ("fit","mismatch","bad"))
    VISION["fit"] = sum(1 for a in assign if a.get("vision")=="fit")
    VISION["mismatches"] = [{"cue":a["cue"],"t":a["s"],"text":a["text"][:80],"asset":a["asset"],
                             "v":a.get("vision"),"seen":a.get("vision_seen","")}
                            for a in assign if a.get("vision") in ("mismatch","bad")][:80]
    for a in assign: a["fit"] = (a.get("vision")=="fit")  # loop18: fit == vision fit, metadata_fit separate
    _assigned_assets={a["asset"] for a in assign}
    VISION["strike_assets_no_new"]=sorted(banned_assets)
    VISION["strike_assets_still_assigned_cues"]=sum(1 for a in assign if a["asset"] in banned_assets)
    VISION["banned_assets"]=sorted(banned_assets-_assigned_assets)  # truly banned = 0 assigned
    VISION["banned_windows_assigned"]=sum(1 for a in assign if a["window_id"] in banned_windows and a.get("vision")!="fit")  # loop22 fit sharers stay
    VISION["banned_windows_assigned_fit"]=sum(1 for a in assign if a["window_id"] in banned_windows and a.get("vision")=="fit")
    json.dump(VISION, open(f"{EV}/vision-check.json","w"), indent=1)  # loop21 dump BEFORE assert: failure evidence was stale mismatches=[]
    json.dump(assign, open(f"{EV}/cue-assignments.json","w"), indent=1)
    assert VISION["banned_windows_assigned"]==0, f"banned window assigned to non-fit cue n={VISION['banned_windows_assigned']} cues={[a['cue'] for a in assign if a['window_id'] in banned_windows and a.get('vision')!='fit'][:20]} fit={VISION['fit']}/{len(assign)} rounds={VISION['rounds']}"
    _unchecked = [a["cue"] for a in assign if a.get("vision") not in ("fit","mismatch","bad")]
    VISION["unchecked"] = len(_unchecked); VISION["incomplete"] = bool(_unchecked)
    json.dump(VISION, open(f"{EV}/vision-check.json","w"), indent=1)
    json.dump(assign, open(f"{EV}/cue-assignments.json","w"), indent=1)
    print(f"VISION FIT {VISION['fit']}/{len(assign)} checked {VISION['checked']} unchecked {len(_unchecked)} incomplete {VISION['incomplete']}", flush=True)
    if _unchecked:
        raise SystemExit(f"VISION GATE FAIL incomplete: unchecked {len(_unchecked)}/{len(assign)} cues {_unchecked[:20]} "
                         f"(api/missing/frame_invalid after {VISION['rounds']} rounds) - fail-closed, no render")
    if EP=="46":
        # loop25 prevention gate: t2-storefront criteria proven on the exact
        # midpoint frames BEFORE render, never discovered post-render again.
        _hook_bad=[a["cue"] for a in assign[:3] if a.get("vision")!="fit" or not is_hook_storefront(a.get("vision_seen",""))]
        assert not _hook_bad, f"EP46 HOOK GATE FAIL pre-render cues {_hook_bad} seen={[assign[i].get('vision_seen') for i in range(3)]} windows={[assign[i]['window_id'] for i in range(3)]}"
        print("EP46 HOOK GATE PASS pre-render cues0-2",[assign[i]["window_id"] for i in range(3)],
              [assign[i].get("vision_seen") for i in range(3)],flush=True)

# ---------- render visual segments in cue order + infomercial mid-episode ----------
_inf_dur0 = dur(f"{W}/infomercial.mp4"); _own = min(38.0, max(10.0,_inf_dur0-20))
run(["ffmpeg","-y","-v","error","-i",f"{W}/infomercial.mp4","-filter_complex",
     # loop18: cover burned-in "CHECK MY COMPANY - $49" banner (top-left) with
     # free-Scorecard-first banner matching narration/description CTA
     f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p,"
     f"drawbox=x=36:y=28:w=900:h=64:color=black@0.92:t=fill,"
     f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='FREE COLLAPSE SCORECARD - LINK IN DESCRIPTION':x=52:y=44:fontsize=34:fontcolor=white,split=2[main][own];"
     f"[own]trim=start={_own}:end={_own+15},setpts=PTS-STARTPTS,crop=1920:886:0:0,scale=1920:1080[head];"
     f"[main]trim=start=15,setpts=PTS-STARTPTS[tail];[head][tail]concat=n=2:v=1:a=0[v]",
     "-map","[v]","-an","-c:v","libx264","-preset","veryfast","-crf","19",f"{W}/inf-norm.mp4"])
print("infomercial owner-first head from", _own, "dur", _inf_dur0, flush=True)
INF_DUR = dur(f"{W}/inf-norm.mp4"); OWNER_HEAD_SRC = _own
# loop12: video-only head swap; original audio taken untouched below
assert abs(INF_DUR-_inf_dur0) < 0.6, f"inf video dur {INF_DUR} != source {_inf_dur0}"
if EP=="46":
    assert abs(insert_at-1196.1) < 6.0, f"insert_at {insert_at} != packet 1196.1 (loop24 refined anchor, packet drift +3-4s)"
    assert abs(INF_DUR-81.5) < 2.0, f"inf dur {INF_DUR} != 81.5"
os.makedirs(f"{W}/segs", exist_ok=True)
seg_files = []; use_count = {}
def seg_offset(asset_id, ci, pdur, seg_len, win=0, win_start=None, win_end=None):
    pdur = max(0.1, float(pdur or 0.1)); seg_len = max(0.1, min(float(seg_len or 0.1), pdur))
    bound = max(0.0, pdur - seg_len)  # hard clamp: offset+segment never past asset EOF
    if win_start is not None and win_end is not None:
        lo = float(win_start); hi = float(win_end) - seg_len
    else:
        lo = pdur*0.12; hi = pdur*0.85 - seg_len
    lo = min(max(lo, 0.0), bound); hi = min(max(hi, lo), bound)
    if EP=="46" and ci in PINNED_OFFSET:  # loop25c exact pinned segment
        return min(max(PINNED_OFFSET[ci], 0.0), bound)
    if EP=="46" and win_start is not None and win_end is not None:
        # loop22 midpoint segment; loop25 math lives in opening_gate so the
        # t=2 preflight frame == rendered frame by construction.
        return midpoint_offset(win_start, win_end, seg_len, pdur)
    h = int(hashlib.md5(f"{asset_id}:{ci}:{win}".encode()).hexdigest()[:8],16)
    return min(bound, lo + (h % 10000)/10000.0 * max(0.0, hi-lo))
# loop30 (51812299848 cue490 0.161s sliver seg fail): snap insert to
# cue boundary when split leaves <0.4s piece; downstream audio/caption
# math all uses snapped insert_at. Fail-closed gates unchanged.
_ins0 = insert_at; insert_at = snap_insert(insert_at, split_cues)
if insert_at != _ins0: print("EP46 INSERT SNAPPED", _ins0, "->", insert_at, flush=True)
# timeline pieces: cues split at insert_at
pieces = []
for ci,c in enumerate(split_cues):
    s, e = c["s"], max(c["e"], c["s"]+0.8)
    if s < insert_at < e:
        pieces.append((s, insert_at, ci)); pieces.append(("INF", None, None)); pieces.append((insert_at, e, ci))
    else:
        if pieces and s >= insert_at and not any(p[0]=="INF" for p in pieces):
            pieces.append(("INF", None, None))
        pieces.append((s, e, ci))
if not any(p[0]=="INF" for p in pieces): pieces.append(("INF",None,None))
# fill gaps: extend each piece to next piece start (narration timeline)
tl = []
for i,p in enumerate(pieces):
    if p[0] == "INF": tl.append(p); continue
    s, e, ci = p
    nxt = None
    for q in pieces[i+1:]:
        if q[0] != "INF": nxt = q[0]; break
    if nxt is not None and nxt > e: e = nxt
    if i == 0: s = 0.0
    tl.append((s, e, ci))
if EP=="46":
    _wc={}
    for a in assign: _wc[a["window_id"]] = _wc.get(a["window_id"],0)+1
    assert len(assign) == len(split_cues), f"assign {len(assign)} != cues {len(split_cues)}"
    assert len(_wc) >= 69, f"distinct windows {len(_wc)} < 69 for {len(assign)} cues"
    assert max(_wc.values()) <= 15, f"window cap exceeded {max(_wc.values())} > 15"
    assert not any(a["asset"] in BAN46 for a in assign), "banned asset assigned pre-render"
    from collections import Counter as _Counter
    _ac=_Counter(a["asset"] for a in assign)
    assert max(_ac.values())<=ASSET_CAP46, f"asset cap exceeded {max(_ac.values())} > {ASSET_CAP46} {_ac.most_common(3)}"
    assert all(assign[i]["asset"]!=assign[i+1]["asset"] for i in range(len(assign)-1)), "adjacent repeat pre-render"
    if VISION["checked"]: assert sum(1 for a in assign if a["fit"])==VISION["fit"], "fit != vision fit"
    print(f"EP46 ASSET CAP PROOF max_per_asset={max(_ac.values())} cap={ASSET_CAP46} adjacent=0 distinct_assets={len(_ac)}",flush=True)
    print(f"EP46 CAP PROOF pre-render cues={len(assign)} distinct_windows={len(_wc)} max_per_window={max(_wc.values())} cap=15 windows_available={len(pool)}", flush=True)
for i,(s,e,ci) in enumerate(tl):
    out = f"{W}/segs/{i:04d}.mp4"
    if s == "INF":
        run(["ffmpeg","-y","-v","error","-i",f"{W}/inf-norm.mp4","-an","-c:v","copy",out])
    else:
        p = next(x for x in pool if x["window_id"] == assign[ci].get("window_id",assign[ci]["asset"]))
        use_count[p["window_id"]] = use_count.get(p["window_id"],0) + 1
        off = seg_offset(p["id"], ci, p["dur"], e-s, assign[ci].get("win",0), assign[ci].get("win_start"), assign[ci].get("win_end"))
        _bound = max(0.0, float(p["dur"]) - (e-s)); _cands = []
        # loop22 EP46: render exactly the vision/CLIP midpoint segment; no
        # fallback offset (unverified frame), failure is fail-closed below
        for _o in ((off,) if EP=="46" else (off, p["dur"]*0.3, p["dur"]*0.15, 1.0, 0.0)):
            _o = round(min(max(_o, 0.0), _bound), 3)
            if _o not in _cands: _cands.append(_o)
        for _off in _cands:
            try:
                run(["ffmpeg","-y","-v","error","-ss",str(_off),"-i",p["path"],"-t",str(e-s),
                     "-vf",render_vf(e-s),
                     "-an","-c:v","libx264","-preset","veryfast","-crf","19",out])
                if not (os.path.exists(out) and os.path.getsize(out) > 0 and dur(out) >= (e-s)*0.8):
                    raise RuntimeError("seg output missing/short/no stream")
                break
            except Exception:
                print("seg retry", ci, p["id"], _off, flush=True)
        else: raise SystemExit(f"seg fail cue {ci} {p['id']}")
    seg_files.append(out)
    if i % 50 == 0: print("seg", i, "/", len(tl), flush=True)
with open(f"{W}/segs.txt","w") as f:
    for p in seg_files: f.write(f"file '{os.path.abspath(p)}'\n")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{W}/segs.txt","-c:v","copy",f"{W}/visuals.mp4"])
# audio: narration with infomercial audio inserted at insert_at
run(["ffmpeg","-y","-v","error","-t",str(insert_at),"-i",f"{W}/narration.wav","-c:a","pcm_s16le",f"{W}/audA.wav"])
run(["ffmpeg","-y","-v","error","-ss",str(insert_at),"-i",f"{W}/narration.wav","-c:a","pcm_s16le",f"{W}/audB.wav"])
run(["ffmpeg","-y","-v","error","-i",f"{W}/infomercial.mp4","-vn","-ac","2","-ar","48000","-c:a","pcm_s16le",f"{W}/audINF.wav"])  # original audio intact
with open(f"{W}/aud.txt","w") as f:
    for p in ["audA.wav","audINF.wav","audB.wav"]: f.write(f"file '{os.path.abspath(W+'/'+p)}'\n")
run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{W}/aud.txt","-c:a","pcm_s16le",f"{W}/full-audio.wav"])

# ---------- captions ASS populate-as-spoken FS60 + SRT ----------
def shift(t): return t + INF_DUR if t >= insert_at else t
def ats(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
def sts(t): return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{t%60:06.3f}".replace(".",",")
events = []; srt_out = []
def add_cue(s, e, word_list):
    txt = " ".join(w["w"] for w in word_list)
    kara = ""
    for i,w in enumerate(word_list):
        nxt = word_list[i+1]["s"] if i+1 < len(word_list) else e
        k = max(1, int(round((nxt - w["s"]) * 100)))
        kara += f"{{\\k{k}}}{w['w']} "
    events.append(f"Dialogue: 0,{ats(s)},{ats(max(e,s+0.4))},Default,,0,0,0,,{kara.strip()}")
    srt_out.append((s, max(e,s+0.4), txt, "nar"))  # loop14 tag
for c in split_cues:
    pre = [w for w in c["words"] if w["s"] < insert_at]
    post = [w for w in c["words"] if w["s"] >= insert_at]
    if pre: add_cue(pre[0]["s"], min(pre[-1]["e"], insert_at), [dict(w) for w in pre])
    if post: add_cue(shift(post[0]["s"]), shift(post[-1]["e"]),
                     [dict(w, s=shift(w["s"]), e=shift(w["e"])) for w in post])
def _chunks(t, n=7):
    # loop18: <=7 words AND <=55 chars (loop17 max 74 chars, 5 cues >60)
    out=[]; cur=""
    for w in t.split():
        if cur and (len(cur.split())>=n or len(cur)+1+len(w)>55): out.append(cur); cur=w
        else: cur=f"{cur} {w}".strip()
    if cur: out.append(cur)
    return out or [t]
inf_split=[]
for s,e,t in inf_cues:
    cs=_chunks(t); step=(e-s)/len(cs)
    for i,c in enumerate(cs): inf_split.append((s+i*step, s+(i+1)*step, c))
inf_cues=inf_split
_inf_span=max(e for s,e,t in inf_cues) if inf_cues else INF_DUR
for s,e,t in inf_cues:  # loop14: scale packet inf cues into actual INF_DUR, no spill past window
    srt_out.append((insert_at+s*INF_DUR/_inf_span, insert_at+e*INF_DUR/_inf_span, t, "inf"))
# clamp: 1-line (<=55 chars by 7-word split), never ahead, zero overlaps
# loop12: subdivide multi-chunk cues proportionally (old code stamped every
# chunk with the same start = 48 overlaps), then sequential clamp, 0 overlaps
_srt=[]
for s0,e0,t0,_tag in sorted(srt_out, key=lambda x: x[0]):  # loop15: stable sort, tuple tie-break scrambled same-start cues (caption WER 1.43%)
    _cs=_chunks(t0); _tot=sum(len(c.split()) for c in _cs); _cur=s0
    for _k,c in enumerate(_cs):
        _end=e0 if _k==len(_cs)-1 else _cur+(e0-s0)*len(c.split())/_tot
        _srt.append([_cur,max(_end,_cur+0.05),c,_tag]); _cur=_end
# loop18: merge <0.35s flash cues into previous (word order kept, no flash)
_merged=[]
for _item in _srt:
    if _merged and _item[1]-_item[0]<0.45 and len(_merged[-1][2])+1+len(_item[2])<=60:
        _merged[-1][1]=_item[1]; _merged[-1][2]+=" "+_item[2]
    else: _merged.append(list(_item))
_srt=_merged
srt_out,_max_delay=_clamp_cues(_srt)  # loop24 hold-through-pause, see top
print("CAPTION max narration delay",round(_max_delay,3),flush=True)
assert _max_delay<1.0, f"caption delay cascade {_max_delay}s"
assert all(srt_out[i][1]<=srt_out[i+1][0] for i in range(len(srt_out)-1)), "caption overlaps remain"
assert not any(re.fullmatch(r"(?:[A-Z]\.\s*)+",t) for _,_,t,_ in srt_out), "degenerate initials cue remains"
assert max(len(t) for _,_,t,_ in srt_out)<=60, f"caption line >60 chars {max(len(t) for _,_,t,_ in srt_out)}"
assert min(e-s for s,e,_,_ in srt_out)>=0.35, f"caption flash {min(e-s for s,e,_,_ in srt_out)}s"
_gaps=[srt_out[i+1][0]-srt_out[i][1] for i in range(len(srt_out)-1)]
assert max(_gaps)<=2.0, f"caption dead gap {max(_gaps):.2f}s at cue {_gaps.index(max(_gaps))} (loop17 89s gap)"
print("CAPTION proof maxlen",max(len(t) for _,_,t,_ in srt_out),"min_dur",round(min(e-s for s,e,_,_ in srt_out),2),"max_gap",round(max(_gaps),2),flush=True)
_cap_words=" ".join(t for s,e,t,_tag in srt_out if _tag=="nar")  # loop14: tagged, inf spill cannot pollute proof
CAPTION_WER=wer(wer_norm(script_fixed),wer_norm(_cap_words))
print("CAPTION proof overlaps 0 cues",len(srt_out),"caption_wer_norm",round(CAPTION_WER,4),flush=True)
assert CAPTION_WER<0.01, f"caption text != script, normalized WER {CAPTION_WER}"
header = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
 "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
 "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,36,1\n"
 "Style: Inf,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,120,1\n\n"
 "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
# burn infomercial captions too (Varda: no caption holes mid-episode)
for s0,e0,t0 in inf_cues:
    events.append(f"Dialogue: 0,{ats(insert_at+s0)},{ats(insert_at+max(e0,s0+0.4))},Inf,,0,0,0,,{t0}")
def _ev_t(x):
    h,m,sec=x.split(":"); return int(h)*3600+int(m)*60+float(sec)
_parsed=[]
for ev in events:
    f=ev.split(",",9); _parsed.append([_ev_t(f[1]),_ev_t(f[2]),f])
_parsed.sort(key=lambda x:x[0])
events=[]; _prev_e=0.0
for i,(s0,e0,f) in enumerate(_parsed):
    nxt=_parsed[i+1][0] if i+1<len(_parsed) else None
    s1=max(s0,_prev_e)
    e1=min(e0,nxt) if (nxt is not None and nxt>s1) else e0
    if nxt is not None and nxt>e1: e1=nxt  # loop24 ASS hold-through pause (match SRT)
    e1=max(e1,s1+0.05)
    f[1]=ats(s1); f[2]=ats(e1); events.append(",".join(f)); _prev_e=e1
ASS_OVERLAPS=sum(1 for i in range(len(_parsed)-1) if _ev_t(events[i].split(",",9)[2])>_ev_t(events[i+1].split(",",9)[1]))
assert ASS_OVERLAPS==0, f"ASS overlaps {ASS_OVERLAPS}"
open(f"{EV}/captions.ass","w").write(header + "\n".join(events) + "\n")
with open(f"{EV}/captions.srt","w") as f:
    for i,(s,e,t,_tag) in enumerate(srt_out,1): f.write(f"{i}\n{sts(s)} --> {sts(e)}\n{t}\n\n")
print("caption events", len(events), flush=True)

# ---------- loop12 gate: t=2 storefront, insert+2 owner, fail-closed ----------
GATE_VISION={}
if EP=="46":
    import base64 as _b64
    def _gate(t,label,question):
        fp=f"{EV}/gate-{label}.jpg"
        subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",f"{W}/visuals.mp4",
                        "-vf","scale=768:432","-frames:v","1","-q:v","4",fp],check=False)
        assert os.path.exists(fp), f"gate frame missing {label} t={t}"
        body=json.dumps({"contents":[{"parts":[{"text":question+GATE_SUFFIX},
            {"inlineData":{"mimeType":"image/jpeg","data":_b64.b64encode(open(fp,"rb").read()).decode()}}]}],
            "generationConfig":{"temperature":0,"responseMimeType":"application/json"}}).encode()
        try:
            r=gemini_call("gemini-3.5-flash-lite", body)  # loop25 shared pool, gate not weakened
            v=json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except AllKeysUnavailable as ex:
            raise SystemExit(f"gate vision unavailable {label} (fail-closed): {ex}")
        GATE_VISION[label]={"t":round(t,1),"yes":bool(v.get("yes")),"seen":str(v.get("seen",""))[:60]}
        assert GATE_VISION[label]["yes"], f"GATE FAIL {label} t={t} seen={GATE_VISION[label]['seen']}"
        print("GATE PASS",label,t,GATE_VISION[label]["seen"],flush=True)
    _gate(2.0,"t2-storefront",T2_QUESTION)  # loop25 identical question preflight+post-render
    _gate(insert_at+2,"inf-owner","Is a human presenter visibly on screen in the scene AND does the top-left banner read FREE COLLAPSE SCORECARD with no dollar price anywhere in the banner? Answer no if no person, or banner shows $49 or any price.")
    json.dump(GATE_VISION,open(f"{EV}/gate-vision.json","w"),indent=1)

# ---------- final mux: burn captions, loudnorm -14 (Burtt) ----------
r = subprocess.run(["ffmpeg","-i",f"{W}/full-audio.wav","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],
                   capture_output=True, text=True)
meas = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group())
print("loudnorm meas", meas, flush=True)
ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
      f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true")
run(["ffmpeg","-y","-v","error","-i",f"{W}/visuals.mp4","-i",f"{W}/full-audio.wav",
     "-vf",f"ass={EV}/captions.ass","-af",ln,"-c:v","libx264","-preset","veryfast","-crf","19",
     "-pix_fmt","yuv420p","-r","30","-c:a","aac","-b:a","192k","-ar","48000",
     "-t",str(dur(f"{W}/full-audio.wav")),"-movflags","+faststart",f"{W}/rebuilt.mp4"])
FD = dur(f"{W}/rebuilt.mp4")
sha = hashlib.sha256(open(f"{W}/rebuilt.mp4","rb").read()).hexdigest()
open(f"{EV}/rebuilt.sha256","w").write(sha + "\n")

# ---------- package fix: first line sell+subscribe, affiliate, chapters ----------
pkg = json.load(open(f"{B}/package.json")); desc = pkg["description"]
first = "Closed for Business tells the true story of the companies America lost, one case file at a time. Subscribe for a new episode every night at 8 PM ET."
free_line = "FREE first — download the Collapse Scorecard (free PDF, instant download): https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk\nJoin the free list: https://jasons-newsletter-d9a419.beehiiv.com/"
lines = [l for l in desc.splitlines() if not l.startswith("FREE first") and not l.startswith("Join the free list")]
desc = free_line + "\n\n" + "\n".join(lines).strip()
aff = ("Listen free with an Audible trial: https://www.amazon.com/hz/audible/arya/mlp?tag=sovereignco05-20\n"
       "As an Amazon Associate I earn from qualifying purchases.\n")
if "audible" not in desc.lower(): desc = desc.replace("\nChapters:", f"\n{aff}\nChapters:")
# recompute chapters: package chapters are pre-rebuild final times; shift post-insert by delta, add paid promotion
delta = INF_DUR - (ins_end - ins_start)
def ch_time(s):
    m = re.match(r"(\d+):(\d+)", s); return int(m[1])*60+int(m[2])
chs = []
for c in pkg["chapters"]:
    t = ch_time(c); title = c.split(" ",1)[1]
    if t >= insert_at: t = int(t + INF_DUR)
    chs.append((t, title))
chs.append((int(insert_at), "Paid Promotion: Collapse Scorecard"))
chs = sorted(set(chs))
# enforce >=10s chapter gaps (YouTube rule): drop earlier of a too-close pair, keep paid promotion
fixed=[]
for t,title in chs:
    if fixed and t-fixed[-1][0] < 10:
        if "Paid Promotion" in title: fixed[-1]=(t,title)
        continue
    fixed.append((t,title))
chs=fixed
ch_lines = [f"{t//60}:{t%60:02d} {title}" for t,title in chs]
desc = re.sub(r"Chapters:\n(?:.*\n?)*$", "Chapters:\n" + "\n".join(ch_lines) + "\n", desc)
pkg["description"] = first + "\n\n" + desc
pkg["chapters"] = ch_lines
pkg["comment_text"] = pkg.get("comment_text","") + "\nAudible free trial: https://www.amazon.com/hz/audible/arya/mlp?tag=sovereignco05-20\nAs an Amazon Associate I earn from qualifying purchases."
if EP=="46":
    pkg["thumbnail_sha256"]="df49fd1d7d56e6fd8004043060d78275dfafc918f1ef04b337da81a780f34753"
    pkg["thumbnail_file"]="thumbnail-fixed-left.jpg (bundle46/thumb.jpg, bottom text LEFT)"
    pkg["thumbnail_bytes"]=1354434; pkg["thumbnail_size"]=[3840,2160]
    pkg["video_file"]=f"rebuilt.mp4 (loop26, sha256 {sha})"; pkg["captions_file"]="captions.srt"
    pkg["burned_captions_ass"]="captions.ass (1-line bottom60, <=55 chars, zero-overlap, no flash/dead-gap)"
    pkg["footage_credits"]=sorted({f"{a['title']} ({a['asset']})" for a in assign})
    # loop26: credits viewer-visible in description (was pkg-json only);
    # compact archive.org ids keep description under YouTube 5000 cap
    _cred="Footage credits (archive.org): "+", ".join(sorted({a["asset"] for a in assign}))
    if "Footage credits" not in pkg["description"]:
        pkg["description"]=pkg["description"].replace("\nChapters:", "\n"+_cred+"\n\nChapters:", 1)
    assert len(pkg["description"])<=4900, f"description {len(pkg['description'])} >4900 with credits"
    pkg["loop"]="loop26"
    pkg["publishAt"]=None; pkg["publishAt_note"]="PRIVATE 12h checker hold only; no publishAt, no swap/delete/unlist/public without owner exact go"
    pkg["infomercial"]={"required":True,"status":"inserted_owner_in_scene","insert_at_s":round(insert_at,1),
      "duration_s":round(INF_DUR,1),"owner_head_src_s":round(OWNER_HEAD_SRC,1),
      "audio":"original infomercial audio intact; video-only owner head swap",
      "note":"owner on screen opening seconds (gate insert+2 verified); paid promotion chapter in description"}
    assert pkg["publishAt"] is None and len(pkg["tags"])>=16
    assert pkg["thumbnail_sha256"]=="df49fd1d7d56e6fd8004043060d78275dfafc918f1ef04b337da81a780f34753" and pkg["thumbnail_bytes"]==1354434
    pkg["tags"]=["thrift drug","thrift drug pittsburgh","eckerd","jc penney drugstores","drugstore history",
      "pittsburgh history","dead retailers","retail documentary","business documentary","closed for business",
      "rite aid history","pharmacy history","pennsylvania history","retail collapse","soda fountain","corner drugstore"]
    pkg["end_screen"]={"required":True,"window":"final_20s","elements":[
      {"type":"playlist","playlist_id":"PLT41D7aO35xQ","playlist_name":"Dead Retailers"},{"type":"subscribe"}],
      "status":"specified_studio_owed_at_publish","hold_if_missing":True}
    pkg["monetization"]={"paid_promotion":True,"ai_disclosure":True,"scorecard_first":True,
      "affiliate_disclosure":"As an Amazon Associate I earn from qualifying purchases.",
      "products":["Collapse Case Files Volume Ten $29","Boardroom Blunders checklist $19","Bundle $39"]}
    for _stale in ("title_previous","metadata_fix_2026_12_19","consistency_fix_2026_12_19"): pkg.pop(_stale,None)
json.dump(pkg, open(f"{EV}/package-fixed.json","w"), indent=1)
# link check
link_status = {}
for u in sorted(set(re.findall(r"https?://\S+", pkg["description"]))):
    try:
        req = urllib.request.Request(u, method="HEAD", headers={"User-Agent":"Mozilla/5.0"})
        link_status[u] = urllib.request.urlopen(req, timeout=20).status
    except Exception as ex:
        code = getattr(ex,"code",None)
        if code in (405,403):
            try:
                req = urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0","Range":"bytes=0-1023"})
                link_status[u] = f"HEAD {code} GET {urllib.request.urlopen(req, timeout=20).status}"
            except Exception as ex2:
                link_status[u] = f"HEAD {code} GET {getattr(ex2,'code',ex2)}"[:60]
        else:
            link_status[u] = str(code or ex)[:60]
print("links", link_status, flush=True)

# ---------- prevention gate: frame/caption/audio alignment ----------
gate_times = sorted(set([2.0, insert_at-5, insert_at+5, insert_at+INF_DUR/2, insert_at+INF_DUR+5] + [t+2 for t,_ in chs]))
frames = []
for t in gate_times:
    fp = f"{EV}/frame-{int(t)}.jpg"
    subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",f"{W}/rebuilt.mp4",
                    "-vf","scale=640:360","-frames:v","1","-q:v","4",fp], check=False)
    cap = next((x[2] for x in srt_out if x[0] <= t <= x[1]), "")
    h = hashlib.md5(open(fp,"rb").read()).hexdigest()[:10] if os.path.exists(fp) else "missing"
    frames.append({"t":round(t,1),"caption":cap[:120],"frame_md5":h})
subprocess.run(["ffmpeg","-y","-v","error","-i",f"{W}/rebuilt.mp4","-vf",
                "fps=1/60,scale=320:180,tile=7x6:margin=4:padding=4","-frames:v","1",f"{EV}/contact.jpg"], check=False)
r = subprocess.run(["ffmpeg","-i",f"{W}/rebuilt.mp4","-vn","-af","loudnorm=print_format=json","-f","null","-"],
                   capture_output=True, text=True)
lm = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group())
r2 = subprocess.run(["ffmpeg","-i",f"{W}/rebuilt.mp4","-vf","blackdetect=d=1:pix_th=0.10","-an","-f","null","-"],
                    capture_output=True, text=True)
blacks = r2.stderr.count("black_start"); open(f"{EV}/blackdetect.log","w").write("\n".join(l for l in r2.stderr.splitlines() if "black_" in l))
_win_counts={}
for a in assign: _win_counts[a["window_id"]] = _win_counts.get(a["window_id"],0)+1
qc = {"ep":EP,"sha256":sha,"duration":round(FD,1),"narration_dur":round(ND,1),
      "insert_at":round(insert_at,1),"inf_dur":round(INF_DUR,1),
      "wer":round(WER,4),"cues":len(split_cues),
      "fit":f"{sum(1 for a in assign if a['fit'])}/{len(assign)}",
      "metadata_fit":f"{sum(1 for a in assign if a.get('metadata_fit'))}/{len(assign)}",
      "pool":len(pool),"windows_available":len(pool),"distinct_windows_used":len(_win_counts),
      "max_uses_per_window":max(_win_counts.values()),
      "max_asset_uses":max(__import__("collections").Counter(a["asset"] for a in assign).values()),
      "asset_cap":25 if EP=="46" else None,"distinct_assets_used":len({a["asset"] for a in assign}),
      "lufs":float(lm["input_i"]),"tp":float(lm["input_tp"]),"black_segments":blacks,
      "caption_events":len(srt_out),"srt_cues":len(srt_out),"ass_events":len(events),"links":link_status,"gate_frames":frames,
      "vision_fit":f"{VISION['fit']}/{len(assign)}" if VISION["checked"] else None,
      "vision_checked":VISION["checked"],"vision_incomplete":VISION["incomplete"],
      "adjacent_repeats":sum(1 for i in range(len(assign)-1) if assign[i]["asset"]==assign[i+1]["asset"]),
      "deletions":DELETIONS,"deletion_rate":round(DEL_RATE,4),"asr_model":"whisper-medium","use_cap":cap,
      "caption_overlaps":sum(1 for i in range(len(srt_out)-1) if srt_out[i][1]>srt_out[i+1][0]),
      "ass_overlaps":ASS_OVERLAPS,"caption_wer_norm":round(CAPTION_WER,4),
      "forced_opening":[assign[i]["window_id"] for i in range(3)] if EP=="46" else None,
      "gate_vision":GATE_VISION,"owner_head_src_s":round(OWNER_HEAD_SRC,1),
      "caption_maxlen":max(len(t) for _,_,t,_ in srt_out),
      "desc_first_line":pkg["description"].splitlines()[0]}
json.dump(qc, open(f"{EV}/qc.json","w"), indent=1)
print(json.dumps({k:v for k,v in qc.items() if k not in ("gate_frames","links")}, indent=1), flush=True)
print("REBUILD_DONE", EP, sha, flush=True)
