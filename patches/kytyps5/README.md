# patches/kytyps5

KytyPS5 patches applied on top of commit `d3e3251` (2 December 2026) by `scripts/build-kyty.sh`.

Moved there from `93cce66` (54 upstream commits). Four patches changed with the move:

| Patch | What changed |
|-------|--------------|
| 0002 | Same change, new line positions |
| 0004 | Kept beside upstream's new CLZERO and MONITORX/MWAITX replacements in the instruction patcher |
| 0037 | Its CLZERO emulation is dropped: upstream emulates CLZERO itself now |
| 0055 | The held-button-on-remap fix is dropped: it was upstream `373dc13b`, now in the base |

Patch 0060 (PDEP and PEXT on the PS4's CPU) was added after the move; `tools/jaguar-test` checks it
against the real instructions on a PC.

The play recording the PS4 build is optimized with (`profile/`) was made on the old base. Code
upstream changed since is built without it until a new recording is made (see `scripts/build-kyty.sh`).

## Numbering gaps

Three patch numbers are intentionally absent:

| Number | Reason |
|--------|--------|
| 0022 | Absorbed by upstream `93cce66` before it was merged here |
| 0029 | Absorbed by upstream `93cce66` before it was merged here |
| 0030 | Absorbed by upstream `93cce66` before it was merged here |

This was noted in the commit that moved to `93cce66` (8b2a6ef):
> *"0022, 0029 and 0030 are dropped, upstream covers them."*

`tools/check-patches.py` enforces this list and fails CI on any other gap.
