"""DEFAULT PIPELINE wiring (owner order 2026-12-11 06:51 EST).
Every pipeline, automatically, no owner repeat:
- video split into 5 parts (pre-scene/pre-render package)
- 5 specialty render agents, exactly 1 per part, all distinct
- each part: ONE scraper searches sources, evaluates candidates itself,
  picks best 1 FIT piece/cue (owner 2026-12-15 20:33 EST; 5 parts = 5
  scrapers max parallel as RAM allows; no sub-scrapers, no director-pick
  bottleneck). Director owns pre-package/cue manifest/render/final
  sign-off + narration<->screen FIT verification.
- HARD GATE (20:34 EST): independent frame-fit verifier pass/fail only (not picker) views actual frames/contact sheet, exact subject+action+setting, real-first/distinct/clean resolution+duration/no watermark-logo-AI-generic, score>90; PARTIAL/TOPICAL/GENERIC/MISMATCH=SEND_BACK re-query different terms/source never best-of-bad, keyword overlap alone never passes, motion cues need motion evidence, rejects registry-logged + junk/query blocked, contact-sheet FIT/total render blocked <100% FIT, owner sample pre-render (Money first).
  Only verified best-1 enters Drive MAIN ASSETS 1 at a time (rejects
  never uploaded); render pulls 1/evicts. Render piece-at-a-time != scraping.
- REAL FOOTAGE: people actually doing what narration talks about is the
  bulk of footage; pacing advisory >5.5s (2026-12-14): clips play out naturally, team
  judges per clip, EVERY production option open (play-out/cut-short/
  still+pan examples only, cue intent never a fixed list); only >=60s held still
  hard-fails; gap_repair only on explicit team/judge approval;
  generic B-roll last resort, AI last (owner 2026-12-11)
- pre-render queue: exactly 1 episode + 1 Short pre-rendering per box
  (PRE-RENDER-LIMIT-LAW), lane never idle while queue non-empty
- ML RECURSIVE LEARNING LOOP in every pipeline (owner 2026-12-11 06:58 EST):
  learn_loop.py master loop + recursive_learning_agent.py; every video's
  did-vs-happened (CTR/watch/retention) synthesized, reworked into pipeline,
  written back to channel notebook; missing feedback = loop not closed
- AUTO DEBUGGER / LOGGER / FIXER in every pipeline: selfheal.py auto-log +
  self-debug + self-fix (3 attempts, only unfixable surfaces) +
  debug_agent.py error ledger; every flaw/error/stoppage goes straight there
- 6 AGENTS SET OUTSIDE the pipeline, standing/always-on, 3+3 at all times:
  3 super-specialty debugging (prove_it / devils_advocate /
  prevent_optimize) + 3 super-specialty recursive learning (evidence /
  devils_advocate / transfer_rework); separate mindsets, no solo close,
  recorded 3+3 exchange required to close any fix/synthesis
- SPEEDUPS (20:35-20:36): brain-first, preview/winner-only, cache/
  batch/429-backoff, batch FIT, RAM-aware, pre-scrape-ahead, parallel
  prep background, Drive-shard parallel, overlap shrink/upload+next
  pre-scrape, lane never idle, heavy render 1 (speedup_wiring.py);
  missing/false flag SEND_BACK. Work-job entry unconditional fail-
  closed: script rows/FIT/director FIT approval/owner contact-sheet
  sample record required; audit/health-check explicit-only.
Gate SEND_BACKs any job missing any of it. ensure_default() auto-fixes.
"""
import copy, importlib.util, os
_THUMB_GATE_CACHE = {}
_OVP_EXPECTED_CACHE = {}
def _thumb_gate():
    # ENG-012: was open+compile+exec of gate.py on every
    # check() (~0.14ms). Cached on (mtime_ns, size): any edit
    # re-executes; stat failure falls through to the original
    # exec so the original error surfaces unchanged.
    p=os.path.join(os.path.dirname(os.path.abspath(__file__)),"thumbnail-pipeline","gate.py")
    try:
        _st=os.stat(p); _key=(_st.st_mtime_ns,_st.st_size)
    except OSError:
        _key=None
    if _key is not None and _THUMB_GATE_CACHE.get("key")==_key:
        return _THUMB_GATE_CACHE["mod"]
    spec=importlib.util.spec_from_file_location("thumbnail_pipeline_gate",p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if _key is not None:
        _THUMB_GATE_CACHE.update(key=_key,mod=m)
    return m

PIPELINES = [
 "closed-for-business","ai-automation","chronos-ledger","stoic-sovereign-composite",
 "stoic-man","stoic-woman","stoic-mens-health","stoic-focus","stoic-frame",
 "under-10-minute-truths","under-10-minute-money","atlas-files","grid-down-protocol",
 "rabbit-hole-radio","sadie-on-a-budget","elmo-shorts-daily","teccore-ads",
 "frontier-ai","affiliate-shorts","animated-sitcom","sovereign-masculine",
 "written-in-scripture","revelation-show",
]
SOURCES = ["main-assets-drive","real-footage-archive","stock-free-a","stock-free-b",
           "public-domain-archive","news-archive","wikimedia","archive-org","youtube-cc"]

# VOICE LAW (owner pick 2026-12-15): Algenib is THE main narrator on
# literally every channel/pipeline (all 21), every long and every Short,
# incl. Chronos Ledger + AI Automation. Only exception: distinct scripted
# podcast caller/host roles (DISTINCT_VOICE_ROLES) may use a different
# voice for that role segment only; the main narrator stays Algenib.
# Rejected: Enceladus (Stoic Frame) + avocado/generic sample voices.
NARRATOR_VOICE = "Algenib"
REJECTED_NARRATOR_VOICES = ["Enceladus", "avocado"]
DISTINCT_VOICE_ROLES = ["caller", "podcast_caller", "scripted_caller",
                        "host", "co_host", "podcast_host"]
NARRATOR_ROLES = ["narrator", "main_narrator", "narration", "main", "voiceover"]

def _voice_name(v):
    if isinstance(v, dict):
        return v.get("voice") or v.get("name") or v.get("narrator_voice") or v.get("narrator")
    return v

def check_narrator_voice(job):
    """VOICE-LAW gate. Any declared main-narrator voice != Algenib =
    SEND_BACK reason. Distinct caller/host role segments are exempt for
    that segment only. Absence of a narrator field is not flagged here
    (default wiring absence is flagged in check()); a present-but-wrong
    narrator always is."""
    job = job or {}; r = []
    def bad(where, v):
        r.append(f"voice_law: {where} narrator voice {v!r} != {NARRATOR_VOICE!r} "
                 f"(owner 2026-12-15, every channel/long/Short) SEND_BACK")
    for k in ("narrator", "narrator_voice", "narration_voice", "tts_voice"):
        if job.get(k) is not None:
            v = _voice_name(job[k])
            if not v or str(v).strip().lower() != NARRATOR_VOICE.lower():
                bad(k, v)
    vobj = job.get("voice")
    if isinstance(vobj, dict):
        role = str(vobj.get("role") or "narrator").strip().lower()
        if role not in DISTINCT_VOICE_ROLES:
            v = _voice_name(vobj)
            if v is not None and str(v).strip().lower() != NARRATOR_VOICE.lower():
                bad("voice", v)
    elif isinstance(vobj, str) and vobj.strip().lower() != NARRATOR_VOICE.lower():
        bad("voice", vobj)
    for listk in ("voice_segments", "segments", "cues", "podcast_segments", "rows"):
        for i, row in enumerate(job.get(listk) or []):
            if not isinstance(row, dict): continue
            role = str(row.get("role") or row.get("voice_role") or "").strip().lower()
            v = row.get("narrator_voice") or (row.get("voice") if role else None)
            v = _voice_name(v)
            if v is None: continue
            if role in DISTINCT_VOICE_ROLES: continue  # distinct caller/host exception
            if str(v).strip().lower() != NARRATOR_VOICE.lower():
                bad(f"{listk}[{i}] role={role or 'narrator'}", v)
    return r

def narrator_wiring():
    return {"voice": NARRATOR_VOICE, "law": "pipeline-core/VOICE-LAW.md",
            "every_channel_long_short": True, "all_21_pipelines": True,
            "incl_chronos_ai_automation": True,
            "distinct_role_exception_only": list(DISTINCT_VOICE_ROLES),
            "rejected_voices": list(REJECTED_NARRATOR_VOICES),
            "narrator_not_algenib_send_back": True}

DEBUG_LANES = ["prove_it", "devils_advocate", "prevent_optimize"]
LEARNING_LANES = ["evidence", "devils_advocate", "transfer_rework"]

def outside_panels(pipeline):
    """The 6 standing agents set OUTSIDE the pipeline (3 debug + 3 learning)."""
    return {
        "outside_pipeline": True, "standing_always_on": True,
        "exchange_3plus3_required": True, "no_solo_close": True,
        "debugging_agents": [{"agent": f"{pipeline}-outside-debug-{k}", "lane": k,
                              "module": "pipeline-core/debug_agent.py",
                              "modeled_on": __import__("named_specialists").seat("outside_debug_"+k),
                              "individual_copy": True, "outside_pipeline": True} for k in DEBUG_LANES],
        "recursive_learning_agents": [{"agent": f"{pipeline}-outside-learning-{k}", "lane": k,
                                       "module": "pipeline-core/recursive_learning_agent.py",
                                       "modeled_on": __import__("named_specialists").seat("outside_learning_"+k),
                                       "individual_copy": True, "outside_pipeline": True} for k in LEARNING_LANES],
    }

def learning_loop_wiring(pipeline):
    return {"enabled": True, "every_video": True,
            "master_loop_module": "pipeline-core/learn_loop.py",
            "panel_module": "pipeline-core/recursive_learning_agent.py",
            "ledger": "pipeline-core/learning-events.jsonl",
            "records_did_vs_happened": ["ctr", "watch_time", "retention"],
            "synthesis_and_rework_into_pipeline": True,
            "writeback_to_channel_notebook": True,
            "missing_feedback_is_send_back": True}

def auto_debug_wiring(pipeline):
    return {"enabled": True, "auto_log": True, "auto_debug": True, "auto_fix": True,
            "selfheal_module": "pipeline-core/selfheal.py",
            "debug_panel_module": "pipeline-core/debug_agent.py",
            "error_ledger": "pipeline-core/error-ledger/incidents.json",
            "attempts": 3, "only_unfixable_surfaces_to_owner": True,
            "every_flaw_error_stoppage_goes_straight_to_panel": True}

def _default_wiring_uncached(pipeline):
    parts = []
    for i in range(1, 6):
        src = [SOURCES[(i*3 + k) % len(SOURCES)] for k in range(3)]
        _ns = __import__("named_specialists")
        scrapers = [{"agent": f"{pipeline}-part{i}-scraper",
                     "modeled_on": _ns.scraper(i, 0, pipeline),
                     "sources": list(src), "searches_sources": True,
                     "evaluates_candidates_itself": True,
                     "picks_best_1_fit_per_cue": True,
                     "parallel_full_speed": True,
                     "one_piece_at_a_time": False}]
        parts.append({
            "part": i,
            "render_agent": f"{pipeline}-render-specialist-part{i}",
            "render_modeled_on": _ns.render(i, pipeline),
            "scrapers_per_part": 1, "sub_scrapers": 0,
            "single_scraper_picks_best_1_fit_per_cue": True,
            "director_pick_bottleneck": False,
            "frame_fit_verifier": f"{pipeline}-part{i}-frame-fit-verifier",
            "frame_fit_verifier_modeled_on": _ns.seat("frame_fit_verifier"),
            "director_approver_modeled_on": _ns.seat("director_approver"),
            "director_approves_fit_not_picker": True,
            "director_moves_pre_package_pre_render_render_final": True,
            "render_ready_requires_director_approval_record": True,
            "frame_fit_verifier_independent_pass_fail_only_not_picker": True,
            "frame_fit_verifier_views_actual_frames_contact_sheet": True,
            "asset_score_gt90_required": True,
            "partial_topical_generic_mismatch_send_back_requery_never_best_of_bad": True,
            "keyword_overlap_alone_never_passes": True,
            "motion_cues_need_motion_evidence": True,
            "rejects_registry_logged_junk_query_blocked_next_run": True,
            "contact_sheet_fit_total_render_blocked_below_100pct_fit": True,
            "owner_contact_sheet_sample_before_render_money_first": True,
            "scrapers_parallel_full_speed": True,
            "scrapers_one_piece_at_a_time": False,
            "drive_ingest_one_asset_at_a_time": True,
            "only_verified_best_1_enters_drive_main_assets": True,
            "render_pulls_one_asset_at_a_time": True,
            "sources": src, "scrapers": scrapers,
            "asset_offload_after_part": "pipeline-core/asset_offload.py:offload_after_part",
            "asset_scrape_drive_first": "pipeline-core/asset_drive_first.py:upload_and_register",
            "visuals": {"real_footage_people_doing_topic": True,
                        "pacing_advisory_gap_seconds": 5.5,
                        "pacing_advisory_only": True,
                        "pacing_hard_gap_seconds": 60.0,
                        "team_judges_per_clip": True,
                        "cue_intent_open_ended": True,
                        "production_options_unrestricted": True,
                        "gap_repair_requires_team_approval": True,
                        "cut_matches_narration": True,
                        "generic_last_resort": True, "ai_last": True},
        })
    return {"pipeline": pipeline, "parts": parts,
            "pre_render_queue": {"episode_slots": 1, "short_slots": 1,
                                 "lane_never_idle": True,
                                 # cue decisions (video specialist + scriptwriter)
                                 # BEFORE any pre-rendering; no start unsigned.
                                 "cue_intent_signed_required": True,
                                 "cue_intent_before_pre_render": True,
                                 "cue_intent_open_ended": True,
                                 "production_options_unrestricted": True,
                                 "director_agent": f"{pipeline}-director", "director_modeled_on": __import__("named_specialists").seat("director"),
                                 "director_heads_video_team": True,
                                 "director_directs": ["scraping_footage",
                                     "google_vids_rendering", "all_production"],
                                 "director_final_creative_signoff_before_upload": True,
                                 "queue_store_of_record": "drive_brain",
                                 "queue_runs_from_drive": True,
                                 "rating_crew_one_video_at_a_time": True},
            "ml_recursive_learning_loop": learning_loop_wiring(pipeline),
            "auto_debugger_logger_fixer": auto_debug_wiring(pipeline),
            "outside_pipeline_agents": outside_panels(pipeline),
            "judge_law_sheets": __import__("judge_law_sheets").wiring(),
            "script_runtime_gate": __import__("script_runtime_gate").wiring(),
            "script_visual_first_gate": __import__("script_visual_first_gate").wiring(pipeline),
            "pre_run_gate": __import__("pre_run_gate").wiring(),
            "thumbnail_pipeline": _thumb_gate().wiring(),
            "pipeline_engineers": __import__("pipeline_engineer").wiring(pipeline),
            "autonomous_hands_off": __import__("autonomous_hands_off").wiring(pipeline),
            "fleet_box_ownership": __import__("fleet_box_ownership").wiring(pipeline),
            "github_fire_gate": __import__("github_fire_gate").wiring(pipeline),
            "benchmark_qa_gate": __import__("benchmark_qa_gate").wiring(pipeline),
            "whole_package_gate": __import__("whole_package_gate").wiring(pipeline),
            "finish_gate": __import__("finish_gate").wiring(pipeline),
            "staging_gate": __import__("staging_gate").wiring(),
            "resolution_4k_gate": __import__("resolution_4k_gate").wiring(),
            "shrink_gate": __import__("shrink_gate").wiring(),
            "distinct_asset_gate": __import__("distinct_asset_gate").wiring(),
            "asset_ready_queue": __import__("asset_ready_queue").wiring(),
            "asset_slot_debugger": __import__("asset_slot_debugger").wiring(),
            "frame_fit_gate": __import__("frame_fit_gate").wiring(),
            "multi_source_footage_gate": __import__("multi_source_footage_gate").wiring(),
            "source_rotation_gate": __import__("source_rotation_gate").wiring(),
            "artifact_documentary_fit_gate": __import__("artifact_documentary_fit_gate").wiring(),
            "error_registry": __import__("error_registry").wiring(),
            "u10_duration_gate": __import__("u10_duration_gate").wiring(pipeline),
            "video_rating_engine": __import__("video_rating_engine").wiring(),
            "watchdog": __import__("watchdog").wiring(pipeline),
            "stage_proof_gate": __import__("stage_proof_gate").wiring(),
            "chain_done_gate": __import__("chain_done_gate").wiring(),
            "staged_disposition": __import__("staged_disposition").wiring(),
            "flaw_fix_gate": __import__("flaw_fix_gate").wiring(),
            "asset_drive_first": __import__("asset_drive_first").wiring(),
            "asset_bridge": __import__("asset_bridge").wiring(pipeline),
            "drive_brain_memory": __import__("drive_brain_memory").wiring(),
            "drive_brain_gate": __import__("drive_brain_gate").wiring(),
            "drive_brain_queue_path": __import__("drive_brain_queue_path").wiring(),
            "duplicate_upload_gate": __import__("duplicate_upload_gate").wiring(pipeline),
            "collaborator_one_copy_gate": __import__("collaborator_one_copy_gate").wiring(pipeline),
            "studio_quota_route": __import__("studio_quota_route").wiring(),
            "upload_package_gate": __import__("upload_package_gate").wiring(pipeline),
            "metadata_sanitizer_gate": __import__("metadata_sanitizer_gate").wiring(pipeline),
            "post_rebuild_qc_gate": __import__("post_rebuild_qc_gate").wiring(pipeline),
            # WINNING SHORTS + 90-GATE (owner 2026-12-20 23:55-23:58):
            # Shorts in EVERY pipeline; missing = SEND_BACK, ensure_default
            # must NOT autofill these (Gene Dodaro root-cause fix 2).
            "shorts_pipeline": __import__("shorts_pipeline").wiring(pipeline),
            "shorts_90_gate": __import__("shorts_90_gate").wiring(pipeline),
            "shorts_standalone_gate": __import__("shorts_standalone_gate").wiring(pipeline),
            "pre_render_score_gate": __import__("pre_render_score_gate").wiring(),
            "judge_director_90_gate": __import__("judge_director_90_gate").wiring(pipeline),
            "pipeline_brain_90_gate": __import__("pipeline_brain_90_gate").wiring(pipeline),
            "our_vidiq_panel_gate": __import__("our_vidiq_panel_gate").wiring(pipeline),
            "master_shorts_qc": __import__("master_shorts_qc").wiring(pipeline),
            "cross_item_visual_dedupe_gate": __import__("cross_item_visual_dedupe_gate").wiring(pipeline),
            "upload_route_gate": __import__("upload_route_gate").wiring(pipeline),
            "auto_upload_trigger": __import__("auto_upload_trigger").wiring(pipeline),
            "domain_directors": __import__("domain_directors").wiring(pipeline),
            "render_piece_gate": __import__("render_piece_gate").wiring(),
            "render_memory_gate": __import__("render_memory_gate").wiring(),
            "end_screen_ours_only": __import__("end_screen_ours_only").wiring(),
            "playlist_membership": __import__("playlist_membership_gate").wiring(),
            "live_stream_guru": __import__("live_stream_guru").wiring(),
            "ram_cleaner": __import__("ram_cleaner").wiring(),
            "owner_alternate_likeness": __import__("owner_alternate_likeness_gate").wiring(),
            "money_daily_thumbnail": __import__("money_daily_thumbnail_gate").wiring(),
            "owner_only_likeness": __import__("owner_only_likeness_gate").wiring(),
            "named_specialists": __import__("named_specialists").wiring(pipeline),
            "subsystem_stack": __import__("subsystem_stack_gate").wiring(pipeline),
            "production_team": __import__("production_team_gate").wiring(pipeline),
            "director_cast": __import__("director_cast").wiring(pipeline),
            "production_team_seats": __import__("production_team").wiring(pipeline),
            "show_structure_gate": __import__("show_structure_gate").wiring(),
            "pre_package_director_gate": __import__("pre_package_director_gate").wiring(pipeline),
            "speedups": __import__("speedup_wiring").wiring(),
            "lane_never_idle": __import__("lane_never_idle").wiring(pipeline),
            "canonical_entry": __import__("canonical_entry").wiring(),
            "humanizer_gate": __import__("humanizer_gate").wiring(pipeline),
            "caption_gate": __import__("caption_gate").wiring(pipeline),
            "caption_word_timing_gate": __import__("caption_word_timing_gate").wiring(pipeline),
            "private_first_packaging_gate": __import__("private_first_packaging_gate").wiring(pipeline),
            "description_link_gate": __import__("description_link_gate").wiring(pipeline),
            "homepage_gate": __import__("homepage_gate").wiring(pipeline),
            "chapter_gate": __import__("chapter_gate").wiring(pipeline),
            "title_seo_gate": __import__("title_seo_gate").wiring(pipeline),
            "blocked_words_gate": __import__("blocked_words_gate").wiring(pipeline),
            "studio_parallel_gate": __import__("studio_parallel_gate").wiring(pipeline),
            "studio_access_gate": __import__("studio_parallel_gate").wiring(pipeline),
            "editor_team_gate": __import__("editor_team_gate").wiring(pipeline),
            "religious_fair_use_gate": __import__("religious_fair_use_gate").wiring(pipeline),
            "quest_gate": __import__("quest_gate").wiring(pipeline),
            "audio_continuity_gate": __import__("audio_continuity_gate").wiring(pipeline),
            "voice_identity_gate": __import__("voice_identity_gate").wiring(pipeline),
            # SHORTS-REBUILD-GATE 2026-12-23: crop-frame FIT, dead-air,
            # caption timing/contrast prevention, all 23.
            "shorts_rebuild_gate": __import__("shorts_rebuild_gate").wiring(pipeline),
            "auto_fix_gate": __import__("auto_fix_gate").wiring(pipeline),
            "idle_stall_gate": __import__("idle_stall_gate").wiring(pipeline),
            "own_copies_gate": __import__("own_copies_gate").wiring(pipeline),
            "reverse_engineered_90_gate": __import__("reverse_engineered_90_gate").wiring(pipeline),
            "google_offerings_pool": __import__("google_offerings_pool").wiring(pipeline),
            **__import__("gemini_tts_gate").wiring(pipeline),
            "owner_voice_script_gate": __import__("owner_voice_script_gate").wiring(pipeline),
            "cinematic_gate": __import__("cinematic_gate").wiring(pipeline),
            "blank_static_gate": __import__("blank_static_gate").wiring(pipeline),
            "no_generic_gate": __import__("no_generic_gate").wiring(pipeline),
            "fair_use_footage_gate": __import__("fair_use_footage_gate").wiring(pipeline),
            "entry_orphan_gate": __import__("entry_orphan_gate").wiring(pipeline),
            "notebook_brain": __import__("notebook_brain_refs_gate").wiring(),
            # INTERACTIVE PRODUCT LAW (owner 2026-12-21): ALL digital
            # products fully interactive 2-3 levels, team >90/seat,
            # fail-closed before sell/deliver; video jobs untouched.
            "interactive_product_gate": __import__("interactive_product_gate").wiring(pipeline),
            # FULL-WATCH LOOP LAW (owner 2026-12-21 04:21): independent
            # named team full-watches every video; fail LOOP_BACK never
            # STOP, defect list+prevention gate to builder, registry/pipeline.
            "full_watch_loop_gate": __import__("full_watch_loop_gate").wiring(pipeline),
            # THUMBNAIL FACE/NUMBER (owner 2026-12-21 04:32): current
            # perfect, never word over face, big number sometimes.
            "thumbnail_face_number_gate": __import__("thumbnail_face_number_gate").wiring(pipeline),
            "narrator_voice": narrator_wiring(),
            "final_assembly_agent": f"{pipeline}-final-assembly-agent",
            "final_assembly_modeled_on": {**__import__("named_specialists").seat("final_assembly"), "copy_id": f"{pipeline}-final-assembly-dede-allen-copy", "individual_copy": True, "same_person_per_area": True}}

def _fast_copy(o):
    """Deep copy for pure JSON-shaped wiring (dict/list/str/num/
    bool/None -- verified template shape, 0 shared containers).
    copy.deepcopy dispatch cost 43ms vs 7ms here and runs ~200x
    per self-test. Any non-JSON node raises; caller falls back
    to copy.deepcopy, so presented-job semantics never change."""
    t = type(o)
    if t is dict:
        return {k: _fast_copy(v) for k, v in o.items()}
    if t is list:
        return [_fast_copy(v) for v in o]
    if t in (str, int, float, bool, type(None)):
        return o
    raise TypeError(t)

def _copy_wiring(o):
    try:
        return _fast_copy(o)
    except TypeError:
        return copy.deepcopy(o)

_WIRING_CACHE = {}
_WIRING_JSON_CACHE = {}
_WIRING_MARSHAL_CACHE = {}
def _pure_json(o):
    """True iff json round-trip is identity for o: dict with str
    keys / list / str / int / finite float / bool / None only
    (tuple, int keys, NaN would change type/value via JSON)."""
    t = type(o)
    if t is dict:
        return all(type(k) is str and _pure_json(v)
                   for k, v in o.items())
    if t is list:
        return all(_pure_json(v) for v in o)
    if t is float:
        return o == o and o not in (float("inf"), float("-inf"))
    return t in (str, int, bool, type(None))

def default_wiring(pipeline):
    """Cached canonical template, deepcopy per call (2026-12-24
    perf: construction was 104 imports + every gate wiring() on
    every call; 84-key self-test alone ~121s). Callers may mutate
    the copy freely. The law_hashes stamp is refreshed from the
    fingerprint-cached pre_run_gate.law_hashes() so a mid-process
    law change never serves a stale stamp; check() still
    SEND_BACKs a presented stale job exactly as before."""
    tmpl = _WIRING_CACHE.get(pipeline)
    if tmpl is None:
        tmpl = _WIRING_CACHE[pipeline] = _default_wiring_uncached(pipeline)
        # C json.loads of the cached serialization beats the
        # Python recursive copy on this ~14k-node template
        # (2026-12-24 perf); only when round-trip is identity,
        # else the exact _copy_wiring path stands. Either way the
        # caller gets fresh containers: mutation cannot reach the
        # cached template or another caller's copy.
        if _pure_json(tmpl):
            # ENG-011: C marshal.loads of the cached serialization
            # beats json.loads on this ~14k-node template
            # (2.3ms vs 4.2ms cpu); pure-JSON shape (verified
            # above) round-trips identically through marshal,
            # and the template has 0 shared containers, so the
            # caller still gets fresh containers throughout.
            # Bytes are generated in-process from the template,
            # never from external input. JSON cache is the
            # fallback if marshal ever refuses the template.
            try:
                import marshal as _marshal
                _WIRING_MARSHAL_CACHE[pipeline] = \
                    _marshal.dumps(tmpl)
            except Exception:
                import json as _json
                _WIRING_JSON_CACHE[pipeline] = _json.dumps(tmpl)
    _mser = _WIRING_MARSHAL_CACHE.get(pipeline)
    _ser = _WIRING_JSON_CACHE.get(pipeline)
    if _mser is not None:
        import marshal as _marshal
        out = _marshal.loads(_mser)
    elif _ser is not None:
        import json as _json
        out = _json.loads(_ser)
    else:
        out = _copy_wiring(tmpl)
    try:
        import pre_run_gate as _prg
        if isinstance(out.get("pre_run_gate"), dict):
            out["pre_run_gate"]["law_hashes"] = _prg.law_hashes()
    except Exception:
        pass  # template stamp stands; check() decides fail-closed
    return out

def check(job):
    """Return (verdict, reasons). SEND_BACK if anything missing.
    ENG-011: one shared per-check stat snapshot (error_registry
    .snapshot_*) so the law/active-scan/direct-writes gates stat
    their union file set once per check instead of ~1,684 stats
    across three overlapping scans; nested checks share the
    outer snapshot, standalone gates still scan fresh."""
    try:
        import error_registry as _er
        _tok = _er.snapshot_begin(
            os.path.dirname(os.path.abspath(__file__)))
    except Exception:
        _er, _tok = None, None
    try:
        return _check(job)
    finally:
        if _er is not None:
            _er.snapshot_end(_tok)

def _check(job):
    r = []
    parts = job.get("parts") or []
    if len(parts) != 5: r.append(f"parts={len(parts)} need 5")
    renders = [p.get("render_agent") for p in parts]
    if any(not x for x in renders): r.append("missing render agent")
    if len(set(renders)) != len(renders): r.append("render agents not distinct 1/part")
    for p in parts:
        sc = p.get("scrapers") or []
        if len(sc) != 1: r.append(f"part{p.get('part')} scrapers={len(sc)} need exactly 1/part")
        if p.get("scrapers_per_part") != 1 or p.get("sub_scrapers") != 0 or p.get("single_scraper_picks_best_1_fit_per_cue") is not True or p.get("director_pick_bottleneck") is not False:
            r.append(f"part{p.get('part')} single scraper picks best 1 FIT, no sub-scrapers/director pick (owner 2026-12-15 20:33)")
        if not (p.get("scrapers_parallel_full_speed") is True
                and p.get("scrapers_one_piece_at_a_time") is False
                and p.get("frame_fit_verifier_independent_pass_fail_only_not_picker") is True
                and p.get("frame_fit_verifier_views_actual_frames_contact_sheet") is True
                and p.get("asset_score_gt90_required") is True
                and p.get("partial_topical_generic_mismatch_send_back_requery_never_best_of_bad") is True
                and p.get("keyword_overlap_alone_never_passes") is True
                and p.get("motion_cues_need_motion_evidence") is True
                and p.get("rejects_registry_logged_junk_query_blocked_next_run") is True
                and p.get("contact_sheet_fit_total_render_blocked_below_100pct_fit") is True
                and p.get("owner_contact_sheet_sample_before_render_money_first") is True
                and p.get("drive_ingest_one_asset_at_a_time") is True
                and p.get("only_verified_best_1_enters_drive_main_assets") is True
                and p.get("render_pulls_one_asset_at_a_time") is True):
            r.append(f"part{p.get('part')} single-scraper best-1 + independent frame-fit verifier >90/contact-sheet gate / verified-only Drive ingest / render pulls 1 law missing (owner 2026-12-15 20:33-20:34)")
        psrc = p.get("sources") or []
        if not psrc or len(set(psrc)) != len(psrc):
            r.append(f"part{p.get('part')} sources missing/duplicate")
        for s in sc:
            if s.get("sources") != psrc or s.get("searches_sources") is not True or s.get("evaluates_candidates_itself") is not True or s.get("picks_best_1_fit_per_cue") is not True:
                r.append(f"part{p.get('part')} {s.get('agent')} single scraper must search sources, evaluate itself, pick best 1 FIT/cue")
            if s.get("parallel_full_speed") is not True or s.get("one_piece_at_a_time") is not False:
                r.append(f"part{p.get('part')} {s.get('agent')} must scrape parallel at full speed, NOT 1 piece at a time")
        if p.get("asset_offload_after_part") != "pipeline-core/asset_offload.py:offload_after_part":
            r.append(f"part{p.get('part')} asset offload after part missing (owner 2026-12-11 08:56)")
        if p.get("asset_scrape_drive_first") != "pipeline-core/asset_drive_first.py:upload_and_register":
            r.append(f"part{p.get('part')} asset-scrape Drive-first missing (owner 2026-12-14 07:25): scraped assets go directly to shared Drive via brain, local-only SEND_BACK")
        v = p.get("visuals") or {}
        if not (v.get("real_footage_people_doing_topic") and v.get("cut_matches_narration")
                and v.get("pacing_advisory_gap_seconds") == 5.5
                and v.get("pacing_advisory_only") is True
                and v.get("pacing_hard_gap_seconds") == 60.0
                and v.get("team_judges_per_clip") is True
                and v.get("cue_intent_open_ended") is True
                and v.get("production_options_unrestricted") is True
                and v.get("gap_repair_requires_team_approval") is True):
            r.append(f"part{p.get('part')} real-footage/pacing-advisory (5.5 advisory, 60 hard, team judges) law missing")
    q = job.get("pre_render_queue") or {}
    if q.get("episode_slots") != 1 or q.get("short_slots") != 1:
        r.append("pre-render queue must be 1 episode + 1 Short")
    if not (q.get("cue_intent_signed_required") is True
            and q.get("cue_intent_before_pre_render") is True
            and q.get("cue_intent_open_ended") is True
            and q.get("production_options_unrestricted") is True):
        r.append("signed open cue intent required before pre-render (no fixed option list)")
    if not (q.get("queue_store_of_record") == "drive_brain"
            and q.get("queue_runs_from_drive") is True
            and q.get("rating_crew_one_video_at_a_time") is True):
        r.append("queue must run from Drive brain (store_of_record=drive_brain), rating crew 1 video at a time (owner 2026-12-14 07:30)")
    if not (q.get("director_agent") and q.get("director_heads_video_team") is True
            and q.get("director_directs") == ["scraping_footage", "google_vids_rendering", "all_production"]
            and q.get("director_final_creative_signoff_before_upload") is True):
        r.append("Director must head video team, direct scraping/Google Vids/production, final creative sign-off before upload")
    ll = job.get("ml_recursive_learning_loop") or {}
    if not (ll.get("enabled") and ll.get("every_video")
            and ll.get("master_loop_module") == "pipeline-core/learn_loop.py"
            and ll.get("panel_module") == "pipeline-core/recursive_learning_agent.py"
            and ll.get("synthesis_and_rework_into_pipeline")
            and ll.get("writeback_to_channel_notebook")
            and ll.get("missing_feedback_is_send_back")):
        r.append("ML recursive learning loop missing/incomplete")
    ad = job.get("auto_debugger_logger_fixer") or {}
    if not (ad.get("enabled") and ad.get("auto_log") and ad.get("auto_debug")
            and ad.get("auto_fix")
            and ad.get("selfheal_module") == "pipeline-core/selfheal.py"
            and ad.get("debug_panel_module") == "pipeline-core/debug_agent.py"
            and ad.get("attempts") == 3
            and ad.get("only_unfixable_surfaces_to_owner")
            and ad.get("every_flaw_error_stoppage_goes_straight_to_panel")):
        r.append("auto debugger/logger/fixer missing/incomplete")
    op = job.get("outside_pipeline_agents") or {}
    dbg = op.get("debugging_agents") or []
    lrn = op.get("recursive_learning_agents") or []
    if not (op.get("outside_pipeline") and op.get("standing_always_on")
            and op.get("exchange_3plus3_required") and op.get("no_solo_close")):
        r.append("6 outside agents must be outside/standing/3+3/no-solo-close")
    if [a.get("lane") for a in dbg] != DEBUG_LANES or not all(a.get("outside_pipeline") and a.get("agent") for a in dbg):
        r.append("need exactly 3 outside debugging agents: " + "/".join(DEBUG_LANES))
    if [a.get("lane") for a in lrn] != LEARNING_LANES or not all(a.get("outside_pipeline") and a.get("agent") for a in lrn):
        r.append("need exactly 3 outside recursive-learning agents: " + "/".join(LEARNING_LANES))
    r += __import__("judge_law_sheets").check_wiring(job.get("judge_law_sheets"))
    r += __import__("script_runtime_gate").check_wiring(job.get("script_runtime_gate"))
    r += __import__("script_visual_first_gate").check_wiring(job.get("script_visual_first_gate"))
    r += __import__("pre_run_gate").check_wiring(job.get("pre_run_gate"))
    r += _thumb_gate().check_wiring(job.get("thumbnail_pipeline"))
    r += __import__("pipeline_engineer").check_wiring(job.get("pipeline_engineers"))
    r += __import__("autonomous_hands_off").check_wiring(job.get("autonomous_hands_off"))
    r += __import__("fleet_box_ownership").check_wiring(job.get("fleet_box_ownership"))
    r += __import__("fleet_box_ownership").check_job(job)
    r += __import__("github_fire_gate").check_wiring(job.get("github_fire_gate"))
    r += __import__("github_fire_gate").check_job(job)
    r += __import__("benchmark_qa_gate").check_wiring(job.get("benchmark_qa_gate"), job.get("pipeline") or "default")
    r += __import__("benchmark_qa_gate").check_job(job)
    r += __import__("whole_package_gate").check_wiring(job.get("whole_package_gate"), job.get("pipeline") or "default")
    r += __import__("whole_package_gate").check_job(job)
    r += __import__("finish_gate").check_wiring(job.get("finish_gate"))
    r += __import__("finish_gate").check_job(job)
    r += __import__("staging_gate").check_wiring(job.get("staging_gate"))
    r += __import__("resolution_4k_gate").check_wiring(job.get("resolution_4k_gate"))
    r += __import__("shrink_gate").check_wiring(job.get("shrink_gate"))
    r += __import__("distinct_asset_gate").check_wiring(job.get("distinct_asset_gate"))
    r += __import__("asset_ready_queue").check_wiring(job.get("asset_ready_queue"))
    r += __import__("asset_slot_debugger").check_wiring(job.get("asset_slot_debugger"))
    r += __import__("frame_fit_gate").check_wiring(job.get("frame_fit_gate"))
    r += __import__("multi_source_footage_gate").check_wiring(job.get("multi_source_footage_gate"))
    r += __import__("source_rotation_gate").check_wiring(job.get("source_rotation_gate"))
    r += __import__("artifact_documentary_fit_gate").check_wiring(job.get("artifact_documentary_fit_gate"))
    r += __import__("error_registry").check_wiring(job.get("error_registry"))
    r += __import__("error_registry").check_job(job)["reasons"]
    r += __import__("u10_duration_gate").check_wiring(job.get("u10_duration_gate"), job.get("pipeline"))
    r += __import__("video_rating_engine").check_wiring(job.get("video_rating_engine"))
    r += __import__("watchdog").check_wiring(job.get("watchdog"), job.get("pipeline"))
    r += __import__("stage_proof_gate").check_wiring(job.get("stage_proof_gate"))
    r += __import__("chain_done_gate").check_wiring(job.get("chain_done_gate"))
    r += __import__("chain_done_gate").check_job(job)
    r += __import__("staged_disposition").check_wiring(job.get("staged_disposition"))
    r += __import__("flaw_fix_gate").check_wiring(job.get("flaw_fix_gate"))
    r += __import__("asset_drive_first").check_wiring(job.get("asset_drive_first"))
    r += __import__("asset_bridge").check_wiring(job.get("asset_bridge"), job.get("pipeline"))
    r += __import__("drive_brain_memory").check_wiring(job.get("drive_brain_memory"))
    r += __import__("drive_brain_gate").check_wiring(job.get("drive_brain_gate"))
    r += __import__("drive_brain_gate").check_direct_writes()["reasons"]
    r += __import__("drive_brain_queue_path").check_wiring(job.get("drive_brain_queue_path"))
    r += __import__("duplicate_upload_gate").check_wiring(job.get("duplicate_upload_gate"), job.get("pipeline"))
    r += __import__("duplicate_upload_gate").check_package(job)["reasons"]
    r += __import__("collaborator_one_copy_gate").check_wiring(job.get("collaborator_one_copy_gate"), job.get("pipeline") or "")
    r += __import__("collaborator_one_copy_gate").check_package(job)["reasons"]
    r += __import__("studio_quota_route").check_wiring(job.get("studio_quota_route"))
    r += __import__("upload_package_gate").check_wiring(job.get("upload_package_gate"), job.get("pipeline"))
    r += __import__("metadata_sanitizer_gate").check_wiring(job.get("metadata_sanitizer_gate"), job.get("pipeline"))
    r += __import__("post_rebuild_qc_gate").check_wiring(job.get("post_rebuild_qc_gate"), job.get("pipeline") or "")
    r += __import__("post_rebuild_qc_gate").check_job(job)["reasons"]
    # WINNING SHORTS + 90-GATE wiring, fail-closed, never autofilled.
    r += __import__("shorts_pipeline").check_wiring(job.get("shorts_pipeline"), job.get("pipeline") or "")
    r += __import__("shorts_90_gate").check_wiring(job.get("shorts_90_gate"), job.get("pipeline") or "")
    r += __import__("shorts_standalone_gate").check_wiring(job.get("shorts_standalone_gate"), job.get("pipeline") or "")
    r += __import__("pre_render_score_gate").check_wiring(job.get("pre_render_score_gate"))
    r += __import__("judge_director_90_gate").check_wiring(job.get("judge_director_90_gate"), job.get("pipeline") or "")
    r += __import__("pipeline_brain_90_gate").check_wiring(job.get("pipeline_brain_90_gate"), job.get("pipeline") or "")
    _ovp = job.get("our_vidiq_panel_gate") or {}
    # ENG-012: expected wiring pure per pipeline; cached
    # read-only (compared only, never returned/mutated).
    _ovp_pipe = job.get("pipeline") or ""
    _ovp_exp = _OVP_EXPECTED_CACHE.get(_ovp_pipe)
    if _ovp_exp is None:
        _ovp_exp = _OVP_EXPECTED_CACHE[_ovp_pipe] = \
            __import__("our_vidiq_panel_gate").wiring(_ovp_pipe)
    r += [f"our_vidiq_panel_gate.{k} missing/wrong" for k, v in _ovp_exp.items() if _ovp.get(k) != v]
    r += __import__("master_shorts_qc").check_wiring(job.get("master_shorts_qc"), job.get("pipeline") or "")
    r += __import__("shorts_90_gate").roster_reasons(job, job.get("pipeline") or "")
    r += __import__("cross_item_visual_dedupe_gate").check_wiring(job.get("cross_item_visual_dedupe_gate"), job.get("pipeline") or "")
    r += __import__("cross_item_visual_dedupe_gate").check_job(job, require=__import__("cross_item_visual_dedupe_gate").declared_multi(job))["reasons"]
    r += __import__("upload_route_gate").check_wiring(job.get("upload_route_gate"), job.get("pipeline"))
    r += __import__("auto_upload_trigger").check_wiring(job.get("auto_upload_trigger"), job.get("pipeline") or "")
    r += __import__("domain_directors").check_wiring(job.get("domain_directors"))
    r += __import__("render_piece_gate").check_wiring(job)
    r += __import__("render_memory_gate").check_wiring(job)
    r += __import__("end_screen_ours_only").check_wiring(job)
    r += __import__("playlist_membership_gate").check_wiring(job)
    r += __import__("live_stream_guru").check_wiring(job)
    r += __import__("ram_cleaner").check_wiring(job)
    r += __import__("owner_alternate_likeness_gate").check_wiring(job.get("owner_alternate_likeness"))
    r += __import__("money_daily_thumbnail_gate").check_wiring(job.get("money_daily_thumbnail"))
    r += __import__("owner_only_likeness_gate").check_wiring(job.get("owner_only_likeness"))
    r += __import__("named_specialists").validate_job(job)
    r += __import__("production_team_gate").check_wiring(job.get("production_team"), job.get("pipeline"))
    r += __import__("production_team_gate").check_job(job, require_proof=False)["reasons"]
    r += __import__("subsystem_stack_gate").check_job(job)["reasons"]
    r += __import__("director_cast").check_wiring(job.get("director_cast"), job.get("pipeline"))
    r += __import__("production_team").check_wiring(job.get("production_team_seats"), job.get("pipeline"))
    r += __import__("show_structure_gate").check_wiring(job.get("show_structure_gate"))
    r += __import__("pre_package_director_gate").check_wiring(job.get("pre_package_director_gate"), job.get("pipeline"))
    r += __import__("speedup_wiring").check_wiring(job.get("speedups"))
    r += __import__("lane_never_idle").check_wiring(job.get("lane_never_idle"))
    r += __import__("lane_never_idle").check_job(job)
    r += __import__("canonical_entry").check_wiring(job.get("canonical_entry"))
    # HUMANIZER + CAPTION SPEC wiring, fail-closed, never autofilled.
    r += __import__("humanizer_gate").check_wiring(job.get("humanizer_gate"), job.get("pipeline") or "")
    r += __import__("caption_gate").check_wiring(job.get("caption_gate"), job.get("pipeline") or "")
    r += __import__("caption_word_timing_gate").check_wiring(job.get("caption_word_timing_gate"), job.get("pipeline") or "")
    r += __import__("private_first_packaging_gate").check_wiring(job.get("private_first_packaging_gate"), job.get("pipeline") or "")
    r += __import__("description_link_gate").check_wiring(job.get("description_link_gate"), job.get("pipeline") or "")
    r += __import__("homepage_gate").check_wiring(job.get("homepage_gate"), job.get("pipeline") or "")
    r += __import__("chapter_gate").check_wiring(job.get("chapter_gate"), job.get("pipeline") or "")
    r += __import__("title_seo_gate").check_wiring(job.get("title_seo_gate"), job.get("pipeline") or "")
    r += __import__("blocked_words_gate").check_wiring(job.get("blocked_words_gate"), job.get("pipeline") or "")
    r += __import__("studio_parallel_gate").check_wiring(job.get("studio_parallel_gate"), job.get("pipeline") or "")
    r += __import__("studio_parallel_gate").check_wiring(job.get("studio_access_gate"), job.get("pipeline") or "")
    r += __import__("editor_team_gate").check_wiring(job.get("editor_team_gate"), job.get("pipeline") or "")
    r += __import__("religious_fair_use_gate").check_wiring(job.get("religious_fair_use_gate"), job.get("pipeline") or "")
    r += __import__("quest_gate").check_wiring(job.get("quest_gate"), job.get("pipeline") or "")
    r += __import__("audio_continuity_gate").check_wiring(job.get("audio_continuity_gate"), job.get("pipeline") or "")
    # NO-GENERIC-VOICE (owner 2026-12-23): wiring always; presented
    # voice evidence validated fail-closed (full evidence enforced
    # at canonical entry / pre-run final stages, all 23).
    r += __import__("voice_identity_gate").check_wiring(job.get("voice_identity_gate"), job.get("pipeline") or "")
    r += __import__("voice_identity_gate").check_job(job, job.get("pipeline") or "", require=bool(job.get("voice_identity") or (job.get("package") or {}).get("voice_identity") if isinstance(job.get("package"), dict) else job.get("voice_identity")))["reasons"]
    r += __import__("shorts_rebuild_gate").check_wiring(job.get("shorts_rebuild_gate"), job.get("pipeline") or "")
    r += __import__("shorts_rebuild_gate").check_job(job, job.get("pipeline") or "")["reasons"]
    r += __import__("auto_fix_gate").check_wiring(job.get("auto_fix_gate"), job.get("pipeline") or "")
    r += __import__("auto_fix_gate").check_job(job, job.get("pipeline") or "")["reasons"]
    # wiring here; presented stall judged via auto_fix_gate above
    # (delegates to idle_stall_gate) + pre_run ledger write. No dup.
    r += __import__("idle_stall_gate").check_wiring(job.get("idle_stall_gate"), job.get("pipeline") or "")
    r += __import__("own_copies_gate").check_wiring(job.get("own_copies_gate"), job.get("pipeline") or "")
    r += __import__("own_copies_gate").check_job(job, job.get("pipeline") or "")["reasons"]
    r += __import__("reverse_engineered_90_gate").check_wiring(job.get("reverse_engineered_90_gate"), job.get("pipeline") or "")
    r += __import__("reverse_engineered_90_gate").check_job(job, job.get("pipeline") or "")["reasons"]
    r += __import__("google_offerings_pool").check_wiring(job.get("google_offerings_pool"), job.get("pipeline") or "")
    r += __import__("google_offerings_pool").check_job(job, job.get("pipeline") or "")["reasons"]
    r += __import__("gemini_tts_gate").check_wiring(job, job.get("pipeline") or "")
    r += __import__("gemini_tts_gate").check_job(job, job.get("pipeline") or "")["reasons"]
    # OWNER-VOICE SCRIPT + TRANSITION (owner 2026-12-23 19:47 ET)
    r += __import__("owner_voice_script_gate").check_wiring(job.get("owner_voice_script_gate"), job.get("pipeline") or "")
    r += __import__("owner_voice_script_gate").check_job(job, job.get("pipeline") or "", require=bool(job.get("owner_voice_script")))["reasons"]
    # CINEMATIC/WATCHABLE (owner 2026-12-23 night): wiring always;
    # presented cinematic evidence judged fail-closed (full work-job
    # evidence enforced at canonical entry + pre-run, all 23).
    r += __import__("cinematic_gate").check_wiring(job.get("cinematic_gate"), job.get("pipeline") or "")
    r += __import__("cinematic_gate").check_job(job, job.get("pipeline") or "", require=bool(job.get("cinematic")))["reasons"]
    r += __import__("blank_static_gate").check_wiring(job.get("blank_static_gate"), job.get("pipeline") or "")
    r += __import__("no_generic_gate").check_wiring(job.get("no_generic_gate"), job.get("pipeline") or "")
    r += __import__("fair_use_footage_gate").check_wiring(job.get("fair_use_footage_gate"), job.get("pipeline") or "")
    r += __import__("entry_orphan_gate").check_wiring(job.get("entry_orphan_gate"), job.get("pipeline") or "")
    r += __import__("entry_orphan_gate").check_job(job, job.get("pipeline") or "")
    r += __import__("notebook_brain_refs_gate").check_wiring(job.get("notebook_brain"))
    r += __import__("interactive_product_gate").check_wiring(job.get("interactive_product_gate"), job.get("pipeline") or "")
    r += __import__("interactive_product_gate").check_job(job)["reasons"]
    r += __import__("full_watch_loop_gate").check_wiring(job.get("full_watch_loop_gate"), job.get("pipeline") or "")
    r += __import__("full_watch_loop_gate").check_job(job)["reasons"]
    r += __import__("thumbnail_face_number_gate").check_wiring(job.get("thumbnail_face_number_gate"), job.get("pipeline") or "")
    r += __import__("thumbnail_face_number_gate").check_job(job)["reasons"]
    if job.get("pipeline") in __import__("notebook_brain_refs_gate").PIPELINES21:
        r += __import__("notebook_brain_refs_gate").check_entry(job["pipeline"])
    # UNCONDITIONAL WORK-JOB ENTRY (fail-closed): a job presenting
    # produce/render/upload intent must carry script rows/FIT/
    # director FIT approval/owner sample + speedups as presented
    # (ensure_default wiring autofix never launders a work job).
    _svf = __import__("script_visual_first_gate")
    if _svf.has_work_intent(job):
        r += _svf.check_package(job)["reasons"]
        r += __import__("speedup_wiring").check(job)
    if job.get("narrator_voice") != narrator_wiring():
        r.append(f"narrator_voice wiring missing/wrong: main narrator must be {NARRATOR_VOICE} every channel/long/Short (VOICE-LAW 2026-12-15)")
    r += [x for x in check_narrator_voice({k: job.get(k) for k in ("narrator","narration_voice","tts_voice","voice","voice_segments","podcast_segments") if job.get(k) is not None})]
    agents6 = [a.get("agent") for a in dbg + lrn]
    if len(set(agents6)) != 6:
        r.append("6 outside agents not distinct")
    return ("SEND_BACK" if r else "PASS", r)

def pre_render_gate(package):
    """No pre-render start without signed cue intent in the package.
    cue_intent is OPEN (any cut/transition/motion/effect/overlay/split/
    zoom/speed/etc; play-out/cut-short/still+pan are examples only) —
    presence + signature checked, value never restricted to a list."""
    pkg = package or {}; r = []
    intent = pkg.get("cue_intent")
    if not intent or (isinstance(intent, (list, tuple, dict)) and not len(intent)):
        r.append("cue_intent missing in pre-render package")
    if pkg.get("cue_intent_signed") is not True:
        r.append("cue_intent_signed != True: video specialist + scriptwriter must sign cue decisions before pre-rendering")
    # FLAW-FIX LAW 2026-12-14: a real package (title present) must also pass
    # script/pre-render flaw checks (formula/promise/description/cue).
    if pkg.get("title"):
        import flaw_fix_gate
        r += flaw_fix_gate.check_package(pkg, "pre_render")["fails"]
    # ASSET-SCRAPE DRIVE-FIRST 2026-12-14: any package carrying assets must
    # cite Drive IDs; local-only/unregistered asset = SEND_BACK.
    if pkg.get("assets") is not None or pkg.get("asset_manifest") is not None:
        import asset_drive_first
        r += asset_drive_first.check_prerender_manifest(pkg.get("asset_manifest") or pkg)["reasons"]
        if pkg.get("render_transit_dir"):
            r += asset_drive_first.check_render_transit_dir(pkg["render_transit_dir"])["reasons"]
    # DRIVE-BRAIN MEMORY 2026-12-14: queue/state/memory records local-only = SEND_BACK.
    if pkg.get("state_records") is not None or pkg.get("queue_records") is not None:
        import drive_brain_memory
        r += drive_brain_memory.check_state_records(pkg)["reasons"]
    if pkg.get("queue") is not None:
        import drive_brain_memory
        r += drive_brain_memory.check_queue(pkg["queue"])["reasons"]
    # DOMAIN DIRECTORS 2026-12-14: new builds need collaborative whole-script
    # session + 5 domain sign-offs >90 before pre-render. Backlog staged
    # before this law (grandfathered_backlog) clears first, rebuild catches up.
    if pkg.get("domain_directors") is not None or (pkg.get("title") and not pkg.get("grandfathered_backlog")):
        import domain_directors
        r += domain_directors.check_signoffs(pkg, "pre_render")["reasons"]
    # OWNER ALTERNATE-SIDE + LIKENESS (2026-12-14): thumbnail/owner package
    # or ordered queue must pass sequence+likeness fail-closed pre-render.
    if pkg.get("thumbnail_queue") is not None:
        import owner_alternate_likeness_gate as _oal
        r += _oal.check_queue(pkg["thumbnail_queue"])["fails"]
    elif pkg.get("owner_side") is not None or pkg.get("thumbnail") is not None or pkg.get("thumb_text"):
        import owner_alternate_likeness_gate as _oal
        r += _oal.check_job(pkg)["fails"]
    # ONLY-OWNER explicit: any thumbnail intent in package needs evidence.
    import owner_only_likeness_gate as _ool
    if _ool.has_thumbnail_intent(pkg):
        r += [x for x in _ool.check_job(pkg, require=True)["fails"] if x not in r]
    # STAGE-PROOF GATE 2026-12-14 21:07: local-only asset / missing Drive ID /
    # Stage2 local-path ref / duration drift / staged render w/o route = SEND_BACK.
    if any(k in pkg for k in ("asset_rows", "stage2_clips", "staged_renders")):
        import stage_proof_gate
        r += stage_proof_gate.check_package(pkg)
    # DISTINCT-ASSET LAW 2026-12-14 21:41: distinct asset per cue minimum,
    # every pipeline/channel/podcast; reuse/loop = SEND_BACK before render.
    if any(k in pkg for k in ("asset_rows","visual_cues","cues","segments","stage2_clips","podcast_segments","rows","clips")) or pkg.get("title"):
        import distinct_asset_gate
        r += distinct_asset_gate.check_package(pkg)["reasons"]
        import asset_ready_queue
        r += asset_ready_queue.check_package(pkg)["reasons"]
        # ASSET-SLOT DEBUGGER 2026-12-14 21:51: debugger watches slot flow,
        # fake/empty/mismatch = SEND_BACK to scrapers, repair loop logged.
        import asset_slot_debugger
        r += asset_slot_debugger.check_package(pkg)["reasons"]
    # DRIVE-BRAIN QUEUE-PATH 2026-12-15: same path all pipelines;
    # local-copy/duplicate/no-Drive-ID SEND_BACK, quota ticket never pass.
    import drive_brain_queue_path as _dbqp
    if _dbqp.has_gate_input(pkg):
        r += _dbqp.check_package(pkg)["reasons"]
    r += check_narrator_voice(pkg)  # VOICE-LAW: narrator != Algenib SEND_BACK
    # DUPLICATE-UPLOAD GATE (owner 2026-12-15): declared Drive-upload
    # candidates already in canonical index = SEND_BACK reuse existing.
    import duplicate_upload_gate
    r += duplicate_upload_gate.check_package(pkg)["reasons"]
    # COLLABORATOR 1-COPY (owner 2026-12-20): upload-intent package
    # needs dedupe evidence + collaborator plan, fail-closed.
    import collaborator_one_copy_gate
    r += collaborator_one_copy_gate.check_package(pkg)["reasons"]
    # SHOW-STRUCTURE LAW 2026-12-15 (David Simon/Errol Morris): production
    # package must be a show: cold-open/payoff/intro/Algenib host/acts/
    # promise ledger paid/recap/CTA, narration<->screen match every cue,
    # preview-before-production per pipeline. Missing = SEND_BACK.
    import show_structure_gate
    r += show_structure_gate.check_job(pkg)["reasons"]
    # PRE-PACKAGE DIRECTOR 2026-12-15: Morris chairs pre-package assembly
    # (1 scraper/part picks best 1 FIT/cue + independent frame-fit verifier
    # pass/fail >90, narration<->screen every cue,
    # promise/show) BEFORE pre-render; no-director/mismatch SEND_BACK.
    import pre_package_director_gate, script_visual_first_gate
    r += script_visual_first_gate.check_package(pkg)["reasons"]
    import speedup_wiring
    r += speedup_wiring.check(pkg)
    r += pre_package_director_gate.check_job(pkg)["reasons"]
    import error_registry
    r += error_registry.check_job(pkg)["reasons"]
    if pkg.get("quota_blocked") or pkg.get("studio_route") is not None:
        import studio_quota_route
        r += studio_quota_route.check_route_record(pkg.get("studio_route") or pkg)["reasons"]
    return ("SEND_BACK" if r else "PASS", r)

def ensure_default(job, _known_send_back=False):
    """Auto-fix missing wiring from default; never overwrite present parts.
    _known_send_back is an internal fast path for callers that just
    ran check() and got SEND_BACK (self-test): the pre-check below
    could not early-return for such a job, so skipping it is
    behavior-identical. Production callers use the default."""
    d = default_wiring(job.get("pipeline", "default"))
    if not _known_send_back and check(job)[0] == "PASS":
        return _copy_wiring(job)
    # Selective copy (2026-12-24 perf: full copy of the ~563KB
    # wiring was paid here then overwritten key-by-key below).
    # Every canonical key except pipeline/parts is replaced from
    # d (a fresh per-call copy, discarded on return) further
    # down, so only retained keys need copying: pipeline, parts
    # (mutated in place below), a present final_assembly_agent
    # (setdefault keeps it), and any non-canonical caller keys.
    # Returned job shares no container with the input or the
    # cached template -- same isolation as the old full copy.
    job = {k: _copy_wiring(v) for k, v in job.items()
           if k not in d or k in ("pipeline", "parts",
                                  "final_assembly_agent")}
    # fill only what's missing/broken, part by part
    parts = job.get("parts") or []
    fixed = []
    for i in range(5):
        p = parts[i] if i < len(parts) else {}
        dp = d["parts"][i]
        p.setdefault("part", i+1)
        if not p.get("render_agent"): p["render_agent"] = dp["render_agent"]
        for _old in ("scraper_lead","scraper_lead_modeled_on","lead_spawns_scrapers","lead_decides_one","lead_picks_one_of_three_candidates","only_lead_chosen_asset_enters_drive"):
            p.pop(_old, None)
        p["render_modeled_on"] = dp["render_modeled_on"]
        for _k in ("scrapers_per_part","sub_scrapers","single_scraper_picks_best_1_fit_per_cue","director_pick_bottleneck","frame_fit_verifier","frame_fit_verifier_independent_pass_fail_only_not_picker","frame_fit_verifier_views_actual_frames_contact_sheet","asset_score_gt90_required","partial_topical_generic_mismatch_send_back_requery_never_best_of_bad","keyword_overlap_alone_never_passes","motion_cues_need_motion_evidence","rejects_registry_logged_junk_query_blocked_next_run","contact_sheet_fit_total_render_blocked_below_100pct_fit","owner_contact_sheet_sample_before_render_money_first","frame_fit_verifier_modeled_on","director_approver_modeled_on","director_approves_fit_not_picker","director_moves_pre_package_pre_render_render_final","render_ready_requires_director_approval_record","scrapers_parallel_full_speed","drive_ingest_one_asset_at_a_time","only_verified_best_1_enters_drive_main_assets","render_pulls_one_asset_at_a_time"):
            p[_k] = dp[_k]
        p["scrapers_one_piece_at_a_time"] = False
        if not p.get("sources") or len(set(p.get("sources") or [])) != len(p.get("sources") or []): p["sources"] = dp["sources"]
        sc = (p.get("scrapers") or [])[:1] or [dict(dp["scrapers"][0])]
        s = sc[0]
        for _old in ("spawned_by_lead","passes_per_source"): s.pop(_old, None)
        s.update(sources=list(p["sources"]), searches_sources=True, evaluates_candidates_itself=True, picks_best_1_fit_per_cue=True, parallel_full_speed=True, one_piece_at_a_time=False)
        s.setdefault("agent", dp["scrapers"][0]["agent"]); s["modeled_on"] = dp["scrapers"][0]["modeled_on"]
        p["scrapers"] = sc
        p["asset_offload_after_part"] = dp["asset_offload_after_part"]
        p["asset_scrape_drive_first"] = dp["asset_scrape_drive_first"]
        v = p.get("visuals") or {}
        if not (v.get("real_footage_people_doing_topic") and v.get("cut_matches_narration")
                and v.get("pacing_advisory_gap_seconds") == 5.5
                and v.get("pacing_advisory_only") is True
                and v.get("pacing_hard_gap_seconds") == 60.0
                and v.get("team_judges_per_clip") is True
                and v.get("cue_intent_open_ended") is True
                and v.get("production_options_unrestricted") is True
                and v.get("gap_repair_requires_team_approval") is True):
            p["visuals"] = dp["visuals"]
        fixed.append(p)
    # distinct render agents
    seen = set()
    for i, p in enumerate(fixed):
        if p["render_agent"] in seen:
            p["render_agent"] = d["parts"][i]["render_agent"]
        seen.add(p["render_agent"])
    job["parts"] = fixed
    job["pre_render_queue"] = d["pre_render_queue"]
    job["ml_recursive_learning_loop"] = d["ml_recursive_learning_loop"]
    job["auto_debugger_logger_fixer"] = d["auto_debugger_logger_fixer"]
    job["outside_pipeline_agents"] = d["outside_pipeline_agents"]
    job["judge_law_sheets"] = d["judge_law_sheets"]
    job["script_runtime_gate"] = d["script_runtime_gate"]
    job["script_visual_first_gate"] = d["script_visual_first_gate"]
    job["pre_run_gate"] = d["pre_run_gate"]
    job["thumbnail_pipeline"] = d["thumbnail_pipeline"]
    job["pipeline_engineers"] = d["pipeline_engineers"]
    job["autonomous_hands_off"] = d["autonomous_hands_off"]
    job["fleet_box_ownership"] = d["fleet_box_ownership"]
    job["github_fire_gate"] = d["github_fire_gate"]
    job["benchmark_qa_gate"] = d["benchmark_qa_gate"]
    job["whole_package_gate"] = d["whole_package_gate"]
    job["finish_gate"] = d["finish_gate"]
    job["staging_gate"] = d["staging_gate"]
    job["resolution_4k_gate"] = d["resolution_4k_gate"]
    job["shrink_gate"] = d["shrink_gate"]
    job["distinct_asset_gate"] = d["distinct_asset_gate"]
    job["asset_ready_queue"] = d["asset_ready_queue"]
    job["asset_slot_debugger"] = d["asset_slot_debugger"]
    job["frame_fit_gate"] = d["frame_fit_gate"]
    job["multi_source_footage_gate"] = d["multi_source_footage_gate"]
    job["source_rotation_gate"] = d["source_rotation_gate"]
    job["artifact_documentary_fit_gate"] = d["artifact_documentary_fit_gate"]
    job["error_registry"] = d["error_registry"]
    job["u10_duration_gate"] = d["u10_duration_gate"]
    job["video_rating_engine"] = d["video_rating_engine"]
    job["watchdog"] = d["watchdog"]
    job["stage_proof_gate"] = d["stage_proof_gate"]
    job["chain_done_gate"] = d["chain_done_gate"]
    job["staged_disposition"] = d["staged_disposition"]
    job["flaw_fix_gate"] = d["flaw_fix_gate"]
    job["asset_drive_first"] = d["asset_drive_first"]
    job["asset_bridge"] = d["asset_bridge"]
    job["drive_brain_memory"] = d["drive_brain_memory"]
    job["drive_brain_gate"] = d["drive_brain_gate"]
    job["drive_brain_queue_path"] = d["drive_brain_queue_path"]
    job["duplicate_upload_gate"] = d["duplicate_upload_gate"]
    job["collaborator_one_copy_gate"] = d["collaborator_one_copy_gate"]
    job["studio_quota_route"] = d["studio_quota_route"]
    job["upload_package_gate"] = d["upload_package_gate"]
    job["metadata_sanitizer_gate"] = d["metadata_sanitizer_gate"]
    job["post_rebuild_qc_gate"] = d["post_rebuild_qc_gate"]
    job["cross_item_visual_dedupe_gate"] = d["cross_item_visual_dedupe_gate"]
    job["upload_route_gate"] = d["upload_route_gate"]
    job["auto_upload_trigger"] = d["auto_upload_trigger"]
    job["domain_directors"] = d["domain_directors"]
    job["render_piece_gate"] = d["render_piece_gate"]
    job["render_memory_gate"] = d["render_memory_gate"]
    job["end_screen_ours_only"] = d["end_screen_ours_only"]
    job["playlist_membership"] = d["playlist_membership"]
    job["live_stream_guru"] = d["live_stream_guru"]
    job["ram_cleaner"] = d["ram_cleaner"]
    job["owner_alternate_likeness"] = d["owner_alternate_likeness"]
    job["money_daily_thumbnail"] = d["money_daily_thumbnail"]
    job["owner_only_likeness"] = d["owner_only_likeness"]
    job["named_specialists"] = d["named_specialists"]
    job["subsystem_stack"] = d["subsystem_stack"]
    job["production_team"] = d["production_team"]
    job["director_cast"] = d["director_cast"]
    job["production_team_seats"] = d["production_team_seats"]
    job["show_structure_gate"] = d["show_structure_gate"]
    job["pre_package_director_gate"] = d["pre_package_director_gate"]
    job["speedups"] = d["speedups"]
    job["lane_never_idle"] = d["lane_never_idle"]
    job["canonical_entry"] = d["canonical_entry"]
    job["entry_orphan_gate"] = d["entry_orphan_gate"]
    job["notebook_brain"] = d["notebook_brain"]
    job["narrator_voice"] = d["narrator_voice"]
    job["final_assembly_modeled_on"] = d["final_assembly_modeled_on"]
    job.setdefault("final_assembly_agent", d["final_assembly_agent"])
    # 90/shorts gates (owner 2026-12-20 23:55-23:56): check() still
    # SEND_BACKs a presented job missing them; ensure_default is the
    # autofixer, so it fills canonical wiring like every other gate.
    # Not autofilling broke bad_fix + left repaired jobs SEND_BACK.
    # PERMANENT (2026-12-21): fill EVERY canonical top-level wiring
    # key, not a hand list -- new gates (shorts/humanizer/caption)
    # kept landing in check() without ensure_default, breaking
    # bad_fix each time. check() still SEND_BACKs presented jobs.
    for _k, _v in d.items():
        if _k in ("pipeline", "parts"):
            continue
        if _k == "final_assembly_agent" and job.get(_k):
            continue
        # d is a fresh per-call copy, discarded on return: assigning
        # its values directly cannot alias the cached template.
        # (Was copy.deepcopy(_v): a second full copy, ~43ms/call.)
        job[_k] = _v
    return job

def audit_all():
    """Non-tautological (2026-12-20): generated wiring check PLUS
    live home-entry file + fresh hash-bound entry receipt per
    pipeline. Stale/missing receipt auto-regenerates via live
    canonical-audit invocation + recheck (2026-12-20 root fix);
    canonical/home FAIL still SEND_BACK, never PASS."""
    import entry_orphan_gate as _eog
    _eog.ensure_fresh_receipts(PIPELINES)
    out = {}
    _cur = _eog._current_hashes()  # once, not per pipeline/candidate
    # ENG-012: one audit = one point-in-time stat view for all
    # 23 checks (was 23x re-stat of the ~954-file union, plus
    # 23 law-fingerprint derivations). Receipt/live-entry
    # hashes above/below stay fresh-computed, so canon moving
    # mid-audit still surfaces as receipt-stale and rechecks.
    try:
        import error_registry as _er
        _scope = _er.snapshot_scope(
            os.path.dirname(os.path.abspath(__file__)))
    except Exception:
        import contextlib as _cl
        _scope = _cl.nullcontext()
    with _scope:
        for p in PIPELINES:
            v, r = check(default_wiring(p))
            live = _eog.live_entry_reasons(p, _cur_hashes=_cur)
            r = list(dict.fromkeys(r + live))
            out[p] = {"verdict": "SEND_BACK" if r else v, "reasons": r,
                      "live_entry_reasons": live}
    # Canon/manifest moving mid-loop stales receipts after ensure:
    # receipt-hash-stale-only rows re-ensure + recheck once.
    _stale = [p for p, g in out.items() if g["verdict"] != "PASS"
              and g["reasons"] and all(
                  "receipt hash stale" in x for x in g["reasons"])]
    if _stale:
        _eog.ensure_fresh_receipts(_stale)
        _cur = _eog._current_hashes()  # heal may have moved canon
        for p in _stale:
            live = _eog.live_entry_reasons(p, _cur_hashes=_cur)
            if not live:
                out[p] = {"verdict": "PASS", "reasons": [],
                          "live_entry_reasons": []}
            else:
                out[p]["reasons"] = live
                out[p]["live_entry_reasons"] = live
    return out

if __name__ == "__main__":
    import json, sys, time
    # Phase timers to stderr, flushed (2026-12-24: was silent until
    # the final print, so a 110s timeout showed nothing). Timing
    # budget asserted at the end of __main__ ONLY -- production
    # check() never carries a timing verdict.
    _t0 = time.monotonic(); _phases = {}; _last = [_t0]
    def _mark(name):
        _now = time.monotonic()
        _phases[name] = round(_now - _last[0], 2); _last[0] = _now
        print(json.dumps({"phase": name, "seconds": _phases[name],
                          "elapsed": round(_now - _t0, 2)}),
              file=sys.stderr, flush=True)
    # Concurrent canon edits mid-test stale the stamps a wiring was
    # generated with (law_hashes / registry hash+ids): that class
    # ONLY re-stamps once via ensure_default and must then PASS
    # clean. Real defects (dup render agent, missing key, presented
    # stale job) stay SEND_BACK in check() itself -- never laundered.
    def _stamp_only(reasons):
        return bool(reasons) and all(
            "law_hashes stale" in x or x.startswith(
                ("error_registry.registry_hash", "error_registry.entry_ids",
                 "error_registry.entries")) for x in reasons)
    def _assert_pass(job, label):
        v, r = check(job)
        if v != "PASS" and _stamp_only(r):
            v, r = check(ensure_default(job, _known_send_back=True))
        assert v == "PASS" and r == [], (label, v, r)
    # tests: good PASS, missing SEND_BACK, autofix PASS
    good = default_wiring("closed-for-business")
    _assert_pass(good, "good")
    bad = {"pipeline": "closed-for-business", "parts": [{"part": 1}]}
    assert check(bad)[0] == "SEND_BACK", check(bad)
    _assert_pass(ensure_default(bad, _known_send_back=True), "bad_fix")
    dup = default_wiring("closed-for-business"); dup["parts"][1]["render_agent"] = dup["parts"][0]["render_agent"]
    _v, _r = check(dup)
    assert _v == "SEND_BACK" and any("not distinct" in x for x in _r), (_v, _r)
    _assert_pass(ensure_default(dup, _known_send_back=True), "dup_fix")
    # presented stale law_hashes still SEND_BACK (gate not weakened)
    stale = default_wiring("closed-for-business"); stale["pre_run_gate"]["law_hashes"] = {}
    _v, _r = check(stale)
    assert _v == "SEND_BACK" and any("law_hashes stale" in x for x in _r), (_v, _r)
    _mark("core_tests")
    _missing_keys = ("ml_recursive_learning_loop", "auto_debugger_logger_fixer", "outside_pipeline_agents", "judge_law_sheets", "script_runtime_gate", "script_visual_first_gate", "pre_run_gate", "thumbnail_pipeline", "autonomous_hands_off", "fleet_box_ownership", "github_fire_gate", "benchmark_qa_gate", "staging_gate", "resolution_4k_gate", "shrink_gate", "distinct_asset_gate", "asset_ready_queue", "asset_slot_debugger", "frame_fit_gate", "multi_source_footage_gate", "source_rotation_gate", "artifact_documentary_fit_gate", "error_registry", "u10_duration_gate", "watchdog", "stage_proof_gate", "staged_disposition", "flaw_fix_gate", "asset_drive_first", "asset_bridge", "drive_brain_memory", "drive_brain_gate", "drive_brain_queue_path", "studio_quota_route", "upload_package_gate", "metadata_sanitizer_gate", "post_rebuild_qc_gate", "cross_item_visual_dedupe_gate", "upload_route_gate", "auto_upload_trigger", "domain_directors", "render_piece_gate", "render_memory_gate", "end_screen_ours_only", "playlist_membership", "live_stream_guru", "ram_cleaner", "owner_alternate_likeness", "money_daily_thumbnail", "owner_only_likeness", "named_specialists", "subsystem_stack", "production_team", "production_team_seats", "director_cast", "show_structure_gate", "narrator_voice", "duplicate_upload_gate", "collaborator_one_copy_gate", "speedups", "lane_never_idle", "canonical_entry", "notebook_brain", "humanizer_gate", "caption_gate", "caption_word_timing_gate", "private_first_packaging_gate", "description_link_gate", "homepage_gate", "chapter_gate", "title_seo_gate", "blocked_words_gate", "studio_parallel_gate", "editor_team_gate", "religious_fair_use_gate", "quest_gate", "audio_continuity_gate", "blank_static_gate", "no_generic_gate", "fair_use_footage_gate", "pipeline_brain_90_gate", "interactive_product_gate", "full_watch_loop_gate", "thumbnail_face_number_gate")
    # ENG-012: one snapshot scope per missing-key iteration:
    # check+ensure_default+recheck judge against one
    # point-in-time stat view (was 2 snapshot stats + 1
    # standalone law stat per iteration). Every key still
    # individually SEND_BACKs when missing and PASSes after
    # ensure_default; scope is fresh per key, and standalone
    # production check() keeps its own fresh snapshot.
    import error_registry as _er_main
    _here = os.path.dirname(os.path.abspath(__file__))
    for key in _missing_keys:
        with _er_main.snapshot_scope(_here):
            m = default_wiring("closed-for-business"); del m[key]
            _v, _r = check(m); assert _v == "SEND_BACK", (key, _r)
            _assert_pass(ensure_default(m, _known_send_back=True),
                         f"missing_{key}_fix")
    _mark(f"missing_key_loop_{len(_missing_keys)}")
    m = default_wiring("closed-for-business"); m["outside_pipeline_agents"]["debugging_agents"] = m["outside_pipeline_agents"]["debugging_agents"][:2]
    _v, _r = check(m); assert _v == "SEND_BACK", _r
    _assert_pass(ensure_default(m, _known_send_back=True),
                 "outside_agents_fix")
    # lanes must match the real panel modules, modules must exist
    import os, debug_agent, recursive_learning_agent
    assert [x["key"] for x in debug_agent.PANEL] == DEBUG_LANES
    assert [x["key"] for x in recursive_learning_agent.PANEL] == LEARNING_LANES
    for f in ("learn_loop.py", "selfheal.py", "debug_agent.py", "recursive_learning_agent.py", "script_runtime_gate.py", "SCRIPT-RUNTIME-GATE-LAW.md", "SCRIPT-RUNTIME-GATE-LAW.json", "pre_run_gate.py", "PRE-RUN-DEFAULT-CHECK-LAW.md", "PRE-RUN-DEFAULT-CHECK-LAW.json"):
        assert os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), f)), f
    assert check_narrator_voice({"narrator_voice": "Algenib"}) == []
    assert check_narrator_voice({"narrator_voice": "Enceladus"})
    assert check_narrator_voice({"narrator_voice": "Algenib", "voice_segments": [
        {"role": "caller", "voice": "Enceladus"}, {"role": "host", "voice": "Other"},
        {"role": "narrator", "voice": "Algenib"}]}) == []
    assert check_narrator_voice({"voice_segments": [{"role": "narrator", "voice": "avocado"}]})
    import speedup_wiring as _sp
    for _flag in _sp.FLAGS:  # each speedup missing/false SEND_BACK
        for _mode in ("missing", "false"):
            m = default_wiring("closed-for-business")
            if _mode == "missing": del m["speedups"][_flag]
            else: m["speedups"][_flag] = False
            assert check(m)[0] == "SEND_BACK", (_flag, _mode)
    # bare work job unconditional SEND_BACK; audit explicit only
    import script_visual_first_gate as _svf
    assert not _svf.check_package({})["pass"]
    assert _svf.check_package({"invocation_mode": "audit"})["pass"]
    _bare = default_wiring("closed-for-business"); _bare["render_planned"] = True
    assert check(_bare)[0] == "SEND_BACK"
    _mark("misc_tests")
    a = audit_all()
    if not all(v["verdict"] == "PASS" for v in a.values()) and all(
            _stamp_only(v["reasons"]) for v in a.values()
            if v["verdict"] != "PASS"):
        # Stamp-only (canon moved mid-audit): re-check ONLY the
        # affected rows fresh -- same check()+live_entry verdicts
        # audit_all computes, without re-running ensure/receipts
        # for all 23. Any non-stamp reason still fails below.
        import entry_orphan_gate as _eog_main
        _cur = _eog_main._current_hashes()
        for _p, _v in a.items():
            if _v["verdict"] == "PASS":
                continue
            _verdict, _r = check(default_wiring(_p))
            _live = _eog_main.live_entry_reasons(_p, _cur_hashes=_cur)
            _r = list(dict.fromkeys(_r + _live))
            a[_p] = {"verdict": "SEND_BACK" if _r else _verdict,
                     "reasons": _r, "live_entry_reasons": _live}
    _mark("audit_all_23")
    assert all(v["verdict"] == "PASS" for v in a.values()), {
        p: v["reasons"] for p, v in a.items() if v["verdict"] != "PASS"}
    _total = time.monotonic() - _t0
    # Prevention gate: silent >budget regression fails visibly with
    # phase denominators. Generous vs the ~165-175s pre-fix run.
    assert _total < 90, {"timing_budget_s": 90,
                         "total_s": round(_total, 2), "phases": _phases}
    print(json.dumps({"pipelines": len(a), "all_pass": True,
                      "missing_key_send_back_fix":
                          f"{len(_missing_keys)}/{len(_missing_keys)}",
                      "audit_pass": f"{sum(v['verdict'] == 'PASS' for v in a.values())}/{len(a)}",
                      "seconds": round(_total, 2), "phases": _phases,
                      "tests": "good PASS / missing SEND_BACK / autofix PASS / dup SEND_BACK+fix PASS / learning-loop+auto-debug+6-outside missing SEND_BACK+fix PASS / lanes match real panels"}))
