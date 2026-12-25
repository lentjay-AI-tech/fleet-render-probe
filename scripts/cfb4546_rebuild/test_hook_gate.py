"""Loop25 regression: run51743615775 hook seen texts must not pass."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_gate import is_hook_storefront

# Exact failing hook frames from run51743615775 evidence
assert not is_hook_storefront("man working in archive")          # cue0
assert not is_hook_storefront("man on telephone in office")      # cue1, covers t=2
assert not is_hook_storefront("man on phone indoors")            # t2 gate seen
assert not is_hook_storefront("crowd on city street")            # cue2 after reassign
assert not is_hook_storefront("old pharmacy interior counter")
assert not is_hook_storefront("person painting storefront window glass")
assert not is_hook_storefront("")
assert not is_hook_storefront(None)
# Proven storefront windows from same run evidence must pass
assert is_hook_storefront("vintage street pharmacy storefront")
assert is_hook_storefront("old prescription pharmacy storefront")
assert is_hook_storefront("storefront street view")
assert is_hook_storefront("vintage store exterior")
assert is_hook_storefront("historic pharmacy storefront exterior")
print("test_hook_gate PASS 13/13")
