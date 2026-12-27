#!/usr/bin/env python3
# Prevention gate cure0018 (Ken Burns): visuals/FIT defects from JUDGE-GO-THELMA/VARDA-2139 + JUDGE-2300.
# Static build audit; frame-scan first/mid/last per cue on rendered segments still required pre-post.
import ast,hashlib,os,sys
R=os.environ.get("EP03_ROOT",os.path.expanduser("~/workspace/ai-automation/circuit-wire/ep03-eta-rl"))
src=open(f"{R}/render/cure0018/build_ep03_cure0018.py").read(); fails=[]
req={"C25 opaque cover h460":"y=h-460:w=iw:h=460:c=black@1.0","opaque caption band":"y=h-170:w=iw:h=170:c=black@1.0",
"blur-fill pillarbox":"gblur=sigma=42","persistent credit (no lt(t,6) on credit)":"boxcolor=black@1.0:boxborderw=28",
"C31 OmniSimulate credited":"Caio Barros cloth sim / OmniSimulate","C17 vendor-animation label":"Vendor animation - not a demo",
"C18 vendor-animation label":"is not deployable - vendor animation","caller card C14":"CALLER 1: DANA","caller card C23":"CALLER 2: MARCUS",
"C13 logo-free window":"'C13': (13.0, 'once')","inset framing":"inset=0.82"}
for k,v in req.items():
    if v not in src: fails.append(f"missing {k}")
for bad in ["black@0.88","black@0.92:t=fill\",\"\n vf+=\",drawbox=x=0:y=h-300","crop=iw*","pad=3840:2160:(ow-iw)/2:(oh-ih)/2:black"]:
    if bad in src: fails.append(f"defect present {bad}")
tree=ast.parse(src); SRC=WIN=None
for n in tree.body:
    if isinstance(n,ast.Assign) and n.targets[0].id=="SRC": SRC=ast.literal_eval(n.value)
    if isinstance(n,ast.Assign) and n.targets[0].id=="WIN": WIN=ast.literal_eval(n.value)
cards=src.count('("') # rough; count CARDS keys explicitly
import re; ck=re.findall(r'"(C\d\d)":\("',src.split("CARDS=")[1].split("}")[0]) if "CARDS=" in src else []
if len(ck)<18: fails.append(f"literal cards {len(ck)}<18")
if len(SRC)!=35: fails.append(f"SRC {len(SRC)}!=35")
ass=hashlib.sha256(open(f"{R}/render/cure1721/captions-cure1721.ass","rb").read()).hexdigest()
if f'ASS_SHA="{ass}"' not in src: fails.append("ASS sha unbound")
print("cards",len(ck),ck); print("SRC cues",len(SRC),"WIN",len(WIN))
print("GATE_VISUAL_CURE0018","FAIL "+str(fails) if fails else "PASS opaque-bands C25-cover blur-fill persistent-credit cards>=18 vendor-label caller-cards C13-window inset ass-bound")
sys.exit(1 if fails else 0)
