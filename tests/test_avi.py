"""RIFF walking on hand-built files: no external tools needed."""

import struct
from pathlib import Path

import pytest

from clearmeta.backends import avi
from clearmeta.model import PrivacyClass as C


def chunk(kind: bytes, data: bytes) -> bytes:
    return kind + struct.pack("<I", len(data)) + data + b"\0" * (len(data) & 1)


def riff_list(kind: bytes, *children: bytes, tag: bytes = b"LIST") -> bytes:
    return chunk(tag, kind + b"".join(children))


def build(tmp_path: Path, *children: bytes) -> Path:
    path = tmp_path / "x.avi"
    path.write_bytes(riff_list(b"AVI ", *children, tag=b"RIFF"))
    return path


def test_blanks_only_the_chosen_classes(tmp_path: Path) -> None:
    info = riff_list(
        b"INFO",
        chunk(b"IART", b"author\0"),
        chunk(b"ICMT", b"secret-comment\0"),
        chunk(b"ISFT", b"Lavf\0"),
    )
    path = build(
        tmp_path,
        riff_list(b"hdrl", chunk(b"IDIT", b"secret-date\0")),
        info,
        riff_list(b"exif", chunk(b"ecor", b"secret-maker")),
        chunk(b"_PMX", b"secret-xmp"),
    )
    size = path.stat().st_size
    assert avi.neutralise(path, frozenset((C.PERSONAL, C.TIME, C.UNKNOWN))) == 4
    data = path.read_bytes()
    assert len(data) == size
    assert b"secret" not in data and b"author" in data and b"Lavf" in data
    assert {c.kind for c in avi.private_chunks(path)} == {b"IART", b"ISFT"}


def test_info_list_with_nothing_left_becomes_padding(tmp_path: Path) -> None:
    path = build(tmp_path, riff_list(b"INFO", chunk(b"ICMT", b"secret\0")))
    avi.neutralise(path, frozenset((C.PERSONAL,)))
    assert b"INFO" not in path.read_bytes() and b"secret" not in path.read_bytes()
    assert avi.private_chunks(path) == []


@pytest.mark.parametrize(
    "body",
    [
        b"IDIT" + struct.pack("<I", 999) + b"short",
        b"LIST" + struct.pack("<I", 2) + b"ab",
    ],
)
def test_impossible_sizes_are_rejected(tmp_path: Path, body: bytes) -> None:
    with pytest.raises(avi.Malformed):
        avi.private_chunks(build(tmp_path, body))


def test_nesting_is_bounded(tmp_path: Path) -> None:
    body = chunk(b"IDIT", b"x")
    for _ in range(12):
        body = riff_list(b"deep", body)
    with pytest.raises(avi.Malformed):
        avi.private_chunks(build(tmp_path, body))
