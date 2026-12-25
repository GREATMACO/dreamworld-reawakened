"""Patches to the original SWFs for various bugfixes or improvements.

- substitutions.py: find-and-replace patches for JS/HTML/CSS.
- swf_patches.py: the ActionScript patches for the SWFs.
- frame_guard.py: the bytecode patch for every mini game SWF.
- ffdec.py: applies the above to the SWFs with ffdec and caches the results in patches/.
"""
from utils.patching.ffdec import get_patched_swf, prewarm
from utils.patching.frame_guard import drop_bitmap_caches, guard_gotos
from utils.patching.substitutions import apply_substitutions
from utils.patching.swf_patches import SWF_PATHS

__all__ = ["SWF_PATHS", "apply_substitutions", "drop_bitmap_caches", "get_patched_swf", "guard_gotos", "prewarm"]
