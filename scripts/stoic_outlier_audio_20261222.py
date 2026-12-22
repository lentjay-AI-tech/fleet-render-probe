#!/usr/bin/env python3
"""Stoic outlier O1-O3 Algenib TTS synth + gap assembly + loudness + QC.
Cicely Berry (voice humanizer) / Tom Cross (transitions). No SFX, breath gaps only.
Keys from env pool only; slot/model logged, never values."""
import base64, hashlib, json, math, os, random, re, statistics, subprocess, sys, time
import urllib.request, urllib.error, wave, zipfile, pathlib

MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts",
          "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts",
          "gemini-2.5-pro-preview-tts"]
ROOT = pathlib.Path("work"); OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
LOG = {"voice": "Algenib", "sfx": "none", "transition": "breath_gap_silence",
       "episodes": {}, "chunks_ok": 0, "chunks_total": 0}

def pool():
    ks = []
    for ln in os.environ.get("GEMINI_KEYS_ENV", "").splitlines():
        if "=" in ln and not ln.strip().startswith("#"):
            ks.append(ln.split("=", 1)[1].strip().strip('"').strip("'"))
    ks += [os.environ.get(f"GEMINI_KEY_{i}", "") for i in range(1, 9)]
    ks += [os.environ.get("GEMINI_API_KEY", "")]
    return [k for k in dict.fromkeys(ks) if k]

KEYS = pool(); DEAD = set(); SLOT = [0]
print(f"key pool size {len(KEYS)}", flush=True)
assert KEYS, "SEND_BACK no Gemini keys in env"

def extract_pcm(resp):
    chunks = []
    for cand in resp.get("candidates") or []:
        for part in ((cand.get("content") or {}).get("parts") or []):
            inline = part.get("inlineData") or part.get("inline_data") or {}
            if inline.get("data"):
                chunks.append(base64.b64decode(inline["data"]))
    if chunks:
        return b"".join(chunks)
    cand = (resp.get("candidates") or [{}])[0]
    raise ValueError(f"no audio finishReason={cand.get('finishReason')}")

def synth(text, label):
    """One model per round across key pool; classify 401/403 dead, 400/404 next
    model, 429/5xx rotate+backoff. Returns (pcm, model, slot, attempts)."""
    attempts = 0; last = ""
    for model in MODELS:
        for _ in range(len(KEYS)):
            slot = SLOT[0] % len(KEYS); SLOT[0] += 1
            if slot in DEAD:
                continue
            attempts += 1
            body = {"contents": [{"parts": [{"text": text}]}],
                    "generationConfig": {"responseModalities": ["AUDIO"],
                     "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig":
                      {"voiceName": "Algenib"}}}}}
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "x-goog-api-key": KEYS[slot]})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    pcm = extract_pcm(json.load(r))
                if len(pcm) < 24000:  # <0.5s audio = bad
                    raise ValueError(f"pcm too short {len(pcm)}")
                print(f"{label} OK model={model} slot={slot} bytes={len(pcm)} att={attempts}", flush=True)
                return pcm, model, slot, attempts
            except urllib.error.HTTPError as e:
                last = f"HTTP{e.code}"
                print(f"{label} {model} slot={slot} HTTP{e.code}", flush=True)
                if e.code in (401, 402, 403):
                    DEAD.add(slot); continue
                if e.code in (400, 404, 422):
                    break  # next model
                ra = e.headers.get("Retry-After") if e.headers else None
                delay = min(float(ra), 20) if ra and ra.replace(".", "").isdigit() \
                    else min(2 * attempts, 12) + random.uniform(0, 2)
                time.sleep(delay); continue
            except Exception as e:
                last = type(e).__name__
                print(f"{label} {model} slot={slot} ERR {last}", flush=True)
                time.sleep(min(2 * attempts, 10)); continue
    raise RuntimeError(f"{label} pool exhausted last={last} dead={sorted(DEAD)}")

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-800:]}")
    return r

def wav_stats(path):
    with wave.open(str(path)) as w:
        n, sr, ch = w.getnframes(), w.getframerate(), w.getnchannels()
        raw = w.readframes(n)
    import array
    a = array.array("h"); a.frombytes(raw[: len(raw) // 2 * 2])
    if not a:
        return {"dur_s": 0, "rms_db": -99, "peak_db": -99, "silence_ratio": 1}
    rms = math.sqrt(sum(x * x for x in a) / len(a))
    peak = max(abs(x) for x in a)
    sil = sum(1 for x in a if abs(x) < 328) / len(a)  # <-40dBFS
    return {"dur_s": round(n / sr, 2), "sr": sr,
            "rms_db": round(20 * math.log10(rms / 32768), 2) if rms else -99,
            "peak_db": round(20 * math.log10(peak / 32768), 2) if peak else -99,
            "silence_ratio": round(sil, 3)}

def loudnorm_measure(path):
    r = subprocess.run(["ffmpeg", "-i", str(path), "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    return json.loads(m.group(0)) if m else {}

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

# fetch bundle
subprocess.run(["gh", "release", "download", "stoic-outlier-regen-20261222",
                "-R", "lentjay-AI-tech/fleet-render-probe", "-p", "*.zip",
                "-D", ".", "--clobber"], check=True)
z = next(pathlib.Path(".").glob("stoic-outlier-regen-20261222.zip"))
assert sha(z) == "4ce09574fe76e18655d1ae0abce2046353d0dc7a13ffed09cc559a7072484995", "bundle sha mismatch"
with zipfile.ZipFile(z) as zf:
    zf.extractall(ROOT)
# bundle may nest; locate O1/plan_main.json
base = next(ROOT.rglob("O1/plan_main.json")).parent.parent
print("bundle base", base, flush=True)

for ep in ("O1", "O2", "O3"):
    plan = json.loads((base / ep / "plan_main.json").read_text())
    chunks = plan["chunks"]; LOG["chunks_total"] += len(chunks)
    edir = OUT / ep; edir.mkdir(exist_ok=True)
    entries = []
    for c in chunks:
        label = c["id"]
        raw_wav = edir / f"{label}.wav"
        try:
            pcm, model, slot, att = synth(c["text"], label)
        except Exception as e:
            entries.append({"id": label, "status": "FAILED", "error": str(e)[:300]})
            print(label, "FAILED", e, flush=True); continue
        pcm_f = edir / f"{label}.pcm"; pcm_f.write_bytes(pcm)
        run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000",
             "-ac", "1", "-i", str(pcm_f), str(raw_wav)])
        pcm_f.unlink()
        st = wav_stats(raw_wav)
        wpm = round(c["word_count"] / (st["dur_s"] / 60)) if st["dur_s"] else 0
        entries.append({"id": label, "status": "OK", "model": model, "slot": slot,
                        "attempts": att, "words": c["word_count"], "wpm": wpm,
                        "gap_after_s": c["gap_after_s"], **st,
                        "sha256": sha(raw_wav)})
        LOG["chunks_ok"] += 1
        (OUT/"audio-log.json").write_text(json.dumps(LOG,indent=1))
    ok = [e for e in entries if e["status"] == "OK"]
    ep_log = {"plan_chunks": len(chunks), "ok": len(ok), "chunks": entries}
    if len(ok) == len(chunks):
        # per-chunk gain-match to median RMS (clamp +-6dB)
        med = statistics.median(e["rms_db"] for e in ok)
        parts = []
        for i, (c, e) in enumerate(zip(chunks, entries)):
            gain = max(-6.0, min(6.0, med - e["rms_db"]))
            e["gain_db"] = round(gain, 2)
            g = edir / f"{c['id']}-gm.wav"
            run(["ffmpeg", "-y", "-v", "error", "-i", str(edir / f"{c['id']}.wav"),
                 "-af", f"volume={gain:.2f}dB", "-ar", "24000", "-ac", "1", str(g)])
            parts.append(g)
            if i < len(chunks) - 1:
                sil = edir / f"gap-{i+1:02d}.wav"
                run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                     "anullsrc=r=24000:cl=mono", "-t", str(c["gap_after_s"]), str(sil)])
                parts.append(sil)
        lst = edir / "concat.txt"
        lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
        joined = edir / f"{ep}-joined.wav"
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(lst), "-ar", "24000", "-ac", "1", str(joined)])
        meas = loudnorm_measure(joined)
        final = OUT / f"{ep}-narration.wav"
        af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}"
              f":measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}"
              f":measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true")
        run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-af", af,
             "-ar", "24000", "-ac", "1", str(final)])
        fin_meas = loudnorm_measure(final)
        ep_log.update({"median_rms_db": med, "joined": wav_stats(joined),
                       "final": str(final), "final_stats": wav_stats(final),
                       "loudness": {"input_i": fin_meas.get("input_i"),
                                    "input_tp": fin_meas.get("input_tp")},
                       "final_sha256": sha(final),
                       "gap_total_s": round(sum(c["gap_after_s"] for c in chunks[:-1]), 2)})
        for p in parts:
            if p.name.startswith("gap-") or p.name.endswith("-gm.wav"):
                p.unlink()
        joined.unlink(); lst.unlink()
    LOG["episodes"][ep] = ep_log
    print(ep, f"{len(ok)}/{len(chunks)}", flush=True)

# narration QC: ASR word recall per assembled episode
try:
    from faster_whisper import WhisperModel
    wm = WhisperModel("base", device="cpu", compute_type="int8")
    for ep in ("O1", "O2", "O3"):
        f = OUT / f"{ep}-narration.wav"
        if not f.exists():
            continue
        segs, _ = wm.transcribe(str(f), language="en", vad_filter=True)
        heard = " ".join(s.text for s in segs)
        norm = lambda t: re.findall(r"[a-z0-9']+", t.lower())
        want, got = norm((base / ep / "spoken_clean.txt").read_text()), norm(heard)
        import difflib
        ratio = difflib.SequenceMatcher(None, want, got).ratio()
        LOG["episodes"][ep]["asr"] = {"words_want": len(want), "words_heard": len(got),
                                      "seq_ratio": round(ratio, 4)}
        (OUT / f"{ep}-asr.txt").write_text(heard)
        print(ep, "ASR ratio", round(ratio, 4), len(got), "/", len(want), flush=True)
except Exception as e:
    LOG["asr_error"] = f"{type(e).__name__}: {e}"[:300]
    print("ASR QC failed", LOG["asr_error"], flush=True)

(OUT / "audio-log.json").write_text(json.dumps(LOG, indent=1))
sums = []
for p in sorted(OUT.rglob("*")):
    if p.is_file():
        sums.append(f"{sha(p)}  {p.relative_to(OUT)}")
(OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
print(f"CHUNKS {LOG['chunks_ok']}/{LOG['chunks_total']}", flush=True)
sys.exit(0 if LOG["chunks_ok"] == LOG["chunks_total"] == 40 else 2)
