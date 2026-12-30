#!/usr/bin/env python3
import hashlib, json, os, subprocess, sys, tempfile, unittest
GATE = os.path.join(os.path.dirname(__file__), "prevention_gate.py")
class T(unittest.TestCase):
    def run_gate(self, ep=53, verdict="ok", pkg=None, manifest=None):
        d = tempfile.mkdtemp(); os.chdir(d)
        os.makedirs(f"scripts/cfb_ep{ep}"); os.makedirs("work/a")
        final = f"work/a/final-ep{ep}-4k.mp4"; open(final, "wb").write(b"final")
        sha = hashlib.sha256(b"final").hexdigest()
        slots = {51:"2026-12-31T01:00:00Z",52:"2027-01-01T01:00:00Z",
                 53:"2027-01-02T01:00:00Z",54:"2027-01-03T01:00:00Z"}
        json.dump(pkg or {"privacy":"private","publishAt":slots[ep]},
                  open(f"work/a/ep{ep}-upload-package-with-infomercial.json","w"))
        v = {"episode":ep,"render_run_id":"123","verdict":"PASS","overall":93,
             "parts":{k:92 for k in
                      ["visuals","audio","captions","thumbnail","metadata","end_screen"]},
             "judges":["a","b","c"],"final_sha256":sha}
        if verdict == "part90": v["parts"]["visuals"] = 90
        if verdict == "wrongrun": v["render_run_id"] = "999"
        if verdict == "badsha": v["final_sha256"] = "0"*64
        if verdict != "missing":
            json.dump(v, open(f"scripts/cfb_ep{ep}/judge-verdict-123.json","w"))
        if ep == 51:
            m = manifest or {"slots":2,"distinct":2,"max_repeat":1,
                "no_repeat_gate":"PASS","pieces":[
                {"shot":1,"asset":"File:Ohio store.jpg","license":"CC0",
                 "artist":"x","source_url":"u","fit":True},
                {"shot":2,"asset":"File:Mall.jpg","license":"CC BY",
                 "artist":"y","source_url":"u","fit":True}]}
            json.dump(m, open("work/a/piece-manifest.json","w"))
            open("work/a/credits.txt","w").write("a\nb\n")
        r = subprocess.run([sys.executable, GATE, "--episode", str(ep),
                            "--render-run-id", "123"],
                           capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    def test_pass53(self): self.assertEqual(self.run_gate()[0], 0)
    def test_pass51(self): self.assertEqual(self.run_gate(ep=51)[0], 0)
    def test_missing_verdict(self): self.assertNotEqual(self.run_gate(verdict="missing")[0], 0)
    def test_part90_sendback(self): self.assertNotEqual(self.run_gate(verdict="part90")[0], 0)
    def test_wrong_run(self): self.assertNotEqual(self.run_gate(verdict="wrongrun")[0], 0)
    def test_bad_sha(self): self.assertNotEqual(self.run_gate(verdict="badsha")[0], 0)
    def test_pass52(self): self.assertEqual(self.run_gate(ep=52)[0], 0)
    def test_pass54(self): self.assertEqual(self.run_gate(ep=54)[0], 0)
    def test_ep52_old_slot_blocked(self):
        rc, _ = self.run_gate(ep=52, pkg={"privacy":"private","publishAt":"2026-12-31T01:00:00Z"})
        self.assertNotEqual(rc, 0)
    def test_wrong_slot(self):
        rc, _ = self.run_gate(pkg={"privacy":"private","publishAt":"2027-01-01T01:00:00Z"})
        self.assertNotEqual(rc, 0)
    def test_public_blocked(self):
        rc, _ = self.run_gate(pkg={"privacy":"public","publishAt":"2027-01-02T01:00:00Z"})
        self.assertNotEqual(rc, 0)
    def test_ep51_repeat(self):
        m = {"slots":2,"distinct":1,"max_repeat":2,"no_repeat_gate":"PASS","pieces":[
            {"shot":1,"asset":"A","license":"CC0","artist":"x","source_url":"u","fit":True},
            {"shot":2,"asset":"A","license":"CC0","artist":"x","source_url":"u","fit":True}]}
        self.assertNotEqual(self.run_gate(ep=51, manifest=m)[0], 0)
    def test_ep51_nofit_nocredit(self):
        m = {"slots":1,"distinct":1,"max_repeat":1,"no_repeat_gate":"PASS","pieces":[
            {"shot":1,"asset":"A","license":"","artist":"","source_url":"","fit":False}]}
        self.assertNotEqual(self.run_gate(ep=51, manifest=m)[0], 0)
if __name__ == "__main__": unittest.main()
