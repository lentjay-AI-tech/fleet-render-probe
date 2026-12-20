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
