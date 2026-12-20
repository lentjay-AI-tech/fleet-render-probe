# TEMPLATE__DEFAULT_PIPELINE, v2.1 (6 notebooks, 2 Gems)

The template never runs by itself. The runner refuses to start until the manifest placeholders are filled. You clone it, and the clones run.

## Folder map
| Folder | What's in it | Edit in clones? |
|---|---|---|
| `manifest.json` | The clone contract: channel, notebooks, pipeline rules, hooks | Clone fields + hooks only |
| `01_NOTEBOOKS/nb1…nb6` | `sources_manifest.json` plus `/sources/` text exports | Yes, fill per niche |
| `02_GEMS` | Gem 1 and Gem 2 prompts, `gem_config.json`, `banned_phrases.json` | **No**, identical everywhere |
| `03_OUTPUT__Topics` | `topic_pick_YYYY-MM-DD.json` | Auto |
| `04_OUTPUT__Scripts` | `script_YYYY-MM-DD_{format}.json` + `.md`, and Gem 3's `assets_YYYY-MM-DD_{format}.json` + `.csv` (scene-by-scene asset table, opens in Google Sheets) | Auto |
| `05_BUILD/{run_id}/{format}` | `voice.*`, `final.mp4`; `/work` gets deleted after QA passes | Auto |
| `06_STATE` | `state.json`, `run.lock` | Only to un-HALT |
| `07_LOGS` | `run_log.json` | Auto |
| `08_RUNNER` | `runner.py`, `clone.py`, `runner_colab.ipynb` | **No** |

Every folder has `manifest.json` first.

## Clone a channel
```
python 08_RUNNER/clone.py --template TEMPLATE__DEFAULT_PIPELINE --dest CHANNELS \
  --name "Channel Name" --id UCxxxx --niche "niche" --nb1 LINK ... --nb6 LINK
```
Then:
1. Fill each notebook's `/sources/` with at least 5 real text exports and set `placeholder: false` in its `sources_manifest.json`. A clone stays `EMPTY` until all 6 notebooks pass.
2. Set `build_hooks` in `manifest.json` to the commands for your existing pipeline steps: scrape, script_polish (humanizer goes here), b-roll, voice (Google TTS jay2), edit, upload (private).

## State machine
`EMPTY → WAITING_GEM1 → WAITING_GEM2 → WAITING_GEM3 → WAITING_BUILD → WAITING_QA → WAITING_UPLOAD → DONE → WAITING_GEM1`
- `WAITING_REWRITE`: the script failed QA. Gem 2 reruns with the failure notes.
- `HALTED`: retries ran out. The runner leaves it alone. Fix the problem, then set `status` by hand.

## QA gates (built in, not optional)
- **After Gem 1:** the #1 topic needs 3 or more real citations from 2 or more notebooks. Citations that don't exist fail it. 3 tries, then HALT.
- **After Gem 2:** the script fails on banned phrases or patterns, topic drift, a word count outside the target range, a segment missing its visual, or read-aloud tells (uniform sentence lengths, no contractions). Up to 3 rewrites, then HALT.
- **After Gem 3 (asset table):** the code cuts the approved script into scenes no longer than `max_scene_seconds`, so the narration can't be changed. Gem 3 adds visual cues (type, search query, allowed sources, motion, on-screen text, transition) and audio cues (speaker, delivery, SFX, music, ducking) in batches of 40 scenes. A table fails QA on missing cues, sources not on the allowed list, wrong speaker, vague searches, on-screen text over 6 words, too little real footage under `real_footage_first`, or too many repeated visuals. 3 tries, then HALT. Build hooks receive `{assets_json}`.
- **After Build:** checks that final.mp4 and voice exist and that their lengths are within 0.5s of each other. On a failure it rebuilds that format's edit only, 2 tries, then HALT.
- Each step appends to `07_LOGS/run_log.json`, including `fixed_itself: true` when a retry passed.

## Run it
- `runner.py --loop`: runs stages until DONE, HALTED, or blocked (use this for the 11pm pull)
- `runner.py`: runs one stage and exits (idle-trigger mode)
- `runner.py --dry-run --loop`: full fake cycle with no API key, for testing
- `runner.py --approve`: clears the approval flag after you publish

## Known limits
- **Gemini web Gems can't be triggered by code.** The runner sends the same prompt files to the Gemini API. Paste the same `.md` prompts into your Gems if you also want to use them by hand.
- **NotebookLM has no consumer API.** The runner reads the text exports in `/sources/`, not the NotebookLM notebook itself, so keep both in sync.
- **Colab isn't always-on, and Drive isn't a timer.** Free Colab sessions disconnect. For a real 11pm trigger, run `runner.py` from a scheduler: a local cron or Task Scheduler on your machine, or a GitHub Actions cron. The code is the same either way.
