#!/usr/bin/env python3
"""Chronos Ep01 cure render (GitHub runner only).
Master sha-bound -> VoiceForge CTA+skit (fail-closed on edge fallback)
-> whisper word alignment -> splice at sentence anchors, truncated tail cut
-> 1-line bottom captions burn (120 @3840x2160 = 60 @1080) -> -14 LUFS
-> 3840x2160 cured final + proof.json. NO YouTube, NO delete/swap.
Dedupe unresolved: R0vwheHll_s / FrO94ibVdLY / qMfrv3Cd1kg.
"""
import hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

W = Path("work"); W.mkdir(exist_ok=True); OUT = Path("out"); OUT.mkdir(exist_ok=True)
MASTER = W / "master.mp4"
EXPECT_SHA = "52f98f49bb93e1b3bee04ae64370dffc8f420c16ca524214fe43462001c1ca5f"
EXPECT_SIZE = 10693776741

CTA = ("Before you close this ledger, open the sources yourself. "
 "Every letter, tablet, and manifest quoted in this episode is in the Primary Source and Historical Systems Vault, linked in the description below. "
 "The Source Pack is fourteen ninety-nine, with Ammurapi's last letters, the Pylos tablets, and the Amarna selections. "
 "The Systems Pack is thirty-nine ninety-nine, adding the six-map Systems Atlas and the Bronze-Ratio Balance Sheet. "
 "The Ledger Room is ninety-nine ninety-nine, adding the complete Ugarit Dossier and every future revision. "
 "And if you read one book on this collapse, read Eric Cline's 1177 B.C. — our Amazon link is in the description too, and as an Amazon Associate, we earn from qualifying purchases. "
 "Then subscribe to The Chronos Ledger, because the next collapse file opens the same way this one did — with a ledger that looked balanced, right up until it wasn't. "
 "History, audited. We'll see you in the next file.")
# (voiceforge preset, spoken) Scribe=Guy->Puck inside VoiceForge, Merchant=Ryan->Iapetus
SKIT = [
 ("en-US-GuyNeural", "Ten copper. One tin. Read it back to me."),
 ("en-GB-RyanNeural", "Ten copper... one tin. Same as last month, same as always."),
 ("en-US-GuyNeural", "And the tin shipment from the east?"),
 ("en-GB-RyanNeural", "Delayed. The caravan master says the road is — well. He says a lot of things."),
 ("en-US-GuyNeural", "Delayed how long?"),
 ("en-GB-RyanNeural", "Long enough that he stopped giving me a date."),
 ("en-US-GuyNeural", "Then write what we have. Not what we were promised."),
 ("en-GB-RyanNeural", "The palace wants bronze for the chariots by the festival."),
 ("en-US-GuyNeural", "The palace can want. I can only count. No tin, no bronze — the ledger doesn't care what the palace wants."),
 ("en-GB-RyanNeural", "So what do I tell them?"),
 ("en-US-GuyNeural", "Tell them the truth, in order. Copper: plenty. Tin: missing. And a kingdom that needs both... only has one."),
 ("en-GB-RyanNeural", "They won't like that."),
 ("en-US-GuyNeural", "Nobody likes an honest ledger. That's why it matters."),
]

def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:300], flush=True)
    return subprocess.run(cmd, check=True, text=True, **kw)

def dur(p):
    r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                        "-of","csv=p=0",str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

def synth_voiceforge(text, preset, dst):
    """VoiceForge ONLY. Eric preset maps to Algenib narrator inside VoiceForge.
    Fail-closed: any edge/flite fallback = SEND_BACK (monetized primary)."""
    # Prevention gate 2026-12-28 (cure 52293103189): pool exhausted mid-skit
    # after repeated reruns re-synthesized identical CTA+13 lines, burning
    # quota each time. Cache every passed segment keyed by preset+text hash;
    # a rerun reuses cached segments and spends ZERO TTS on them.
    cache = W / "seg-cache"; cache.mkdir(exist_ok=True)
    ckey = hashlib.sha256((preset + "\x00" + text).encode()).hexdigest()[:16]
    cwav, cmeta = cache / f"{ckey}.wav", cache / f"{ckey}.json"
    if cwav.exists() and cwav.stat().st_size > 0 and cmeta.exists():
        meta = json.loads(cmeta.read_text())
        if not meta.get("fallback_labeled") and "voiceforge-gemini-3.8-inside" in meta.get("engine", ""):
            shutil.copyfile(cwav, dst)
            print("VOICEFORGE CACHE HIT", preset, ckey, meta["engine"], flush=True)
            return meta
    sys.path.insert(0, "chronos-cure-20261227")
    import voiceforge
    out, meta = voiceforge.synth(text, preset, engine="voiceforge")
    print("VOICEFORGE", preset, meta["engine"], "attempts", meta["gemini_attempts"],
          "statuses", meta["gemini_statuses"], "fallback", meta["fallback_labeled"], flush=True)
    if meta["fallback_labeled"] or "voiceforge-gemini-3.8-inside" not in meta["engine"]:
        raise SystemExit(f"SEND_BACK VoiceForge fallback/non-primary: {meta['engine']}")
    run(["ffmpeg","-v","error","-y","-i",str(out),"-ar","48000","-ac","1",str(dst)])
    shutil.copyfile(dst, cwav)
    cmeta.write_text(json.dumps({"engine": meta["engine"],
        "fallback_labeled": meta["fallback_labeled"], "preset": preset}))
    print("VOICEFORGE CACHE STORE", preset, ckey, flush=True)
    return meta

def whisper_words(audio):
    from faster_whisper import WhisperModel
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(audio), language="en", beam_size=1, word_timestamps=True)
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append({"w": w.word.strip(), "s": float(w.start), "e": float(w.end)})
    return words

def norm(w): return re.sub(r"[^a-z0-9']", "", w.lower())

def find_phrase_end(words, phrase, after=0.0, before=None, fallbacks=()):
    """Fuzzy anchor gate (2026-12-28, run 52275003010): exact phrase first,
    then <=1 word mismatch in position window, then shorter unique fallback
    anchors. ASR variants must not SEND_BACK a passed VoiceForge cure.
    On miss, print nearest-context windows for diagnosis."""
    seq = [norm(x["w"]) for x in words]
    def scan(ph, max_miss):
        want = [norm(x) for x in ph.split()]
        best = None
        for i in range(len(seq) - len(want) + 1):
            if words[i]["s"] < after or (before is not None and words[i]["s"] > before):
                continue
            miss = sum(1 for a, b in zip(seq[i:i+len(want)], want) if a != b)
            if miss == 0:
                return i + len(want) - 1, 0, i
            if best is None or miss < best[1]:
                best = (i + len(want) - 1, miss, i)
        if best and best[1] <= max_miss:
            return best
        return None, (best[1] if best else 99), (best[2] if best else -1)
    idx, miss, at = scan(phrase, 1)
    if idx is not None:
        print(f"ANCHOR {phrase!r} hit end_idx={idx} t={words[idx]['e']:.2f} mismatches={miss}", flush=True)
        return idx
    for fb in fallbacks:
        idx, miss, at = scan(fb, 0)
        if idx is not None:
            print(f"ANCHOR fallback {fb!r} for {phrase!r} hit end_idx={idx} t={words[idx]['e']:.2f}", flush=True)
            return idx
    if at >= 0:
        lo, hi = max(0, at - 8), min(len(words), at + len(phrase.split()) + 8)
        ctx = " ".join(x["w"] for x in words[lo:hi])
        print(f"ANCHOR MISS {phrase!r} nearest_mismatches={miss} at t={words[at]['s']:.2f} context: {ctx}", flush=True)
    return None

def ass_time(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def make_ass(words, path):
    """1 line, bottom, 120@4K (=60@1080), <=7 words/<=42 chars, start=first word onset."""
    events, cur = [], []
    for wd in words:
        if not wd["w"]:
            continue
        trial = cur + [wd]
        if cur and (len(trial) > 7 or len(" ".join(x["w"] for x in trial)) > 42
                    or wd["s"] - cur[-1]["e"] > 0.8):
            events.append(cur); cur = [wd]
        else:
            cur = trial
    if cur: events.append(cur)
    lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 3840", "PlayResY: 2160",
             "WrapStyle: 2", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             "Style: Default,DejaVu Sans,120,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,0,2,160,160,120,1",
             "", "[Events]",
             "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for i, ev in enumerate(events):
        start = ev[0]["s"]; end = ev[-1]["e"] + 0.30
        if i + 1 < len(events):
            end = min(end, events[i+1][0]["s"])
        end = max(end, start + 0.10)
        text = " ".join(x["w"] for x in ev).replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{text}")
    Path(path).write_text("\n".join(lines) + "\n")
    return len(events)

def main():
    assert MASTER.stat().st_size == EXPECT_SIZE, "master size mismatch SEND_BACK"
    import hashlib
    h = hashlib.sha256()
    with open(MASTER, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""): h.update(chunk)
    assert h.hexdigest() == EXPECT_SHA, "master sha mismatch SEND_BACK"
    mdur = dur(MASTER); print("MASTER", mdur, h.hexdigest(), flush=True)

    # --- VoiceForge segments (CTA Algenib via Eric preset; skit 2 voices) ---
    # Prevention gate 2026-12-28: validate every preset against VoiceForge
    # profiles BEFORE any TTS/key burn (run 52262332002 died on en-US-RyanNeural;
    # real profile is en-GB-RyanNeural -> Iapetus).
    sys.path.insert(0, "chronos-cure-20261227"); import voiceforge as _vf
    _known={v["voice_id"] for v in _vf.profiles()}
    _want={"en-US-EricNeural"} | {preset for preset,_ in SKIT}
    assert _want <= _known, f"SEND_BACK unknown VoiceForge presets {_want-_known}"
    print("PREFLIGHT presets ok", sorted(_want), flush=True)
    metas = [synth_voiceforge(CTA, "en-US-EricNeural", W/"cta.wav")]
    skit_parts = []
    for i, (preset, line) in enumerate(SKIT):
        p = W / f"skit-{i:02d}.wav"
        metas.append(synth_voiceforge(line, preset, p)); skit_parts.append(p)
    # join skit turns with 0.35s humanized silence, no SFX
    lst = W/"skit-list.txt"; entries = []
    sil = W/"sil035.wav"
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.35",str(sil)])
    for p in skit_parts: entries += [p, sil]
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in entries[:-1]))
    run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",str(lst),
         "-ar","48000","-ac","1",str(W/"skit.wav")])
    skit_d, cta_d = dur(W/"skit.wav"), dur(W/"cta.wav")
    print("SEGMENTS skit", skit_d, "cta", cta_d, flush=True)

    # --- alignment on master audio ---
    run(["ffmpeg","-v","error","-y","-i",str(MASTER),"-vn","-ac","1","-ar","16000",str(W/"master16k.wav")])
    words = whisper_words(W/"master16k.wav")
    json.dump(words, open(OUT/"master-words.json","w"))
    print("WORDS", len(words), flush=True)
    # Anchors bound to ACTUAL master ASR (artifact 18047012572, run
    # 52287347417): script chunks 290/580 phrases are NOT spoken verbatim
    # in this master ("marched north"/"silence keeps" absent, 8996 words).
    # Act2->3 break spoken ending = "...written in ash." (~2570.9s, 60.5%);
    # spoken ending before truncated tease = "...never reached its king".
    i_skit = find_phrase_end(words, "written in ash",
                             after=mdur*0.30, before=mdur*0.70,
                             fallbacks=("be written in ash",))
    i_tail = find_phrase_end(words, "never reached its king", after=mdur-300,
                             fallbacks=("reached its king",))
    if i_skit is None or i_tail is None:
        raise SystemExit(f"SEND_BACK anchor missing skit={i_skit} tail={i_tail}")
    cut_skit = words[i_skit]["e"] + 0.30
    # cut truncated tease: first word after chunk580 sentence, minus 0.15
    nxt = words[i_tail+1]["s"] if i_tail + 1 < len(words) else mdur
    cut_tail = min(mdur, max(words[i_tail]["e"] + 0.20, nxt - 0.15))
    tail_words = [x["w"] for x in words[i_tail+1:]]
    print("CUTS skit_at", cut_skit, "tail_at", cut_tail, "removed_tail_words", tail_words, flush=True)

    # --- excise spoken instruction-leakage segments (same ASR artifact) ---
    # L1 ~2572-2589s refusal/summary offer; L2 ~2685-2688s summary offer.
    # Fail-closed: known defects must be located+removed, never shipped.
    leaks = []
    for start_ph, end_ph in [
            ("would you like the summary of the next",
             "broader late bronze age collapse"),
            ("would you like a summary of the chapter",
             "this historical narrative")]:
        i_end_start = find_phrase_end(words, start_ph, after=cut_skit, before=cut_tail)
        i_end = find_phrase_end(words, end_ph, after=cut_skit, before=cut_tail)
        assert i_end_start is not None and i_end is not None, \
            f"SEND_BACK leakage segment not located {start_ph!r}"
        i_start = i_end_start - len(start_ph.split()) + 1
        lo = max(cut_skit, words[i_start]["s"] - 0.20)
        hi = min(cut_tail, words[i_end]["e"] + 0.30)
        assert lo < hi, "SEND_BACK leakage interval empty"
        leaks.append({"start_s": lo, "end_s": hi, "i_start": i_start, "i_end": i_end,
                      "words": [x["w"] for x in words[i_start:i_end+1]]})
    leaks.sort(key=lambda x: x["start_s"])
    assert all(leaks[i]["end_s"] < leaks[i+1]["start_s"] for i in range(len(leaks)-1)), \
        "SEND_BACK leakage intervals overlap"
    keep_b, cursor = [], cut_skit
    for lk in leaks:
        if lk["start_s"] > cursor: keep_b.append((cursor, lk["start_s"]))
        cursor = max(cursor, lk["end_s"])
    if cursor < cut_tail: keep_b.append((cursor, cut_tail))
    print("LEAK_EXCISIONS", [(round(x["start_s"],2), round(x["end_s"],2)) for x in leaks],
          "keep_b", [(round(a,2), round(b,2)) for a,b in keep_b], flush=True)

    # --- caption word list on cured timeline ---
    GAP = 0.6; HOLD = 2.0
    skit_start = cut_skit + GAP; skit_end = skit_start + skit_d
    b_start = skit_end + GAP; b_dur = sum(b - a for a, b in keep_b)
    cta_start = b_start + b_dur + GAP; total = cta_start + cta_d + HOLD
    cured_words = [dict(x) for x in words[:i_skit+1]]
    for audio, off, label in [(W/"skit.wav", skit_start, "skit"), (W/"cta.wav", cta_start, "cta")]:
        run(["ffmpeg","-v","error","-y","-i",str(audio),"-ac","1","-ar","16000",str(W/f"{label}16k.wav")])
        for x in whisper_words(W/f"{label}16k.wav"):
            cured_words.append({"w": x["w"], "s": x["s"]+off, "e": x["e"]+off})
        if label == "skit":
            off = b_start
            for a, b in keep_b:
                for x in words[i_skit+1:i_tail+1]:
                    if a - 0.05 <= x["s"] < b:
                        cured_words.append({"w": x["w"], "s": x["s"]-a+off,
                                            "e": x["e"]-a+off})
                off += b - a
    cured_words.sort(key=lambda x: x["s"])
    _ctext = " ".join(norm(x["w"]) for x in cured_words)
    for _bad in ("would you like", "copyrighted script", "summary of the next",
                 "summary of the chapter"):
        assert _bad not in _ctext, f"SEND_BACK leakage survived cure: {_bad}"
    n_events = make_ass(cured_words, W/"captions-cured.ass")
    json.dump(cured_words, open(OUT/"cured-words.json","w"))
    print("CAPTIONS events", n_events, "words", len(cured_words), "total_dur", total, flush=True)

    # freeze frames for skit / CTA plates
    run(["ffmpeg","-v","error","-y","-ss",str(max(0,cut_skit-2)),"-i",str(MASTER),
         "-frames:v","1",str(W/"skit-plate.jpg")])
    run(["ffmpeg","-v","error","-y","-ss",str(max(0,cut_tail-3)),"-i",str(MASTER),
         "-frames:v","1",str(W/"cta-plate.jpg")])

    # --- assemble audio first (loudnorm measure), then one 4K video pass ---
    # audio: A + gap + skit + gap + B + gap + cta + hold
    _a_parts = [f"[0:a]atrim=0:{cut_skit:.3f},asetpts=PTS-STARTPTS[a0];",
                f"[1:a]adelay={int(GAP*1000)}:all=1,apad=pad_dur={GAP}[a1];"]
    _a_labels = ["[a0]", "[a1]"]
    for _i, (_a, _b) in enumerate(keep_b):
        _a_parts.append(f"[0:a]atrim={_a:.3f}:{_b:.3f},asetpts=PTS-STARTPTS[ab{_i}];")
        _a_labels.append(f"[ab{_i}]")
    _a_parts.append(f"[2:a]adelay={int(GAP*1000)}:all=1,apad=pad_dur={HOLD}[a3];")
    _a_labels.append("[a3]")
    fc_a = "".join(_a_parts) + "".join(_a_labels) + f"concat=n={len(_a_labels)}:v=0:a=1[aout]"
    run(["ffmpeg","-v","error","-y","-i",str(MASTER),"-i",str(W/"skit.wav"),"-i",str(W/"cta.wav"),
         "-filter_complex",fc_a,"-map","[aout]","-ar","48000","-ac","1",str(W/"cured-audio.wav")])
    r = subprocess.run(["ffmpeg","-i",str(W/"cured-audio.wav"),"-vn","-af",
                        "loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"],
                       capture_output=True, text=True)
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)".*?"input_tp"\s*:\s*"(-?[\d.]+)"', r.stderr, re.S)
    if not m: raise SystemExit("SEND_BACK loudnorm measure parse fail")
    mi, mtp = float(m.group(1)), float(m.group(2))
    gain = round(-14.0 - mi, 2)
    print("LOUD measured", mi, "tp", mtp, "gain", gain, flush=True)

    skit_seg_d = GAP + skit_d + GAP; cta_seg_d = GAP + cta_d + HOLD
    _v_b = "".join(f"[0:v]trim={_a:.3f}:{_b:.3f},setpts=PTS-STARTPTS,fps=30,scale=3840:2160[vb{_i}];"
                   for _i, (_a, _b) in enumerate(keep_b))
    _v_labels = "[v0][v1]" + "".join(f"[vb{_i}]" for _i in range(len(keep_b))) + "[v3]"
    fc_v = (f"[0:v]trim=0:{cut_skit:.3f},setpts=PTS-STARTPTS,fps=30,scale=3840:2160[v0];"
            f"[1:v]scale=3840:2160,fps=30,trim=0:{skit_seg_d:.3f},setpts=PTS-STARTPTS[v1];"
            + _v_b +
            f"[2:v]scale=3840:2160,fps=30,trim=0:{cta_seg_d:.3f},setpts=PTS-STARTPTS,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"text='Primary Source and Historical Systems Vault':fontsize=110:fontcolor=white:"
            f"borderw=6:bordercolor=black:x=(w-text_w)/2:y=180,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
            f"text='Source Pack 14.99  |  Systems Pack 39.99  |  Ledger Room 99.99':fontsize=84:"
            f"fontcolor=white:borderw=5:bordercolor=black:x=(w-text_w)/2:y=360,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
            f"text='Links in the description below':fontsize=84:fontcolor=white:"
            f"borderw=5:bordercolor=black:x=(w-text_w)/2:y=500[v3];"
            + _v_labels + f"concat=n={2+len(keep_b)+1}:v=1:a=0,subtitles={W/'captions-cured.ass'}[vout]")
    cured = OUT/"chronos-ep01-cured-4k.mp4"
    run(["ffmpeg","-v","error","-y","-i",str(MASTER),
         "-loop","1","-framerate","30","-i",str(W/"skit-plate.jpg"),
         "-loop","1","-framerate","30","-i",str(W/"cta-plate.jpg"),
         "-i",str(W/"cured-audio.wav"),
         "-filter_complex",fc_v,
         "-map","[vout]","-map","3:a",
         "-af",f"volume={gain}dB,alimiter=limit=0.79:level=false",
         "-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",
         "-c:a","aac","-b:a","192k","-ar","48000","-ac","1",
         "-movflags","+faststart",str(cured)])

    # --- verify ---
    probe = subprocess.run(["ffprobe","-v","error","-show_entries",
        "format=duration,size","-show_entries","stream=codec_type,codec_name,width,height,sample_rate",
        "-of","json",str(cured)], capture_output=True, text=True, check=True).stdout
    pj = json.loads(probe); (OUT/"cured-probe.json").write_text(probe)
    v = [s for s in pj["streams"] if s["codec_type"]=="video"][0]
    assert (v["width"], v["height"]) == (3840, 2160), "not exact 4K SEND_BACK"
    r = subprocess.run(["ffmpeg","-i",str(cured),"-vn","-af",
                        "loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"],
                       capture_output=True, text=True)
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)".*?"input_tp"\s*:\s*"(-?[\d.]+)"', r.stderr, re.S)
    li, ltp = float(m.group(1)), float(m.group(2))
    assert -14.5 <= li <= -13.5 and ltp <= -1.0, f"loudness SEND_BACK {li} {ltp}"
    import hashlib as hl
    h = hl.sha256()
    with open(cured,"rb") as f:
        for chunk in iter(lambda: f.read(1<<22), b""): h.update(chunk)
    for t in [5, int(cut_skit+30), int(skit_start+10), int(cta_start+10), int(total-5)]:
        run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",str(cured),"-frames:v","1",
             "-vf","scale=960:-1",str(OUT/f"frame-{t}.jpg")])
    proof = {"master_sha256": EXPECT_SHA, "master_duration_s": mdur,
             "cut_skit_s": cut_skit, "cut_tail_s": cut_tail, "removed_tail_words": tail_words,
             "leak_excisions": [{k: x[k] for k in ("start_s","end_s","words")} for x in leaks],
             "keep_b": keep_b,
             "skit_s": skit_d, "cta_s": cta_d, "cured_duration_s": float(pj["format"]["duration"]),
             "cured_size": int(pj["format"]["size"]), "cured_sha256": h.hexdigest(),
             "width": 3840, "height": 2160, "loudness_lufs": li, "true_peak": ltp,
             "caption_events": n_events, "caption_words": len(cured_words),
             "voiceforge_engines": sorted({x["engine"] for x in metas}),
             "voiceforge_fallback": any(x["fallback_labeled"] for x in metas),
             "youtube_upload": False, "delete_swap": False,
             "dedupe_unresolved": ["R0vwheHll_s","FrO94ibVdLY","qMfrv3Cd1kg"]}
    (OUT/"proof.json").write_text(json.dumps(proof, indent=1))
    (W/"captions-cured.ass").replace(OUT/"captions-cured.ass")
    print("CURED", json.dumps(proof), flush=True)

if __name__ == "__main__":
    main()
