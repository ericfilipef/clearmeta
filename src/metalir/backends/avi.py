"""AVI metadata lives in RIFF chunks that can be blanked without moving a single byte.

FFmpeg would rewrite the index and change the packet timeline, so nothing is remuxed.
"""

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

# `strd` is left alone: it can hold codec initialisation data.
_PRIVATE_CHUNKS = frozenset((b"IDIT", b"strn", b"_PMX"))
_PRIVATE_LISTS = frozenset((b"INFO", b"exif"))
_MAX_DEPTH = 8
_ZEROS = bytes(1 << 16)


class Malformed(Exception):
    pass


@dataclass(frozen=True)
class Chunk:
    offset: int
    kind: bytes  # for a LIST, its list type
    size: int


def private_chunks(path: Path) -> list[Chunk]:
    with open(path, "rb") as stream:
        return list(_walk(stream, 0, path.stat().st_size, 0))


def _walk(stream: BinaryIO, start: int, end: int, depth: int) -> Iterator[Chunk]:
    position = start
    while position + 8 <= end:
        stream.seek(position)
        kind, size = struct.unpack("<4sI", stream.read(8))
        if position + 8 + size > end:
            raise Malformed("an AVI chunk is longer than the file")
        if kind in (b"RIFF", b"LIST"):
            if size < 4 or depth >= _MAX_DEPTH:
                raise Malformed("an AVI list has an impossible size or nesting")
            list_type = stream.read(4)
            if list_type in _PRIVATE_LISTS:
                yield Chunk(position, list_type, size)
            elif list_type != b"movi":
                yield from _walk(stream, position + 12, position + 8 + size, depth + 1)
        elif kind in _PRIVATE_CHUNKS:
            yield Chunk(position, kind, size)
        position += 8 + size + (size & 1)


def neutralise(path: Path) -> int:
    """Turn every private chunk into zeroed padding, in place. Only call on a temporary copy."""
    chunks = private_chunks(path)
    with open(path, "r+b") as stream:
        for chunk in chunks:
            stream.seek(chunk.offset)
            stream.write(b"JUNK" + struct.pack("<I", chunk.size))
            remaining = chunk.size
            while remaining:
                remaining -= stream.write(_ZEROS[:remaining])
    return len(chunks)
