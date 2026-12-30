#!/bin/sh
# Copyright (C) 2026 Chokri Hammedi (blue0x1) <https://github.com/blue0x1>
# Run as root on the PS4 by the 1.0.17 update (scripts/make-release.sh 1.0.17 --post this file):
# 1.0.17 is a security and reliability update — no new packages needed.
# This script cleans up .restore-temp directories left by a failed 1.0.16 save-restore,
# which the new atomic restore code (system.py) replaces with a proper temp-and-replace flow.
set -e
DATA_DIR=/home/ps5/data
KYTY_DIR=/home/ps5/.kytyps5

cleaned=0
for base in "$DATA_DIR" "$KYTY_DIR"; do
    for d in "$base".restore-temp "$base"/_SaveData.restore-temp "$base"/_Trophies.restore-temp \
             "$base"/users/*/_SaveData.restore-temp "$base"/users/*/_Trophies.restore-temp; do
        [ -d "$d" ] || continue
        rm -rf "$d"
        echo "Removed stale restore temp: $d"
        cleaned=$((cleaned + 1))
    done
done

[ "$cleaned" -gt 0 ] && echo "$cleaned stale restore-temp folder(s) removed." || echo "No stale restore-temp folders found."
exit 0
