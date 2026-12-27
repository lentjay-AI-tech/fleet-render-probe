#!/usr/bin/env python3
"""PACKET_PREFLIGHT_V1 (2026-12-27): dispatch bundle must grep-verify the
caption-gate fix before firing, fail-closed SEND_BACK otherwise.
Checks inside the bundle zip: script-aligned captions + pre-render assert
in build/master, progressive reconstruction in qc, run_packet preflight,
and pipeline-core/upscale_4k.py (missing module killed Ep52 s2 / Ep53 s3
v5 after build+QC PASS, runs 52086003505 / 52086350327).
Usage: caption_packet_preflight.py <bundle.zip> ; exit 0 PASS / 3 SEND_BACK."""
import sys, zipfile

REQUIRED = [
    ('build_ep52.py', ['SCRIPT_ALIGNED_CAPTIONS_V1', 'CAPTION_SEQ_ASSERT_V1',
                       'script_aligned_captions', 'assert_caption_sequence_file']),
    ('master_shorts_qc.py', ['def script_aligned_captions',
                             'def assert_caption_sequence_file',
                             'CAPTION_SEQ_ASSERT_V1']),
    ('qc_ep52.py', ["startswith(chunks[-1] + ' ')", 'caption_sequence_match']),
    ('run_packet.py', ['PACKET_PREFLIGHT_V1']),
    ('pipeline-core/upscale_4k.py', ['def convert_video_to_4k']),
    ('pipeline-core/resolution_4k_gate.py', ['import upscale_4k']),
    ('voiceforge/voiceforge.py', []),
]

def check_bundle(path):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    fails = []
    for suffix, markers in REQUIRED:
        hits = [n for n in names if n.endswith(suffix)]
        if not hits:
            fails.append(f'missing {suffix}')
            continue
        body = z.read(hits[0]).decode('utf-8', 'replace')
        for m in markers:
            if m not in body:
                fails.append(f'{hits[0]} missing marker {m!r}')
    return fails

if __name__ == '__main__':
    fails = check_bundle(sys.argv[1])
    if fails:
        print('PACKET_PREFLIGHT_V1 SEND_BACK:', '; '.join(fails))
        sys.exit(3)
    print(f'PACKET_PREFLIGHT_V1 PASS {sys.argv[1]} ({len(REQUIRED)}/{len(REQUIRED)} entries)')
