#!/usr/bin/env python3
# Checks that every gap in the patches/kytyps5/ numbering sequence is intentional.
# Intentional gaps: numbers that upstream KytyPS5 absorbed before they were added here.
KNOWN_GAPS = {22, 29, 30}  # Covered by upstream 93cce66; see commit 8b2a6ef.

import os, re, sys

d = sys.argv[1] if len(sys.argv) > 1 else "patches/kytyps5"
nums = set()
for name in os.listdir(d):
    m = re.match(r"^(\d{4})-", name)
    if m:
        nums.add(int(m.group(1)))

if not nums:
    print(f"No patches found in {d}"); sys.exit(1)

lo, hi = min(nums), max(nums)
unexpected = []
for n in range(lo, hi + 1):
    if n not in nums and n not in KNOWN_GAPS:
        unexpected.append(n)

if unexpected:
    print(f"Unexpected gap(s) in patch numbering: {unexpected}")
    print(f"If intentional, add to KNOWN_GAPS in {__file__}")
    sys.exit(1)

known_present = KNOWN_GAPS & nums
if known_present:
    print(f"Patches listed as KNOWN_GAPS are present: {known_present}")
    print(f"Remove them from KNOWN_GAPS in {__file__}")
    sys.exit(1)

print(f"Patch numbering OK: {len(nums)} patches, {len(KNOWN_GAPS)} intentional gap(s) ({sorted(KNOWN_GAPS)}).")
