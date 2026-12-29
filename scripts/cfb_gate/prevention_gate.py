#!/usr/bin/env python3
"""CFB prevention gate (Sean Cannell seat, 2026-12-29).

Upload mode MUST NOT run without a committed judge verdict bound to the
exact render: scripts/cfb_ep<EP>/judge-verdict-<render_run_id>.json with
{"episode":51,"render_run_id":"<id>","verdict":"PASS","overall":>90,
 "parts":{">=6 parts, every score >90},"judges":[">=3 distinct names"],
 "final_sha256":"<sha256 of decrypted final-ep<EP>-4k.mp4>"}
Exactly 90 = SEND_BACK. Slot gate: private + exact publishAt below.
Ep52 SLOT_CONFLICT: package publishAt 2026-12-31T01:00:00Z = Dec30 20:00 ET
collides Ep51 cure slot; Dec31 20:00 ET = Ep53, Jan1 20:00 ET = Ep54.
Coordinator must assign Ep52 a slot, then update SLOTS here + package +
upload_ep52.py assert together. Until then Ep52 upload fails closed.
"""
import argparse, hashlib, json, os, sys

SLOTS = {51: "2026-12-31T01:00:00Z",   # Dec30 20:00 ET cure slot
         52: None,                      # SLOT_CONFLICT, see docstring
         53: "2027-01-01T01:00:00Z",   # Dec31 20:00 ET
         54: "2027-01-02T01:00:00Z"}   # Jan1 20:00 ET

def fail(msg):
    print(f"::error::PREVENTION_GATE {msg}"); sys.exit(1)

def check(ep, render_run_id, verdict_path, pkg_path, final_path, work):
    if not str(render_run_id).isdigit():
        fail(f"upload requires numeric render_run_id, got {render_run_id!r}")
    if not os.path.isfile(verdict_path):
        fail(f"no judge verdict {verdict_path} - upload barred until judges "
             f"PASS >90 every part on render {render_run_id} and verdict committed")
    v = json.load(open(verdict_path))
    if v.get("episode") != ep: fail(f"verdict episode {v.get('episode')} != {ep}")
    if str(v.get("render_run_id")) != str(render_run_id):
        fail(f"verdict render_run_id {v.get('render_run_id')} != {render_run_id}")
    if v.get("verdict") != "PASS": fail(f"verdict {v.get('verdict')} != PASS")
    if not isinstance(v.get("overall"), (int, float)) or v["overall"] <= 90:
        fail(f"overall {v.get('overall')} <=90 SEND_BACK")
    parts = v.get("parts") or {}
    if len(parts) < 6: fail(f"parts {len(parts)} <6 scored parts required")
    bad = {k: s for k, s in parts.items()
           if not isinstance(s, (int, float)) or s <= 90}
    if bad: fail(f"parts <=90 SEND_BACK {bad}")
    judges = v.get("judges") or []
    if len(set(judges)) < 3: fail(f"judges {judges} <3 distinct")
    slot = SLOTS[ep]
    if slot is None:
        fail(f"Ep{ep} SLOT_CONFLICT package slot collides Ep51 Dec30/Ep53 "
             "Dec31/Ep54 Jan1 20:00 ET - coordinator assign slot first")
    pkg = json.load(open(pkg_path))
    if pkg.get("privacy") != "private": fail(f"privacy {pkg.get('privacy')} != private")
    if pkg.get("publishAt") != slot:
        fail(f"publishAt {pkg.get('publishAt')} != slot {slot}")
    sha = hashlib.sha256(open(final_path, "rb").read()).hexdigest()
    if v.get("final_sha256") != sha:
        fail("final_sha256 mismatch - verdict not bound to this final file")
    if ep == 51:
        mpath = os.path.join(work, "piece-manifest.json")
        if not os.path.isfile(mpath): fail("Ep51 piece-manifest.json missing")
        m = json.load(open(mpath))
        shots = [p for p in m.get("pieces", []) if "shot" in p]
        if m.get("no_repeat_gate") != "PASS": fail("Ep51 no_repeat_gate != PASS")
        if m.get("max_repeat", 99) > 1: fail(f"Ep51 max_repeat {m.get('max_repeat')} >1")
        if m.get("distinct") != m.get("slots") or len(shots) != m.get("slots"):
            fail(f"Ep51 distinct {m.get('distinct')} slots {m.get('slots')} shots {len(shots)}")
        if len({p["asset"] for p in shots}) != len(shots):
            fail("Ep51 repeated asset in manifest")
        nocredit = [p["asset"] for p in shots
                    if not (p.get("license") and p.get("artist") and p.get("source_url"))]
        if nocredit: fail(f"Ep51 credits missing {nocredit[:5]}")
        nofit = [p["asset"] for p in shots if p.get("fit") is not True]
        if nofit: fail(f"Ep51 FIT unverified {nofit[:5]}")
        cpath = os.path.join(work, "credits.txt")
        if not os.path.isfile(cpath) or len(open(cpath).read().strip().splitlines()) < len(shots):
            fail("Ep51 credits.txt missing/short")
    print(f"PREVENTION_GATE PASS ep{ep} render {render_run_id} overall "
          f"{v['overall']} parts {len(parts)}/{len(parts)} >90 slot private {slot}")

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--episode", type=int, required=True)
    a.add_argument("--render-run-id", required=True)
    a.add_argument("--work", default="work/a")
    x = a.parse_args()
    check(x.episode, x.render_run_id,
          f"scripts/cfb_ep{x.episode}/judge-verdict-{x.render_run_id}.json",
          f"{x.work}/ep{x.episode}-upload-package-with-infomercial.json",
          f"{x.work}/final-ep{x.episode}-4k.mp4", x.work)
