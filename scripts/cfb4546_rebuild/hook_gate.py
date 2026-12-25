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
