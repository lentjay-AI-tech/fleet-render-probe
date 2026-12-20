#!/usr/bin/env python3
"""Prevention: ffprobe takes exactly ONE input file. Two positional media
args = exit 1 'already specified' (run 50683004518 Fetch step 18s fail,
downstream Caption step skipped 0s, Post setup-python skipped).
Scan workflows+scripts; any ffprobe segment with >=2 media args fails."""
import pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
MEDIA = re.compile(r"\.(mp4|mkv|mov|webm|wav|mp3|m4a)[\"']?$")
def scan(root):
    hits, scanned = [], 0
    for p in sorted(root.rglob("*")):
        if p.suffix not in (".yml", ".yaml", ".sh", ".py") or p.name == pathlib.Path(__file__).name:
            continue
        if ".git" in p.parts: continue
        scanned += 1
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            for seg in re.split(r";|&&|\|\|", line):
                if "ffprobe" not in seg: continue
                toks = re.findall(r'"[^"]+"|\'[^\']+\'|\S+', seg.split("ffprobe", 1)[1])
                media = [t for t in toks if MEDIA.search(t.strip("\"',)"))]
                if len(media) >= 2:
                    hits.append(f"{p.relative_to(root)}:{i}: {line.strip()}")
    return scanned, hits
if __name__ == "__main__":
    bad = "ffprobe -v error -of csv work/master.mp4 work/infomercial.mp4"
    assert len([t for t in bad.split() if MEDIA.search(t)]) == 2
    scanned, hits = scan(ROOT)
    print(f"ffprobe-single-input scanned={scanned} multi_input_hits={len(hits)}")
    for h in hits: print("SEND_BACK", h)
    sys.exit(1 if hits else 0)
