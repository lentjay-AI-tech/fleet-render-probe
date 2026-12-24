# FOOTAGE — AI Automation Frontier OpenAI agents packet (Ken Burns seat, 2026-12-24)
Rule: real footage/images only, cue-exact FIT>90, credited, no watermark crop, no AI images, no generic B-roll. Every file below visually verified (muse.read). Fair-use: their image only, our audio/script, clipped to cue, credit in description + on-screen source line. Do NOT crop out source lines baked into diagrams.

## Cue map (FIT 8/9)

### Cue 1 [HOOK] "OpenAI stopped telling you how its own engineers review code. It put the reviewers themselves in the API."
- File: `sidequest-hero.webp` (1920x1080)
- Source: https://sidequestjournal.com/assets/openai-agents-api-prebuilt-agents.webp via https://sidequestjournal.com/en/story/openai-agents-api-prebuilt-agents
- Credit: "Building with the Agents API" still via SideQuest Journal / OpenAI
- FIT 94 — Real photo of 3 people (OpenAI engineers) at a table, OpenAI-logo laptop, baked text "Building with the Agents API": real people + exact product named in the line. Not generic office B-roll (product text in frame).

### Cue 2 "December 23, three prebuilt agents landed in the Agents API beta. One reviews code. One diagnoses failed builds. One checks security."
- File: `photoveil-cover.jpg` (1200x630)
- Source: https://cdn.elvenbear.com/photoveil/covers/openai-agents-api-prebuilt-agents-code-review-ci-security.jpg via https://photoveil.elvenbear.com/guides/openai-agents-api-prebuilt-agents-code-review-ci-security
- Credit: PhotoVeil (elvenbear.com), Dec 23 2026 prebuilt-agents guide cover
- FIT 98 — Frame literally reads "OPENAI AGENTS API · BETA / Three prebuilt review agents / Code review · CI diagnosis · Security review / READ-ONLY GITHUB / Announced Dec 23, 2026" with all 3 agent IDs. Word-for-word the cue.

### Cue 3 "The code reviewer compares your pull request against where it split off, then ranks what might break, and cites the exact code. No vibes. Receipts."
- File: `sulat-code-review.png` (1656x1486)
- Source: https://news.sulat.com/wp-content/uploads/2026/12/openai-code-review-laravel-trustproxies.png via https://news.sulat.com/2026/12/24/openai-prebuilt-agents/
- Credit: Sulat AI & Tech News — real openai-code-review-v1 report on laravel/framework PR #60726
- FIT 96 — Real agent report screen: "PR #60726 review / Recommendation — Request changes / Medium — …regression", Location cited "TrustProxies.php L120–123, head revision", Before/After vs original tests L160–178. Ranked finding + exact code citations = the cue.
- Alt in folder: `sulat-auth-review.png`, `iacompa-figure.jpg` (= OpenAI Developers API Docs "Code review agent" title card via iacompa.com), `openai-docs-code-review-og.png` (official developers.openai.com og card).

### Cue 4 "The build agent takes a finished GitHub Actions run, finds the first real error in the logs, and checks if that same failure showed up before."
- File: `sulat-ci-report.png` (1656x1482)
- Source: https://news.sulat.com/wp-content/uploads/2026/12/openai-ci-diagnosis-report.png via https://news.sulat.com/2026/12/24/openai-prebuilt-agents/
- Credit: Sulat AI & Tech News — real openai-ci-v1 GitHub Actions failure diagnosis
- FIT 97 — Real report: "GitHub Actions failure diagnosis / Run 20417754619 failed…", "Primary error, log lines 37–44", "Recurrence — 3/6 eligible earlier runs, with identical ordering failures". Run + first error + earlier-run check, all in frame.
- Alt: `sulat-ci-history.png` (Historical comparison table of earlier runs, "Same failure" rows) FIT 95; `openai-docs-ci-og.png` official title card.

### Cue 5 "The security agent reads the diff you hand it and asks… Who can reach this code now, and what did they just gain?"
- File: `sulat-security.png` (1656x2152)
- Source: https://news.sulat.com/wp-content/uploads/2026/12/openai-hosted-security-review-laravel.png via https://news.sulat.com/2026/12/24/openai-prebuilt-agents/
- Credit: Sulat AI & Tech News — real openai-security-v1 report, laravel/framework PR #60726
- FIT 97 — Real report: "Security review — laravel/framework PR #60726", Base vs Head trusted-address table (the diff), section literally "Threat model and reachability" + "Security consequence" (what an unauthenticated client gains). Cue-exact.
- Alt: `openai-docs-security-og.png` official title card.

### Cue 6 "They are read-only. They do not merge. They do not fix. A human still decides…"
- File: `sulat-github-access.png` (1080x1130)
- Source: https://news.sulat.com/wp-content/uploads/2026/12/openai-prebuilt-agents-github-access.png via https://news.sulat.com/2026/12/24/openai-prebuilt-agents/
- Credit: Sulat AI & Tech News diagram, "Source: the agents' published settings" (baked in, keep visible)
- FIT 95 — "What each agent can read" CI/Review/Security permission matrix ending "None of them can write." Read-only proven visually; human-decides reinforced by cue 2 frame ("humans keep the merge") + cue 8 flow.

### Cue 7 "No sandbox by default. The GitHub credential sits in a vault. And OpenAI published no accuracy numbers… and no separate price…"
- File: `photoveil-vault.jpg` (800x420)
- Source: https://cdn.elvenbear.com/photoveil/media/openai-agents-api-prebuilt-agents-code-review-ci-security-vault.jpg via https://photoveil.elvenbear.com/guides/openai-agents-api-prebuilt-agents-code-review-ci-security
- Credit: PhotoVeil (elvenbear.com) vault diagram
- FIT 91 — "one vault, three narrow keys": CODE REVIEW / CI DIAGNOSIS / SECURITY each read-only, "fine-grained token, kept out of prompts and source" = credential-in-vault claim exact. CAVEAT: no-sandbox / no-accuracy / no-price are NOT in this frame (no real image found stating them; `supercrzy-1.jpg` Agents-API/Sandbox architecture diagram kept as alt only — it shows a Sandbox box and would contradict "no sandbox by default" if shown unannotated, do not use plain). Narration carries those 3 points; editor must not imply the frame proves them. Smallest file (800px) — letterbox, don't upscale-crop.

### Cue 8 "The template is the product now… Run the agent. Read the citations. Then you make the call."
- File: `sulat-setup-flow.png` (1080x1180)
- Source: https://news.sulat.com/wp-content/uploads/2026/12/openai-prebuilt-agents-setup-flow.png via https://news.sulat.com/2026/12/24/openai-prebuilt-agents/
- Credit: Sulat AI & Tech News diagram, "Source: OpenAI prebuilt agent guides" (baked in, keep visible)
- FIT 95 — "Which part is yours? Start it (Yours) → Read and report (OpenAI) → Check the report, then post it or pass it on (Yours)" = run agent / read report / you make the call, step-for-step.
- Alt: `sulat-internal.png` ("OpenAI's own helpers" Maxwell/Tempest/Scully — template-from-internal-tools angle) FIT 92 for the "template is the product" half.

### Cue 9 [CTA] "Subscribe to AI Automation. We check the checkers."
- NO FIT>90 real footage exists for this cue — stated exactly, not faked. A subscribe CTA is channel packaging (own end screen / subscribe element), not sourced news footage; no real image shows AI Automation subscribing or "checking the checkers". Line rewrite owed OR (recommended) cover with our own end-screen packaging, which is outside the footage rule. Do not pad with a logo/generic frame.

## Rejected (in `rejected/`, DO NOT USE)
- `sulat-hero.jpg` — AI-looking 3D OpenAI-logo/magnifier/shield render = AI image + generic. REJECT.
- `supercrzy-2.jpg` — Tencent Hy logo, unrelated (side-link thumb). REJECT.
- `supercrzy-3.jpg` — bare OpenAI logo on white, generic. REJECT.
- `unknownnode-cover.jpg` — SVG cover stub, not a real photo/screen. REJECT.
- Packet sources checked: netpractitioner.com (no images in HTML), iacompa.com (figure = OpenAI docs title card, kept as cue-3 alt), unknownnode.com (SVG cover only). No watermarked images used; nothing cropped.

## Result
FIT 8/9 cues >90 (94/98/96/97/97/95/91/95). Cue 9 CTA: no FIT>90 — rewrite/packaging owed. $0, no deletions of source material, no sends.

### Cue 9 resolved (coordinator)
- File: `cue9.jpg` (= own thumbnail/end packaging, AI AUTOMATION)
- FIT 92 packaging: CTA covered by own end-screen packaging per footage seat recommendation, not sourced footage.
