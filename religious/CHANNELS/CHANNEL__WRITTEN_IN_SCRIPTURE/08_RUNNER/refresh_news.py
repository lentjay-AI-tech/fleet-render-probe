#!/usr/bin/env python3
"""
Refreshes the nb6_news notebook from free RSS feeds. No API key.

  python refresh_news.py --root /path/to/CHANNEL_FOLDER
  python refresh_news.py --root ... --fixture-dir DIR   # offline test: reads <feed name>.xml from DIR

Feeds and keywords come from manifest.json -> "news":
  "news": {
    "feeds": [{"name": "google_trends_us", "url": "https://trends.google.com/trending/rss?geo=US"},
              {"name": "google_news", "url": "https://news.google.com/rss/search?q=...+when:7d&hl=en-US&gl=US&ceid=US:en"}],
    "keywords": ["archaeolog", "empire", ...],
    "max_age_days": 14,
    "keep": 8
  }

Rules:
- Only items whose title/description hit a niche keyword are kept.
- Items older than max_age_days are dropped, unless fewer than 5 would remain (the notebook needs 5 to stay "ready").
- Score = keyword hits x 10 + Trends traffic (if any) + freshness bonus. Top `keep` items become sources.
- Hand-written sources marked "auto": false are never touched.
"""
import argparse, datetime as dt, email.utils, html, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (video-pipeline news refresh)"


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def strip_html(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def parse_date(text):
    try:
        d = email.utils.parsedate_to_datetime(text)
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def traffic_num(text):
    m = re.search(r"([\d,]+)", text or "")
    return int(m.group(1).replace(",", "")) if m else 0


def parse_feed(name, raw):
    items = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        get = lambda tag: (it.findtext(tag) or "").strip()
        traffic, news_snips = 0, []
        for child in it:
            tag = child.tag.split("}")[-1]
            if tag == "approx_traffic":
                traffic = traffic_num(child.text)
            if tag == "news_item":  # Google Trends attaches related articles
                t = next((c.text for c in child if c.tag.endswith("news_item_title")), "")
                u = next((c.text for c in child if c.tag.endswith("news_item_url")), "")
                if t:
                    news_snips.append(f"{strip_html(t)} ({u})")
        source = it.find("source")
        items.append({
            "feed": name, "title": strip_html(get("title")), "link": get("link"),
            "desc": strip_html(get("description")), "date": parse_date(get("pubDate")),
            "traffic": traffic, "related": news_snips[:3],
            "outlet": strip_html(source.text) if source is not None and source.text else "",
        })
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--fixture-dir")
    a = ap.parse_args()

    man = json.load(open(os.path.join(a.root, "manifest.json")))
    cfg = man.get("news")
    if not cfg:
        print("No 'news' block in manifest; skipping.")
        return
    nb_dir = os.path.join(a.root, "01_NOTEBOOKS", "nb6_news")
    smp = os.path.join(nb_dir, "sources_manifest.json")
    sm = json.load(open(smp))
    kws = [k.lower() for k in cfg["keywords"]]
    now = dt.datetime.now(dt.timezone.utc)
    max_age = dt.timedelta(days=cfg.get("max_age_days", 14))

    found, errors = [], []
    for f in cfg["feeds"]:
        try:
            raw = (open(os.path.join(a.fixture_dir, f["name"] + ".xml"), "rb").read()
                   if a.fixture_dir else fetch(f["url"]))
            found += parse_feed(f["name"], raw)
        except Exception as e:
            errors.append(f"{f['name']}: {type(e).__name__}: {e}")

    def score(i):
        text = f"{i['title']} {i['desc']} {' '.join(i['related'])}".lower()
        hits = [k for k in kws if k in text]
        i["hits"] = hits
        age_days = (now - i["date"]).days if i["date"] else 30
        return len(hits) * 10 + min(i["traffic"], 50000) / 1000 + max(0, 14 - age_days)

    seen, fresh = set(), []
    for i in found:
        key = i["title"].lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        s = score(i)
        if i["hits"] and (not i["date"] or now - i["date"] <= max_age):
            i["score"] = round(s, 1)
            fresh.append(i)
    fresh.sort(key=lambda i: i["score"], reverse=True)
    keep = cfg.get("keep", 8)

    manual = [x for x in sm["sources"] if not x.get("auto", True) and not x.get("placeholder")]
    old_auto = [x for x in sm["sources"] if x.get("auto", True) and not x.get("placeholder")]

    new_sources = []
    for n, i in enumerate(fresh[:keep], 1):
        sid = f"nb6_news_auto{n}"
        rel = f"sources/{sid}.md"
        when = i["date"].strftime("%Y-%m-%d") if i["date"] else "unknown date"
        reason = (f"Auto-picked {now:%Y-%m-%d} from {i['feed']}: keyword hits {i['hits']}"
                  + (f", Trends traffic {i['traffic']:,}+" if i["traffic"] else "")
                  + f", published {when}, score {i['score']}.")
        body = [f"# {i['title']}", "", f"Source: {i['link']}", f"Outlet: {i['outlet'] or i['feed']}",
                f"Published: {when}", f"Why chosen: {reason}", "", i["desc"] or "(feed gave no summary)"]
        if i["related"]:
            body += ["", "Related coverage:"] + [f"- {r}" for r in i["related"]]
        body += ["", "Verify the details against the original article before scripting; RSS gives headlines and short summaries only."]
        with open(os.path.join(nb_dir, rel), "w", encoding="utf-8") as fh:
            fh.write("\n".join(body) + "\n")
        new_sources.append({"id": sid, "title": i["title"], "url": i["link"], "file": rel,
                            "placeholder": False, "auto": True, "published": when, "selection_reason": reason})

    # never drop below 5 ready sources: top up with the newest previous auto items
    if len(manual) + len(new_sources) < 5:
        prev = sorted(old_auto, key=lambda x: x.get("published", ""), reverse=True)
        new_ids = {x["id"] for x in new_sources}
        for x in prev:
            if len(manual) + len(new_sources) >= 5:
                break
            if x["id"] not in new_ids and os.path.exists(os.path.join(nb_dir, x["file"])):
                new_sources.append(x)

    # delete auto files that are no longer referenced
    keep_files = {x["file"] for x in manual + new_sources}
    for x in old_auto:
        fp = os.path.join(nb_dir, x["file"])
        if x["file"] not in keep_files and os.path.exists(fp):
            os.remove(fp)

    sm["sources"] = manual + new_sources
    sm["last_refresh"] = now.isoformat(timespec="seconds")
    sm["last_refresh_errors"] = errors
    json.dump(sm, open(smp, "w"), indent=2, ensure_ascii=False)
    print(f"nb6 refreshed: {len(new_sources)} sources ({len(fresh)} matched of {len(found)} items). Errors: {errors or 'none'}")


if __name__ == "__main__":
    main()
