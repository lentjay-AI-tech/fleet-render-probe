"""Prevention gate: ALEXA WIRE render precedence + judge packet.
READY blocked unless: precedence 5/5 declared in workflow (concurrency group,
cancel-in-progress false), judge packet unencrypted + sha-bound (proxy/ear/
contact/captions/qc/thumb/script/metadata), ear>90 on final sha.
Root 2026-12-27: final only AES in artifact; local artifact CDN TLS timeout
0B/240s -> judges 0/3 ear. Cure: GH-side decrypt -> proxy -> Release asset."""
import json,sys
REQ=["judge-proxy","ear-final","contact-sheet","captions","render-qc","thumbnail","script","metadata"]
def check(wf_text,packet_files,final_sha,manifest_sha,ear_score):
    f=[]
    if "group: alexa-wire-render-precedence" not in wf_text: f.append("precedence concurrency group missing")
    if "cancel-in-progress: false" not in wf_text: f.append("never-kill-healthy missing")
    for r in REQ:
        if not any(r in p.lower() for p in packet_files): f.append(f"packet missing {r}")
    if any(p.endswith(".enc") for p in packet_files): f.append("encrypted-only packet forbidden")
    if final_sha!=manifest_sha: f.append("sha not bound")
    if not (ear_score and ear_score>90): f.append("ear/full-watch not >90 on final sha")
    return {"pass":not f,"failures":f,"packet":f"{sum(any(r in p.lower() for p in packet_files) for r in REQ)}/{len(REQ)}"}
if __name__=="__main__":
    print(json.dumps(check(open(sys.argv[1]).read(),sys.argv[2].split(","),sys.argv[3],sys.argv[4],float(sys.argv[5]))))
