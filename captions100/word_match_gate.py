#!/usr/bin/env python3
"""WORD-MATCH GATE (owner 2026-12-20 16:08 ET: "Don't match the words
on those videos fix it" — CFB Ep44-46, 2 Shorts, Stoic Day100, all
reportedly judge14 >90). Owner seat: Gene Dodaro (watchdog/root-cause).

ROOT CAUSE it closes: caption_gate only checked self-declared booleans
(word_for_word:true, frame_verified:true) and exempted Shorts entirely;
judge14/post-rebuild QC scored declared parts, never compared actual
caption words to actual narration (ASR), and no gate compared actual
thumbnail words to the actual title. A splice/shift or repeated
headline therefore passed >90 on declaration alone.

Fail-closed, computed from presented evidence, never booleans:
(a) CAPTIONS vs NARRATION: timed ASR words of the FINAL audio vs timed
    caption words/cues. Normalized token alignment WER == 0 (100 gate, owner 2026-12-21
    00:06 ET: word-match video+captions 100%, not 90) AND sync:
    median |caption_start - asr_start| <= 0.50s, p95 <= 1.00s over
    aligned equal tokens. Missing/untimed evidence = SEND_BACK.
    Shorts NOT exempt. Self-declared word_for_word/whisper score alone
    is NOT evidence.
(b) THUMBNAIL vs TITLE: any shared content word (light-stemmed) between
    title and thumbnail headline text = SEND_BACK (thumbnail shows the
    promise, never repeats the title). Exempt ONLY: stopwords, pure
    numbers, channel/show names, the CFB bottom block (company name +
    CLOSED FOR BUSINESS + schedule line — passed as bottom/company_name/
    allowed_names, never counted as headline), and explicit
    allowed_names (company/channel). Numbers exempt because title law
    is number-first and the GTA headline may carry the same figure;
    the word beside the number is NOT exempt.
Evidence shape (flat or nested word_match/captions/thumbnail/template):
  title, thumbnail_text|thumb_lines|thumbnail_headline|thumbnail{hook,
  lines,text}, bottom/company_name/channel_name/allowed_names[],
  word_match{asr_words:[{word,start_s}], caption_words:[{word,start_s}]}
  or caption_cues:[{text,start_s,end_s}] + asr_words; plain-string
  transcripts (asr_transcript+caption_text) prove words only, sync
  unproven = SEND_BACK unless timed words also presented.
CLI: word_match_gate.py input.json ; exit 0 PASS, 1 SEND_BACK."""
import difflib, json, re, statistics, sys

MAX_WER = 0.0  # 100 gate owner 2026-12-21 00:06 ET: 100% or SEND_BACK
MAX_SYNC_MEDIAN_S = 0.50
MAX_SYNC_P95_S = 1.00
STOPWORDS = set("""the a an and or of to in on at for with from by is are
was were be been it its this that these those as into over under after
before then than so but if not no yes you your we our they their he she
his her them us i me my do does did have has had will would can could
one two""".split())
# channel/show/schedule phrases: exempt wherever they appear
EXEMPT_PHRASES = ("closed for business", "under 10 minute money",
  "under 10 minute truths", "new episodes every night at 8 o'clock",
  "new episodes every night", "stoic sovereign composite",
  "rabbit hole radio", "sadie on a budget", "ai automation",
  "grid down protocol", "atlas files", "frontier ai")
_CONTRACT = {"don't": "do not", "can't": "can not", "won't": "will not",
  "it's": "it is", "that's": "that is", "didn't": "did not",
  "doesn't": "does not", "isn't": "is not", "wasn't": "was not",
  "aren't": "are not", "couldn't": "could not", "shouldn't": "should not",
  "wouldn't": "would not", "i'm": "i am", "you're": "you are",
  "we're": "we are", "they're": "they are", "i've": "i have",
  "we've": "we have", "let's": "let us", "o'clock": "oclock"}

_ONES = {"zero":0,"oh":0,"one":1,"two":2,"three":3,"four":4,"five":5,
  "six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,
  "thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,
  "eighteen":18,"nineteen":19}
_TENS = {"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,
  "seventy":70,"eighty":80,"ninety":90}
_ORD = {"first":1,"second":2,"third":3,"fourth":4,"fifth":5,"sixth":6,
  "seventh":7,"eighth":8,"ninth":9,"tenth":10,"eleventh":11,"twelfth":12,
  "thirteenth":13,"fourteenth":14,"fifteenth":15,"sixteenth":16,
  "seventeenth":17,"eighteenth":18,"nineteenth":19,"twentieth":20,
  "thirtieth":30,"fortieth":40,"fiftieth":50,"sixtieth":60,
  "seventieth":70,"eightieth":80,"ninetieth":90}
_SCALE = {"hundred":100,"thousand":1000,"million":10**6,
  "billion":10**9,"trillion":10**12}
_NUMWORDS = set(_ONES)|set(_TENS)|set(_ORD)|set(_SCALE)

def _num_value(words):
    """Number-word phrase -> canonical numeric string, or None."""
    # year form: nineteen eighty / twenty twenty six / twenty oh five
    if len(words)>=2 and words[0] in ("nineteen","twenty"):
        rest = words[1:]
        if rest[0]=="oh" and len(rest)==2 and rest[1] in _ONES:
            return str((19 if words[0]=="nineteen" else 20)*100+_ONES[rest[1]])
        if rest[0] in _TENS and (len(rest)==1 or
                (len(rest)==2 and rest[1] in _ONES and _ONES[rest[1]]<10)):
            v=_TENS[rest[0]]+(_ONES[rest[1]] if len(rest)==2 else 0)
            return str((19 if words[0]=="nineteen" else 20)*100+v)
    total, cur, seen = 0, 0, False
    for w in words:
        if w in _ONES: cur += _ONES[w]; seen=True
        elif w in _TENS: cur += _TENS[w]; seen=True
        elif w in _ORD: cur += _ORD[w]; seen=True
        elif w=="hundred": cur = max(cur,1)*100; seen=True
        elif w in _SCALE:
            total += max(cur,1)*_SCALE[w]; cur=0; seen=True
        elif w=="and" and seen: continue
        else: return None
    return str(total+cur) if seen else None

def _normalize_spans(toks):
    """Spoken-form normalization (owner 100 gate): caption 'nineteen'
    == ASR '19', 'seven point one' == '7.1', 'December nineteenth' ==
    'December 19th', 'five percent/dollars' == '5%'/'$5'. Legitimate
    format equivalence only; different values still mismatch."""
    out, i = [], 0  # (token, first_idx, end_idx)
    while i < len(toks):
        t = toks[i]
        m = re.fullmatch(r"(\d+)(?:st|nd|rd|th)", t)
        if m: t = m.group(1)
        if t in _NUMWORDS or re.fullmatch(r"\d+(?:\.\d+)?", t):
            # year phrase first: twenty twenty six / nineteen eighty
            if t in ("nineteen","twenty"):
                for ln in (3,2):
                    ph = toks[i:i+ln]
                    if len(ph)==ln and (ph[1] in _TENS or ph[1]=="oh"):
                        v = _num_value(ph)
                        if v and int(v) >= 1900:
                            out.append((v,i,i+ln)); i += ln; break
                else:
                    ph = None
                if ph and int(_num_value(ph) or 0) >= 1900:
                    continue
            j, phrase = i, []
            def _kind(w):
                if w in _ORD: return "ord"
                if w in _SCALE: return "scale"
                if w in _TENS: return "ten"
                if w in _ONES: return "one" if _ONES[w] < 10 else "teen"
                return "and"
            while j < len(toks):
                w = toks[j]
                if w == "and":
                    if phrase and _kind(phrase[-1]) == "scale" \
                            and j+1 < len(toks) and toks[j+1] in _NUMWORDS:
                        phrase.append(w); j += 1; continue
                    break
                if w not in _NUMWORDS: break
                if phrase:
                    pk, k = _kind(phrase[-1]), _kind(w)
                    if pk == "and": pass
                    elif pk == "ord": break
                    elif k == "ord" and pk != "ten": break
                    elif k == "one" and pk not in ("ten", "scale") \
                            and not (phrase == ["oh"] and j+1 < len(toks)
                                     and toks[j+1] == "hundred"): break
                    elif k in ("teen", "ten") and pk != "scale": break
                    elif k == "scale" and w == "hundred" \
                            and pk not in ("one",): break
                    elif k == "scale" and w != "hundred" and pk == "scale" \
                            and _SCALE[w] >= max(_SCALE[p] for p in phrase
                                                  if p in _SCALE): break
                phrase.append(w); j += 1
            if phrase and not (len(phrase)==1 and phrase[0]=="oh"):
                # decimal tail: point + digit words
                if j < len(toks) and toks[j]=="point":
                    k, digs = j+1, []
                    while k < len(toks) and toks[k] in _ONES \
                            and _ONES[toks[k]] < 10:
                        digs.append(str(_ONES[toks[k]])); k += 1
                    if digs:
                        out.append((f"{_num_value(phrase)}.{''.join(digs)}", i, k))
                        i = k; continue
                v = _num_value(phrase)
                if v is not None:
                    out.append((v,i,j)); i = j
                    if i < len(toks) and toks[i] in ("percent","dollars","dollar"):
                        i += 1
                    continue
            if re.fullmatch(r"\d+(?:\.\d+)?", t):
                out.append((str(int(t)) if "." not in t else
                           t.rstrip("0").rstrip("."), i, i+1))
                i += 1
                if i < len(toks) and toks[i] in ("percent","dollars","dollar"):
                    i += 1
                continue
        out.append((t,i,i+1)); i += 1
    # adjacent digit tokens: ASR splits decimals/times/years
    # (4 5 == 4.5, 12 54 == 1254, 19 80 == 1980); same both sides
    merged, i = [], 0
    while i < len(out):
        if i+1 < len(out) and re.fullmatch(r"\d+", out[i][0]) \
                and re.fullmatch(r"\d+", out[i+1][0]):
            a, b = out[i][0], out[i+1][0]
            if b == "0" and int(a) >= 7:
                v = a + "000"  # ASR split thousands: 185 0 == 185,000
            elif len(b) == 1 and len(a) <= 2:
                v = f"{a}.{b}".rstrip("0").rstrip(".")
            else:
                v = a + b
            merged.append((v, out[i][1], out[i+1][2])); i += 2; continue
        merged.append(out[i]); i += 1
    out = merged
    # join spelled acronyms: u t c == utc (never a/i articles)
    joined, i = [], 0
    while i < len(out):
        if len(out[i][0])==1 and out[i][0].isalpha() and out[i][0] not in "ai":
            j = i
            while j < len(out) and len(out[j][0])==1 \
                    and out[j][0].isalpha() and out[j][0] not in "ai":
                j += 1
            if j-i >= 2:
                joined.append(("".join(x[0] for x in out[i:j]),
                               out[i][1], out[j-1][2])); i = j; continue
        joined.append(out[i]); i += 1
    return joined

def _normalize_numbers(toks):
    return [t for t, _, _ in _normalize_spans(toks)]

def _normalize_timed(pairs):
    """Merge number/acronym phrases in timed tokens, keep first start."""
    if not pairs: return pairs
    return [(t, pairs[a][1]) for t, a, _ in
            _normalize_spans([w for w, _ in pairs])]

_SPELL = {"kilometres":"kilometers","kilometre":"kilometer",
  "organised":"organized","organise":"organize","realised":"realized",
  "favourite":"favorite","behaviour":"behavior","centre":"center",
  "metres":"meters","metre":"meter","litres":"liters",
  "labelled":"labeled","travelled":"traveled","ploughing":"plowing",
  "fulfilment":"fulfillment","catalogues":"catalogs",
  "totalling":"totaling","southwest":"southwest"}
def _raw_tokens(text):
    t = str(text or "").lower().replace("\u2019", "'")
    for k, v in _CONTRACT.items(): t = t.replace(k, v)
    t = re.sub(r"(\d),(\d)", r"\1\2", t)
    return [_SPELL.get(w, w) for w in
            re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", t)]

def tokens(text):
    return _normalize_numbers(_raw_tokens(text))

def _stem(w):
    for suf in ("ing", "edly", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            w = w[:-len(suf)]
            if suf in ("ing", "ed") and len(w) > 2 and w[-1] == w[-2]:
                w = w[:-1]
            break
    return w

def content_words(text, allowed=()):
    """Stemmed content-word set; stopwords/numbers/exempt phrases out."""
    t = " " + " ".join(tokens(text)) + " "
    for ph in list(EXEMPT_PHRASES) + [str(a) for a in allowed]:
        t = t.replace(" " + " ".join(tokens(ph)) + " ", " ")
    return {_stem(w) for w in t.split()
            if w not in STOPWORDS and not re.fullmatch(r"[0-9.]+", w)
            and len(w) >= 3}

def _flat(job):
    p = dict(job or {})
    for k in ("word_match", "captions", "caption_evidence", "thumbnail",
              "template", "metadata", "package"):
        if isinstance(p.get(k), dict):
            for kk, vv in p[k].items(): p.setdefault(kk, vv)
    return p

def _timed_words(rows):
    """[{word|text,start_s|start}] or [str] -> [(token, start|None)]."""
    out = []
    for row in rows or []:
        if isinstance(row, dict):
            start = row.get("start_s", row.get("start", row.get("t")))
            start = float(start) if isinstance(start, (int, float)) \
                and not isinstance(start, bool) else None
            # cue row: only first token carries cue start (sync point);
            # later words in cue have no own timestamp
            for i, tok in enumerate(
                    _raw_tokens(row.get("word") or row.get("text") or "")):
                out.append((tok, start if i == 0 else None))
        elif isinstance(row, str):
            out += [(tok, None) for tok in _raw_tokens(row)]
    return out

def caption_reasons(p):
    asr = _normalize_timed(_timed_words(p.get("asr_words") or p.get("narration_asr_words")
                       or p.get("transcript_words")))
    cap = _normalize_timed(_timed_words(p.get("caption_words")
                       or p.get("caption_cues") or p.get("cues")))
    if not asr and p.get("asr_transcript"):
        asr = [(t, None) for t in tokens(p["asr_transcript"])]
    if not cap and p.get("caption_text"):
        cap = [(t, None) for t in tokens(p["caption_text"])]
    if not asr or not cap:
        return ["word_match: captions-vs-narration evidence missing "
                "(timed asr_words of FINAL audio + timed caption_words/"
                "caption_cues required; declared word_for_word/whisper "
                "score is not evidence) SEND_BACK caption_word_mismatch"]
    a, c = [t for t, _ in asr], [t for t, _ in cap]
    # true Levenshtein (SequenceMatcher misaligns repeated phrases)
    n, m = len(a), len(c)
    prev = list(range(m + 1)); back = []
    for i in range(1, n + 1):
        cur = [i] + [0] * m; brow = bytearray(m + 1); ai = a[i - 1]
        for j in range(1, m + 1):
            sub = prev[j - 1] + (ai != c[j - 1])
            dele, ins = prev[j] + 1, cur[j - 1] + 1
            if sub <= dele and sub <= ins: cur[j] = sub; brow[j] = 0
            elif dele <= ins: cur[j] = dele; brow[j] = 1
            else: cur[j] = ins; brow[j] = 2
        back.append(brow); prev = cur
    edits, deltas = prev[m], []
    i, j = n, m
    while i > 0 and j > 0:
        b = back[i - 1][j]
        if b == 0:
            if a[i - 1] == c[j - 1]:
                sa, sc = asr[i - 1][1], cap[j - 1][1]
                if sa is not None and sc is not None:
                    deltas.append(abs(sc - sa))
            i -= 1; j -= 1
        elif b == 1: i -= 1
        else: j -= 1
    wer = edits / max(len(a), 1)
    r = []
    if wer > MAX_WER:
        r.append(f"word_match: caption WER {wer:.3f} > {MAX_WER} vs ASR "
                 f"({edits} edits/{len(a)} narration words) SEND_BACK "
                 "caption_word_mismatch")
    # sync points = cue starts / timed words; need a spread, not 1 point
    if len(deltas) < max(2, min(20, int(0.1 * min(len(a), len(c))))):
        r.append(f"word_match: caption sync unproven ({len(deltas)} timed "
                 "aligned words; timed ASR + timed captions required) "
                 "SEND_BACK caption_sync_mismatch")
    else:
        med = statistics.median(deltas)
        p95 = sorted(deltas)[min(len(deltas) - 1,
                                  int(0.95 * len(deltas)))]
        if med > MAX_SYNC_MEDIAN_S or p95 > MAX_SYNC_P95_S:
            r.append(f"word_match: caption sync median {med:.2f}s "
                     f"p95 {p95:.2f}s exceeds {MAX_SYNC_MEDIAN_S}/"
                     f"{MAX_SYNC_P95_S}s SEND_BACK caption_sync_mismatch")
    return r

def thumbnail_reasons(p):
    title = p.get("title") or ""
    thumb = p.get("thumbnail_text") or p.get("thumbnail_headline") \
        or p.get("thumb_lines") or p.get("headline") or p.get("hook") \
        or p.get("hook_pixels") or ""
    if isinstance(thumb, (list, tuple)): thumb = " ".join(map(str, thumb))
    if not str(title).strip() or not str(thumb).strip():
        return ["word_match: title/thumbnail headline text missing "
                "(actual words required, score is not evidence) "
                "SEND_BACK thumbnail_title_word_repeat"]
    allowed = list(p.get("allowed_names") or []) + [
        p.get(k) for k in ("company_name", "company", "channel_name",
                           "channel", "bottom") if p.get(k)]
    overlap = sorted(content_words(title, allowed)
                     & content_words(thumb, allowed))
    if overlap:
        return [f"word_match: thumbnail headline repeats title word(s) "
                f"{overlap} (thumbnail shows promise, never repeats "
                "title; only stopwords/numbers/channel/company exempt) "
                "SEND_BACK thumbnail_title_word_repeat"]
    return []

def reasons(job, require=True):
    p = _flat(job)
    has = any(p.get(k) for k in ("asr_words", "caption_words",
              "caption_cues", "asr_transcript", "caption_text",
              "thumbnail_text", "thumbnail_headline", "thumb_lines",
              "headline", "hook"))
    if not require and not has: return []
    return caption_reasons(p) + thumbnail_reasons(p)

def check_job(job, require=True):
    r = reasons(job, require=require)
    return {"verdict": "PASS" if not r else "SEND_BACK", "pass": not r,
            "reasons": r}

check_package = check_job

def good_evidence():
    """Proof fixture only: timed matching captions + non-repeat headline."""
    words = "the mill closed and nobody came back".split()
    return {"title": "55 Years of Big Wheel Destroyed (Workers Lost the Bid)",
            "thumbnail_headline": ["Mill Towns", "Went Dark",
                                   "(Signs Came Down)"],
            "company_name": "Big Wheel",
            "bottom": "Big Wheel CLOSED FOR BUSINESS",
            "word_match": {
              "asr_words": [{"word": w, "start_s": i * 0.4}
                            for i, w in enumerate(words)],
              "caption_cues": [{"text": "the mill closed", "start_s": 0.0},
                               {"text": "and nobody came back",
                                "start_s": 1.2}]}}

def wiring(pipeline=""):
    return {"word_match_gate": "pipeline-core/word_match_gate.py",
            "word_match_seat": "Gene Dodaro",
            "caption_asr_wer_max": MAX_WER,
            "word_match_100_gate_video_and_captions": True,
            "caption_sync_median_max_s": MAX_SYNC_MEDIAN_S,
            "caption_sync_p95_max_s": MAX_SYNC_P95_S,
            "caption_declared_boolean_not_evidence": True,
            "caption_shorts_not_exempt": True,
            "thumbnail_title_content_word_repeat_send_back": True,
            "thumbnail_exempt_only": ["stopwords", "pure_numbers",
              "channel_show_names", "cfb_bottom_company_block"],
            "word_match_fail_closed": True}

def check_wiring(w, pipeline=""):
    w = w or {}
    return [f"word_match_gate.{k} missing/wrong"
            for k, v in wiring(pipeline).items() if w.get(k) != v]

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); sys.exit(0 if len(sys.argv) == 2 else 2)
    r = check_job(json.load(open(sys.argv[1])))
    print(json.dumps(r, indent=1)); sys.exit(0 if r["pass"] else 1)
