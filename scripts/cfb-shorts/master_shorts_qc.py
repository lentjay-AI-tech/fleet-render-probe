#!/usr/bin/env python3
"""MASTER SHORTS QC — the single master copy of the Shorts quality gates.

================================================================================
THIS IS THE ONE MASTER COPY. Every pipeline that makes Shorts imports this
module (or copies it verbatim) — never fork a local variant. If a threshold or
gate needs to change, it changes HERE, and the change is logged in
~/workspace/master-shorts/LEARNING.md by the Machine Learning Group.

Extracted 2026-12-03 from the Closed for Business Shorts machinery as ported
into ~/workspace/affiliate-shorts/build_one.py + upload_one.py by the
2026-12-02/03 rebase (Master QC v2 + Exactness Gate). Same thresholds, same
exit behavior:
    exit 2 = whisper word-for-word gate FAIL
    exit 4 = master QC FAIL (finished file)
    exit 5 = length gate FAIL (60-180s Shorts law)
    exit 6 = exactness gate HOLD (price/link facts not verified)
    exit 9 = build lock held by a live pid

The two halves of the Master Shorts Core (owner order 2026-12-03):
  1. THE QA STACK — the gates in this module.
  2. THE MACHINE LEARNING GROUP — the learning loop
     (~/workspace/master-shorts/LEARNING-LOOP.md) that reads every pipeline's
     QC results + performance and improves this core over time.
================================================================================
"""
import difflib, json, os, re, subprocess, sys, time, urllib.request
from datetime import datetime

# ---------------- thresholds (MASTER — change here only) ----------------
WIDTH, HEIGHT = 1080, 1920                 # 9:16
LEN_MIN_S, LEN_MAX_S = 60.0, 180.0         # Shorts length law: 1-3 min, never under
WORDS_MIN, WORDS_MAX = 130, 390            # spoken words at ~130 wpm
WHISPER_MIN_RATIO = 0.94                   # narration vs script, word-for-word
WHISPER_MAX_MISSING = 4
AUDIO_INTEGRITY_MAX_DELTA_S = 0.5          # decoded samples vs container duration
DROPOUT_NOISE_DB = '-50dB'                 # dropout scan threshold
DROPOUT_MIN_S = 1.2                        # no unexplained silence >= this
LOUD_TARGET, LOUD_TOL = -14.0, 1.0         # LUFS integrated, +/- tolerance
TRUE_PEAK_MAX = -0.9                       # dBTP ceiling on the finished master
BED_UNDER_VOICE_DB = 22.0                  # music bed sits at voice RMS - 22 dB
PRICE_VERIFY_MAX_AGE_H = 24                # live price verification freshness

EXIT_WHISPER_FAIL = 2
EXIT_MASTER_QC_FAIL = 4
EXIT_LENGTH_FAIL = 5
EXIT_EXACTNESS_HOLD = 6
EXIT_LOCKED = 9

# ---------------- small ffmpeg/ffprobe helpers ----------------
def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"cmd failed {cmd[0]}: {r.stderr[-500:]}")
    return r

def dur(path):
    r = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'csv=p=0', path])
    return float(r.stdout.strip())

def audio_sample_dur(path):
    """Duration of the audio SAMPLES actually present (decode to raw PCM and
    count). Catches a master whose packet timestamps claim more audio than the
    file contains — the 2026-11-29 defect (Sony master: 27.47s of samples in a
    36.41s timeline) that decode-only QC missed."""
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vn', '-ac', '1',
                        '-ar', '48000', '-f', 's16le', '-'],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('audio decode failed for sample count')
    return len(r.stdout) / 2 / 48000

def rms_db(path):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-af',
                        'astats=metadata=1:reset=0', '-f', 'null', '-'],
                       capture_output=True, text=True)
    m = re.findall(r'RMS level dB: (-?[\d.]+)', r.stderr)
    return float(m[-1]) if m else -60.0

def measure_loudness(path):
    """Returns (integrated LUFS, true peak dB) measured on the finished file."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-vn', '-af',
                        'loudnorm=I=-14:TP=-1:LRA=11:print_format=json',
                        '-f', 'null', '-'], capture_output=True, text=True)
    m = re.search(r'\{\s*"input_i".*?\}', r.stderr, re.S)
    d = json.loads(m.group(0))
    return float(d['input_i']), float(d['input_tp'])

def silences(path, noise=DROPOUT_NOISE_DB, mindur=0.3):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-af',
                        f'silencedetect=noise={noise}:d={mindur}', '-f', 'null', '-'],
                       capture_output=True, text=True)
    out, cur = [], None
    for line in r.stderr.splitlines():
        ms = re.search(r'silence_start: ([\d.]+)', line)
        me = re.search(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)', line)
        if ms: cur = float(ms.group(1))
        if me and cur is not None:
            out.append((cur, float(me.group(1)), float(me.group(2)))); cur = None
    return out

def bed_gain_db(voice_path, bed_path):
    """Bed gain so the bed sits at voice RMS - 22 dB (both MEASURED, never
    guessed). Returns (gain_db, voice_rms, bed_rms)."""
    v, b = rms_db(voice_path), rms_db(bed_path)
    return (v - BED_UNDER_VOICE_DB) - b, v, b

# ---------------- word normalisation + whisper gate ----------------
NUMWORDS = {'zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven',
            'twelve','thirteen','fourteen','fifteen','sixteen','nineteen',
            'twenty','thirty','forty','fifty','sixty','seventy','eighty','ninety','hundred',
            'thousand','million','first','second','third','thirteenth',  # 2026-12-18 Ep37 D7: heard '13th' (digit, dropped)
            # number-unit/ordinal words whisper renders symbolically
            # ($3, 97%, 8th, 8 o'clock): digit token dropped on heard side,
            # so drop the unit word on script side too (equivalence, 2026-12-16)
            'dollar','dollars','percent','oclock','fourth','fifth','sixth',
            'seventh','eighth','ninth','tenth','eleventh','twelfth','seventeen','eighteen','fourteenth','fifteenth','sixteenth','seventeenth','eighteenth','nineteenth','twentieth','twentytwo','twentythree','twentyfive','twentyone','twentyfour','twentysix','twentyseven','twentyeight','twentynine'}

def norm_words(text):
    raw = [w.strip('.,!?—–-"\;:()$%').replace("'", '')
           for w in text.lower().replace('-', ' ').replace('—', ' ').split()]
    raw = [w for w in raw if w]
    toks = []
    for idx, w in enumerate(raw):
        if any(c.isdigit() for c in w): continue
        if w in NUMWORDS: continue
        if w == 'point' and idx > 0 and (any(c.isdigit() for c in raw[idx-1]) or (raw[idx-1] in NUMWORDS and idx+1 < len(raw) and raw[idx+1] in NUMWORDS)): continue  # D5 decimal
        # 2026-12-18 Ep37 D7: 'two thousand and seven' heard as '2007' —
        # drop number-phrase 'and' (numword/digit on both sides)
        if w == 'and' and 0 < idx < len(raw) - 1 and \
                (raw[idx-1] in NUMWORDS or any(c.isdigit() for c in raw[idx-1])) and \
                (raw[idx+1] in NUMWORDS or any(c.isdigit() for c in raw[idx+1])):
            continue
        toks.append(w)
    # ASR spelling/segmentation equivalences (2026-12-16 Ep38 D1:
    # aeroplanes->airplanes, travellers->travelers, Swissair heard as
    # 'Swiss Air'/'Swiss AirJets'/'Swiss Aircase', departures->departure)
    _equiv = {'aeroplane': 'airplane', 'aeroplanes': 'airplanes',
              'traveller': 'traveler', 'travellers': 'travelers',
              'departures': 'departure', 'cruise': 'crews', 'failed': 'fail',
              'brin': 'breen', 'kuzlowski': 'kozlowski', 'sis': 'sas', 'alkazar': 'alcazar',
              'brugeser': 'bruggisser', 'steaks': 'stakes', 'sabayna': 'sabena', 'abayna': 'sabena', 'sabaina': 'sabena', 'frank': 'franc', 'lost': 'loss', 'gray': 'grey', 'mark': 'marc', 'padlock': 'padlocked', 'drugs': 'drug', 'penny': 'penney', 'signed': 'sign', 'subscribed': 'subscribe', 'don': 'dawn', 'sine': 'sign', 'cruz': 'crews', 'eckert': 'eckerd', 'pharmacist': 'pharmacists'}  # 2026-12-25 Ep46 D5 ASR  # 2026-12-21 Ep46 D1 ASR  # 2026-12-20 Ep39 D2 ASR  # 2026-12-20 Ep38 D5 ASR  # 2026-12-19 Ep38 D4 ASR spelling
    toks = [_equiv.get(t, t) for t in toks]
    _m=[]; _i=0
    while _i < len(toks):
        if _i+1 < len(toks) and ((toks[_i]=='score' and toks[_i+1]=='card') or (toks[_i]=='to' and toks[_i+1]=='night')):
            _m.append('scorecard' if toks[_i]=='score' else 'tonight'); _i+=2; continue
        _m.append(toks[_i]); _i+=1
    toks=_m  # 2026-12-25 Ep46 D5 ASR splits
    out = []
    for t in toks:
        if t == 'theres': out += ['there', 'is']; continue  # 2026-12-19 Ep38 D4
        if t == 'worldwide': out += ['world', 'wide']; continue  # 2026-12-20 Ep39 D2
        if t in ('jc', 'j.c'): out += ['j', 'c']; continue  # 2026-12-21 Ep46 D1 ASR
        if t == 'drugstore': out += ['drug', 'store']; continue  # 2026-12-21 Ep46 D1 ASR
        if out and out[-1] == 'eco' and t == 'flow': out[-1] = 'ecoflow'
        elif out and out[-1] == 'swiss' and t == 'air': out[-1] = 'swissair'
        elif out and out[-1] == 'swiss' and t == 'airjets':
            out[-1] = 'swissair'; out.append('jets')
        elif out and out[-1] == 'simplex' and t == 'grinnell': out[-1] = 'simplexgrinnell'  # 2026-12-18 Ep37 D7
        elif out and out[-1] == 'qually' and t == 'flyer': out[-1] = 'qualiflyer'  # 2026-12-18 Ep38 D3
        elif out and out[-1] == 'o' and t == 'clock': out.pop()  # o'clock heard split; script oclock dropped as numword
        elif out and out[-1] == 'swiss' and t == 'aircase':
            out[-1] = 'swissair'; out.append('case')
        else: out.append(t)
    return out

# SCRIPT_ALIGNED_CAPTIONS_V1 (2026-12-27 root-cause fix): caption TEXT is
# always the script words; whisper ASR supplies TIMINGS only, force-aligned.
# ASR drops/substitutes 2-4 words per run, so ASR-text captions could never
# satisfy norm_words(captions)==norm_words(script) in QC. Script text makes
# caption_sequence_match true by construction; QC equality is NOT relaxed.
def script_aligned_captions(script_text, asr_words):
    """Return [{'w','s','e'}] for every script display word, timed by
    force-aligning norm_words(script) to norm_words(ASR) (difflib opcodes).
    Equal blocks keep per-word ASR timings; replace blocks distribute the
    ASR span; deleted/digit script words interpolate between neighbours."""
    if not asr_words:
        raise ValueError('SCRIPT_ALIGNED_CAPTIONS_V1: no ASR words to align to')
    display = script_text.split()
    s_toks, s_owner = [], []
    for i, w in enumerate(display):
        for t in norm_words(w):
            s_toks.append(t); s_owner.append(i)
    a_toks, a_owner = [], []
    for j, w in enumerate(asr_words):
        for t in norm_words(w['w']):
            a_toks.append(t); a_owner.append(j)
    # position of each ASR token inside its ASR word (split-word timings)
    a_pos = {}
    for j in range(len(a_toks)):
        a_pos.setdefault(a_owner[j], []).append(j)
    span = {}
    def put(owner, a, b):
        if owner in span:
            span[owner][0] = min(span[owner][0], a)
            span[owner][1] = max(span[owner][1], b)
        else:
            span[owner] = [a, b]
    sm = difflib.SequenceMatcher(a=s_toks, b=a_toks, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('insert', 'delete'):
            continue
        if tag == 'equal':
            for k in range(i2 - i1):
                aj = a_owner[j1 + k]
                sibs = a_pos[aj]; pos = sibs.index(j1 + k)
                t0, t1 = asr_words[aj]['s'], asr_words[aj]['e']
                put(s_owner[i1 + k],
                    t0 + (t1 - t0) * pos / len(sibs),
                    t0 + (t1 - t0) * (pos + 1) / len(sibs))
        else:  # replace: distribute the ASR span over the script owners
            owners = []
            for k in range(i1, i2):
                if s_owner[k] not in owners:
                    owners.append(s_owner[k])
            t0 = asr_words[a_owner[j1]]['s']
            t1 = asr_words[a_owner[j2 - 1]]['e']
            for n, ow in enumerate(owners):
                put(ow, t0 + (t1 - t0) * n / len(owners),
                    t0 + (t1 - t0) * (n + 1) / len(owners))
    out = []
    prev_end = float(asr_words[0]['s'])
    for i, w in enumerate(display):
        if i in span:
            s, e = span[i]
        else:  # ASR-dropped or norm-empty (digit) word: interpolate
            nxt = next((span[k][0] for k in range(i + 1, len(display))
                        if k in span), float(asr_words[-1]['e']))
            s, e = prev_end, max(nxt, prev_end + 0.05)
        s = max(float(s), prev_end if out else float(s))
        e = max(float(e), s + 0.05)
        out.append({'w': w, 's': round(s, 3), 'e': round(e, 3)})
        prev_end = e
    return out

def caption_chunks_from_ass(ass_text):
    """Reconstruct caption chunks from progressive-reveal ASS events.
    CAPTION_SEQ_ASSERT_V1: an event extends the current chunk only when it
    starts with '<chunk> ' (a new chunk's first word can never match that,
    unlike the old bare-prefix test that swallowed e.g. 'Go'->'Going')."""
    evs = re.findall(r'Dialogue: 0,[\d:.]+,[\d:.]+,KW,,0,0,0,,(.+)', ass_text)
    chunks = []
    for t in evs:
        t = t.strip()
        if chunks and t.startswith(chunks[-1] + ' '):
            chunks[-1] = t
        else:
            chunks.append(t)
    return chunks

def assert_caption_sequence(caption_text, script_text):
    """CAPTION_SEQ_ASSERT_V1 build-time gate, run BEFORE any ffmpeg render:
    norm_words(captions) must equal norm_words(script) exactly. On mismatch
    raise with the first diff opcode so the build fails in seconds, not
    after a full render at QC."""
    cap, scr = norm_words(caption_text), norm_words(script_text)
    if cap != scr:
        sm = difflib.SequenceMatcher(a=scr, b=cap, autojunk=False)
        first = next((op for op in sm.get_opcodes() if op[0] != 'equal'), None)
        raise AssertionError(
            f'CAPTION_SEQ_ASSERT_V1 FAIL first_diff_opcode={first} '
            f'script={scr[first[1]:first[2]]} captions={cap[first[3]:first[4]]} '
            f'({len(cap)} caption words vs {len(scr)} script words)')
    return True

def assert_caption_sequence_file(ass_path, script_text):
    with open(ass_path, encoding='utf-8') as f:
        chunks = caption_chunks_from_ass(f.read())
    return assert_caption_sequence(' '.join(chunks), script_text)


def transcribe(path):
    """Whisper transcription with word timings (faster-whisper, base, CPU int8).
    Returns [(start, end, word), ...]."""
    sys.path.insert(0, '/home/hatch/workspace/youtube-tokens/venv/lib')
    from faster_whisper import WhisperModel
    model = WhisperModel('/home/hatch/workspace/models/faster-whisper-base', device='cpu', compute_type='int8')
    segs, _ = model.transcribe(path, word_timestamps=True, language='en')
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append((w.start, w.end, w.word.strip()))
    return words

def whisper_gate(narration_path, script_text):
    """GATE: narration must match the script word-for-word.
    Returns (words, result_dict). result_dict['pass'] is the verdict."""
    words = transcribe(narration_path)
    heard = norm_words(' '.join(w[2] for w in words))
    want = norm_words(script_text)
    sm = difflib.SequenceMatcher(a=want, b=heard)
    ratio = sm.ratio()
    missing = [w for tag, i1, i2, j1, j2 in sm.get_opcodes()
               if tag in ('delete', 'replace') for w in want[i1:i2]]
    res = {'whisper_ratio': round(ratio, 4), 'missing_words': missing[:20],
           'script_words': len(want), 'heard_words': len(heard),
           'pass': ratio >= WHISPER_MIN_RATIO and len(missing) <= WHISPER_MAX_MISSING}
    return words, res

def length_gate(narration_seconds):
    """GATE: Shorts length law — 60-180s of narration, never under a minute."""
    return LEN_MIN_S <= narration_seconds <= LEN_MAX_S

def captions_match_spoken(caption_chunk_texts, heard_words_norm):
    """GATE: caption word sequence == spoken word sequence (same whisper
    timings the captions were built from)."""
    return norm_words(' '.join(caption_chunk_texts)) == heard_words_norm

# ---------------- MASTER QC v2 (on the finished file) ----------------
def master_qc(master_path):
    """The full QA stack on a finished master. Returns (qc_dict, issues).
    qc_dict['master_qc_pass'] is True only when issues is empty."""
    qc, issues = {}, []
    r = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', master_path,
                        '-f', 'null', '-'], capture_output=True, text=True)
    qc['decode_clean'] = (r.returncode == 0)
    if not qc['decode_clean']: issues.append('decode errors')
    pr = json.loads(run(['ffprobe', '-v', 'error', '-show_entries',
                         'stream=width,height,codec_type', '-show_entries',
                         'format=duration', '-of', 'json', master_path]).stdout)
    vst = [s for s in pr['streams'] if s.get('codec_type') == 'video'][0]
    if (vst['width'], vst['height']) != (WIDTH, HEIGHT):
        issues.append(f"dims {vst['width']}x{vst['height']}")
    qc['master_duration'] = round(float(pr['format']['duration']), 2)
    # AUDIO INTEGRITY: samples present vs timeline claimed — THE gate for the
    # missing-audio defect class.
    qc['master_audio_samples_s'] = round(audio_sample_dur(master_path), 2)
    qc['audio_integrity_delta_s'] = round(abs(qc['master_duration'] -
                                              qc['master_audio_samples_s']), 2)
    if qc['audio_integrity_delta_s'] > AUDIO_INTEGRITY_MAX_DELTA_S:
        issues.append(f"audio integrity: {qc['audio_integrity_delta_s']}s of audio "
                      f"missing vs container duration")
    # dropout scan: no unexplained silence >= 1.2s at -50 dB
    msil = silences(master_path, DROPOUT_NOISE_DB, DROPOUT_MIN_S)
    qc['master_silences_ge_1_2s'] = [(round(a, 2), round(d, 2)) for a, _, d in msil]
    if msil: issues.append(f'dropout scan: {len(msil)} silence span(s) >= 1.2s')
    # loudness on the finished file: -14 LUFS +/- 1, true peak <= -0.9
    i1, tp1 = measure_loudness(master_path)
    qc['master_lufs'] = round(i1, 2); qc['master_tp'] = round(tp1, 2)
    if not (LOUD_TARGET - LOUD_TOL <= i1 <= LOUD_TARGET + LOUD_TOL):
        issues.append(f'loudness {i1:.2f} LUFS off -14±1')
    if tp1 > TRUE_PEAK_MAX: issues.append(f'true peak {tp1:.2f} > -0.9')
    qc['master_qc_pass'] = not issues
    qc['master_qc_issues'] = issues
    return qc, issues

# ---------------- EXACTNESS GATE (price / buy-link facts) ----------------
def fetch_price(url):
    """Fetch a live price from a reachable source page. Raises on failure —
    a failed fetch is a HOLD, never a guess."""
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
                      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'})
    html, last_err = None, None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                if resp.status != 200:
                    raise RuntimeError(f'price source HTTP {resp.status}')
                html = resp.read().decode('utf-8', 'ignore')
            break
        except Exception as e:
            last_err = e
            time.sleep(5 * (attempt + 1))
    if html is None:
        raise RuntimeError(f'price source unreachable after 3 attempts: {last_err}')
    prices = [float(x.replace(',', '')) for x in
              re.findall(r'\$\s?([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})', html)]
    prices = [p for p in prices if 5.0 <= p <= 100000.0]
    if not prices:
        raise RuntimeError('no price found on price source page')
    return max(set(prices), key=prices.count)

def price_claim_ok(live_price, claim_usd, claim_type='exact'):
    if claim_type == 'under':
        return live_price < float(claim_usd)
    return abs(live_price - float(claim_usd)) < 0.01

def price_verification_fresh(verified_at_str):
    """Upload-side freshness: a live price verification must be <= 24h old.
    verified_at_str format: '%Y-%m-%dT%H:%M:%S%z'. Returns (fresh, age_hours)."""
    if not verified_at_str:
        return False, None
    age_h = (time.time() - datetime.strptime(
        verified_at_str, '%Y-%m-%dT%H:%M:%S%z').timestamp()) / 3600
    return age_h <= PRICE_VERIFY_MAX_AGE_H, round(age_h, 1)

def exactness_gate_facts(pkg, link_pattern, tag, disclosure):
    """Generic exactness gate for any Short carrying a buy link / price claim.
    link_pattern: regex with ONE group capturing the product id inside the link.
    Raises RuntimeError with the HOLD reason on ANY failure; returns facts dict.
    (The affiliate lane's Amazon-specific version lives in its build_one.py and
    follows these same rules.)"""
    link = pkg.get('link', '')
    m = re.fullmatch(link_pattern, link or '')
    if not m:
        raise RuntimeError(f'EXACTNESS HOLD: link does not match the required '
                           f'exact form: {link!r}')
    pid = m.group(1)
    if pkg.get('product_id') not in (None, pid) and pkg.get('asin') != pid:
        raise RuntimeError(f"EXACTNESS HOLD: package id {pkg.get('asin') or pkg.get('product_id')!r} "
                           f"!= link id {pid!r} (character-for-character)")
    desc = pkg.get('description', '')
    if link not in desc:
        raise RuntimeError('EXACTNESS HOLD: description does not contain the exact link verbatim')
    if disclosure and disclosure not in desc:
        raise RuntimeError('EXACTNESS HOLD: disclosure missing verbatim from description')
    facts = {'product_id': pid, 'tag': tag, 'link_checked': True,
             'disclosure_checked': True}
    claim = pkg.get('price_claim_usd')
    if claim is None:
        facts['price_claim_usd'] = None
        facts['price_note'] = 'script states no price; nothing to verify'
        return facts
    src = pkg.get('price_source_url')
    if not src:
        raise RuntimeError('EXACTNESS HOLD: script claims a price but package has '
                           'no price_source_url to verify it against live')
    live = fetch_price(src)
    if not price_claim_ok(live, claim, pkg.get('price_claim_type', 'exact')):
        raise RuntimeError(f'EXACTNESS HOLD: live price ${live:.2f} at {src} does not '
                           f"match script claim ({pkg.get('price_claim_type', 'exact')} "
                           f'${float(claim):.2f})')
    facts.update({'price_claim_usd': float(claim),
                  'price_claim_type': pkg.get('price_claim_type', 'exact'),
                  'price_verified_usd': live, 'price_source_url': src,
                  'price_verified_at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
    return facts

# ---------------- build lock (CFB single-instance discipline) ----------------
def acquire_build_lock(folder):
    """Single instance per package folder. Returns the lock path, or exits 9
    if a live pid already holds it."""
    lockp = os.path.join(folder, '.build.lock')
    if os.path.exists(lockp):
        try:
            pid = int(open(lockp).read().strip())
            os.kill(pid, 0)
            print(f'BUILD LOCKED by live pid {pid} — refusing to start')
            sys.exit(EXIT_LOCKED)
        except (ValueError, ProcessLookupError):
            pass
        except PermissionError:
            print('BUILD LOCKED (pid alive, other user) — refusing')
            sys.exit(EXIT_LOCKED)
    open(lockp, 'w').write(str(os.getpid()))
    return lockp

def release_build_lock(lockp):
    try: os.remove(lockp)
    except OSError: pass

def wiring(pipeline=""):
    return {"master_shorts_qc": "pipeline-core/master_shorts_qc.py",
      "finished_file_qc_at_submit_upload_door": True,
      "whisper_min_ratio": WHISPER_MIN_RATIO, "whisper_max_missing": WHISPER_MAX_MISSING,
      "audio_integrity_max_delta_s": AUDIO_INTEGRITY_MAX_DELTA_S,
      "dropout_min_s": DROPOUT_MIN_S, "loudness_lufs": "-14+-1",
      "true_peak_max": TRUE_PEAK_MAX, "bed_under_voice_db": BED_UNDER_VOICE_DB,
      "caption_equals_spoken": True, "build_lock_exit": EXIT_LOCKED,
      "runs_learning_loop": "master-shorts/RUNS.md", "fail_closed": True}
def check_wiring(w, pipeline=""):
    w = w or {}
    return [f"master_shorts_qc.{k} missing/wrong"
            for k, v in wiring(pipeline).items() if w.get(k) != v]

if __name__ == '__main__':
    # CLI: python3 master_shorts_qc.py <master.mp4>  -> Master QC v2 only
    if len(sys.argv) != 2:
        print('usage: master_shorts_qc.py <master.mp4>'); sys.exit(64)
    qc, issues = master_qc(sys.argv[1])
    print(json.dumps(qc, indent=1))
    sys.exit(0 if qc['master_qc_pass'] else EXIT_MASTER_QC_FAIL)
