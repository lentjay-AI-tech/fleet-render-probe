import os,sys
sys.path.insert(0,os.path.join(os.path.dirname(__file__)))
os.environ["GEMINI_KEYS_ENV"]="A=k1\nB=k2\nC=k3"
import tts_key_probe as p
# flash-first: flash dead, pro works on 2nd key
calls=[]
def fake(k,m):
 calls.append((k,m))
 return 200 if (m==p.MODELS[1] and k=="k2") else 429
# seed rotation unknown order; just assert model order + success model
key,model,_=p.choose("seed",probe_fn=lambda k,m: 200 if m==p.MODELS[1] else 429)
assert model==p.MODELS[1] and key in ("k1","k2","k3"),(key,model)
key,model,_=p.choose("seed",probe_fn=lambda k,m: 429)
assert key is None and model is None
assert p.MODELS[0].startswith("gemini-2.5-flash") and "3.1" in p.MODELS[2]
print("TESTS 3/3 PASS flash-first, pro fallback, exhausted=None")
