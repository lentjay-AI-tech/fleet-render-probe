#!/usr/bin/env python3
"""
Always-on stage runner, v2.1_6NB_2GEM.

Reads manifest.json -> knows which channel it is.
Reads 06_STATE/state.json -> runs whatever stage is next, writes the next status, exits.

  python runner.py --root /path/to/CHANNEL_FOLDER          # run ONE stage, then exit (idle-trigger mode)
  python runner.py --root /path/to/CHANNEL_FOLDER --loop   # keep going until DONE / HALTED / blocked (11pm auto-pull)
  python runner.py --root ... --dry-run                    # fake Gemini output, no API key needed (testing)
  python runner.py --root ... --mode cloud   # only Gem/QA/state stages (GitHub Actions). Stops at WAITING_BUILD.
  python runner.py --root ... --mode render  # only build/QA/upload stages (your machine).
  python runner.py --root ... --approve                    # you approved the private upload -> clears the flag

State machine:
  EMPTY -> WAITING_GEM1 -> WAITING_GEM2 -> WAITING_GEM3 -> WAITING_BUILD -> WAITING_QA -> WAITING_UPLOAD -> DONE -> WAITING_GEM1
  Side states: WAITING_REWRITE (script failed QA), HALTED (needs a human; the runner won't touch it)
"""
import argparse, datetime as dt, glob, json, os, re, shutil, statistics, subprocess, sys, time
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/New_York")
NOTEBOOKS = ["nb1_bible", "nb2_competitors", "nb3_audience", "nb4_research", "nb5_examples", "nb6_news"]
BUILD_STEPS = ["scrape", "script_polish", "broll", "voice", "edit"]
WORD_RANGES = {"short_60s": (120, 160), "short_2min": (260, 320), "long_9min": (1200, 1350),
               "long_30min": (4300, 4700), "long_60min": (7800, 9000)}
VISUAL_TYPES = {"real_footage", "broll", "diagram", "text_on_screen"}
ASSET_VISUAL_TYPES = VISUAL_TYPES | {"ai_reconstruction"}
DEFAULT_ASSET_SOURCES = ["Library of Congress", "Wikimedia Commons", "The Met Open Access", "Smithsonian Open Access",
                         "NASA", "Pexels", "Pixabay", "Shared Drive B-roll", "Google Flow/Imagen"]
GEM3_BATCH = 40
MAX_GEM1_ATTEMPTS = 3
WPM = 150

def word_range(fmt):
    """Named formats use the table; any other short_Ns / long_Nmin gets N x 150 wpm +/-5%."""
    if fmt in WORD_RANGES:
        return WORD_RANGES[fmt]
    m = re.fullmatch(r"(short|long)_(\d+)(s|min)", fmt)
    if not m:
        raise ValueError(f"unknown format {fmt!r}")
    minutes = int(m.group(2)) / (60 if m.group(3) == "s" else 1)
    target = minutes * WPM
    return int(target * 0.95), int(target * 1.05)
MODE_STAGES = {
    "cloud": {"EMPTY", "WAITING_GEM1", "WAITING_GEM2", "WAITING_REWRITE", "WAITING_GEM3", "DONE"},
    "render": {"WAITING_BUILD", "WAITING_QA", "WAITING_UPLOAD"},
}


# ---------- io ----------
def now():
    return dt.datetime.now(TZ)

def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def jsave(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)  # atomic: a crash never leaves half a state file


class Runner:
    def __init__(self, root, dry_run=False, mode="all"):
        self.root = os.path.abspath(root)
        self.dry = dry_run
        self.mode = mode
        self.m = jload(self.p("manifest.json"))
        self.state_path = self.p(self.m["state_file"])
        self.lock_path = self.p(self.m["lock_file"])
        self.log_path = self.p(self.m["run_log"])
        self.s = jload(self.state_path)
        self.cfg = jload(self.p(self.m["gems"]["config"]))
        self.qa = self.m["pipeline"]["qa_gate"]

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    # ---------- logging / state ----------
    def log(self, stage, result, detail="", fixed=False):
        entry = {"ts": now().isoformat(timespec="seconds"), "channel": self.m["channel_name"],
                 "cycle": self.s.get("cycle"), "run_id": self.s.get("run_id"),
                 "stage": stage, "result": result, "detail": detail, "fixed_itself": fixed}
        log = jload(self.log_path) if os.path.exists(self.log_path) else []
        log.append(entry)
        jsave(self.log_path, log)
        print(f"[{entry['ts']}] {stage}: {result} {detail}")

    def set_status(self, status, **kw):
        self.s["status"] = status
        self.s.update(kw)
        self.s["updated"] = now().isoformat(timespec="seconds")
        jsave(self.state_path, self.s)

    # ---------- lock ----------
    def acquire_lock(self):
        if os.path.exists(self.lock_path):
            age_min = (time.time() - os.path.getmtime(self.lock_path)) / 60
            if age_min < self.m.get("lock_stale_minutes", 180):
                print(f"Locked ({age_min:.0f} min old). Another run is active. Exiting.")
                return False
            os.remove(self.lock_path)
            self.log("lock", "STALE_LOCK_CLEARED", f"lock was {age_min:.0f} min old", fixed=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, f"{os.getpid()} {now().isoformat()}".encode())
        os.close(fd)
        return True

    def release_lock(self):
        if os.path.exists(self.lock_path):
            os.remove(self.lock_path)

    # ---------- guards ----------
    def check_cloned(self):
        unfilled = [k for k in ("channel_name", "channel_id", "niche") if "[[" in str(self.m.get(k, ""))]
        if unfilled:
            sys.exit(f"Refusing to run: manifest.json still has template placeholders in {unfilled}. "
                     f"Clone it with clone.py first. The template itself never runs.")

    # ---------- notebooks ----------
    def notebook_sources(self):
        """Returns (text_by_notebook, known_source_ids, readiness_problems)."""
        texts, ids, problems = {}, set(), []
        cap = self.cfg.get("max_source_chars_per_notebook", 60000)
        for nb in NOTEBOOKS:
            sm = jload(self.p("01_NOTEBOOKS", nb, "sources_manifest.json"))
            real, chunks = 0, []
            for src in sm["sources"]:
                if src.get("placeholder", True):
                    continue
                fp = self.p("01_NOTEBOOKS", nb, src["file"])
                if not os.path.exists(fp):
                    problems.append(f"{nb}: {src['id']} listed but file missing ({src['file']})")
                    continue
                body = open(fp, encoding="utf-8", errors="ignore").read().strip()
                if len(body) < 200:
                    problems.append(f"{nb}: {src['id']} is too thin (<200 chars)")
                    continue
                real += 1
                ids.add(src["id"])
                chunks.append(f"### [{src['id']}] {src.get('title','')}\n{body}")
            need = sm.get("min_real_sources", 5)
            if real < need:
                problems.append(f"{nb}: {real}/{need} real sources")
            texts[nb] = "\n\n".join(chunks)[:cap]
        return texts, ids, problems

    def notebooks_block(self, texts):
        return "\n\n".join(f"===== NOTEBOOK: {nb} =====\n{texts[nb] or '(empty)'}" for nb in NOTEBOOKS)

    # ---------- gemini ----------
    def gemini(self, prompt, gem_key):
        if self.dry:
            return None  # caller substitutes fake output
        from google import genai
        from google.genai import types
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set (Colab secret or env var).")
        g = self.cfg[gem_key]
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(
            model=self.cfg["model"], contents=prompt,
            config=types.GenerateContentConfig(
                temperature=g["temperature"], max_output_tokens=g["max_output_tokens"],
                response_mime_type="application/json"))
        txt = resp.text.strip()
        txt = re.sub(r"^```(?:json)?|```$", "", txt).strip()
        return json.loads(txt)

    def fill(self, template, **extra):
        out = template.replace("{{CHANNEL_NAME}}", self.m["channel_name"]).replace("{{NICHE}}", self.m["niche"])
        out = out.replace("{{VOICE}}", str(self.m["pipeline"].get("voice", "")))
        note = self.s.get("rewrite_note")
        out = out.replace("{{REWRITE_NOTE}}", f"\n## REWRITE: the last attempt failed QA. Fix this:\n{note}\n" if note else "")
        for k, v in extra.items():
            out = out.replace("{{" + k + "}}", v)
        return out

    # ---------- topic queue ----------
    def next_queue_item(self):
        done = set(self.s.get("queue_done", []))
        for item in self.m.get("topic_queue", []):
            if item.get("status", "queued") == "queued" and item["code"] not in done:
                return item
        return None

    # ---------- stages ----------
    def stage_empty(self):
        _, _, problems = self.notebook_sources()
        if problems:
            self.log("readiness", "NOT_READY", "; ".join(problems))
            return False
        self.set_status("WAITING_GEM1")
        self.log("readiness", "READY", "all 6 notebooks have enough real sources")
        return True

    def stage_gem1(self):
        texts, ids, problems = self.notebook_sources()
        if problems:
            self.set_status("EMPTY")
            self.log("gem1", "BACK_TO_EMPTY", "notebooks no longer ready: " + "; ".join(problems))
            return False
        self.s["attempts"]["gem1"] += 1
        q = self.next_queue_item()
        queue_note = ""
        if q:
            queue_note = (f"\n## QUEUED TOPIC (required)\nRank 1 MUST be this exact title: \"{q['title']}\"\n"
                          f"Build its hook, angle, scores and 3+ citations from the notebooks. Ranks 2-3 are your free picks.\n")
        prompt = self.fill(open(self.p(self.m["gems"]["gem1_topic_miner"]), encoding="utf-8").read(),
                           QUEUE_NOTE=queue_note)
        prompt += "\n\n---\nNOTEBOOKS:\n" + self.notebooks_block(texts)
        out = self.gemini(prompt, "gem1") or fake_gem1(self, ids)

        if self.dry and q:
            out["topics"][0]["title"] = q["title"]
        problems = qa_topics(out, ids, self.qa["topic_min_citations"])
        if q and sorted(out.get("topics", []), key=lambda x: x.get("rank", 99))[0].get("title", "").strip().lower() != q["title"].strip().lower():
            problems.append(f"rank 1 must be the queued topic: {q['title']}")
        if problems:
            if self.s["attempts"]["gem1"] >= MAX_GEM1_ATTEMPTS:
                self.set_status("HALTED", last_error="Gem 1 failed QA %d times: %s" % (MAX_GEM1_ATTEMPTS, problems))
                self.log("gem1_qa", "HALTED", "; ".join(problems))
                return False
            self.set_status("WAITING_GEM1", rewrite_note="; ".join(problems))
            self.log("gem1_qa", "FAIL_RETRY", "; ".join(problems))
            return True

        date = now().strftime("%Y-%m-%d")
        rel = f"03_OUTPUT__Topics/topic_pick_{date}.json"
        jsave(self.p(rel), out)
        fixed = self.s["attempts"]["gem1"] > 1
        self.s["attempts"]["gem1"] = 0
        formats = list(self.m["pipeline"]["formats"])
        if q and q.get("format"):
            formats = [f for f in formats if f.startswith("short")] + [q["format"]]
        self.set_status("WAITING_GEM2", topic_file=rel, rewrite_note=None,
                        run_id=f"{date}_c{self.s['cycle']}", queue_item=q["code"] if q else None,
                        formats_this_run=formats)
        self.log("gem1", "PASS", f"#1: {out['topics'][0]['title']}", fixed=fixed)
        return True

    def stage_gem2(self):
        texts, ids, _ = self.notebook_sources()
        topic = jload(self.p(self.s["topic_file"]))["topics"][0]
        base = open(self.p(self.m["gems"]["gem2_script_writer"]), encoding="utf-8").read()
        banned = jload(self.p(self.qa["script_banned_phrases_file"]))
        self.s["attempts"]["gem2"] += 1
        date = self.s["run_id"].split("_c")[0]
        scripts, all_problems = {}, []
        for fmt in self.s.get("formats_this_run") or self.m["pipeline"]["formats"]:
            prompt = self.fill(base, FORMAT=fmt, TOPIC_JSON=json.dumps(topic, indent=2))
            prompt += "\n\n---\nNOTEBOOKS:\n" + self.notebooks_block(texts)
            out = self.gemini(prompt, "gem2") or fake_gem2(self, topic, fmt, ids)
            out["_hosts"] = self.m["pipeline"].get("hosts", [])
            probs = qa_script(out, topic, fmt, banned, ids)
            all_problems += [f"[{fmt}] {x}" for x in probs]
            scripts[fmt] = out

        if all_problems:
            if self.s["attempts"]["gem2"] >= self.qa["script_max_rewrites"]:
                self.set_status("HALTED", last_error="Script failed QA %d times" % self.s["attempts"]["gem2"])
                self.log("gem2_qa", "HALTED", "; ".join(all_problems))
                return False
            self.set_status("WAITING_REWRITE", rewrite_note="; ".join(all_problems))
            self.log("gem2_qa", "FAIL_REWRITE", "; ".join(all_problems))
            return True

        files = {}
        for fmt, out in scripts.items():
            stem = f"04_OUTPUT__Scripts/script_{date}_{fmt}"
            jsave(self.p(stem + ".json"), out)
            with open(self.p(stem + ".md"), "w", encoding="utf-8") as f:
                f.write(script_to_md(out))
            files[fmt] = stem + ".json"
        fixed = self.s["attempts"]["gem2"] > 1
        self.s["attempts"]["gem2"] = 0
        build = {fmt: {"steps": {st: "PENDING" for st in BUILD_STEPS}, "rebuilds": 0} for fmt in files}
        self.set_status("WAITING_GEM3", script_file=files, rewrite_note=None, build=build)
        self.log("gem2", "PASS", f"scripts: {list(files)}", fixed=fixed)
        return True

    def stage_gem3(self):
        pipe = self.m["pipeline"]
        max_sec = float(pipe.get("max_scene_seconds", 6.0))
        sources = pipe.get("asset_sources") or DEFAULT_ASSET_SOURCES
        hosts = pipe.get("hosts", [])
        gem_path = self.m["gems"].get("gem3_asset_builder", "02_GEMS/gem3_asset_builder_prompt.md")
        base = open(self.p(gem_path), encoding="utf-8").read()
        base = (base.replace("{{FOOTAGE_RULE}}", str(pipe.get("footage_rule", "")))
                    .replace("{{VISUAL_MIX}}", str(pipe.get("visual_mix", "not specified")))
                    .replace("{{ASSET_SOURCES}}", ", ".join(sources))
                    .replace("{{AUDIO_RULES}}", str(pipe.get("audio_rules", "music bed under voice, voice always on top")))
                    .replace("{{MAX_SCENE_SECONDS}}", str(max_sec)))
        self.s["attempts"].setdefault("gem3", 0)
        self.s["attempts"]["gem3"] += 1
        date = self.s["run_id"].split("_c")[0]
        assets, all_problems = {}, []
        for fmt, rel in self.s["script_file"].items():
            script = jload(self.p(rel))
            scenes = chunk_script(script, max_sec)
            cues = {}
            for i in range(0, len(scenes), GEM3_BATCH):
                batch = scenes[i:i + GEM3_BATCH]
                brief = [{"scene_id": sc["scene_id"], "speaker": sc["speaker"],
                          "visual_hint": f"{sc['visual_type']}: {sc['visual_query']}", "narration": sc["narration"]}
                         for sc in batch]
                prompt = self.fill(base, SCENES_JSON=json.dumps(brief, ensure_ascii=False, indent=1))
                out = self.gemini(prompt, "gem3") or fake_gem3(batch, sources)
                for c in out.get("scenes", []):
                    cues[c.get("scene_id")] = c
                if not self.dry and i + GEM3_BATCH < len(scenes):
                    time.sleep(self.cfg.get("gem3_pause_seconds", 7))  # stay under free-tier requests/minute
            table = merge_cues(scenes, cues)
            probs = qa_assets(table, sources, hosts, pipe.get("footage_rule"), pipe.get("min_real_share", 0.5))
            all_problems += [f"[{fmt}] {x}" for x in probs]
            assets[fmt] = table

        if all_problems:
            if self.s["attempts"]["gem3"] >= self.qa["script_max_rewrites"]:
                self.set_status("HALTED", last_error="Asset table failed QA %d times" % self.s["attempts"]["gem3"])
                self.log("gem3_qa", "HALTED", "; ".join(all_problems[:10]))
                return False
            self.set_status("WAITING_GEM3", rewrite_note="; ".join(all_problems[:10]))
            self.log("gem3_qa", "FAIL_RETRY", "; ".join(all_problems[:10]))
            return True

        files = {}
        for fmt, table in assets.items():
            stem = f"04_OUTPUT__Scripts/assets_{date}_{fmt}"
            jsave(self.p(stem + ".json"), {"format": fmt, "scene_count": len(table),
                                           "total_seconds": round(table[-1]["end"], 1), "scenes": table})
            write_assets_csv(self.p(stem + ".csv"), table)
            files[fmt] = stem + ".json"
        fixed = self.s["attempts"]["gem3"] > 1
        self.s["attempts"]["gem3"] = 0
        self.set_status("WAITING_BUILD", assets_file=files, rewrite_note=None)
        self.log("gem3", "PASS", ", ".join(f"{f}: {len(t)} scenes / {t[-1]['end']/60:.1f} min" for f, t in assets.items()),
                 fixed=fixed)
        return True

    def run_hook(self, name, fmt):
        cmd = self.m["build_hooks"].get(name)
        run_dir = self.p("05_BUILD", self.s["run_id"], fmt)
        os.makedirs(os.path.join(run_dir, "work") if name != "upload" else run_dir, exist_ok=True)
        if self.dry:
            fake_hook(name, run_dir)
            return True, "dry-run"
        if not cmd:
            return None, f"hook '{name}' not configured in manifest.build_hooks"
        cmd = cmd.format(root=self.root, run_dir=run_dir, format=fmt,
                         script_json=self.p(self.s["script_file"][fmt]),
                         assets_json=self.p((self.s.get("assets_file") or {}).get(fmt, "")))
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        tail = (r.stdout[-400:] + r.stderr[-400:]).strip()
        return r.returncode == 0, tail

    def stage_build(self):
        # finds the next PENDING step for any format, runs it, saves. Resumes exactly where a crash stopped.
        for fmt, b in self.s["build"].items():
            for step in BUILD_STEPS:
                if b["steps"][step] == "DONE":
                    continue
                ok, detail = self.run_hook(step, fmt)
                if ok is None:
                    self.set_status("WAITING_BUILD", last_error=detail)
                    self.log(f"build:{fmt}:{step}", "BLOCKED", detail)
                    return False
                if not ok:
                    b["steps"][step] = "FAILED"
                    self.set_status("HALTED", last_error=f"{fmt}/{step}: {detail}")
                    self.log(f"build:{fmt}:{step}", "FAIL", detail)
                    return False
                b["steps"][step] = "DONE"
                self.set_status("WAITING_BUILD")
                self.log(f"build:{fmt}:{step}", "DONE")
                return True
        self.set_status("WAITING_QA")
        self.log("build", "ALL_STEPS_DONE")
        return True

    def stage_qa(self):
        tol = self.qa["av_length_tolerance_sec"]
        for fmt, b in self.s["build"].items():
            run_dir = self.p("05_BUILD", self.s["run_id"], fmt)
            final = os.path.join(run_dir, "final.mp4")
            voice = (glob.glob(os.path.join(run_dir, "voice.*")) or [None])[0]
            problem = None
            if not os.path.exists(final):
                problem = "final.mp4 missing"
            elif voice is None:
                problem = "voice file missing"
            else:
                vlen, alen = duration(final), duration(voice)
                if vlen is None or alen is None:
                    problem = "could not read durations (is ffprobe installed?)"
                elif abs(vlen - alen) > tol:
                    problem = f"A/V length mismatch: video {vlen:.2f}s vs voice {alen:.2f}s"
            if problem:
                b["rebuilds"] += 1
                if b["rebuilds"] > self.qa["build_max_clip_rebuilds"]:
                    self.set_status("HALTED", last_error=f"{fmt}: {problem} after {b['rebuilds']-1} rebuilds")
                    self.log(f"build_qa:{fmt}", "HALTED", problem)
                    return False
                b["steps"]["edit"] = "PENDING"  # rebuild THAT clip only
                self.set_status("WAITING_BUILD")
                self.log(f"build_qa:{fmt}", "FAIL_REBUILD_CLIP", problem)
                return True
        # all formats passed: clean up intermediates, keep finals/voice/thumbnails/logs
        for fmt in self.s["build"]:
            shutil.rmtree(self.p("05_BUILD", self.s["run_id"], fmt, "work"), ignore_errors=True)
        fixed = any(b["rebuilds"] for b in self.s["build"].values())
        self.set_status("WAITING_UPLOAD")
        self.log("build_qa", "PASS", "intermediates deleted", fixed=fixed)
        return True

    def stage_upload(self):
        for fmt in self.s["build"]:
            ok, detail = self.run_hook("upload", fmt)
            if ok is None:
                self.set_status("WAITING_UPLOAD", last_error=detail)
                self.log(f"upload:{fmt}", "BLOCKED", detail)
                return False
            if not ok:
                self.set_status("HALTED", last_error=f"upload {fmt}: {detail}")
                self.log(f"upload:{fmt}", "FAIL", detail)
                return False
        self.set_status("DONE", publish_pending_approval=self.m["pipeline"]["publish_requires_approval"],
                        last_error=None)
        tail = ", waiting on Jay's approval to publish" if self.m["pipeline"]["publish_requires_approval"] else ", notify Jay"
        self.log("upload", "DONE", f"uploaded as {self.m['pipeline']['upload_visibility']}{tail}")
        return True

    def stage_done(self):
        if self.s.get("queue_item"):
            self.s.setdefault("queue_done", []).append(self.s["queue_item"])
        self.set_status("WAITING_GEM1", cycle=self.s["cycle"] + 1, run_id=None, topic_file=None,
                        script_file=None, rewrite_note=None, build={}, attempts={"gem1": 0, "gem2": 0},
                        queue_item=None, formats_this_run=None, assets_file=None)
        self.log("cycle", "NEW_CYCLE", f"cycle {self.s['cycle']}")
        return True

    # ---------- dispatch ----------
    def step(self):
        st = self.s["status"]
        table = {"EMPTY": self.stage_empty, "WAITING_GEM1": self.stage_gem1,
                 "WAITING_GEM2": self.stage_gem2, "WAITING_REWRITE": self.stage_gem2,
                 "WAITING_GEM3": self.stage_gem3,
                 "WAITING_BUILD": self.stage_build, "WAITING_QA": self.stage_qa,
                 "WAITING_UPLOAD": self.stage_upload, "DONE": self.stage_done}
        if self.mode != "all" and st not in MODE_STAGES[self.mode]:
            other = "render machine" if self.mode == "cloud" else "nightly GitHub run"
            print(f"{self.m['channel_name']}: {st} belongs to the {other}. Nothing to do here.")
            return False
        if st == "HALTED":
            print(f"HALTED: {self.s.get('last_error')}. Fix it, then set status in state.json by hand.")
            return False
        try:
            return table[st]()
        except Exception as e:
            self.set_status(st, last_error=f"{type(e).__name__}: {e}")
            self.log(st, "ERROR", f"{type(e).__name__}: {e}")
            return False


# ---------- QA gates ----------
def qa_topics(out, known_ids, min_cites):
    probs = []
    topics = out.get("topics") if isinstance(out, dict) else None
    if not topics:
        return ["no topics returned"]
    t = sorted(topics, key=lambda x: x.get("rank", 99))[0]
    cites = t.get("citations", [])
    real = [c for c in cites if c.get("source_id") in known_ids]
    fake = [c.get("source_id") for c in cites if c.get("source_id") not in known_ids]
    if fake:
        probs.append(f"#1 topic cites sources that don't exist: {fake}")
    if len(real) < min_cites:
        probs.append(f"#1 topic has {len(real)} real citations, needs {min_cites}")
    if len({c['source_id'].rsplit('_src', 1)[0] for c in real}) < 2:
        probs.append("#1 topic citations must span at least 2 notebooks")
    if not t.get("hook") or not t.get("angle"):
        probs.append("#1 topic missing hook or angle")
    return probs

def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]

def qa_script(out, topic, fmt, banned, known_ids):
    probs = []
    segs = out.get("segments") or []
    if not segs:
        return ["no segments"]
    if out.get("topic_title", "").strip().lower() != topic["title"].strip().lower():
        probs.append("script drifted off the Gem 1 #1 topic (topic_title mismatch)")
    text = " ".join(s.get("narration", "") for s in segs)
    low = text.lower()
    hits = [ph for ph in banned["phrases"] if ph.lower() in low]
    hits += [pt for pt in banned.get("patterns", []) if re.search(pt, low)]
    if hits:
        probs.append(f"AI-slop phrases: {hits[:10]}")
    words = len(text.split())
    lo, hi = word_range(fmt)
    if not (lo * 0.95 <= words <= hi * 1.05):
        probs.append(f"{words} words, target {lo}-{hi}")
    for s in segs:
        if s.get("visual_type") not in VISUAL_TYPES or not s.get("visual_query"):
            probs.append(f"segment {s.get('id')} missing a valid visual")
            break
        bad = [c for c in s.get("citations", []) if c not in known_ids]
        if bad:
            probs.append(f"segment {s.get('id')} cites unknown sources {bad}")
            break
    hosts = out.get("_hosts") or []
    if hosts and any(s.get("speaker") not in hosts for s in segs):
        probs.append(f"every segment needs a speaker from {hosts}")
    # read-aloud heuristics: human speech varies sentence length and uses contractions
    lens = [len(x.split()) for x in sentences(text)]
    if len(lens) >= 8:
        if statistics.pstdev(lens) < 4:
            probs.append("sentence lengths too uniform (reads robotic)")
        if statistics.mean(lens) > 24:
            probs.append("sentences too long for read-aloud")
    if words > 150 and not re.search(r"\b\w+'(s|t|re|ve|ll|d|m)\b", text):
        probs.append("no contractions (reads stiff)")
    return probs

def chunk_script(script, max_sec):
    """Splits narration into scenes no longer than max_sec at 150 wpm, on sentence then comma then word boundaries.
    Narration is never changed: joining all scene text gives back the script text exactly (modulo spacing)."""
    max_words = max(4, int(max_sec * WPM / 60))
    scenes, t = [], 0.0
    for seg in script["segments"]:
        units = []  # sentences, or clause/word slices of sentences that are too long on their own
        for sent in sentences(seg.get("narration", "")):
            words = sent.split()
            if len(words) <= max_words:
                units.append(sent)
                continue
            buf = []
            for part in re.split(r"(?<=[,;:])\s+", sent):
                pw = part.split()
                if buf and len(buf) + len(pw) > max_words:
                    units.append(" ".join(buf)); buf = []
                while len(pw) > max_words:
                    units.append(" ".join(pw[:max_words])); pw = pw[max_words:]
                buf += pw
            if buf:
                units.append(" ".join(buf))
        pieces, cur = [], []  # pack short units together up to the scene limit
        for u in units:
            uw = u.split()
            if cur and len(cur) + len(uw) > max_words:
                pieces.append(" ".join(cur)); cur = []
            cur += uw
        if cur:
            pieces.append(" ".join(cur))
        for piece in pieces:
            dur = round(len(piece.split()) / WPM * 60, 2)
            scenes.append({"scene_id": len(scenes) + 1, "segment_id": seg.get("id"), "chapter": seg.get("chapter"),
                           "speaker": seg.get("speaker"), "narration": piece,
                           "visual_type": seg.get("visual_type"), "visual_query": seg.get("visual_query"),
                           "citations": seg.get("citations", []),
                           "start": round(t, 2), "end": round(t + dur, 2), "duration": dur})
            t += dur
    return scenes

def merge_cues(scenes, cues):
    table = []
    for sc in scenes:
        c = cues.get(sc["scene_id"], {})
        row = dict(sc)
        row["visual"] = c.get("visual")
        row["audio"] = c.get("audio")
        table.append(row)
    return table

def qa_assets(table, allowed_sources, hosts, footage_rule, min_real_share):
    probs, allowed = [], {x.lower() for x in allowed_sources}
    missing = [r["scene_id"] for r in table if not r.get("visual") or not r.get("audio")]
    if missing:
        probs.append(f"{len(missing)} scenes have no cues (first: {missing[:5]})")
    for r in table:
        v, a = r.get("visual") or {}, r.get("audio") or {}
        if not v or not a:
            continue
        sid = r["scene_id"]
        if v.get("type") not in ASSET_VISUAL_TYPES:
            probs.append(f"scene {sid}: bad visual type {v.get('type')!r}"); break
        if not v.get("search_query") or len(v["search_query"].split()) < 2:
            probs.append(f"scene {sid}: search_query missing or too vague"); break
        bad = [x for x in v.get("sources", []) if x.lower() not in allowed]
        if not v.get("sources") or bad:
            probs.append(f"scene {sid}: sources must come from the allowed list (got {v.get('sources')})"); break
        if v.get("on_screen_text") and len(str(v["on_screen_text"]).split()) > 6:
            probs.append(f"scene {sid}: on_screen_text over 6 words"); break
        if hosts and a.get("speaker") != r.get("speaker"):
            probs.append(f"scene {sid}: audio speaker must be {r.get('speaker')!r}"); break
        if not a.get("delivery"):
            probs.append(f"scene {sid}: missing delivery direction"); break
    typed = [r["visual"]["type"] for r in table if r.get("visual")]
    if footage_rule == "real_footage_first" and typed:
        share = sum(t == "real_footage" for t in typed) / len(typed)
        if share < min_real_share:
            probs.append(f"real footage is {share:.0%} of scenes, rule needs at least {min_real_share:.0%}")
    repeats = sum(1 for a, b in zip(table, table[1:])
                  if a.get("visual") and b.get("visual") and a["visual"].get("search_query") == b["visual"].get("search_query"))
    if table and repeats / len(table) > 0.25:
        probs.append(f"{repeats} back-to-back repeated visuals (too static)")
    return probs

def write_assets_csv(path, table):
    import csv
    cols = ["scene", "start", "end", "duration", "chapter", "speaker", "narration", "visual_type", "search_query",
            "sources", "motion", "on_screen_text", "transition", "delivery", "sfx", "music", "ducking_db", "citations"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in table:
            v, a = r.get("visual") or {}, r.get("audio") or {}
            w.writerow([r["scene_id"], r["start"], r["end"], r["duration"], r.get("chapter") or "", r.get("speaker") or "",
                        r["narration"], v.get("type"), v.get("search_query"), " | ".join(v.get("sources", [])),
                        v.get("motion"), v.get("on_screen_text") or "", v.get("transition"), a.get("delivery"),
                        a.get("sfx") or "", a.get("music"), a.get("ducking_db"), " ".join(r.get("citations", []))])

def script_to_md(out):
    lines = [f"# {out.get('topic_title','')}", f"_format: {out.get('format')} | words: {out.get('total_words')}_", ""]
    for s in out["segments"]:
        lines += [f"## {s['id']}. {s.get('subject','')}",
                  f"**Visual ({s['visual_type']}):** {s['visual_query']}", "", s["narration"], ""]
    return "\n".join(lines)

def duration(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
        return float(r.stdout.strip())
    except Exception:
        return None


# ---------- dry-run fakes (testing only) ----------
def fake_gem1(r, ids):
    ids = sorted(ids)
    return {"date": now().strftime("%Y-%m-%d"), "channel": r.m["channel_name"], "topics": [
        {"rank": i + 1, "title": f"Test topic {i+1}", "hook": "Nobody saw this coming.", "angle": "Test angle.",
         "scores": {"trend": 7, "coverage": 8, "novelty": 6, "total": 21},
         "citations": [{"source_id": s, "notebook": s.rsplit('_src', 1)[0], "fact": "x"} for s in ids[i::7][:4]]}
        for i in range(3)]}

def fake_gem2(r, topic, fmt, ids):
    lo, hi = word_range(fmt)
    para = ("The town lost power at nine. Nobody knew why. By midnight, three crews were out on the ridge "
            "with flashlights and a map that didn't match the roads anymore. It's the kind of night people "
            "still argue about. ")
    n_words = len(para.split())
    reps = max(1, round((lo + hi) / 2 / n_words))
    per_seg = 3
    segs = []
    for i in range(0, reps, per_seg):
        k = min(per_seg, reps - i)
        segs.append({"id": len(segs) + 1, "chapter": None, "subject": f"part {len(segs)+1}",
                     "narration": (para * k).strip(), "visual_type": "real_footage",
                     "visual_query": "night power outage town", "on_screen_text": None,
                     "citations": [sorted(ids)[0]], "est_seconds": 20,
                     "speaker": (r.m["pipeline"].get("hosts") or [None, None])[len(segs) % 2] if r.m["pipeline"].get("hosts") else None})
    return {"date": now().strftime("%Y-%m-%d"), "channel": r.m["channel_name"], "format": fmt,
            "topic_title": topic["title"], "title_options": ["a", "b", "c"], "segments": segs,
            "total_words": reps * n_words, "est_total_seconds": reps * n_words / 2.5}

def fake_gem3(batch, sources):
    out = []
    for i, sc in enumerate(batch):
        kind = "real_footage" if i % 3 else "diagram"
        out.append({"scene_id": sc["scene_id"],
                    "visual": {"type": kind, "search_query": f"test query {sc['scene_id']} archival", "sources": [sources[0]],
                               "motion": "slow push-in", "on_screen_text": None, "transition": "cut"},
                    "audio": {"speaker": sc["speaker"], "delivery": "measured", "sfx": None, "music": "continue",
                              "ducking_db": -18}})
    return {"scenes": out}

def fake_hook(name, run_dir):
    if name == "voice":
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-t", "5", os.path.join(run_dir, "voice.wav")])
    if name == "edit":
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=5",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "5", "-shortest",
                        os.path.join(run_dir, "final.mp4")])
    if name != "upload":
        open(os.path.join(run_dir, "work", f"{name}.tmp"), "w").write("intermediate")


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--loop", action="store_true", help="run stages until DONE, HALTED or blocked")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mode", choices=["all", "cloud", "render"], default="all")
    ap.add_argument("--approve", action="store_true", help="clear publish_pending_approval after you publish")
    a = ap.parse_args()

    r = Runner(a.root, dry_run=a.dry_run, mode=a.mode)
    r.check_cloned()
    if a.approve:
        r.s["publish_pending_approval"] = False
        jsave(r.state_path, r.s)
        r.log("approval", "APPROVED_BY_JAY")
        return
    if not r.acquire_lock():
        return
    try:
        while True:
            progressed = r.step()
            if not a.loop or not progressed or r.s["status"] in ("DONE", "HALTED"):
                break
    finally:
        r.release_lock()

if __name__ == "__main__":
    main()
