# Plagues v5 revoice — HOLD 2026-12-22 (quota), auto-retry scheduled
Owner 16:08 ET: v4 voice (Gacrux-mapped google-translate-tts) horrible, fix.
Built: branch wis-v5-20261222 wis-v5/render_v5.py + metadata.md + thumbnail.jpg(94);
workflow .github/workflows/wis-v5-revoice.yml (main + branch).
Design: audition Algenib/Charon/Sadaltager (same passage, ASR WER + pace, Algenib
kept unless clearly worse), per-sentence Gemini TTS raw narration only (no
instructions to read), trim + breathing gaps 0.42/0.50/0.60s, pace corr clamp,
ASR word-timed captions 1-line bottom (60 shrink-to-fit) never ahead, v4 visuals
retimed per scene (46/52 footage BibleProject+Minno credited, diagram credit added),
0.22s xfades, two-pass loudnorm -14 LUFS TP-1.5, chapters/metadata/playlist
PLKwTDXIjd71M/AI YES/own chapters auto OFF/private+12h in metadata.md.
Runs: 51193716515 deps fail (av wheel py3.14) -> pin py3.12;
51194076274 + 51194314145 TTS exhausted: 9/9 banked keys x 5 models
(3.8-flash-lite,3.8-flash,3.1-flash,2.5-flash,2.5-pro) = 429 x6, 403 x1, 402 x2 slots.
video-pipeline 5 other Gemini keys unusable: private-repo Actions billing-blocked
(run 51194791705 job not started). No other Google voice route generic-side.
Auto-retry: cron 2026-12-23 08:15 UTC (03:15 ET, after quota reset) same workflow;
on green it commits packet frames + creates release wis-plagues-v5-revoice (final,
proxy, captions, chapters, ledger, auditions) + artifact wis-plagues-v5.
Then owed: fresh full-watch judge >90 every part bound to sha256 (=90 SEND_BACK),
Studio PRIVATE upload dedupe exact title, channel UCXWcviVByQ54QQ8ZOn9ux_Q,
publishAt+12h, thumb94, playlist, AI YES, end screen. No WiS API token (secret absent).
Old Xx7Mri26gmU NOT deleted, nothing public. URGENT: old publishes 20:45 ET tonight
with horrible voice unless parent/owner holds it in Studio before then.
Browser alternative now: AI Studio/Flow signed-in account generate Algenib narration.
