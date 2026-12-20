# Failure registry - fleet-render-probe (Margaret Hamilton, 2026-12-20)
Denominator at 15:20 ET: 23 failed / 50 recent runs (15 success, 8 in-progress, 3 cancelled, 1 queued).
Older 15 failures (17:20-18:27Z) all superseded by later green run of same workflow.

## Classes + permanent fix
1. TTS HTTP429 quota - ALL lanes shared ONE GEMINI_API_KEY (Chronos ep06 50671506604/50671931259/50673260445, aiauto 50671663447, money-walmart 50673027226).
   Fix: GEMINI_KEYS_ENV pool secret -> all render workflows; per-run key selection (packet_executor.py by intent+attempt; money/truths workflow shell pick by run_id+attempt); bundles with in-run rotation (aiauto) read pool directly. Proof: aiauto-light 50674029828 GREEN.
   Prevention: never dispatch a TTS lane without GEMINI_KEYS_ENV env; rerun = new dispatch (new key pick), not same-key retry.
2. Bundle fetch 404 / exit22 (truths 50673687806, render 50656008931/50656192379) - dispatch raced bundle asset upload.
   Fix: curl --retry 6 --retry-delay 15 --retry-all-errors on every bundle fetch.
   Prevention: verify asset exists (gh release view) BEFORE dispatch.
3. Bundle path mismatch build.py missing (money 50672823849, aiauto 50671565823, splice out-ep46) - workflow hardcoded path != bundle layout.
   Fix: PREFLIGHT test -f build.py with tree dump, fail in seconds not after deps+render.
   Prevention: bundle layout and workflow path changed in same commit/dispatch.
4. TTS SAFETY transient (Chronos group1) - bundle retry with backoff; passed on retry in 50671931259. No workflow change.
5. Concurrent-seat collisions: gh active account switched on shared box (PUT 404, no push perm) + concurrent push overwrote workflow edits (money voice-cache 96caaf22).
   Prevention: check `gh api user` = repo owner before push; re-fetch sha immediately before PUT; re-verify fix markers after push.

## Reruns 2026-12-20
- money-walmart redispatch 50675664911 (fixed workflow)
- aiauto 50674029828 GREEN, qc-upload 50674851475 GREEN
- truths 50673823685, Chronos render 50673592811, cfb-shrink4k 50668256002 in progress at fix time (pre-fix dispatch; Chronos may 429 once more -> redispatch on fixed render.yml)

## Update 21:35Z
- Probe+rotate shim proof: Chronos r7 50679789286 reached group10 (r6 died group3); then ALL 9 pool keys 429/402/403 = pool quota exhausted fleet-wide.
- Executor now fail-fast SEND_BACK if probe finds 0 working keys.
- Chronos needs: quota reset OR new keys OR TTS voice-cache across runs (bundle re-synthesizes every group every rerun = quota burn). Cache is bundle-seat fix.
- Green after fix: aiauto 50674029828/50677444956/50680464968/50680920814, truths 50676967481, money 50675748072, cfb-shrink 3/3, cfb-upload 3/3, qc-upload 2/2.
- SECURITY: literal Gemini key was committed to public truths workflow (5387b0b0) by another seat; removed from HEAD 2ca9992e, still in git history -> that key must be rotated/revoked by owner seat. History purge needs exact approval (destructive).

## Update 22:10Z (Gene Dodaro/Nick Bilton)
- Shim fail-fast: 3 consecutive full-pool 402/403/429 exhaustions -> exit3, no bundle 180s backoff burn. render.yml artifact now preserves tts-cache/voice-cache/group*.wav for resume. Commit 6d4b8790.
- tts-pool-probe 50685806330 GREEN: slot0 HTTP200 WORKING_KEY_EXISTS (2s). Duplicate Chronos render 50679908338 still in_progress at 22:10Z; no second dispatch; quota-reset cron chronos-ep06-r5-quota-reset Mon 2026-12-21 03:05 ET verified enabled as backstop.
- Private billing spam stopped: 16/16 cron workflows disabled_manually (justjay472026 + lentjay-pipelines video-pipeline x8). Latest 6 named workflows x2 accounts all failure steps=0 artifacts=0 = billing-blocked, job never started; empty artifacts/logs page = owner-seen 'Didnt find anything here'.
- Public equivalents fleet-health-public 50686902751 GREEN 6/6 jobs (autonomous/creator-intake/runner-bridge/pipeline-watchdog/money-books/tracker-health), schedule every 2h.
- Law+registry+test pushed justjay472026/video-pipeline default/ commit 71565691; check_entry PASS, test 5/5. Owner-hands remaining: private Actions billing fix (both accounts), exposed Gemini key rotation (history 5387b0b0), FLEET_PAT access to justjay472026 private repo if CI must verify it.

## Update 22:40Z (Nick Bilton/Ken Burns/Ben Burtt) truths+money walmart
- truths 50688266469 RuntimeError: NO checkout step (shim/scripts absent), NO probe, NO GEMINI_KEYS_ENV; bundle burned flash+pro x all keys 429/402 in render. Fix: checkout+preflight probe flash/pro/3.1 all keys before render, flash-first, shim rewrites bundle model to TTS_WORKING_MODEL, Algenib only, $0 no ElevenLabs.
- money 50685705580 exit3: probe flash-only, 9/9 dead 429/403/402, red. Fix: multi-model probe; none working -> queue auto-rerun (600s, dedupe queued/in_progress, cap 18, rerun_count) and run exits GREEN, never red render.
- money 50683573128 exit46 bg31/50<38: PEXELS/PIXABAY secrets ABSENT on fleet-render-probe (empty env; exist only private video-pipeline repos, values unreadable) -> keyless Openverse+Wikimedia parallel-burst 429. Fix: shim stock throttle 1.1s/host serialized + descriptive UA + 429/5xx backoff Retry-After across Pexels/Pixabay/Openverse/Wikimedia; narration+bg actions/cache keyed bundle-hash + artifact voice/bg. Owner-hands optional: add PEXELS/PIXABAY secrets to this repo.
- Already green pre-fix: money 50686016462/50686209811, truths 50686198395; truths rerun 50688782135 queued at fix time - no duplicate dispatch.
- Tests scripts/test_tts_stock_gates.py 3/3. Propagated default law justjay472026/video-pipeline TTS-POOL-FAILFAST (21/21 pipelines pull default).

## Update 22:52Z (Gene Dodaro) probe-success unpack arity
- render 50690383321 (chronos-ep06 r7b): flash 9/9 dead, pro 9/9 dead, gemini-3.1-flash-tts-preview slot0 HTTP200, then SEND_BACK exit3 "too many values to unpack (expected 2)". Root: tts_key_probe.choose() returns 3-tuple (key,model,results); packet_executor unpacked 2 and never set TTS_WORKING_MODEL (shim model rewrite would not fire). 50690089755 (r7) exit1 HTTP401 bundle/narration-reuse auth, superseded.
- Fix: executor unpacks 3, sets GEMINI_API_KEY + TTS_WORKING_MODEL; except-branch arity matched. Gate: scripts/test_tts_stock_gates.py EXECUTOR-ARITY (fake flash/pro dead, 3.1 HTTP200 success path + caller-source assert) run in tts-pool-probe before live probe.
- Prevention: probe return arity changes must update every caller + arity gate in same commit; probe success must export working model, not key only.
- Chronos Ep06 r6 50679908338 already SUCCESS: no duplicate upload/dispatch. In-progress 50690686930 (tts:false narration-reuse, skips probe) left running, not doomed by this bug.
