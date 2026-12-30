"""The .zar reader (lib/ps5/zar.py) with archives made here: a game dump on a drive is not trusted."""
import struct
import time

import pytest

from ps5 import zar


def archive(path, tree, data=b""):
    """tree: {name: bytes (a file) or dict (a folder)}. Files are stored as whole 64 KiB blocks."""
    names, entries, blocks = bytearray(), [], bytearray()

    def name_at(name):
        at = len(names)
        raw = name.encode()
        names.extend(bytes([len(raw)]) + raw)
        return at

    def add(folder, index):
        start = len(entries)
        children = sorted(folder.items())
        entries.extend([None] * len(children))
        entries[index] = (entries[index][0], start, len(children), 0)
        for i, (name, content) in enumerate(children):
            if isinstance(content, dict):
                entries[start + i] = (name_at(name), 0, 0, 0)
                add(content, start + i)
            else:
                offset = len(blocks)
                blocks.extend(content + bytes(-len(content) % zar.BLOCK))
                entries[start + i] = (name_at(name) | 0x80000000, offset, len(content), 0)

    entries.append((name_at(""), 0, 0, 0))
    add(tree, 0)
    count = len(blocks) // zar.BLOCK
    records = b"".join(zar.RECORD.pack(first * zar.BLOCK, *[zar.BLOCK - 1] * 16)
                       for first in range(0, count + 16, 16))
    table = b"".join(zar.ENTRY.pack(*entry) for entry in entries)
    sections, body = [], bytearray()
    for part in (bytes(blocks) + data, records, bytes(names), table, b"", b""):
        sections += [len(body), len(part)]
        body += part
    footer = zar.FOOTER.pack(*sections, b"\0" * 32, len(body) + zar.FOOTER.size, zar.VERSION1, zar.MAGIC)
    path.write_bytes(bytes(body) + footer)
    return str(path)


def test_files_are_read_from_the_top_or_from_the_one_game_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(zar, "CACHE", str(tmp_path / "cache"))
    picture = bytes(range(256)) * 300                   # More than one block.
    for number, tree in enumerate([{"sce_sys": {"param.json": b'{"titleId": "PPSA00001"}', "icon0.png": picture}},
                                   {"PPSA00001": {"SCE_SYS": {"param.json": b'{"titleId": "PPSA00001"}',
                                                              "icon0.png": picture}}, "other": {}}]):
        folder = zar.extract(archive(tmp_path / f"game{number}.zar", tree), ["param.json", "icon0.png", "pic0.png"])
        assert open(folder + "/param.json", "rb").read() == b'{"titleId": "PPSA00001"}'
        assert open(folder + "/icon0.png", "rb").read() == picture
        assert open(folder + "/.pic0.png.missing").read() == ""


def test_archive_of_thousands_of_empty_folders_does_not_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(zar, "CACHE", str(tmp_path / "cache"))
    path = archive(tmp_path / "folders.zar", {f"folder{n:05d}": {} for n in range(4000)})
    started = time.monotonic()
    folder = zar.extract(path, ["param.json"])
    assert time.monotonic() - started < 2               # It took about 40 seconds.
    assert open(folder + "/.param.json.missing").read() == ""


@pytest.mark.parametrize("damage", ["short", "magic", "tree", "count"])
def test_broken_archive_is_refused(tmp_path, monkeypatch, damage):
    monkeypatch.setattr(zar, "CACHE", str(tmp_path / "cache"))
    path = archive(tmp_path / "broken.zar", {"sce_sys": {"param.json": b"{}"}})
    raw = bytearray(open(path, "rb").read())
    if damage == "short":
        raw = raw[:50]
    elif damage == "magic":
        raw[-1] ^= 0xFF
    elif damage == "tree":                              # The tree's offset: past the end of the file.
        struct.pack_into(">Q", raw, len(raw) - zar.FOOTER.size + 6 * 8, 1 << 40)
    else:                                               # The top folder says it has 2^31 entries.
        tree = struct.unpack_from(">Q", raw, len(raw) - zar.FOOTER.size + 6 * 8)[0]
        struct.pack_into(">I", raw, tree + 8, 1 << 31)
    open(path, "wb").write(raw)
    with pytest.raises(ValueError):
        zar.extract(path, ["param.json"])
