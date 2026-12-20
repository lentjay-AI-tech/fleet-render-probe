#!/usr/bin/env python3
"""CFB Ep44-46 infomercial splice + whole loudnorm + QC + judge14 packet.
Fail-closed: sha mismatch, missing master/infomercial, LUFS/TP/duration fail => exit 1.
Insert at chapter boundary (sentence-end per plan), paid promotion.
Video re-encoded once (trim/concat, veryfast crf18) for frame-accurate insert;
audio loudnorm 2-pass to -14 LUFS, TP<=-1 (target TP -1.5). Burned captions
(size60 episode + infomercial burned) preserved, never double-burned.
"""
import argparse, hashlib, json, pathlib, re, subprocess, sys

EPS = {
 "44": dict(slug="ep44-big-wheel", insert=1292.0, insert_label="21:32 Changing Hands",
   src_repo="lentjay-pipelines/video-pipeline", run_id=50498268682, artifact_id=17317487587,
   artifact="packet-result-cfb-ep44-render-20261219-fix2b", master_dur=2418.52, master_tp=-0.42),
 "45": dict(slug="ep45-murphys", insert=1187.0, insert_label="19:47 Murphy's Mart",
   src_repo="lentjay-AI-tech/video-pipeline", run_id=50492139719, artifact_id=17314950323,
   artifact="packet-result-cfb-ep45-render-20261219-fix1", master_dur=2338.52, master_tp=0.12),
 "46": dict(slug="ep46-thrift-drug", insert=1191.0, insert_label="19:51 The Buying Spree",
   src_repo="lentjay-AI-tech/video-pipeline", run_id=50492688541, artifact_id=17316218754,
   artifact="packet-result-cfb-ep46-render-20261219-fix1", master_dur=2413.12, master_tp=-0.53),
}
def run(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw)
def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def probe(p):
    out = run(["ffprobe","-v","error","-show_entries",
      "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
      "-of","json",str(p)]).stdout
    d = json.loads(out); v = next(s for s in d["streams"] if s["codec_type"]=="video")
    a = next(s for s in d["streams"] if s["codec_type"]=="audio")
    num, den = v["r_frame_rate"].split("/"); fps = float(num)/float(den or 1)
    return dict(duration=float(d["format"]["duration"]), size=int(d["format"]["size"]),
                width=v["width"], height=v["height"], fps=round(fps,3),
                vcodec=v["codec_name"], acodec=a["codec_name"],
                sample_rate=int(a["sample_rate"]), channels=a["channels"])
def loudnorm_measure(p):
    r = subprocess.run(["ffmpeg","-hide_banner","-i",str(p),"-vn",
      "-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],
      text=True, capture_output=True)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m: raise SystemExit("FAIL loudnorm measure: no json\n"+r.stderr[-2000:])
    return json.loads(m[-1])
def srt_parse(text):
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        if len(lines) < 2: continue
        m = re.match(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)", lines[1] if lines[0].strip().isdigit() else lines[0])
        if not m: continue
        g = list(map(int, m.groups()))
        start = g[0]*3600+g[1]*60+g[2]+g[3]/1000; end = g[4]*3600+g[5]*60+g[6]+g[7]/1000
        body = lines[2:] if lines[0].strip().isdigit() else lines[1:]
        cues.append([start, end, "\n".join(body)])
    return cues
def srt_fmt(t):
    ms = int(round(t*1000)); h, ms = divmod(ms, 3600000); mi, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{mi:02d}:{s:02d},{ms:03d}"
def chapter_secs(c):
    t = c.split()[0].split(":"); return int(t[0])*60+int(t[1]) if len(t)==2 else int(t[0])*3600+int(t[1])*60+int(t[2])
def fmt_chapter(sec, label):
    sec = int(round(sec)); return f"{sec//60}:{sec%60:02d} {label}" if sec < 3600 else f"{sec//3600}:{(sec%3600)//60:02d}:{sec%60:02d} {label}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True, choices=list(EPS))
    ap.add_argument("--master-dir", required=True)
    ap.add_argument("--infomercial", required=True)
    ap.add_argument("--infomercial-sha256", required=True)
    ap.add_argument("--packet-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(); ep = EPS[a.episode]; out = pathlib.Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    pkt = pathlib.Path(a.packet_dir)
    info = pathlib.Path(a.infomercial)
    if not info.is_file(): raise SystemExit(f"FAIL infomercial missing: {info} (caption-fixed not staged)")
    got = sha256(info)
    if got.lower() != a.infomercial_sha256.strip().lower():
        raise SystemExit(f"FAIL infomercial sha256 mismatch got={got} want={a.infomercial_sha256}")
    mp4s = sorted(pathlib.Path(a.master_dir).rglob("*.mp4"), key=lambda p: p.stat().st_size, reverse=True)
    mp4s = [p for p in mp4s if p.stat().st_size > 100_000_000]
    if not mp4s: raise SystemExit(f"FAIL no master mp4 >100MB under {a.master_dir}: {list(pathlib.Path(a.master_dir).rglob('*'))[:50]}")
    master = mp4s[0]; mp, ip = probe(master), probe(info)
    print("master", master, mp); print("infomercial", info, ip)
    if abs(mp["duration"] - ep["master_dur"]) > 5:
        raise SystemExit(f"FAIL master duration {mp['duration']} != expected {ep['master_dur']}±5 (wrong artifact?)")
    ins, idur = ep["insert"], ip["duration"]
    if not (60 < idur < 120): raise SystemExit(f"FAIL infomercial duration {idur} not ~81.5s")
    fps = mp["fps"] if mp["fps"] > 0 else 30
    # Splice: 3 segment encodes + concat demuxer (filtergraph trim/concat
    # truncated at 1282.537s in runs 50660780299/50662028868 root cause).
    spliced = out / "spliced-pre-loudnorm.mp4"
    vf = f"scale=1920:1080:flags=lanczos,fps={fps},format=yuv420p"
    vf_info = f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps={fps},format=yuv420p"
    segs = []
    specs = [
      ("seg0.mp4", ["-i", str(master), "-t", str(ins), "-vf", vf]),
      ("seg1.mp4", ["-i", str(info), "-vf", vf_info]),
      ("seg2.mp4", ["-ss", str(ins), "-i", str(master), "-vf", vf]),
    ]
    for name, args in specs:
        seg = out / name; segs.append(seg)
        run(["ffmpeg","-hide_banner","-y",*args,"-af","aresample=48000,aformat=channel_layouts=stereo",
             "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","192k","-ar","48000",
             "-video_track_timescale","30000",str(seg)])
        print(name, probe(seg))
    concat_list = out / "concat.txt"
    concat_list.write_text("".join(f"file '{p.resolve()}'\n" for p in segs))
    run(["ffmpeg","-hide_banner","-y","-f","concat","-safe","0","-i",str(concat_list),
         "-c","copy","-movflags","+faststart",str(spliced)])
    print("spliced", probe(spliced))
    for p in segs: p.unlink()
    concat_list.unlink()
    # Whole-episode 2-pass loudnorm, video stream-copy.
    meas = loudnorm_measure(spliced); print("loudnorm pass1", meas)
    linear = "true" if float(meas["target_offset"]) != 0 else "true"
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
          f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}"
          f":offset={meas['target_offset']}:linear={linear}")
    final = out / f"final-ep{a.episode}-with-infomercial.mp4"
    run(["ffmpeg","-hide_banner","-y","-i",str(spliced),"-c:v","copy","-af",af,
         "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",str(final)])
    spliced.unlink()
    fp = probe(final); fm = loudnorm_measure(final)
    lufs, tp = float(fm["input_i"]), float(fm["input_tp"])
    expected = mp["duration"] + idur
    # Silence scan (report only; long silence at insert = fail)
    sil = subprocess.run(["ffmpeg","-hide_banner","-i",str(final),"-vn",
      "-af","silencedetect=noise=-45dB:d=3","-f","null","-"], text=True, capture_output=True).stderr
    silences = re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", sil, re.S)
    bad_silence = [s for s in silences if float(s[2]) > 5]
    # Frames around insert + random for captions60 / no-double-burn visual QC
    frames = []
    for label, t in [("insert-minus5", ins-5), ("insert-plus5", ins+5), ("insert-end-plus5", ins+idur+5),
                     ("mid1", fp["duration"]*0.25), ("mid2", fp["duration"]*0.75)]:
        f = out / f"frame-{label}.jpg"
        try:
            run(["ffmpeg","-hide_banner","-y","-ss",str(t),"-i",str(final),"-an","-vf","scale=960:-2","-frames:v","1","-update","1","-q:v","3",str(f)])
            if f.is_file() and f.stat().st_size>0: frames.append(f.name)
        except Exception as e:
            print(f"WARN frame {label}@{t} failed (non-fatal, Ep44 run50517648028 root fix): {e}")
    # SRT: shift cues at/after insert, insert infomercial cues at offset
    ep_srt = pkt / f"ep{a.episode}-captions.srt"; info_srt = pkt / "infomercial-captions.srt"
    cues = []
    for s, e, body in srt_parse(ep_srt.read_text()):
        if s >= ins: s, e = s+idur, e+idur
        cues.append([s, e, body])
    for s, e, body in srt_parse(info_srt.read_text()):
        cues.append([s+ins, e+ins, body])
    cues.sort(key=lambda c: c[0])
    srt_out = out / f"ep{a.episode}-captions-with-infomercial.srt"
    srt_out.write_text("\n\n".join(f"{i+1}\n{srt_fmt(s)} --> {srt_fmt(e)}\n{b}" for i, (s, e, b) in enumerate(cues)) + "\n")
    # ASS (size60) shifted copy for record/re-burn: cues at/after insert +idur
    ass_src = pkt / f"ep{a.episode}-captions-v3-size60.ass"
    if ass_src.is_file():
        def _ass_shift(m):
            def ts(x):
                h,mi,sec = x.split(":"); return int(h)*3600+int(mi)*60+float(sec)
            def fmt(x):
                return f"{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}"
            a1,b1 = ts(m.group(1)), ts(m.group(2))
            if a1 >= ins: a1,b1 = a1+idur, b1+idur
            return f"Dialogue: {m.group(0).split(': ',1)[1].split(',',1)[0]},{fmt(a1)},{fmt(b1)},"
        ass_txt = re.sub(r"Dialogue: \d+,(\d+:\d{2}:\d{2}\.\d{2}),(\d+:\d{2}:\d{2}\.\d{2}),", _ass_shift, ass_src.read_text(errors="replace"))
        (out / f"ep{a.episode}-captions-v3-size60-with-infomercial.ass").write_text(ass_txt)
    # Upload package: chapters shift + Paid promotion, infomercial status, description chapter block rebuild
    pkg_file = next(pkt.glob(f"{ep['slug']}-upload-package.json"))
    pkg = json.loads(pkg_file.read_text())
    chapters = []
    for c in pkg["chapters"]:
        sec = chapter_secs(c); label = c.split(" ", 1)[1]
        chapters.append(fmt_chapter(sec+idur if sec >= ins else sec, label))
    chapters.append(fmt_chapter(ins, "Paid promotion"))
    chapters.sort(key=chapter_secs); pkg["chapters"] = chapters
    pkg["paid_promotion"] = True
    pkg["video_file"] = final.name; pkg["captions_file"] = srt_out.name
    pkg["infomercial"] = dict(required=True, status="INSERTED", insert_seconds=ins,
        insert_label=ep["insert_label"], duration_seconds=round(idur, 2), sha256=got,
        file=info.name, paid_promotion=True)
    desc_lines = [l for l in pkg.get("description", "").splitlines()
                  if not re.match(r"^\d+:\d{2}(:\d{2})?\s", l.strip())]
    pkg["description"] = "\n".join(desc_lines).strip() + "\n\nChapters:\n" + "\n".join(chapters) + \
        "\n\nIncludes paid promotion."
    (out / f"{ep['slug']}-upload-package-with-infomercial.json").write_text(json.dumps(pkg, indent=2))
    qc = dict(episode=a.episode, slug=ep["slug"], source_repo=ep["src_repo"], source_run_id=ep["run_id"],
      source_artifact_id=ep["artifact_id"], source_artifact=ep["artifact"], master_file=master.name,
      master_duration=mp["duration"], master_tp_before=ep["master_tp"], infomercial_sha256=got,
      infomercial_duration=round(idur, 2), insert_seconds=ins, insert_label=ep["insert_label"],
      final_file=final.name, final_duration=fp["duration"], expected_duration=round(expected, 2),
      width=fp["width"], height=fp["height"], fps=fp["fps"], lufs=lufs, true_peak_dbtp=tp,
      loudnorm_pass1=meas, silences_over_5s=bad_silence, frames=frames,
      captions="burned size60 episode ASS + infomercial burned; no double-burn; frames for visual verify",
      srt_cues=len(cues), chapters=chapters)
    qc["checks"] = dict(
      duration_ok=abs(fp["duration"]-expected) <= 0.5, res_1080p=(fp["width"], fp["height"])==(1920,1080),
      lufs_ok=-15 <= lufs <= -13, tp_ok=tp <= -1.0, no_long_silence=not bad_silence)
    qc["qc_pass"] = all(qc["checks"].values())
    (out / "qc.json").write_text(json.dumps(qc, indent=2))
    manifest = dict(qc, final_sha256=sha256(final), final_bytes=final.stat().st_size,
                    srt_file=srt_out.name, thumbnail_file=f"{ep['slug']}-thumbnail-final.jpg")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    # Judge14 packet: evidence only, scores PENDING independent judge (maker never self-scores)
    parts = ["thumbnail","metadata/title","script","captions","audio","hook","visuals","editing",
             "retention","description/tags","end screen","monetization/CTA","headline/playlist/AI/paid-promotion","overall"]
    judge = dict(episode=a.episode, slug=ep["slug"], gate=">90 every part; 90=SEND_BACK; independent judge, not maker",
      evidence=dict(final=final.name, final_sha256=manifest["final_sha256"], qc="qc.json", qc_pass=qc["qc_pass"],
        lufs=lufs, true_peak_dbtp=tp, duration=fp["duration"], insert_seconds=ins,
        infomercial_sha256=got, thumbnail=manifest["thumbnail_file"], frames=frames,
        srt=srt_out.name, ass=f"ep{a.episode}-captions-v3-size60.ass",
        upload_package=f"{ep['slug']}-upload-package-with-infomercial.json", chapters=chapters),
      parts={p: dict(score=None, status="PENDING_INDEPENDENT_JUDGE") for p in parts})
    (out / "judge14-packet.json").write_text(json.dumps(judge, indent=2))
    (out / "JUDGE14-PACKET.md").write_text(
      f"# Judge14 packet Ep{a.episode} {ep['slug']}\nGate: >90 every part, 90=SEND_BACK, independent judge.\n"
      f"Final {final.name} sha256 {manifest['final_sha256']} dur {fp['duration']}s LUFS {lufs} TP {tp} qc_pass {qc['qc_pass']}\n"
      f"Insert {ins}s ({ep['insert_label']}) infomercial sha256 {got} paid_promotion=true\n"
      "Parts (score each, show thumbnail+metadata+overall): " + ", ".join(parts) + "\n"
      f"Evidence: qc.json manifest.json {srt_out.name} ep{a.episode}-captions-v3-size60.ass "
      f"{manifest['thumbnail_file']} frames {frames} chapters {chapters}\n")
    print(json.dumps({k: qc[k] for k in ("episode","final_duration","lufs","true_peak_dbtp","qc_pass","checks")}))
    if not qc["qc_pass"]: raise SystemExit(f"FAIL qc {qc['checks']}")
if __name__ == "__main__": main()
