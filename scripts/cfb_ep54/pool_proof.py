#!/usr/bin/env python3
"""Ep54 pool proof BEFORE dispatch: distinct FIT stills (title/url denylist
+ OCR pixels, fail-closed) + empty-shelf<=12 + plates vs projected slots.
No TTS, no render. Exit 1 if supply < projected slots."""
import ast, hashlib, json, math, os, re, shutil, subprocess, sys, time
import urllib.request
from PIL import Image
assert shutil.which("tesseract"), "SEND_BACK tesseract missing - OCR gate cannot run"
src = open("scripts/cfb_ep54/render_ep54.py").read()
tree = ast.parse(src)
BAN = BAN_SLUGS = None
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "BAN":
        BAN = ast.literal_eval(node.value)
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "BAN_SLUGS":
        BAN_SLUGS = ast.literal_eval(node.value)
assert BAN and BAN_SLUGS, "BAN parse failed"
OCR_BRANDS = ("gold circle","kmart","k-mart","sears","target","jcpenney","fye","giant eagle","hotel bethlehem","sprouts","wegmans","lucky's","jake's","county market","hyatt","sysco","fresco","walmart","kroger","aldi","costco","safeway","publix","tesco","ikea","morrisons","carrefour","lidl","dollar tree","dollar general","rite aid","walgreens","best buy","home depot")
FIT_KEYS = ("lazarus","federated","department store","plaza","mall","christmas","window","macy","bloomingdale","filene","columbus","ohio","main street","discount","circular","newspaper","store","sign","building","liquidation","vacant","empty","abandoned","dead mall","former","shopping center","city center","herald square")
EMPTY = ("empty","vacant","abandoned","dead mall","liquidation","store closing","closing sale","former")
vis = json.load(open("work/bundle/visuals.json"))
meta = dict(vis["meta"])
for a in json.load(open("scripts/cfb_ep53/visual-manifest.json")):
    meta.setdefault(a["title"], {"url": a["url"]})
os.makedirs("work/img", exist_ok=True)
ready, ocr_out, banned, failed = {}, [], 0, 0
last = [0.0]
for title, m in meta.items():
    x = (title+" "+m.get("url","")).lower()
    if title in BAN_SLUGS or any(b in x for b in BAN):
        banned += 1; continue
    url = m.get("url", "")
    if not url: continue
    h = hashlib.md5(title.encode()).hexdigest()[:10]
    raw = f"work/img/{h}.raw"
    try:
        if url.startswith("local:"):
            shutil.copy("work/bundle/" + url[6:], raw)
        else:
            gap = 1.6 if "wikimedia.org" in url else 0.35
            wait = gap - (time.time() - last[0])
            if wait > 0: time.sleep(wait)
            last[0] = time.time()
            req = urllib.request.Request(url, headers={"User-Agent": "ClosedForBusinessEp54/1.0 (documentary; contact via github lentjay-AI-tech)"})
            open(raw, "wb").write(urllib.request.urlopen(req, timeout=60).read())
        im = Image.open(raw).convert("RGB")
        white = sum(1 for p in im.resize((64,36)).convert("L").getdata() if p > 235) / 2304
        if white > 0.62:
            failed += 1; continue
        tmp = raw + ".ocr.jpg"; oi = im.copy(); oi.thumbnail((1100,700)); oi.save(tmp, quality=80)
        out = subprocess.run(["tesseract", tmp, "stdout", "--psm", "11"], capture_output=True, text=True, timeout=60).stdout
        os.remove(tmp)
        on = " " + re.sub(r"[^a-z0-9']+", " ", out.lower()) + " "
        hit = next((d for d in OCR_BRANDS if re.search(r"\b" + re.escape(d) + r"\b", on)), None)
        if hit:
            ocr_out.append((title, hit)); continue
        ready[title] = hashlib.sha256(im.resize((64,36)).convert("L").tobytes()).hexdigest()
    except Exception as e:
        failed += 1; print("IMG FAIL", title, str(e)[:80], flush=True)
    finally:
        if os.path.exists(raw): os.remove(raw)
# distinct by pixel hash
seen, distinct = set(), []
for t, hh in ready.items():
    if hh in seen: continue
    seen.add(hh); distinct.append(t)
fit = [t for t in distinct if any(k in t.lower() for k in FIT_KEYS) and not any(k in t.lower() for k in EMPTY)]
empty = [t for t in distinct if any(k in t.lower() for k in EMPTY)]
# Projected slots: spoken words in committed script (paras excl opening
# plug + infomercial para) at 2.7 words/s (Ep53 final measured 2.74),
# infomercial 81.5s excluded, 8.5s avg shots, plate every 3rd slot.
_script = open("work/bundle/ep54-script-fixed.md").read()
_paras = [p.strip() for p in _script.split("\n\n") if p.strip()]
_spoken_words = sum(len(p.split()) for i, p in enumerate(_paras) if i not in (1, 11)) + 45
slots = math.ceil((_spoken_words / 2.7) / 8.5)
plates = slots // 3
supply = len(fit) + min(12, len(empty)) + plates
proof = {"projected_photo_slots": slots, "plates_cap": plates, "fit_ready": len(fit),
         "empty_ready": len(empty), "empty_capped": min(12, len(empty)),
         "distinct_ready": len(distinct), "supply": supply,
         "ocr_excluded": ocr_out, "title_banned": banned, "fetch_failed": failed,
         "pool_total": len(meta), "spoken_words": _spoken_words}
print("POOL PROOF", json.dumps(proof), flush=True)
os.makedirs("out-ep54", exist_ok=True)
json.dump(proof, open("out-ep54/pool-proof.json", "w"), indent=1)
assert len(fit) >= 130, f"SEND_BACK fit photos {len(fit)}<130 plates would dominate"
assert supply >= slots, f"SEND_BACK POOL PROOF supply {supply}/{slots} - no doomed render"
print(f"POOL PROOF PASS supply {supply}/{slots} fit {len(fit)} plates {plates} ocr_excluded {len(ocr_out)}", flush=True)
