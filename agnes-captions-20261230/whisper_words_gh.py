import json, sys, hashlib, wave
import numpy as np
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
print("input sha256", hashlib.sha256(open(src, "rb").read()).hexdigest(), src)
w = wave.open(src)
assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
m = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = m.transcribe(audio, language="en", beam_size=1, word_timestamps=True)
words = [{"w": x.word.strip(), "s": round(x.start, 3), "e": round(x.end, 3),
          "p": round(x.probability, 3)} for s in segs for x in (s.words or [])]
json.dump(words, open(out, "w"), indent=0)
print(len(words), "words ->", out, "duration", round(info.duration, 3))
