#!/usr/bin/env python3
"""
Clone = copy the template folder + fill the clone fields. Nothing else gets edited by hand.

  python clone.py --template /path/TEMPLATE__DEFAULT_PIPELINE --dest /path/CHANNELS \
      --name "Rabbit Hole Radio" --id UCxxxxxxxx --niche "unsolved mysteries" \
      [--nb1 LINK --nb2 LINK ... --nb6 LINK]

Notebook links can also be filled in later inside manifest.json.
"""
import argparse, datetime as dt, json, os, re, shutil, sys
from zoneinfo import ZoneInfo

NB = ["nb1_bible", "nb2_competitors", "nb3_audience", "nb4_research", "nb5_examples", "nb6_news"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--dest", required=True, help="parent folder the clone goes into")
    ap.add_argument("--name", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--niche", required=True)
    for i in range(1, 7):
        ap.add_argument(f"--nb{i}", default=None)
    a = ap.parse_args()

    slug = re.sub(r"[^A-Za-z0-9]+", "_", a.name).strip("_").upper()
    target = os.path.join(a.dest, f"CHANNEL__{slug}")
    if os.path.exists(target):
        sys.exit(f"{target} already exists. Not overwriting.")
    shutil.copytree(a.template, target, ignore=shutil.ignore_patterns("*.lock", "__pycache__"))

    mp = os.path.join(target, "manifest.json")
    m = json.load(open(mp))
    stamp = dt.datetime.now(ZoneInfo("America/New_York")).isoformat(timespec="seconds")
    m.update(channel_name=a.name, channel_id=a.id, niche=a.niche, created=stamp, last_modified=stamp)
    for i, key in enumerate(NB, 1):
        link = getattr(a, f"nb{i}")
        if link:
            m["notebooks"][key] = link
            smp = os.path.join(target, "01_NOTEBOOKS", key, "sources_manifest.json")
            sm = json.load(open(smp)); sm["notebooklm_link"] = link
            json.dump(sm, open(smp, "w"), indent=2)
    json.dump(m, open(mp, "w"), indent=2)

    # fresh state + empty log for the clone
    st = os.path.join(target, "06_STATE", "state.json")
    s = json.load(open(st)); s.update(status="EMPTY", cycle=0, run_id=None, build={}, updated=stamp)
    json.dump(s, open(st, "w"), indent=2)
    json.dump([], open(os.path.join(target, "07_LOGS", "run_log.json"), "w"))
    print(f"Cloned -> {target}\nNext: fill all 6 notebooks (5+ real sources each), set build_hooks, then run runner.py.")

if __name__ == "__main__":
    main()
