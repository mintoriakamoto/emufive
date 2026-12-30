"""Saves backup and restore (lib/ps5/system.py): what 1.0.16 broke, and what restoring promises."""
import os
import shutil

import pytest

from ps5 import store, system


@pytest.fixture
def ps4(tmp_path, monkeypatch):
    """A PS4 with saves for the first profile and profile 1001, and a mounted USB drive."""
    usb = tmp_path / "usb"
    monkeypatch.setattr(system, "USB_MOUNT", str(usb))
    monkeypatch.setattr(system, "SAVES_DIR", str(usb / "PS5-saves"))
    monkeypatch.setattr(system, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(store, "KYTY_WORK", str(tmp_path / "kyty"))
    monkeypatch.setattr(system, "mounted", lambda path: True)
    write(tmp_path / "data/game/save.bin", "data-1")
    write(tmp_path / "kyty/_SaveData/first.bin", "first-1")
    write(tmp_path / "kyty/users/1001/_SaveData/second.bin", "second-1")
    write(tmp_path / "kyty/users/1001/_Trophies/t.bin", "trophy-1")
    usb.mkdir()
    return tmp_path


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def backup():
    ok, message = system.backup_saves()
    assert ok, message
    return system.save_backups()[0]


def change_everything(ps4):
    for name in ("data/game/save.bin", "kyty/_SaveData/first.bin", "kyty/users/1001/_SaveData/second.bin"):
        write(ps4 / name, "changed")


def test_backup_then_restore_brings_every_profile_back(ps4):
    name = backup()
    change_everything(ps4)
    ok, message = system.restore_saves(name)
    assert ok, message
    assert (ps4 / "data/game/save.bin").read_text() == "data-1"
    assert (ps4 / "kyty/_SaveData/first.bin").read_text() == "first-1"
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "second-1"
    assert (ps4 / "kyty/users/1001/_Trophies/t.bin").read_text() == "trophy-1"
    # The saves from before the restore are kept.
    assert (ps4 / "data.before-restore/game/save.bin").read_text() == "changed"
    assert not list(ps4.rglob("*.restore-temp"))


def test_backup_made_by_1_0_16_restores_with_profiles_on_the_ps4(ps4):
    """1.0.16 wrote the mark without "v2". Those backups hold every profile; a PS4 with profiles
    must not refuse them."""
    name = backup()
    mark = os.path.join(system.SAVES_DIR, name, system.BACKUP_MARK)
    with open(mark, "w") as f:
        f.write("EmuFive saves backup: data is ~/data, kytyps5 is ~/.kytyps5 (saves and trophies).\n")
    change_everything(ps4)
    ok, message = system.restore_saves(name)
    assert ok, message
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "second-1"


def test_backup_without_mark_is_a_copy_of_data(ps4):
    old = ps4 / "usb/PS5-saves/2026-01-01 12.00.00"
    write(old / "game/save.bin", "data-0")
    ok, message = system.restore_saves(old.name)
    assert ok, message
    assert (ps4 / "data/game/save.bin").read_text() == "data-0"
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "second-1"    # Untouched.


def test_profile_only_in_the_backup_is_restored(ps4):
    name = backup()
    shutil.rmtree(ps4 / "kyty/users/1001")
    ok, message = system.restore_saves(name)
    assert ok, message
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "second-1"


def test_failed_copy_changes_nothing(ps4, monkeypatch):
    """A drive pulled out in the middle: every folder is as it was, the new profile is not half there."""
    name = backup()
    change_everything(ps4)
    shutil.rmtree(ps4 / "kyty/users/1001/_Trophies")          # In the backup only.
    copytree, calls = shutil.copytree, []

    def cut_off(source, target, *more, **named):
        if str(source).startswith(system.SAVES_DIR + "/" + name + "/") and not more:
            calls.append(source)                              # One call per part of the backup.
            if len(calls) == 3:
                os.makedirs(target)                           # A half-made copy is left behind.
                raise OSError("Input/output error")
        return copytree(source, target, *more, **named)

    monkeypatch.setattr(shutil, "copytree", cut_off)
    ok, message = system.restore_saves(name)
    assert not ok and "Input/output error" in message
    assert (ps4 / "data/game/save.bin").read_text() == "changed"
    assert (ps4 / "kyty/_SaveData/first.bin").read_text() == "changed"
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "changed"
    assert not (ps4 / "kyty/users/1001/_Trophies").exists()
    assert not list(ps4.rglob("*.restore-temp")) and not list(ps4.rglob("*.before-restore"))


def test_failed_swap_puts_the_swapped_folders_back(ps4, monkeypatch):
    name = backup()
    change_everything(ps4)
    rename, moved = os.rename, []

    def fail_late(source, target):
        if source.endswith(".restore-temp"):
            moved.append(source)
            if len(moved) == 3:
                raise OSError("No space left on device")
        return rename(source, target)

    monkeypatch.setattr(os, "rename", fail_late)
    ok, _ = system.restore_saves(name)
    assert not ok
    assert (ps4 / "data/game/save.bin").read_text() == "changed"
    assert (ps4 / "kyty/_SaveData/first.bin").read_text() == "changed"
    assert (ps4 / "kyty/users/1001/_SaveData/second.bin").read_text() == "changed"
    assert not list(ps4.rglob("*.restore-temp"))


def test_leftover_temp_folder_does_not_block_a_restore(ps4):
    name = backup()
    write(ps4 / "data.restore-temp/stale.bin", "stale")
    ok, message = system.restore_saves(name)
    assert ok, message
    assert not (ps4 / "data/stale.bin").exists()


def test_links_in_a_backup_are_not_followed(ps4):
    """A backup on the drive is not trusted: its links could point at any file on the PS4."""
    name = backup()
    secret = ps4 / "secret"
    write(secret / "key.txt", "secret")
    source = ps4 / "usb/PS5-saves" / name
    os.symlink(secret / "key.txt", source / "data/game/link.txt")
    os.symlink(secret, source / "data/linked-folder")
    os.symlink(secret, source / "kytyps5/users/2000")         # A whole profile that is a link.
    (secret / "_SaveData").mkdir()
    ok, message = system.restore_saves(name)
    assert ok, message
    assert (ps4 / "data/game/save.bin").read_text() == "data-1"
    assert not (ps4 / "data/game/link.txt").exists()
    assert not (ps4 / "data/linked-folder").exists()
    assert not (ps4 / "kyty/users/2000").exists()


def test_backup_with_nothing_in_it_says_so(ps4):
    empty = ps4 / "usb/PS5-saves/2026-02-02 12.00.00"
    write(empty / system.BACKUP_MARK, "EmuFive saves backup v2\n")
    ok, message = system.restore_saves(empty.name)
    assert not ok and "no saves" in message


def test_only_the_newest_auto_backups_are_kept(ps4, monkeypatch):
    stamps = iter(f"2026-03-{day:02d} 10.00.00" for day in range(1, 20))
    monkeypatch.setattr(system.time, "strftime", lambda _: next(stamps))
    backup()                                                  # By hand: never removed.
    for _ in range(system.AUTO_BACKUPS_KEPT + 3):
        assert system.backup_saves(auto=True)[0]
    names = system.save_backups()
    assert len([n for n in names if n.endswith(" auto")]) == system.AUTO_BACKUPS_KEPT
    assert "2026-03-01 10.00.00" in names
