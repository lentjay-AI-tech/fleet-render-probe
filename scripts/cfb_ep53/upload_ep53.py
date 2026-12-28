#!/usr/bin/env python3
"""Ep53 upload: private+publishAt, dedupe exact title, thumb/captions/playlist/AI YES, verify."""
import json, os, sys, time
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
W=os.environ.get("WORK","work/a")
pkg=json.load(open(f"{W}/ep53-upload-package-with-infomercial.json"))
# PREVENTION GATE 2026-12-26: defective pre-CTA-fix artifact (cta85) must
# never upload, incl. scheduled reruns pointing at the old render run.
assert pkg.get("cta_fix")=="2026-12-26-cta85-v1", "HOLD: artifact predates CTA fix, rebuild + fresh judge >90 every part required"

# METADATA CURE 2026-12-28 (judge metadata86/monetization87/CTA88 SEND_BACK):
# canonical cured description+pin; chapters19 incl 18:27 Paid promotion,
# Scorecard first, verified Kmart book sovereignco05-20, disclosure.
_DESC="Closed for Business — the rise and fall of the chains America grew up with. Subscribe for a new case file every night at 8PM ET.\n\nFREE first — grab the free Collapse Scorecard (5 warning signs, score any company in about 10 minutes): https://muse.ai/s/closed-for-business-downloads-72291bc9-xrt6xz4xiq0haxt/utlcafssKw5vmgkbCZSSrz3cLYppmRRUojQmrkh8HK4\nJoin the free list for release notices: https://jasons-newsletter-d9a419.beehiiv.com/\n\nGold Circle was built in Columbus in nineteen sixty-seven by Federated Department Stores to beat Kmart at its own game — seventy-six stores, the first chain-wide barcode scanning in American discount retail, and a formula that held its towns at Kmart's peak. Then Federated was bought with borrowed money, and Gold Circle was sold for parts: its stores became Hills, Target and Kmart locations in a single season. This is the full case file.\n\nThe book on the rival Gold Circle was built to beat: Kmart's Ten Deadly Sins by Marcia Layton Turner: https://www.amazon.com/dp/0471435937/?tag=sovereignco05-20\n\nCollapse Case Files, Volume Eleven ($29): https://buy.stripe.com/fZu7sM9NXgOkg9M0rbbMQ0l\nBoardroom Blunders checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05\nVolume Eleven + Checklist bundle ($39): https://buy.stripe.com/cNi3cw2lvbu0cXA2zjbMQ0m\n\nCollapse Watch — spot the next collapse before it happens:\nDead Company Walking: The 12 Warning Signs ($29): https://buy.stripe.com/bJebJ2d090Pmg9M8XHbMQ0F\nCollapse Watch Monthly Watchlist ($12/month): https://buy.stripe.com/14A6oIgcl0Pm2iW2zjbMQ0G\nCheck My Company scored report ($49): https://buy.stripe.com/9B6aEY8JTeGc5v87TDbMQ0H\nEducation and information from public facts only — not financial advice.\n\nDisclosure: this video contains paid promotion for our own digital products. As an Amazon Associate I earn from qualifying purchases.\n\nCHAPTERS\n{chapters}\n\nNEXT EPISODE: Lazarus — the house that built Federated, and the empire Gold Circle's parent came from.\n\nPhoto and footage credits: Wikimedia Commons / Openverse / Internet Archive (CC BY / CC BY-SA / CC0 / public domain). Full per-asset credits in the production package.\n\nNewark AI Audits — Is AI recommending your competitors instead of you? Get found by AI search: https://justjay472026.github.io/newark-ai-audits/ — call 740-258-4752\n\nNew episodes every night at 8 o'clock (8PM ET).\nWatch the full Dead Retailers playlist: https://www.youtube.com/playlist?list=PLT41D7aO35xQ"
_PIN="FREE first — grab the free Collapse Scorecard (5 warning signs, score any company in about 10 minutes): https://muse.ai/s/closed-for-business-downloads-72291bc9-xrt6xz4xiq0haxt/utlcafssKw5vmgkbCZSSrz3cLYppmRRUojQmrkh8HK4\nThe book on the rival Gold Circle was built to beat: Kmart's Ten Deadly Sins by Marcia Layton Turner: https://www.amazon.com/dp/0471435937/?tag=sovereignco05-20\nCollapse Case Files, Volume Eleven ($29): https://buy.stripe.com/fZu7sM9NXgOkg9M0rbbMQ0l\nBoardroom Blunders checklist ($19): https://buy.stripe.com/eVqdRa7FPeGc2iW2zjbMQ05\nVolume Eleven + Checklist bundle ($39): https://buy.stripe.com/cNi3cw2lvbu0cXA2zjbMQ0m\nCollapse Watch: Dead Company Walking guide ($29) https://buy.stripe.com/bJebJ2d090Pmg9M8XHbMQ0F · Monthly Watchlist ($12/month) https://buy.stripe.com/14A6oIgcl0Pm2iW2zjbMQ0G · Check My Company report ($49) https://buy.stripe.com/9B6aEY8JTeGc5v87TDbMQ0H\nDisclosure: paid promotion for our own digital products. As an Amazon Associate I earn from qualifying purchases.\nFull Dead Retailers playlist: https://www.youtube.com/playlist?list=PLT41D7aO35xQ\nAnd if you have any ideas for new episodes, please leave a comment."
def _cure_pkg(pkg,chapters):
    assert len(chapters)==20 and any(c.endswith("Paid promotion") for c in chapters) and any(c.endswith("The Takeover Battle") for c in chapters),chapters
    pkg["description"]=_DESC.format(chapters="\n".join(chapters))
    pkg["comment_text"]=_PIN; pkg["metadata_cure"]="2026-12-28-ep53-v1"
    d=pkg["description"]
    assert d.index("Collapse Scorecard")<d.index("buy.stripe.com")
    assert d.count("buy.stripe.com")==6 and pkg["comment_text"].count("buy.stripe.com")==6
    for m in ("0471435937/?tag=sovereignco05-20","As an Amazon Associate I earn from qualifying purchases","PLT41D7aO35xQ","justjay472026.github.io/newark-ai-audits"):
        assert m in d and (m in pkg["comment_text"] or "newark" in m),m
    assert pkg["comment_text"].startswith("FREE first")
    return pkg
_cure_pkg(pkg,pkg["chapters"])
assert "Collapse Scorecard" in pkg["description"] and pkg["comment_text"].startswith("FREE first")
assert pkg.get("end_screen",{}).get("required") is True
assert pkg["privacy"]=="private" and pkg["publishAt"]=="2027-01-01T01:00:00Z"
assert pkg["ai_disclosure"] is True and pkg["made_for_kids"] is False and pkg["paid_promotion"] is True
video=f"{W}/final-ep53-4k.mp4"; thumb=f"{W}/ep53-thumbnail-final.jpg"; caps=f"{W}/ep53-captions-with-infomercial.srt"
for p in (video,thumb,caps): assert os.path.getsize(p)>1000,p
s=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_CFB_JSON"])))
r=s.get("https://www.googleapis.com/youtube/v3/channels",params={"part":"id,contentDetails","mine":"true"})
if not r.ok: print("CHANNELS_ERR",r.status_code,r.text[:600],flush=True)
r.raise_for_status()
ch=r.json()["items"][0]; assert ch["id"]==pkg["channel_id"],ch["id"]
uploads=ch["contentDetails"]["relatedPlaylists"]["uploads"]; page=None; n=0
while True:
    kw={"part":"snippet","playlistId":uploads,"maxResults":50}
    if page: kw["pageToken"]=page
    d=s.get("https://www.googleapis.com/youtube/v3/playlistItems",params=kw).json()
    for it in d.get("items",[]):
        n+=1
        assert it["snippet"]["title"]!=pkg["title"],f"DUPLICATE {it['snippet']['resourceId']['videoId']}"
    page=d.get("nextPageToken")
    if not page: break
print("dedupe scanned",n,"exact-title hits 0",flush=True)
size=os.path.getsize(video)
meta={"snippet":{"title":pkg["title"],"description":pkg["description"],"tags":pkg["tags"],
"categoryId":pkg["category_id"],"defaultLanguage":"en"},
"status":{"privacyStatus":"private","publishAt":pkg["publishAt"],
"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
r=s.post("https://www.googleapis.com/upload/youtube/v3/videos",
 params={"uploadType":"resumable","part":"snippet,status"},
 headers={"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Length":str(size),
 "X-Upload-Content-Type":"video/mp4"},data=json.dumps(meta)); r.raise_for_status()
loc=r.headers["Location"]; vid=None
with open(video,"rb") as f:
    off=0
    while off<size:
        data=f.read(8*1024*1024); end=off+len(data)-1
        r=s.put(loc,headers={"Content-Length":str(len(data)),"Content-Range":f"bytes {off}-{end}/{size}"},data=data)
        if r.status_code in (200,201): vid=r.json()["id"]; break
        assert r.status_code==308,r.text[:300]
        off=end+1; print(f"{off/size*100:.0f}%",flush=True)
assert vid; print("UPLOAD_COMPLETE",vid,"https://www.youtube.com/watch?v="+vid,flush=True)
json.dump({"video_id":vid,"url":"https://www.youtube.com/watch?v="+vid},open("result-ep53.json","w"))
def retry(label,fn):
    for i in range(5):
        r=fn(); print(label,i+1,r.status_code,flush=True)
        if r.status_code<300: return r
        if r.status_code in (429,500,502,503) and i<4: time.sleep([60,180,300,600][i]); continue
        print(label,"FAILED pending (never re-upload):",r.text[:200]); return r
retry("thumbnail",lambda:s.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
 params={"videoId":vid},headers={"Content-Type":"image/jpeg"},data=open(thumb,"rb").read()))
srt=open(caps,"rb").read(); b="----cfbboundary"
cap=json.dumps({"snippet":{"videoId":vid,"language":"en","name":"","isDraft":False}})
body=(f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{cap}\r\n"
 f"--{b}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()+srt+f"\r\n--{b}--".encode()
retry("captions",lambda:s.post("https://www.googleapis.com/upload/youtube/v3/captions",
 params={"uploadType":"multipart","part":"snippet"},
 headers={"Content-Type":f"multipart/related; boundary={b}"},data=body))
retry("playlist",lambda:s.post("https://www.googleapis.com/youtube/v3/playlistItems",
 params={"part":"snippet"},json={"snippet":{"playlistId":pkg["playlist_id"],
 "resourceId":{"kind":"youtube#video","videoId":vid}}}))
if pkg.get("comment_text"):
    retry("comment",lambda:s.post("https://www.googleapis.com/youtube/v3/commentThreads",
     params={"part":"snippet"},json={"snippet":{"videoId":vid,"topLevelComment":
     {"snippet":{"textOriginal":pkg["comment_text"]}}}}))
v=s.get("https://www.googleapis.com/youtube/v3/videos",params={"part":"snippet,status","id":vid}).json()["items"][0]
print("VERIFY",json.dumps({"id":vid,"title":v["snippet"]["title"],"privacy":v["status"].get("privacyStatus"),
"publishAt":v["status"].get("publishAt"),"madeForKids":v["status"].get("madeForKids"),
"thumbnails":list(v["snippet"].get("thumbnails",{}).keys())}),flush=True)
print("STUDIO-OWED paid promotion YES + end screen playlist/subscribe final20s + pin comment + AI toggle verify",vid)
