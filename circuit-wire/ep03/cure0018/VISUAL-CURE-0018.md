# VISUAL-CURE-0018 — THE CIRCUIT WIRE ep03-eta-rl (Ken Burns, visuals/FIT ONLY)
Owner go 2026-12-27 00:18 ET waives ONLY canonical 1061 + duration 588.370s≠600s for ep03.
Prior final sha256 0b2720c1b14184d269a51a2c76bc3246c108374126e3bd88308ff7980b51c94a run 52046659816.
Read: RENDER-GO-2139, JUDGE-GO-THELMA-2139 (FIT89/ret88/credits93), JUDGE-GO-VARDA-2139
(FIT87/ret88/credits89), JUDGE-2300 (FIT89), WATCHDOG-2300. No render/upload/post/delete/spend/send.

## Verdict: NO_FIRE 00:30 ET — cure plan ready, slot mathematically dead
Clock: seat start 00:19 ET, last slot 00:30, expiry 00:41:41 ET. Prior render run
52046659816 took ~29.6 min (02:49:29Z→03:19:04Z) + fresh literal full-watch 3-judge
≥9.8 min watch alone. Even dispatch at 00:19 → final ~00:49 > expiry 00:41. Render-ready
in time: 0/1. Do NOT dispatch dedupe re-render for ep03; story dead after 00:41:41 ET.
Cure below is the ready segment plan for exactly 1 dedupe-first re-render IF owner re-anchors
story/slot; scores NOT claimed — rebuild = fresh full-watch 3-judge >90 every part.

## Root causes
1. C25: cover band h300 black@0.92, strip top at ~85.4% of 2160 (y≈1845, measured slw
   frame) → margin ~15px + 8% show-through = collision with burned caption.
2. C31: yMUO logo in-scene at 0/25/35/40s frames, absent 5/10/15s; C31@35 all-logo,
   C13@5 speed1.25 consumes to 23.6s into logo return. Uncredited OmniSimulate branding.
3. C17/C18: only clean GPU/rack source on disk is NVIDIA 854x480 vendor animation;
   alternatives worse (reuters-racks: people + tweet screenshot @9s; datacenter:
   COURTESY/AFP bug + crowd). Defect = unlabeled animation + full-frame 480p→4K upscale.
4. Taskbar/sim-UI C08/C33 (EWaB) C34/C35 (8mor) + DreamLabs branding C14/C23/C24:
   full-frame pad magnifies UI; no inset framing, no literal card to carry the line.
5. Generic arms/retention88: headline 0–4.5s only, then 10–17s unchanging sim;
   literal numbers (cards) existed only C01/C02/C11/C30.
6. Credits89–93: credit+Archive only first 6s, 52px, translucent boxes over source
   titles; caller lower-thirds clipped over source page layout.

## Cure implemented in code (not rendered) — render/cure0018/build_ep03_cure0018.py
- C25 cover h460 black@1.0 (y1700, 145px margin over strip top); caption band h170
  opaque all 35; headline band black@0.94.
- Blur-fill pillarbox all cues (split bg scale-crop gblur42 darken / fg pad overlay),
  black bars 0; inset framing C17/C18/C31 0.82, C08/C33/C34/C35 0.88 (no crop, no
  watermark removal — logo/UI shrunk in frame, credited).
- C13 WIN (13.0,once) speed 1.144, source 5–18s logo-free (frames 5/10/15 verified);
  C31 credit → "Caio Barros cloth sim / OmniSimulate" (SCRIPT+METADATA triple-sync
  owed before any render — 1 cue).
- C17/C18 on-screen "Vendor animation" label + literal 55GB/server card.
- Literal data cards 19 cues (C04/05/07/09/12/13/16/17/18/19/20/21/22/25/26/27/29/
  32/33) t=5–12s mid-cue rehook; caller cards C14/C23 t=0.3–6s centered opaque.
- Credit + Archive persistent full cue, 56px, opaque boxes.
Filter syntax validated 1-frame testsrc null: FILTER_OK. py_compile OK.
Gate: gate_visual_cure0018.py PASS (opaque bands, C25 cover, blur-fill, persistent
credit, cards 19≥18, vendor labels, caller cards, C13 window, inset, ASS sha bound).

## Denominators
Defect classes cured in plan/code 6/6; cues touched 35/35 (bands/blur/credit) +
cards 19/35 + inset 7/35 + window/credit fix 2/35. Render-ready for 00:30: 0/1
(clock). Remaining before any re-render: SCRIPT/METADATA C31 credit sync 0/1;
frame-scan first/mid/last 35/35 on rendered segments; fresh full-watch 3-judge
>90 every part 0/3; Victor voice/humanizer + audio88 + hook/transitions (other
seats, not waived); C31 logo still present (credited+inset, judge risk);
C17/C18 still vendor animation 480p (labeled+inset, judge risk); taskbar/UI
still present inset (judge risk). Predicted FIT/retention/credits: NOT scored.
