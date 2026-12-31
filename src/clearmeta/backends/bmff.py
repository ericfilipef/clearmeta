"""Find and blank data in MP4, MOV, HEIC and AVIF boxes that ExifTool does not report.

Boxes are blanked in place, so no sample offset moves.
"""

import os
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

FORMATS = ("mp4", "m4v", "mov", "m4a", "heic", "heif", "avif")
_TOP = frozenset(
    b"ftyp moov mdat free skip wide uuid meta pdin moof mfra sidx styp prft pnot PICT junk".split()
)
_CONTAINERS = frozenset((b"moov", b"trak", b"mdia", b"minf", b"udta", b"meta"))
_XMP_UUID = bytes.fromhex("be7acfcb97a942e89c71999491e3afac")  # has its own reader
_C2PA_UUID = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")
_C2PA_BOX = "ContentCredentials"
_CHUNK = 1 << 20


@dataclass(frozen=True)
class Box:
    offset: int
    header: int
    size: int  # 0 for trailing bytes
    label: str


def _zeros(stream: BinaryIO, offset: int, count: int) -> bool:
    stream.seek(offset)
    while count > 0:
        data = stream.read(min(count, _CHUNK))
        if not data or data.strip(b"\0"):
            return not data
        count -= len(data)
    return True


def _walk(stream: BinaryIO, start: int, end: int, depth: int) -> Iterator[Box]:
    position = start
    while position + 8 <= end:
        stream.seek(position)
        size, kind = struct.unpack(">I4s", stream.read(8))
        header = 8
        if size == 1 and position + 16 <= end:
            size, header = struct.unpack(">Q", stream.read(8))[0], 16
        elif size == 0:
            size = end - position
        if size < header or position + size > end:
            break
        body = position + header
        if kind in (b"free", b"skip", b"junk"):
            if not _zeros(stream, body, size - header):
                yield Box(position, header, size, "BoxFree")
        elif kind == b"uuid":
            stream.seek(body)
            uuid = stream.read(16)
            if uuid != _XMP_UUID:
                label = _C2PA_BOX if uuid == _C2PA_UUID else "BoxUUID"
                yield Box(position, header, size, label)
        elif depth == 0 and kind not in _TOP:
            yield Box(position, header, size, "BoxUnknown")
        elif kind in _CONTAINERS and depth < 6:
            if kind == b"meta":
                # ISO `meta` has version and flags before its children, QuickTime does not.
                stream.seek(body)
                body += 4 if stream.read(4) == bytes(4) else 0
            yield from _walk(stream, body, position + size, depth + 1)
        position += size
    # Inside a container this is left alone: only the end of the file can be cut.
    if depth == 0 and position < end and not _zeros(stream, position, end - position):
        yield Box(position, 0, 0, "BoxTrailer")


def foreign(path: Path) -> list[Box]:
    with open(path, "rb") as stream:
        return list(_walk(stream, 0, path.stat().st_size, 0))


def neutralise(path: Path, *, credentials_only: bool = False) -> None:
    """Turn foreign boxes into empty padding. Only call on a temporary copy."""
    boxes = [box for box in foreign(path) if not credentials_only or box.label == _C2PA_BOX]
    with open(path, "r+b") as stream:
        for box in boxes:
            if not box.size:
                stream.truncate(box.offset)
                continue
            stream.seek(box.offset + 4)
            stream.write(b"free")
            stream.seek(box.offset + box.header)
            remaining = box.size - box.header
            while remaining:
                remaining -= stream.write(bytes(min(remaining, _CHUNK)))
        stream.flush()
        os.fsync(stream.fileno())
