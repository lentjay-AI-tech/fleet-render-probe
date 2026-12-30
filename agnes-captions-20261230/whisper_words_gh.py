import json, sys, hashlib
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
print("input sha256", hashlib.sha256(open(src, "rb").read()).hexdigest(), src)
m = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = m.transcribe(src, language="en", beam_size=1, word_timestamps=True)
words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3),
          "p": round(w.probability, 3)} for s in segs for w in (s.words or [])]
json.dump(words, open(out, "w"), indent=0)
print(len(words), "words ->", out, "duration", round(info.duration, 3))
