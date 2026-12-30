"""The updater (bin/ps5-update, lib/ps5/update.py), run for real against a folder that stands in
for / and a release list in a file (EMUFIVE_TEST_ROOT, EMUFIVE_TEST_RELEASES)."""
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tarfile

import pytest

from conftest import ROOT
from ps5 import update

UPDATER = os.path.join(ROOT, "overlay/opt/ps5-on-ps4/bin/ps5-update")


def tar_of(path, files, links=()):
    with tarfile.open(path, "w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in links:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = tarfile.SYMTYPE, target
            tar.addfile(info)


class Server:
    """Releases as GitHub lists them, their files next to the list."""

    def __init__(self, folder):
        self.folder, self.list = folder, []
        folder.mkdir()
        self.write()

    def write(self):
        (self.folder / "releases.json").write_text(json.dumps(self.list))

    def release(self, version, files=None, remove=(), post=None, links=(), meta_version=None, damage=False,
                extra=None, **flags):
        stage = self.folder / f"stage-{version}"
        stage.mkdir()
        parts = {"update.json": json.dumps({"version": meta_version or version, "restart": False,
                                            "remove": list(remove)}).encode()}
        if files or links:
            tar_of(stage / "files.tar", {n: d.encode() for n, d in (files or {}).items()}, links)
            parts["files.tar"] = (stage / "files.tar").read_bytes()
        if post:
            parts["post.sh"] = post.encode()
        parts.update(extra or {})
        pack = self.folder / f"emufive-{version}.tar"
        tar_of(pack, parts)
        digest = hashlib.sha256(pack.read_bytes()).hexdigest()
        (self.folder / (pack.name + ".sha256")).write_text(f"{'0' * 64 if damage else digest}  {pack.name}\n")
        self.list.append({"tag_name": version, "body": "notes", **flags, "assets": [
            {"name": pack.name, "browser_download_url": pack.as_uri()},
            {"name": pack.name + ".sha256", "browser_download_url": pack.as_uri() + ".sha256"}]})
        self.write()


class Root(type(pathlib.Path())):
    server = None


@pytest.fixture
def ps4(tmp_path):
    root = Root(tmp_path / "root")
    (root / "etc").mkdir(parents=True)
    (root / "etc/ps5-on-ps4-version").write_text("1.0.0\n")
    (root / "opt/ps5-on-ps4").mkdir(parents=True)
    (root / "opt/ps5-on-ps4/old.txt").write_text("old")
    (root / "opt/ps5-on-ps4/gone.txt").write_text("to be removed")
    root.server = Server(tmp_path / "server")
    return root


def run(ps4, what="install"):
    env = dict(os.environ, EMUFIVE_TEST_ROOT=str(ps4), EMUFIVE_TEST_RELEASES=(ps4.server.folder / "releases.json").as_uri())
    done = subprocess.run([sys.executable, UPDATER, what], env=env, capture_output=True, text=True, timeout=60)
    status = json.loads((ps4 / "run/emufive-update/status.json").read_text())
    return done.returncode, status, done.stdout + done.stderr


def version(ps4):
    return (ps4 / "etc/ps5-on-ps4-version").read_text().strip()


def test_installs_every_newer_release_in_turn_and_rolls_back(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new", "opt/ps5-on-ps4/added.txt": "added"},
                       remove=["opt/ps5-on-ps4/gone.txt"])
    ps4.server.release("1.0.2", {"opt/ps5-on-ps4/old.txt": "newer"})
    ps4.server.release("1.0.3", {"opt/ps5-on-ps4/old.txt": "draft"}, draft=True)
    ps4.server.release("1.0.4", {"opt/ps5-on-ps4/old.txt": "pre"}, prerelease=True)
    code, status, output = run(ps4)
    assert code == 0, output
    assert status["state"] == "done" and status["version"] == "1.0.2" and status["previous"] == "1.0.0"
    assert version(ps4) == "1.0.2"
    assert (ps4 / "opt/ps5-on-ps4/old.txt").read_text() == "newer"
    assert (ps4 / "opt/ps5-on-ps4/added.txt").read_text() == "added"
    assert not (ps4 / "opt/ps5-on-ps4/gone.txt").exists()

    code, status, output = run(ps4, "rollback")
    assert code == 0, output
    assert version(ps4) == "1.0.0"
    assert (ps4 / "opt/ps5-on-ps4/old.txt").read_text() == "old"
    assert (ps4 / "opt/ps5-on-ps4/gone.txt").read_text() == "to be removed"
    assert not (ps4 / "opt/ps5-on-ps4/added.txt").exists()
    assert run(ps4, "rollback")[0] == 1                       # Nothing left to roll back.


def unchanged(ps4):
    return (version(ps4) == "1.0.0" and (ps4 / "opt/ps5-on-ps4/old.txt").read_text() == "old"
            and (ps4 / "opt/ps5-on-ps4/gone.txt").exists() and not (ps4 / "opt/ps5-on-ps4/added.txt").exists()
            and not (ps4 / "var/lib/ps5-on-ps4/update/backup").exists())


def test_nothing_newer(ps4):
    code, status, _ = run(ps4)
    assert code == 0 and status["state"] == "done" and status["latest"] is True


def test_damaged_download_is_not_installed(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new"}, damage=True)
    code, status, _ = run(ps4)
    assert code == 1 and status["state"] == "failed" and "damaged" in status["message"]
    assert unchanged(ps4)


def test_second_release_failing_puts_the_first_one_back_too(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new", "opt/ps5-on-ps4/added.txt": "added"},
                       remove=["opt/ps5-on-ps4/gone.txt"])
    ps4.server.release("1.0.2", {"opt/ps5-on-ps4/old.txt": "newer"}, post="exit 3\n")
    code, status, _ = run(ps4)
    assert code == 1 and status["state"] == "failed"
    assert unchanged(ps4)


@pytest.mark.parametrize("name", ["../outside.txt", "/etc/absolute.txt", "opt/../../outside.txt"])
def test_file_outside_the_system_is_refused(ps4, name):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new", name: "escaped"})
    code, status, _ = run(ps4)
    assert code == 1 and status["state"] == "failed"
    assert unchanged(ps4)
    assert not (ps4.parent / "outside.txt").exists()


def test_removal_outside_the_system_is_refused(ps4):
    (ps4.parent / "outside.txt").write_text("keep")
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new"}, remove=["../outside.txt"])
    assert run(ps4)[0] == 1
    assert (ps4.parent / "outside.txt").read_text() == "keep" and unchanged(ps4)


def test_unexpected_part_in_a_pack_is_refused(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new"}, extra={"evil.sh": b"exit 0\n"})
    code, status, _ = run(ps4)
    assert code == 1 and "unexpected" in status["message"].lower() and unchanged(ps4)


def test_pack_for_another_version_is_refused(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4/old.txt": "new"}, meta_version="9.9.9")
    assert run(ps4)[0] == 1 and unchanged(ps4)


def test_update_does_not_replace_a_folder(ps4):
    ps4.server.release("1.0.1", {"opt/ps5-on-ps4": "a file where the folder is"})
    assert run(ps4)[0] == 1 and unchanged(ps4)


def test_link_in_an_update_is_installed_as_a_link_and_rolled_back(ps4):
    ps4.server.release("1.0.1", links=[("opt/ps5-on-ps4/link.txt", "old.txt")])
    assert run(ps4)[0] == 0
    assert os.readlink(ps4 / "opt/ps5-on-ps4/link.txt") == "old.txt"
    assert run(ps4, "rollback")[0] == 0
    assert not os.path.lexists(ps4 / "opt/ps5-on-ps4/link.txt")


@pytest.mark.parametrize("text, version", [("1.0.1", (1, 0, 1)), ("v1.0.1", (1, 0, 1)), (" 1.10.0\n", (1, 10, 0)),
                                           ("1.0", None), ("1.0.1-rc1", None), ("", None), (None, None)])
def test_version_names(text, version):
    assert update.parse(text) == version


def test_versions_sort_by_number_not_by_text():
    assert update.parse("1.0.10") > update.parse("1.0.9")
