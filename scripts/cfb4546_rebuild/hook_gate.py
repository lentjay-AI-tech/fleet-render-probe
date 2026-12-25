"""Ep46 loop25 hook gate (run51743615775).

Root: post-render t2-storefront gate failed seen='man on phone indoors'
after vision 984/984 fit. Cue1 (1.7-3.94s, covers t=2) was CaseofSp1940#6
vision_seen='man on telephone in office' with verdict 'fit': generic CLIP
counted office as good, generic vision prompt counted chapter-setting as
fit, BADCLASS only applied on mismatch/bad, and reassign tiers dropped the
hook topic filter (cue2 landed street crowd). The t2 gate criteria were
never enforced before render. This module is the single deterministic
classifier: a hook cue (0-2) is fit only if the judged midpoint frame's
seen text affirmatively shows a storefront exterior and no disqualifier.
"""
import re

HOOK_TOPICS = ("pharmacy", "store", "closing", "shelf")

_STOREFRONT = re.compile(
    r"storefront|shopfront|store front|shop front|drugstore exterior|"
    r"pharmacy exterior|store exterior|shop exterior|"
    r"exterior of (?:a |the )?(?:drugstore|pharmacy|store|shop)",
    re.I,
)
_DISQUALIFY = re.compile(
    r"telephone|phone|office|archive|interior|inside|counter|shelves|aisle|"
    r"crowd|traffic|painting|talking|interview|cartoon|animated|animation|"
    r"title card|text overlay|blank|black screen|dark frame|kitchen|"
    r"living room|bedroom|dining|classroom|factory|industrial|grave|"
    r"cemetery|document|certificate|close ?up|portrait",
    re.I,
)


def is_hook_storefront(seen):
    """True only for an affirmative storefront-exterior seen, no disqualifier."""
    s = str(seen or "")
    return bool(_STOREFRONT.search(s)) and not _DISQUALIFY.search(s)


def hook_verdict(ci, verdict, seen):
    """Loop29 (51796893095): pinned hook cues get NO exemption.

    Cue2 was pinned 97224...#19 by exact-frame preflight, generic vision
    then called it fit / 'drugstore interior with signage', the pinned
    exemption skipped the override, and the pre-render hook assert fired
    only after 32 rounds. A hook fit without affirmative storefront seen
    is bad for every cue 0-2, pinned or not; partition_bad then reruns
    the pin loop excluding that window instead of asserting at the end.
    """
    if ci < 3 and verdict == "fit" and not is_hook_storefront(seen):
        return "bad"
    return verdict
