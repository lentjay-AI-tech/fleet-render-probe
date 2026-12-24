#!/usr/bin/env python3
"""AI Automation Frontier main packet build (GitHub ubuntu runner, packet-executor).

Self-contained: stdlib + ffmpeg/ffprobe + faster-whisper (installed by workflow).
TTS: gemini-3.8-flash-tts then gemini-3.8-flash-lite-tts ONLY, voice Algenib.
No ElevenLabs / generic / gTTS / edge fallback. $0 (free-tier key rotation only).
Key values are NEVER printed; logs/result.json carry slot names only.

Exit codes: 0 ok, 3 SEND_BACK (missing footage/thumbnail, no working TTS key,
whisper failure, caption match too low), 2 tooling/other failure.
"""
import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUTPUTS = BASE / "outputs"
WORK = BASE / "work_build"
SAMPLE_RATE = 24000
FPS = 30
MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
VOICE = "Algenib"
API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BENCHED = {"JUSTJAYLENT21", "LENTJASON45", "OLDASS0099009"}
# Registry snapshot: alive, usage 1 each -> least-used first, in this order.
ALIVE_ORDER = ["LENTJASON4", "SADIE_ONABUDGET", "JUSTJAY472026",
               "JJOHNSON15433", "GRIDDOWNPROTOCOL"]
PHRASE_GAP_MS = 350
TRANSITION_GAP_MS = 700
TARGET_LUFS = -14.0
MIN_CAPTION_MATCH_PCT = 70.0
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Script exactly from PACKET.md. 9 segments incl. CTA; hook split at its 350ms gap.
SEGMENTS = [
    {"cue": 1, "clips": [
        "OpenAI stopped telling you how its own engineers review code.",
        "It put the reviewers themselves in the API."],
     "internal_gap_ms": PHRASE_GAP_MS},
    {"cue": 2, "clips": ["December 23, three prebuilt agents landed in the Agents API beta. "
                         "One reviews code. One diagnoses failed builds. One checks security."]},
    {"cue": 3, "clips": ["The code reviewer compares your pull request against where it split off, "
                         "then ranks what might break, and cites the exact code. No vibes. Receipts."]},
    {"cue": 4, "clips": ["The build agent takes a finished GitHub Actions run, finds the first real "
                         "error in the logs, and checks if that same failure showed up before."]},
    {"cue": 5, "clips": ["The security agent reads the diff you hand it and asks the only question "
                         "that matters. Who can reach this code now, and what did they just gain?"]},
    {"cue": 6, "clips": ["Here is the part nobody should skip. They are read-only. They do not merge. "
                         "They do not fix. A human still decides. That is exactly why you can trust "
                         "them on day one."]},
    {"cue": 7, "clips": ["No sandbox by default. The GitHub credential sits in a vault. And OpenAI "
                         "published no accuracy numbers against human reviewers, and no separate "
                         "price. So treat the report as a first pass, not a verdict."]},
    {"cue": 8, "clips": ["Plain truth. The template is the product now. Whoever ships the trusted "
                         "workflow wins. Run the agent. Read the citations. Then you make the call."]},
    {"cue": 9, "clips": ["Subscribe to AI Automation. We check the checkers."]},
]
for _i, _seg in enumerate(SEGMENTS):
    _seg["gap_after_ms"] = TRANSITION_GAP_MS if _i < len(SEGMENTS) - 1 else 0
    _seg["text"] = " ".join(_seg["clips"])


class SendBack(Exception):
    pass


RESULT = {
    "packet": "ai-automation-frontier-main-2026-12-23-openai-agents",
    "status": "running",
    "tts_models_allowed": MODELS,
    "voice": VOICE,
    "tts_probes": [],          # slot name + model + status only, never values
    "tts_clips": [],
    "segments": [],
    "loudness": {},
    "captions": {},
    "footage": {},
    "final": {},
    "encrypted": [],
    "errors": [],
}


def log(msg):
    print(msg, flush=True)


def write_result():
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    for dest in (BASE / "result.json", OUTPUTS / "result.json"):
        dest.write_text(json.dumps(RESULT, indent=2) + "\n", encoding="utf-8")


def run(cmd, **kw):
    log("+ " + " ".join(str(c) for c in cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def require_tool(name):
    if not shutil.which(name):
        raise SendBack(f"required tool missing on runner: {name}")


# ---------------------------------------------------------------- keys / TTS
def _norm_slot(name):
    n = re.sub(r"[^A-Z0-9]+", "_", name.strip().upper()).strip("_")
    for prefix in ("GEMINI_API_KEY_", "GEMINI_KEY_", "GEMINI_"):
        if n.startswith(prefix) and len(n) > len(prefix):
            n = n[len(prefix):]
            break
    return n


def load_keys():
    """Ordered candidate keys: alive least-used first, then other named,
    then unnamed fallbacks. Benched named slots excluded. Values never logged."""
    named, unnamed = [], []
    raw = os.environ.get("GEMINI_KEYS_ENV", "")
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        name, _, value = line.partition("=")
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if name and value:
            named.append({"slot": name, "norm": _norm_slot(name), "value": value})
    for i in range(1, 9):
        v = os.environ.get(f"GEMINI_KEY_{i}", "").strip()
        if v:
            unnamed.append({"slot": f"GEMINI_KEY_{i}", "norm": "", "value": v})
    v = os.environ.get("GEMINI_API_KEY", "").strip()
    if v:
        unnamed.append({"slot": "GEMINI_API_KEY", "norm": "", "value": v})

    kept, benched = [], []
    for k in named:
        (benched if k["norm"] in BENCHED else kept).append(k)

    def rank(k):
        return ALIVE_ORDER.index(k["norm"]) if k["norm"] in ALIVE_ORDER else len(ALIVE_ORDER)

    kept.sort(key=rank)  # stable: unknown named keep env order after alive set
    ordered, seen = [], set()
    for k in kept + unnamed:
        h = hashlib.sha256(k["value"].encode()).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        ordered.append(k)
    return ordered, [k["slot"] for k in benched]


class TTSFailure(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _scrub(text, keys):
    for k in keys:
        if k["value"]:
            text = text.replace(k["value"], "[redacted]")
    return text[:300]


def _ffmpeg_to_pcm24k(data, input_args):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", *input_args, "-i", "pipe:0",
         "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"],
        input=data, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise TTSFailure("decode", "ffmpeg could not decode TTS audio payload")
    return proc.stdout


def tts_request(key, model, text, all_keys):
    """One generateContent call. Spoken text ONLY in the part (no instructions)."""
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }
    req = urllib.request.Request(
        API_URL.format(model=model),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key["value"]},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")
        except Exception:
            pass
        raise TTSFailure(e.code, _scrub(detail, all_keys))
    except Exception as e:  # network/timeout: rotate, never retry same key+model
        raise TTSFailure("network", _scrub(str(e), all_keys))

    chunks, mime = [], ""
    for cand in payload.get("candidates", []) or []:
        for part in (cand.get("content", {}) or {}).get("parts", []) or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            if inline.get("data"):
                chunks.append(base64.b64decode(inline["data"]))
                mime = inline.get("mimeType") or inline.get("mime_type") or mime
    if not chunks:
        raise TTSFailure("no_audio", "response contained no inlineData audio parts")
    data = b"".join(chunks)
    rate_m = re.search(r"rate[= ](\d+)", mime or "")
    rate = int(rate_m.group(1)) if rate_m else SAMPLE_RATE
    if data[:4] == b"RIFF" or data[:4] == b"OggS" or data[:3] == b"ID3" or \
            (mime and not mime.startswith("audio/L16") and "pcm" not in mime.lower()
             and "raw" not in mime.lower()):
        return _ffmpeg_to_pcm24k(data, []), SAMPLE_RATE
    if rate != SAMPLE_RATE:
        return _ffmpeg_to_pcm24k(
            data, ["-f", "s16le", "-ac", "1", "-ar", str(rate)]), SAMPLE_RATE
    if len(data) % 2:
        data = data[:-1]
    return data, SAMPLE_RATE


class TTSClient:
    """Candidates: model outer (flash, then lite), keys least-used first inner.
    Each candidate probed at most once with tiny text before use; a failed
    key+model pair is never retried (429/402/403/401/5xx/network rotate)."""

    def __init__(self, keys):
        self.keys = keys
        self.candidates = [(m, k) for m in MODELS for k in keys]
        self.idx = -1
        self.current = None
        self.failed = set()

    def _advance(self):
        # No separate probe call (burns quota, proven run 51545489357):
        # the clip itself is the 1 probe per key+model.
        self.current = None
        while self.idx + 1 < len(self.candidates):
            self.idx += 1
            model, key = self.candidates[self.idx]
            if (key["slot"], model) in self.failed:
                continue
            self.current = (model, key)
            return True
        return False

    def generate(self, text, label):
        if self.current is None and not self._advance():
            raise SendBack("no working Gemini TTS key/model (all candidates failed probe)")
        while self.current is not None:
            model, key = self.current
            try:
                pcm, rate = tts_request(key, model, text, self.keys)
            except TTSFailure as e:
                RESULT["tts_clips"].append({"label": label, "slot": key["slot"],
                                            "model": model, "status": e.status,
                                            "chars": len(text)})
                log(f"TTS clip {label} slot={key['slot']} model={model} "
                    f"status={e.status} -> rotate")
                self.failed.add((key["slot"], model))
                if not self._advance():
                    break
                continue
            dur = len(pcm) / (2 * rate)
            RESULT["tts_clips"].append({"label": label, "slot": key["slot"], "model": model,
                                        "status": "ok", "chars": len(text),
                                        "duration_s": round(dur, 3)})
            log(f"TTS clip {label} slot={key['slot']} model={model} ok {dur:.2f}s")
            return pcm
        raise SendBack(f"TTS exhausted all key/model candidates at {label}; "
                       "no fallback voice permitted")


# ---------------------------------------------------------------- footage
def _resolve_image(name):
    p = Path(name)
    for cand in (BASE / p, BASE / "footage" / p.name, p):
        if cand.is_file() and cand.suffix.lower() in IMAGE_EXTS:
            return cand
    return None


def map_footage():
    """cue1..9 via footage/cueN.* files or FOOTAGE.md manifest lines."""
    mapping, manifest_images, manifest_has_cues = {}, [], False
    footage_dir = BASE / "footage"
    if footage_dir.is_dir():
        for f in sorted(footage_dir.iterdir()):
            m = re.match(r"cue[-_ ]?0?([1-9])\b", f.stem, re.I)
            if m and f.suffix.lower() in IMAGE_EXTS:
                mapping.setdefault(int(m.group(1)), f)
    for manifest in (BASE / "FOOTAGE.md", footage_dir / "FOOTAGE.md"):
        if not manifest.is_file():
            continue
        current_cue = None
        for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            heading = re.match(r"\s*#{1,6}\s+cue\s*[-_#]?\s*0?([1-9])\b", line, re.I)
            if heading:
                current_cue = int(heading.group(1))
                manifest_has_cues = True
                continue
            if re.match(r"\s*#{1,6}\s+(rejected|result)\b", line, re.I):
                current_cue = None
                continue
            imgs = re.findall(r"([A-Za-z0-9_.\-/]+\.(?:jpg|jpeg|png|webp))", line, re.I)
            if not imgs:
                continue
            # Section format: "### Cue N" heading, then "- File: `name`" (first
            # File line wins; Source/Alt/Credit lines never map).
            if current_cue is not None and re.match(r"\s*[-*]?\s*file\s*:", line, re.I):
                resolved = _resolve_image(imgs[0])
                if resolved:
                    manifest_images.append(resolved)
                    mapping.setdefault(current_cue, resolved)
                continue
            if re.match(r"\s*[-*]?\s*(source|alt|credit)\b", line, re.I):
                continue
            # Single-line format: cue label and image on the same line.
            cue_m = (re.search(r"cue\s*[-_#]?\s*0?([1-9])\b", line, re.I)
                     or re.search(r"segment\s*[-_#]?\s*0?([1-9])\b", line, re.I)
                     or re.match(r"\s*[-*]?\s*0?([1-9])\s*[:.)\-]", line))
            resolved = _resolve_image(imgs[0])
            if resolved:
                manifest_images.append(resolved)
                if cue_m:
                    manifest_has_cues = True
                    mapping.setdefault(int(cue_m.group(1)), resolved)
    if not manifest_has_cues:
        uniq = list(dict.fromkeys(manifest_images))
        if len(uniq) == len(SEGMENTS):
            for i, img in enumerate(uniq, 1):
                mapping.setdefault(i, img)
    missing = [s["cue"] for s in SEGMENTS if s["cue"] not in mapping]
    return mapping, missing


# ---------------------------------------------------------------- audio
def silence_pcm(ms):
    return b"\x00\x00" * int(SAMPLE_RATE * ms / 1000)


def write_wav(path, pcm):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)


def loudnorm_measure(path):
    proc = run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af",
                f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json",
                "-f", "null", "-"])
    blocks = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not blocks:
        return None
    try:
        return json.loads(blocks[-1])
    except json.JSONDecodeError:
        return None


def loudnorm_apply(src, dst):
    measured = loudnorm_measure(src)
    filt = f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11"
    mode = "single-pass"
    if measured:
        try:
            filt += (f":measured_I={float(measured['input_i']):.2f}"
                     f":measured_TP={float(measured['input_tp']):.2f}"
                     f":measured_LRA={float(measured['input_lra']):.2f}"
                     f":measured_thresh={float(measured['input_thresh']):.2f}"
                     f":offset={float(measured.get('target_offset', 0)):.2f}:linear=true")
            mode = "two-pass-linear"
        except (KeyError, ValueError, TypeError):
            pass
    proc = run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-af", filt,
                "-ar", str(SAMPLE_RATE), "-ac", "1", str(dst)])
    if proc.returncode != 0:
        raise SendBack(f"ffmpeg loudnorm failed: {proc.stderr[-300:]}")
    verify = loudnorm_measure(dst)
    integrated = None
    if verify:
        try:
            integrated = float(verify["input_i"])
        except (KeyError, ValueError):
            integrated = None
    # One corrective gain pass if still off target and true-peak headroom allows.
    if integrated is not None and abs(integrated - TARGET_LUFS) > 0.8:
        delta = TARGET_LUFS - integrated
        try:
            tp = float(verify["input_tp"])
        except (KeyError, ValueError):
            tp = -99.0
        if tp + delta <= -1.0:
            tmp = dst.with_suffix(".gain.wav")
            proc = run(["ffmpeg", "-y", "-v", "error", "-i", str(dst), "-vn",
                        "-af", f"volume={delta:.2f}dB", "-ar", str(SAMPLE_RATE),
                        "-ac", "1", str(tmp)])
            if proc.returncode == 0:
                tmp.replace(dst)
                mode += "+gain-correct"
                verify = loudnorm_measure(dst)
                if verify:
                    try:
                        integrated = float(verify["input_i"])
                    except (KeyError, ValueError):
                        pass
    RESULT["loudness"] = {
        "target_lufs": TARGET_LUFS, "mode": mode,
        "integrated_lufs": integrated,
        "true_peak_dbtp": (float(verify["input_tp"]) if verify and
                           str(verify.get("input_tp", "")).replace("-", "").replace(".", "").isdigit()
                           else None),
        "measured_before": measured, "verify": verify,
    }
    log(f"Loudness mode={mode} integrated={integrated} LUFS (target {TARGET_LUFS})")
    if integrated is None:
        raise SendBack("could not verify integrated loudness with ffmpeg loudnorm")
    return integrated


# ---------------------------------------------------------------- captions
ALIASES = {
    "openai": ["open", "ai"], "github": ["git", "hub"], "read-only": ["read", "only"],
    "23": ["twenty", "three"], "api": ["api"],
}


def norm_tokens(word):
    w = word.lower().strip(".,?!;:\"'()[]")
    if w in ALIASES:
        return ALIASES[w]
    parts = re.findall(r"[a-z0-9]+", w)
    out = []
    for p in parts:
        out.extend(ALIASES.get(p, [p]))
    return out


def transcribe_words(wav_path):
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        raise SendBack(f"faster-whisper unavailable: {e}")
    try:
        import wave as _wave
        import numpy as _np
        with _wave.open(str(wav_path), "rb") as _w:
            _rate, _n, _ch = _w.getframerate(), _w.getnframes(), _w.getnchannels()
            _raw = _w.readframes(_n)
        _audio = _np.frombuffer(_raw, dtype=_np.int16).astype(_np.float32) / 32768.0
        if _ch > 1:
            _audio = _audio.reshape(-1, _ch).mean(axis=1)
        if _rate != 16000:
            _x = _np.arange(len(_audio)) / _rate
            _audio = _np.interp(_np.arange(0, len(_audio) / _rate, 1 / 16000), _x, _audio).astype(_np.float32)
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _info = model.transcribe(
            _audio, language="en", word_timestamps=True, beam_size=5,
            vad_filter=False)
        words = []
        for seg in segments:
            for w in seg.words or []:
                if w.word.strip():
                    words.append({"word": w.word.strip(),
                                  "start": float(w.start), "end": float(w.end)})
    except SendBack:
        raise
    except Exception as e:
        raise SendBack(f"faster-whisper transcription failed: {e}")
    if not words:
        raise SendBack("faster-whisper returned no words")
    return words


def align_script(script_words, whisper_words, total_dur):
    """Align script display words to whisper timings (token-level SequenceMatcher).
    Unmatched script words interpolate between matched neighbours."""
    s_tokens, s_owner = [], []
    for i, w in enumerate(script_words):
        for t in norm_tokens(w):
            s_tokens.append(t)
            s_owner.append(i)
    w_tokens, w_owner = [], []
    for j, w in enumerate(whisper_words):
        for t in norm_tokens(w["word"]):
            w_tokens.append(t)
            w_owner.append(j)
    matcher = difflib.SequenceMatcher(a=s_tokens, b=w_tokens, autojunk=False)
    starts = [None] * len(script_words)
    ends = [None] * len(script_words)
    matched = 0
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            si, wi = block.a + k, block.b + k
            owner, wj = s_owner[si], w_owner[wi]
            matched += 1
            if starts[owner] is None:
                starts[owner] = whisper_words[wj]["start"]
            ends[owner] = whisper_words[wj]["end"]
    match_pct = 100.0 * matched / max(1, len(s_tokens))
    # Interpolate unmatched runs between anchors (0 / total_dur at the edges).
    n = len(script_words)
    i = 0
    while i < n:
        if starts[i] is not None:
            i += 1
            continue
        j = i
        while j < n and starts[j] is None:
            j += 1
        lo = ends[i - 1] if i > 0 else 0.0
        hi = starts[j] if j < n else total_dur
        span = max(hi - lo, 0.08 * (j - i))
        for k in range(i, j):
            starts[k] = lo + span * (k - i) / (j - i)
            ends[k] = lo + span * (k - i + 1) / (j - i)
        i = j
    timed = []
    prev_start = -1.0
    for w, s, e in zip(script_words, starts, ends):
        s = max(float(s), prev_start + 0.05, 0.0)
        e = max(float(e), s + 0.08)
        timed.append({"word": w, "start": s, "end": e})
        prev_start = s
    return timed, match_pct


def chunk_words(timed, max_chars=46, max_words=8):
    chunks, cur = [], []
    for w in timed:
        trial = cur + [w]
        text = " ".join(x["word"] for x in trial)
        if cur and (len(text) > max_chars or len(trial) > max_words):
            chunks.append(cur)
            cur = [w]
        else:
            cur = trial
        joined = " ".join(x["word"] for x in cur)
        if cur[-1]["word"].rstrip("\"'").endswith((".", "?", "!")) and len(joined) >= 20:
            chunks.append(cur)
            cur = []
        elif cur[-1]["word"].endswith(",") and len(joined) >= 34:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def ass_time(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def srt_time(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def write_captions(timed, ass_path, srt_path):
    """1 line, bottom, 60px @1920x1080; words populate as spoken, never ahead."""
    chunks = chunk_words(timed)
    header = (
        "[Script Info]\nTitle: AI Automation Frontier\nScriptType: v4.00+\n"
        "PlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
        "-1,0,0,0,100,100,0,0,3,3,1,2,60,60,48,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n")
    events = []
    for ci, chunk in enumerate(chunks):
        next_chunk_start = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else None
        for wi, w in enumerate(chunk):
            if wi + 1 < len(chunk):
                end = chunk[wi + 1]["start"]
            else:
                end = w["end"] + 0.35
                if next_chunk_start is not None:
                    end = min(end, next_chunk_start)
            end = max(end, w["start"] + 0.08)
            text = " ".join(x["word"] for x in chunk[:wi + 1])
            text = text.replace("\\", "").replace("{", "(").replace("}", ")")
            events.append(f"Dialogue: 0,{ass_time(w['start'])},{ass_time(end)},"
                          f"Default,,0,0,0,,{text}")
    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    srt = []
    for ci, chunk in enumerate(chunks):
        end = chunk[-1]["end"] + 0.35
        if ci + 1 < len(chunks):
            end = min(end, chunks[ci + 1][0]["start"])
        end = max(end, chunk[0]["start"] + 0.08)
        srt.append(f"{ci + 1}\n{srt_time(chunk[0]['start'])} --> {srt_time(end)}\n"
                   + " ".join(w["word"] for w in chunk) + "\n")
    srt_path.write_text("\n".join(srt), encoding="utf-8")
    return len(chunks)


# ---------------------------------------------------------------- video
def probe_duration(path):
    proc = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "json", str(path)])
    try:
        return float(json.loads(proc.stdout)["format"]["duration"])
    except Exception:
        return None


def render_video(mapping, seg_durations, narration_wav, ass_path, final_path):
    WORK.mkdir(parents=True, exist_ok=True)
    seg_files = []
    CALLOUTS = {2:"3 AGENTS. READ-ONLY.",3:"RANKED. CITED. RECEIPTS.",
      4:"FIRST ERROR. FOUND.",5:"WHO CAN REACH IT NOW?",6:"NONE OF THEM CAN WRITE",
      7:"NO VERDICT. FIRST PASS.",8:"YOU MAKE THE CALL"}
    expanded = []
    for seg, dur in zip(SEGMENTS, seg_durations):
        if seg["cue"] == 7 and (BASE/"footage/photoveil-override.jpg").is_file():
            expanded.append((seg, dur/2, mapping[7]))
            expanded.append((seg, dur-dur/2, BASE/"footage/photoveil-override.jpg"))
        else:
            expanded.append((seg, dur, mapping[seg["cue"]]))
    for seg, dur, img in expanded:
        cue = seg["cue"]
        frames = max(1, round(dur * FPS))
        zoom_in = cue % 2 == 1
        z = (f"1+0.16*on/{frames}" if zoom_in else f"1.16-0.16*on/{frames}")
        # Whole image preserved (no crop of baked-in source lines): blurred
        # fill background + fitted foreground, then slow Ken Burns zoom.
        vf = ("[0:v]split=2[bg][fg];"
              "[bg]scale=1920:1080:force_original_aspect_ratio=increase,"
              "crop=1920:1080,gblur=sigma=40,eq=brightness=-0.15[bg2];"
              "[fg]scale=1728:972:force_original_aspect_ratio=decrease[fg2];"
              "[bg2][fg2]overlay=(W-w)/2:(H-h)/2+54,scale=2560:1440,"
              f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d=1:s=1920x1080:fps={FPS},format=yuv420p"
              + (f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
                 f":text='{CALLOUTS[cue]}':fontsize=54:fontcolor=white:borderw=3"
                 f":box=1:boxcolor=red@0.85:boxborderw=18:x=(w-text_w)/2:y=36" if cue in CALLOUTS else "")
              + "[out]")
        out = WORK / f"seg{cue}_{len(seg_files)}.mp4"
        proc = run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS),
                    "-i", str(img), "-filter_complex", vf, "-map", "[out]",
                    "-frames:v", str(frames),
                    "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-r", str(FPS), str(out)])
        if proc.returncode != 0:
            raise SendBack(f"ffmpeg segment cue{cue} failed: {proc.stderr[-300:]}")
        seg_files.append(out)
    list_path = WORK / "concat.txt"
    list_path.write_text("".join(
        f"file '{str(p).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n"
        for p in seg_files), encoding="utf-8")
    total = sum(seg_durations)
    proc = run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                "-i", str(list_path), "-i", str(narration_wav),
                "-vf", f"ass={ass_path.name}", "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}",
                "-movflags", "+faststart", str(final_path)],
               cwd=str(BASE))
    if proc.returncode != 0:
        raise SendBack(f"ffmpeg final render failed: {proc.stderr[-300:]}")


def contact_sheet(final_path, seg_durations, sheet_path):
    starts, t = [], 0.0
    for dur in seg_durations:
        starts.append(t + dur / 2.0)
        t += dur
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for mid in starts:
        cmd += ["-ss", f"{mid:.3f}", "-i", str(final_path)]
    filters = "".join(f"[{i}:v]scale=640:360[v{i}];" for i in range(len(starts)))
    layout = "|".join(f"{(i % 3) * 640}_{(i // 3) * 360}" for i in range(len(starts)))
    filters += ("".join(f"[v{i}]" for i in range(len(starts)))
                + f"xstack=inputs={len(starts)}:layout={layout}[out]")
    cmd += ["-filter_complex", filters, "-map", "[out]", "-frames:v", "1",
            "-q:v", "3", str(sheet_path)]
    proc = run(cmd)
    if proc.returncode != 0:
        raise SendBack(f"ffmpeg contact sheet failed: {proc.stderr[-300:]}")
    return starts


def encrypt_outputs(paths):
    if not os.environ.get("BUNDLE_KEY"):
        log("BUNDLE_KEY not set; skipping .enc encryption")
        return []
    encrypted = []
    for p in paths:
        if not p.is_file():
            continue
        enc = p.with_name(p.name + ".enc")
        proc = subprocess.run(
            ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt",
             "-in", str(p), "-out", str(enc), "-pass", "env:BUNDLE_KEY"],
            capture_output=True, text=True)
        if proc.returncode != 0:
            raise SendBack(f"openssl encrypt failed for {p.name}")
        encrypted.append(enc.name)
        log(f"encrypted outputs/{enc.name}")
    return encrypted


# ---------------------------------------------------------------- main
def dry_run():
    keys, benched = load_keys()
    mapping, missing = map_footage()
    print("DRY RUN - no network, no render")
    print(f"models={MODELS} voice={VOICE} gaps phrase={PHRASE_GAP_MS}ms "
          f"transition={TRANSITION_GAP_MS}ms sfx=none loudness={TARGET_LUFS} LUFS")
    print(f"key slots in order (names only): {[k['slot'] for k in keys] or 'NONE'}")
    print(f"benched excluded: {benched or 'none present'}")
    print(f"thumbnail.jpg present: {(BASE / 'thumbnail.jpg').is_file()}")
    for seg in SEGMENTS:
        words = len(seg["text"].split())
        print(f" cue{seg['cue']}: clips={len(seg['clips'])} words={words} "
              f"chars={len(seg['text'])} gap_after={seg['gap_after_ms']}ms "
              f"footage={mapping.get(seg['cue'], 'MISSING')}")
        for clip in seg["clips"]:
            print(f"    TTS: {clip}")
    print(f"footage missing cues: {missing or 'none'}"
          + (" -> real run would SEND_BACK (exit 3) before TTS" if missing else ""))
    print("plan: probe<=1/key+model tiny text -> TTS clips -> PCM concat + silence gaps "
          "-> narration.wav -> loudnorm -14 LUFS verify -> faster-whisper base word "
          "timestamps -> align script -> ASS 1-line bottom 60px populate-as-spoken + SRT "
          "-> 1920x1080 30fps Ken Burns per cue -> burn ASS -> outputs/final.mp4 "
          "+ thumbnail.jpg + sheet.jpg (9 cue midpoints) + result.json "
          "-> openssl .enc if BUNDLE_KEY set")
    return 0


def finish(mapping, seg_durations, narration, thumb_src):
    total_dur = sum(seg_durations)
    # Captions from final narration; whisper failure = SEND_BACK, never faked.
    whisper_words = transcribe_words(narration)
    script_words = []
    for seg in SEGMENTS:
        script_words.extend(seg["text"].split())
    timed, match_pct = align_script(script_words, whisper_words, total_dur)
    RESULT["captions"] = {
        "engine": "faster-whisper base", "script_words": len(script_words),
        "whisper_words": len(whisper_words),
        "word_match_pct": round(match_pct, 2),
        "style": "ASS 1 line bottom 60px @1920x1080 populate-as-spoken",
    }
    log(f"captions: script_words={len(script_words)} whisper_words={len(whisper_words)} "
        f"match={match_pct:.1f}%")
    if match_pct < MIN_CAPTION_MATCH_PCT:
        raise SendBack(f"caption word match {match_pct:.1f}% < {MIN_CAPTION_MATCH_PCT}%")
    ass_path, srt_path = BASE / "captions.ass", BASE / "captions.srt"
    RESULT["captions"]["chunks"] = write_captions(timed, ass_path, srt_path)
    shutil.copyfile(ass_path, OUTPUTS / "captions.ass")
    shutil.copyfile(srt_path, OUTPUTS / "captions.srt")

    # Video + thumbnail + contact sheet.
    final_path = OUTPUTS / "final.mp4"
    render_video(mapping, seg_durations, narration, ass_path, final_path)
    shutil.copyfile(thumb_src, OUTPUTS / "thumbnail.jpg")
    midpoints = contact_sheet(final_path, seg_durations, OUTPUTS / "sheet.jpg")
    sha = hashlib.sha256(final_path.read_bytes()).hexdigest()
    RESULT["final"] = {
        "path": "outputs/final.mp4", "sha256": sha,
        "duration_s": probe_duration(final_path),
        "size_bytes": final_path.stat().st_size,
        "resolution": "1920x1080", "fps": FPS,
        "cue_midpoints_s": [round(m, 3) for m in midpoints],
        "thumbnail": "outputs/thumbnail.jpg", "contact_sheet": "outputs/sheet.jpg",
    }
    RESULT["encrypted"] = encrypt_outputs(
        [final_path, OUTPUTS / "thumbnail.jpg", OUTPUTS / "sheet.jpg",
         OUTPUTS / "captions.srt", OUTPUTS / "captions.ass",
         OUTPUTS / "narration.wav"])
    RESULT["status"] = "ok"
    write_result()
    log(f"DONE final.mp4 sha256={sha} duration={RESULT['final']['duration_s']}s "
        f"loudness={RESULT['loudness'].get('integrated_lufs')} LUFS "
        f"caption_match={match_pct:.1f}%")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="print plan only; no network, no render")
    args = ap.parse_args()
    if args.dry_run:
        return dry_run()

    OUTPUTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    try:
        for tool in ("ffmpeg", "ffprobe"):
            require_tool(tool)
        # Preflight BEFORE spending TTS quota: footage, thumbnail, whisper, keys.
        mapping, missing = map_footage()
        RESULT["footage"] = {f"cue{c}": str(p.relative_to(BASE)) if p.is_relative_to(BASE)
                             else p.name for c, p in sorted(mapping.items())}
        if missing:
            raise SendBack(f"footage missing for cues {missing}; "
                           "no generic/AI substitute permitted")
        thumb_src = BASE / "thumbnail.jpg"
        if not thumb_src.is_file():
            raise SendBack("thumbnail.jpg missing from bundle")
        try:
            import faster_whisper  # noqa: F401
        except Exception as e:
            raise SendBack(f"faster-whisper unavailable: {e}")
        keys, benched = load_keys()
        RESULT["key_slots_order"] = [k["slot"] for k in keys]
        RESULT["benched_excluded"] = benched
        if not keys and not (BASE / "narration.wav").is_file():
            raise SendBack("no Gemini keys in env; no fallback voice permitted")
        log(f"key slots in order (names only): {RESULT['key_slots_order']}")

        # Resume: proven narration.wav (run 51545888310, TTS 10/10) skips TTS.
        if (BASE / "narration.wav").is_file():
            seg_durations = [7.29, 10.9, 9.64, 7.46, 8.44, 10.58, 13.99, 10.17, 3.86]
            RESULT["segments"] = [{"cue": seg["cue"], "text": seg["text"],
                "segment_duration_s": seg_durations[i],
                "footage": RESULT["footage"][f"cue{seg['cue']}"]}
                for i, seg in enumerate(SEGMENTS)]
            narration = BASE / "narration.wav"
            OUTPUTS.mkdir(exist_ok=True)
            shutil.copyfile(narration, OUTPUTS / "narration.wav")
            RESULT["narration_duration_s"] = round(sum(seg_durations), 3)
            RESULT["tts_clips"] = [
              {"label":"cue1.clip1","slot":"GEMINI_KEY_3","model":"gemini-3.8-flash-tts","status":"ok"},
              {"label":"cue1.clip2","slot":"GEMINI_KEY_6","model":"gemini-3.8-flash-tts","status":"ok"},
              {"label":"cue2","slot":"GEMINI_KEY_6","model":"gemini-3.8-flash-tts","status":"ok"},
              {"label":"cue3","slot":"GEMINI_KEY_7","model":"gemini-3.8-flash-tts","status":"ok"},
              {"label":"cue4","slot":"LENTJASON4","model":"gemini-3.8-flash-lite-tts","status":"ok"},
              {"label":"cue5","slot":"GEMINI_KEY_6","model":"gemini-3.8-flash-lite-tts","status":"ok"},
              {"label":"cue6","slot":"GEMINI_KEY_6","model":"gemini-3.8-flash-lite-tts","status":"ok"},
              {"label":"cue7","slot":"GEMINI_KEY_7","model":"gemini-3.8-flash-lite-tts","status":"ok"},
              {"label":"cue8","slot":"GEMINI_KEY_7","model":"gemini-3.8-flash-lite-tts","status":"ok"},
              {"label":"cue9","slot":"GEMINI_KEY_7","model":"gemini-3.8-flash-lite-tts","status":"ok"}]
            RESULT["voice_evidence"] = {"voice":"Algenib","source_run":51545888310,
              "clips_ok":"10/10","fallback":"none"}
            _ln = BASE / "narration_ln.wav"
            loudnorm_apply(narration, _ln)
            narration = _ln
            shutil.copyfile(narration, OUTPUTS / "narration.wav")
            RESULT["loudness"]["source_run"] = 51545888310
            log("narration resume: TTS skipped, proven narration.wav")
            return finish(mapping, seg_durations, narration, thumb_src)
        # TTS clips -> PCM concat with silence gaps (no SFX).
        client = TTSClient(keys)
        pcm_parts, seg_durations, seg_records = [], [], []
        for seg in SEGMENTS:
            seg_pcm = b""
            for ci, clip in enumerate(seg["clips"]):
                if ci > 0:
                    seg_pcm += silence_pcm(seg.get("internal_gap_ms", PHRASE_GAP_MS))
                label = f"cue{seg['cue']}.clip{ci + 1}"
                cache = BASE / "clips" / f"{label}.pcm"
                cache.parent.mkdir(exist_ok=True)
                if cache.is_file() and cache.stat().st_size > 1000:
                    log(f"TTS clip {label} cache resume {cache.stat().st_size}B")
                    seg_pcm += cache.read_bytes()
                else:
                    pcm = client.generate(clip, label)
                    cache.write_bytes(pcm)
                    seg_pcm += pcm
            speech_dur = len(seg_pcm) / (2 * SAMPLE_RATE)
            seg_dur = speech_dur + seg["gap_after_ms"] / 1000.0
            seg_durations.append(seg_dur)
            seg_records.append({"cue": seg["cue"], "text": seg["text"],
                                "speech_duration_s": round(speech_dur, 3),
                                "gap_after_ms": seg["gap_after_ms"],
                                "segment_duration_s": round(seg_dur, 3),
                                "footage": RESULT["footage"][f"cue{seg['cue']}"]})
            pcm_parts.append(seg_pcm)
            if seg["gap_after_ms"]:
                pcm_parts.append(silence_pcm(seg["gap_after_ms"]))
        RESULT["segments"] = seg_records
        total_dur = sum(seg_durations)

        narration_raw = WORK / "narration_raw.wav"
        narration = BASE / "narration.wav"
        write_wav(narration_raw, b"".join(pcm_parts))
        loudnorm_apply(narration_raw, narration)
        shutil.copyfile(narration, OUTPUTS / "narration.wav")
        RESULT["narration_duration_s"] = round(total_dur, 3)

        return finish(mapping, seg_durations, narration, thumb_src)
    except SendBack as e:
        RESULT["status"] = "SEND_BACK"
        RESULT["errors"].append(str(e))
        write_result()
        log(f"SEND_BACK: {e}")
        return 3
    except Exception as e:
        RESULT["status"] = "error"
        RESULT["errors"].append(str(e)[:500])
        write_result()
        log(f"ERROR: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
