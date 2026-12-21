#!/usr/bin/env python3
"""Captions 100-gate audit: ASR final audio vs captions.srt, all 8 eps."""
import difflib, glob, json, os, re, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import word_match_gate as g
from faster_whisper import WhisperModel

MODEL = os.environ.get("ASR_MODEL", "small.en")
model = WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=4)

def srt_cues(path):
    cues = []
    for block in re.split(r"\n\s*\n", open(path).read().strip()):
        ls = block.strip().splitlines()
        if len(ls) < 2: continue
        ti = 1 if ls[0].strip().isdigit() else 0
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", ls[ti])
        if not m: continue
        v = list(map(int, m.groups()))
        cues.append((v[0]*3600+v[1]*60+v[2]+v[3]/100, v[4]*3600+v[5]*60+v[6]+v[7]/100,
                     " ".join(ls[ti+1:]), len(ls[ti+1:])))
    return cues

def align(a, b):
    """a=asr [(tok,t)], b=cap [(tok,t)] -> edits, deltas, residuals"""
    sm = difflib.SequenceMatcher(a=[t for t,_ in a], b=[t for t,_ in b], autojunk=False)
    edits, deltas, res = 0, [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2-i1):
                if a[i1+k][1] is not None and b[j1+k][1] is not None:
                    deltas.append(abs(b[j1+k][1]-a[i1+k][1]))
        else:
            edits += max(i2-i1, j2-j1)
            res.append({"tag": tag, "t": a[i1][1] if i1 < len(a) else None,
                        "asr": " ".join(t for t,_ in a[max(0,i1-4):i2+4]),
                        "cap": " ".join(t for t,_ in b[max(0,j1-4):j2+4]),
                        "asr_span": " ".join(t for t,_ in a[i1:i2]),
                        "cap_span": " ".join(t for t,_ in b[j1:j2])})
    return edits, deltas, res

report = {"model": MODEL, "episodes": {}}
EPS=os.environ.get("EPS","").split(",")
for srt in sorted(glob.glob("captions100/srt/*.srt")):
    if EPS[0] and os.path.basename(srt)[:-4] not in EPS: continue
    ep = os.path.basename(srt)[:-4]
    cues = srt_cues(srt)
    cap_timed = []
    for start, end, text, _ in cues:
        toks = g._raw_tokens(text)
        for i, tok in enumerate(toks):
            cap_timed.append((tok, start if i == 0 else None))
    cap = g._normalize_timed(cap_timed)
    proper = sorted({w.strip(".,;:!?()\"'") for _,_,text,_ in cues
                     for w in text.split()
                     if w[:1].isupper() and len(w) > 2})
    prompt = "Bible narration. Names: " + ", ".join(proper[:60]) + "."
    segs, _ = model.transcribe(f"captions100/audio/{ep}.ogg", language="en",
                               beam_size=5, word_timestamps=True,
                               vad_filter=False, initial_prompt=prompt)
    asr_raw = []
    for s in segs:
        for w in (s.words or []):
            for tok in g._raw_tokens(w.word):
                asr_raw.append((tok, round(w.start, 2)))
    asr = g._normalize_timed(asr_raw)
    edits, deltas, res = align(asr, cap)
    raw_edits, _, _ = align(asr_raw, cap_timed)
    med = round(statistics.median(deltas), 3) if deltas else None
    p95 = round(sorted(deltas)[min(len(deltas)-1, int(0.95*len(deltas)))], 3) if deltas else None
    row = {"cues": len(cues), "max_lines_per_cue": max(c[3] for c in cues),
           "max_words_per_cue": max(len(c[2].split()) for c in cues),
           "cap_words": len(cap), "asr_words": len(asr),
           "raw_edits": raw_edits, "edits": edits,
           "match_pct": round(100*(1-edits/max(len(asr),1)), 2),
           "sync_median_s": med, "sync_p95_s": p95, "sync_points": len(deltas),
           "residuals": res, "asr_words": asr, "cap_words_timed": cap}
    report["episodes"][ep] = row
    print(ep, row["match_pct"], f"edits={edits}/{len(asr)}",
          f"sync med={med} p95={p95}", flush=True)
    json.dump(report, open("captions100-report.json", "w"), indent=1)
print("DONE")
