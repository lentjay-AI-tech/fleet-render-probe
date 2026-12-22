#!/usr/bin/env python3
"""Packet-preservation gate tests for runner_finish.py (2026-12-22 root-cause fix).
Runs runner as subprocess: --skip-qc --render-only (no upload, no network).
Regression: packet must be read/preserved BEFORE any overwrite; SEND_BACK leaves
studio-packet.json byte-for-byte intact."""
import json, os, subprocess, sys, tempfile, unittest
RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runner_finish.py')
CH = "0:00 Why the system breaks down\n5:00 The hidden cost nobody counts\n11:30 What actually fixes it for good"
FIRST = "Rabbit Hole Radio goes deep on broken systems every day — subscribe for a new deep-dive episode."
DESC = FIRST + "\n\nChapters:\n" + CH + "\n\nTry Amazon Prime free: https://amzn.to/3Wm09UF\nAs an Amazon Associate I earn from qualifying purchases. #ad"

def run_case(packet=None, manifest_desc="generic manifest description", manifest_tags=None):
    d = tempfile.mkdtemp()
    manifest = {'video_id': 'OLDVID12345', 'queue_n': 1, 'title': 'Why the system breaks down',
        'infomercial': {'choice': 'x', 'fit_score': 95, 'file': 'info.mp4'},
        'thumbnail': {'score': 95, 'file': 'thumb.jpg'}, 'source_audio': 'a.mp3', 'cue_sheet': 'cues.json',
        'metadata': {'title': 'Why the system breaks down', 'description': manifest_desc,
                     'tags': manifest_tags or [], 'playlist_id': 'PLtest'}}
    json.dump(manifest, open(os.path.join(d, 'manifest.json'), 'w'))
    json.dump({'qc_pass': True, 'qc_score': 92}, open(os.path.join(d, 'result.json'), 'w'))
    open(os.path.join(d, 'captions.srt'), 'w').write('1\n00:00:00,000 --> 00:00:01,000\nhi\n')
    open(os.path.join(d, 'final.mp4'), 'wb').write(b'x')
    before = None
    if packet is not None:
        before = json.dumps(packet, indent=1)
        open(os.path.join(d, 'studio-packet.json'), 'w').write(before)
    r = subprocess.run([sys.executable, RUNNER, '--manifest', 'manifest.json', '--final', 'final.mp4',
                        '--skip-qc', '--render-only'], cwd=d, capture_output=True, text=True)
    pkt_path = os.path.join(d, 'studio-packet.json')
    after = open(pkt_path).read() if os.path.exists(pkt_path) else None
    result = json.load(open(os.path.join(d, 'result.json')))
    return r, before, after, result

def good_packet(**kw):
    p = {'old_video_id': 'OLDVID12345', 'title': 'Why the system breaks down', 'description': DESC,
         'chapters': CH, 'tags': ['rabbit hole radio', 'broken systems'], 'playlist_id': 'PLtest',
         'final_release_tag': 'rhr-final-OLDVID12345'}
    p.update(kw); return p

class PacketGate(unittest.TestCase):
    def test_good_packet_preserved_chapters_desc_tags(self):
        r, before, after, res = run_case(good_packet())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pkt = json.loads(after)
        self.assertEqual(pkt['chapters'], CH)
        self.assertIn(CH, pkt['description'])
        self.assertTrue(pkt['description'].splitlines()[0].startswith('Rabbit Hole Radio'))
        self.assertIn('subscribe', pkt['description'].splitlines()[0].lower())
        self.assertIn('https://amzn.to/3Wm09UF', pkt['description'])
        self.assertEqual(pkt['final_release_tag'], 'rhr-final-OLDVID12345')  # extra fields preserved
        self.assertGreaterEqual(len(pkt['tags']), 5)
        self.assertGreaterEqual(sum(' ' in t for t in pkt['tags']), 3)
        self.assertEqual(res['packet_gate']['verdict'], 'PASS')

    def test_chapters_missing_from_desc_injected(self):
        desc = FIRST + "\n\nTry Amazon Prime free: https://amzn.to/3Wm09UF\n#ad Amazon Associate"
        r, before, after, res = run_case(good_packet(description=desc))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(CH, json.loads(after)['description'])

    def assert_send_back_intact(self, packet, **kw):
        r, before, after, res = run_case(packet, **kw)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(res['packet_gate']['verdict'], 'SEND_BACK')
        self.assertTrue(res['packet_gate']['reasons'])
        self.assertEqual(after, before)  # original packet never overwritten

    def test_too_few_chapters_send_back(self):
        self.assert_send_back_intact(good_packet(chapters="0:00 Why the system breaks down",
            description=FIRST + "\n\n0:00 Why the system breaks down\n\nhttps://amzn.to/3Wm09UF #ad Amazon Associate"))

    def test_no_subscribe_first_line_send_back(self):
        self.assert_send_back_intact(good_packet(
            description="This is a podcast episode about systems.\n\nChapters:\n" + CH + "\n\nhttps://amzn.to/3Wm09UF #ad Amazon Associate"))

    def test_no_verified_link_send_back(self):
        self.assert_send_back_intact(good_packet(
            description=FIRST + "\n\nChapters:\n" + CH + "\n\nBuy stuff: https://example-shop.invalid/deal"))

    def test_generic_chapter_titles_send_back(self):
        ch = "0:00 Intro\n5:00 Part 1\n11:30 Conclusion"
        self.assert_send_back_intact(good_packet(chapters=ch,
            description=FIRST + "\n\nChapters:\n" + ch + "\n\nhttps://amzn.to/3Wm09UF #ad Amazon Associate"))

    def test_no_packet_generic_manifest_send_back_no_packet_written(self):
        r, before, after, res = run_case(None)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIsNone(after)
        self.assertEqual(res['packet_gate']['verdict'], 'SEND_BACK')

    def test_long_desc_not_truncated_send_back(self):
        self.assert_send_back_intact(good_packet(description=DESC + "\n" + "credit line\n" * 600))

    def test_duplicate_000_introduction_repaired(self):
        ch = "0:00 Introduction\n" + CH
        desc = FIRST + "\n\nChapters:\n" + ch + "\n\nhttps://amzn.to/3Wm09UF #ad Amazon Associate"
        r, before, after, res = run_case(good_packet(chapters=ch, description=desc))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pkt = json.loads(after)
        self.assertNotIn('Introduction', pkt['chapters'])
        self.assertNotIn('0:00 Introduction', pkt['description'])
        self.assertIn(CH, pkt['description'])

if __name__ == '__main__':
    unittest.main(verbosity=2)
