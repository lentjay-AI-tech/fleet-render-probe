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
assert "flash" in p.MODELS[0] and any("3.1" in m for m in p.MODELS) and any("pro" in m for m in p.MODELS)
print("TESTS 3/3 PASS flash-first, pro fallback, exhausted=None")

# EXECUTOR-ARITY gate (50690383321): choose() returns 3-tuple; executor unpacked 2
# -> probe HTTP200 on 3.1 still SEND_BACK exit3. Success path + caller arity locked.
key,model,results=p.choose("seed",probe_fn=lambda k,m: 200 if m==p.MODELS[2] else 429)
assert key and model==p.MODELS[2] and len(results)==3,(key,model,results)
_src=open(os.path.join(os.path.dirname(__file__),"..","packet_executor.py")).read()
assert "_key,_model,_res=choose(" in _src and "_key,_res=choose(" not in _src
assert 'os.environ["TTS_WORKING_MODEL"]=_model' in _src
print("EXECUTOR-ARITY GATE PASS probe-success 3-tuple + TTS_WORKING_MODEL set")
