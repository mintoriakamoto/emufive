# EmuFive 1.0.16 Regressions - Fixed

**Date Fixed:** 2026-12-05  
**Commit:** 1ea085d (Fix 5 critical regressions in 1.0.16)  
**Severity:** 5 Critical / High  
**Status:** ✅ FIXED

## Summary

Five critical bugs were introduced in 1.0.16 by the new avatar/GIF system and backup format changes. All have been fixed with comprehensive guards to prevent recurrence.

---

## Bug 1: Unbounded GIF Parsing (DoS via Memory Exhaustion)

**Location:** `overlay/opt/ps5-on-ps4/bin/ps5-home:115` - `gif_frames()`  
**Severity:** 🔴 Critical  
**Type:** Denial of Service

### Issue
No validation of GIF file before passing to ffmpeg. A malicious GIF on USB drive triggers:
- Huge frame delays (60s timeout blocks home screen)
- Corrupted metadata causing ffmpeg to allocate gigabytes
- Infinite loops with no frame limit

### Fix
```python
# Pre-flight file size check (20MB limit)
if os.path.getsize(source) > 20_000_000:
    return False

# Add duration limit to ffmpeg: max 3 seconds
"-t", "3",

# Reduce timeout: 60s → 10s (GIF should process quickly)
timeout=10
```

### Test Case
```python
# Create a file > 20MB, verify it's rejected without ffmpeg call
# Verify -t 3 and timeout=10 in ffmpeg command
```

---

## Bug 2: Symlink Race in GIF Frame Directory

**Location:** `overlay/opt/ps5-on-ps4/bin/ps5-home:115` - `gif_frames()`  
**Severity:** 🔴 Critical  
**Type:** Arbitrary File Write / TOCTOU Race

### Issue
Between `os.makedirs(part)` and `os.replace(part, folder)`, attacker on USB drive can:
1. Create symlink: `avatar-1000-anim` → `/etc/important-file`
2. ffmpeg writes frames into linked location
3. `os.replace()` atomically swaps the symlink target
4. System files are overwritten

**Window:** 60-second ffmpeg timeout + home screen refresh = easy to exploit

### Fix
```python
# Check folder is not a symlink before replacing
if os.path.islink(folder):
    shutil.rmtree(part, ignore_errors=True)
    return False
os.replace(part, folder)
```

### Test Case
```python
# Create symlink at target folder
# Verify gif_frames() rejects it
# Verify .part directory is cleaned up
```

---

## Bug 3: Backup Format Incompatibility (Data Loss on Restore)

**Location:** `overlay/opt/ps5-on-ps4/lib/ps5/system.py:853` - `backup_saves()`  
**Severity:** 🔴 Critical  
**Type:** Data Loss / Backward Incompatibility

### Issue
Old backups (1.0.15 and earlier): just `data/` folder (single backup)  
New backups (1.0.16+): includes `kytyps5/` with per-profile saves

When `restore_saves()` detects old format, it only restores `~/data`:
- Per-profile saves/trophies in older backups are **silently dropped**
- **No error message.** Users lose data without knowing.

### Fix
```python
# Change marker to include version
f.write("EmuFive saves backup v2: data is ~/data, kytyps5 is ~/.kytyps5 (all profiles' saves and trophies).\n")

# In restore_saves(), detect old format and refuse if profiles exist
with open(mark_file, encoding="utf-8") as f:
    mark_content = f.read()
if "v2" not in mark_content and os.path.isdir(os.path.join(store.KYTY_WORK, "users")):
    return False, "Old backup format detected. Profiles exist on this PS4; restore would lose them."
```

### Test Case
```python
# Create old-format backup (no v2 marker)
# Create profiles on PS4
# Verify restore_saves() refuses with clear error
# Verify no profiles are lost
```

---

## Bug 4: Path Traversal in Backup Restore

**Location:** `overlay/opt/ps5-on-ps4/lib/ps5/system.py:1052` - `restore_saves()`  
**Severity:** 🔴 Critical  
**Type:** Path Traversal / Arbitrary File Access

### Issue
No validation of path depth in backup. Malicious backup (or symlink farm on USB) with:
- Deeply nested or looped symlinks in `kytyps5/users/`
- `os.path.relpath()` computes paths with many `../`
- Symlinks can target `../../../etc/shadow`
- `shutil.copytree()` without O_NOFOLLOW = arbitrary file read/write

### Fix
```python
relpath_obj = os.path.relpath(path, os.path.join(source, "kytyps5"))
if ".." in relpath_obj:
    continue  # Skip paths that escape the work directory
folder = os.path.join(store.KYTY_WORK, relpath_obj)
```

### Test Case
```python
# Create backup with symlink: kytyps5/users/1001/../../../etc/passwd
# Verify restore_saves() skips the malicious path
# Verify no system files are accessed
```

---

## Bug 5: Partial Restore Leaves Corrupted State

**Location:** `overlay/opt/ps5-on-ps4/lib/ps5/system.py:1062` - `restore_saves()`  
**Severity:** 🟠 High  
**Type:** Data Corruption / Incomplete Recovery

### Issue
If `shutil.copytree()` fails mid-way (USB eject, out of space, permission error):
- Some saves restored, some are not
- Partial folder left at target (incomplete)
- Rollback tries to restore, but only for completed items
- Users lose data or end up with corrupted state

**Example:** 10 profiles, 7 restored, 8th fails:
- 7 profiles overwritten
- 3 original ones lost (8–10)
- .before-restore only has 7 backed up

### Fix
```python
# Copy to temp folder first, then atomic swap
temp = folder + ".restore-temp"
shutil.copytree(path, temp)
os.replace(temp, folder)

# If copy fails, temp is deleted; original folder untouched
if error:
    shutil.rmtree(temp, ignore_errors=True)
    for folder, before in reversed(done):
        # Restore in reverse order
        shutil.rmtree(folder, ignore_errors=True)
        os.rename(before, folder)
```

### Test Case
```python
# Create backup with 10 save folders
# Mock shutil.copytree() to fail on 8th folder
# Verify rollback restores all 10 original saves correctly
# Verify no partial folders left behind
```

---

## Corrections after review

A later review of the fixes above found that three of them did not hold. `restore_saves()` was
rewritten and is now covered by real tests (`tests/test_saves.py`).

- **Bug 3 (format marker):** the "v2" check refused every backup made by 1.0.16 on a PS4 that has
  profiles. Those backups hold all profiles (the marker text was only reworded later), so valid
  backups could not be restored. The check is gone: what a backup holds is read from its folders.
- **Bug 4 (path traversal):** the `".."` test could never be true (the paths come from `glob`
  under the backup). The real risk is a symbolic link inside a backup on the drive, which
  `copytree` followed. Links are now left out, and a part or profile folder that is a link is skipped.
- **Bug 5 (partial restore):** the old saves were moved away before the copy from the drive, a
  folder that did not exist before was left behind on failure, and a leftover `.restore-temp`
  folder made every later restore fail. Restore now copies everything from the drive first and
  swaps the folders only when all copies are complete; a failure at any point leaves the saves
  as they were.

The unit tests listed below were placeholders that asserted nothing; they are replaced by
`tests/test_saves.py`, `tests/test_update.py` and `tests/test_data.py`, which CI runs.

---

## Regression Testing

To prevent these bugs from recurring:

1. **Unit Tests** (`tests/test_1_0_16_regressions.py`)
   - File size validation for GIFs
   - Symlink detection and rejection
   - Backup format version detection
   - Path traversal guards
   - Partial restore recovery

2. **CI/CD Integration**
   - Run tests on every commit
   - Block merges if regression tests fail

3. **Code Review Checklist**
   - ✅ File validation before subprocess calls
   - ✅ Symlink checks before filesystem operations
   - ✅ Format versioning for data structures
   - ✅ Path traversal guards
   - ✅ Atomic operations for multi-step changes

---

## Deployment

**1.0.16 users should:**
1. Apply this fix (commit 1ea085d)
2. Test backup/restore thoroughly before shipping
3. Release as 1.0.16.1 hotfix

**Recommendation:** Mark 1.0.16 as "do not use for backup/restore" until 1.0.16.1 ships.

---

## References

- **Diagram & Analysis:** See artifact "EmuFive 1.0.16 Regressions" for detailed audit
- **Commit:** `git show 1ea085d`
- **Files Changed:**
  - `overlay/opt/ps5-on-ps4/bin/ps5-home` (+14 lines)
  - `overlay/opt/ps5-on-ps4/lib/ps5/system.py` (+34 lines)
