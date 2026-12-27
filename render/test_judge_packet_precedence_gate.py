import sys; sys.path.insert(0,"/home/hatch/workspace/pipeline-core")
from judge_packet_precedence_gate import check
WF="concurrency:\n  group: alexa-wire-render-precedence\n  cancel-in-progress: false\n"
PK=["judge-proxy-960x540.mp4","ear-final.mp3","contact-sheet.jpg","captions-v3.ass","render-qc-v3.json","thumbnail.jpg","SCRIPT.md","metadata-v3.md"]
assert check(WF,PK,"a","a",93)["pass"]
assert not check("",PK,"a","a",93)["pass"]            # precedence 0/5 blocked
assert not check(WF,["v3-final.zip.enc"],"a","a",93)["pass"]  # encrypted-only blocked
assert not check(WF,PK,"a","b",93)["pass"]            # sha unbound
assert not check(WF,PK,"a","a",0)["pass"]             # ear 0 blocked
assert not check(WF,PK,"a","a",90)["pass"]            # exactly 90 fails
print("6/6 PASS")
