# patches/kytyps5

KytyPS5 patches applied on top of commit `93cce66` by `scripts/build-kyty.sh`.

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
