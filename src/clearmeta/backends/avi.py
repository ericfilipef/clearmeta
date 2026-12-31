"""AVI metadata lives in RIFF chunks that can be blanked without moving a single byte.

FFmpeg would rewrite the index and change the packet timeline, so nothing is remuxed.
"""

import re
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from clearmeta.model import PrivacyClass as C

# `strd` is left alone: it can hold codec initialisation data.
_PRIVATE_CHUNKS = frozenset((b"IDIT", b"strn", b"_PMX"))
_CLASSES = {
    b"INAM": C.DESCRIPTIVE,
    b"ISBJ": C.DESCRIPTIVE,
    b"IKEY": C.DESCRIPTIVE,
    b"strn": C.DESCRIPTIVE,
    b"IART": C.RIGHTS,
    b"ICOP": C.RIGHTS,
    b"ICMT": C.PERSONAL,
    b"ICRD": C.TIME,
    b"IDIT": C.TIME,
    b"ISFT": C.SOFTWARE,
    b"C2PA": C.PROVENANCE,
}
# Chunks every AVI may carry. Anything else outside `movi` is reported and blanked.
_STRUCTURAL = frozenset((b"avih", b"strh", b"strf", b"strd", b"indx", b"idx1", b"dmlh", b"vprp"))
_TRAILER = b"TAIL"
_FFMPEG_NAME = re.compile(rb"Lav[fc](\d+(\.\d+)*)?")
_MAX_DEPTH = 8
_ZEROS = bytes(1 << 16)


class Malformed(Exception):
    pass


@dataclass(frozen=True)
class Chunk:
    offset: int
    kind: bytes  # for a LIST, its list type
    size: int
    privacy: C
    foreign: bool = False  # ExifTool and FFprobe may not report it


@dataclass(frozen=True)
class _List:
    offset: int
    size: int


def private_chunks(path: Path) -> list[Chunk]:
    with open(path, "rb") as stream:
        found = _walk(stream, 0, path.stat().st_size, 0, False)
        return [item for item in found if isinstance(item, Chunk)]


def _walk(
    stream: BinaryIO, start: int, end: int, depth: int, in_info: bool
) -> Iterator[Chunk | _List]:
    position = start
    while position + 8 <= end:
        stream.seek(position)
        kind, size = struct.unpack("<4sI", stream.read(8))
        if depth == 0 and kind != b"RIFF":
            break
        if position + 8 + size > end:
            raise Malformed("an AVI chunk is longer than the file")
        if kind in (b"RIFF", b"LIST"):
            if size < 4 or depth >= _MAX_DEPTH:
                raise Malformed("an AVI list has an impossible size or nesting")
            list_type = stream.read(4)
            if list_type == b"exif":
                yield Chunk(position, list_type, size, C.UNKNOWN, True)
            elif list_type != b"movi":
                if list_type == b"INFO":
                    yield _List(position, size)
                inside = in_info or list_type == b"INFO"
                yield from _walk(stream, position + 12, position + 8 + size, depth + 1, inside)
        elif kind != b"JUNK" and (in_info or kind in _PRIVATE_CHUNKS):
            privacy = _CLASSES.get(kind, C.UNKNOWN)
            # FFmpeg signs every file it writes.
            if kind == b"ISFT" and _FFMPEG_NAME.fullmatch(stream.read(min(size, 64)).rstrip(b"\0")):
                privacy = C.TECHNICAL
            yield Chunk(position, kind, size, privacy, not in_info and kind == b"_PMX")
        elif kind != b"JUNK" and kind not in _STRUCTURAL:
            yield Chunk(position, kind, size, _CLASSES.get(kind, C.UNKNOWN), True)
        position += 8 + size + (size & 1)
    if depth == 0 and position < end:
        stream.seek(position)
        if stream.read(end - position).strip(b"\0"):
            yield Chunk(position, _TRAILER, end - position, C.UNKNOWN, True)


def has_stream_text(path: Path) -> bool:
    """`strd` is codec data that cannot be removed; readable text in it must be reported."""
    with open(path, "rb") as stream:
        data = stream.read(1 << 20)  # stream headers sit at the start of the file
    position = data.find(b"strd")
    if position < 0:
        return False
    size = int.from_bytes(data[position + 4 : position + 8], "little")
    return re.search(rb"[ -~]{6,}", data[position + 8 : position + 8 + size]) is not None


def neutralise(path: Path, remove: frozenset[C]) -> int:
    """Turn the chunks of these classes into padding, in place. Only call on a temporary copy."""
    with open(path, "r+b") as stream:
        items = list(_walk(stream, 0, path.stat().st_size, 0, False))
        removed = [c for c in items if isinstance(c, Chunk) and c.privacy in remove]
        lists = [item for item in items if isinstance(item, _List)]
        for chunk in removed:
            if chunk.kind == _TRAILER:
                stream.truncate(chunk.offset)
            elif not any(_within(chunk, info) for info in lists):
                _pad(stream, chunk.offset, chunk.size)
        # Readers list any entry inside INFO, even JUNK: move the kept ones up and pad after.
        for info in lists:
            entries = [c for c in items if isinstance(c, Chunk) and _within(c, info)]
            if not any(c in removed for c in entries):
                continue
            payload = b""
            for entry in entries:
                if entry not in removed:
                    stream.seek(entry.offset)
                    payload += stream.read(8 + entry.size + (entry.size & 1))
            if not payload:
                _pad(stream, info.offset, info.size)
                continue
            total = 8 + info.size + (info.size & 1)
            stream.seek(info.offset)
            stream.write(b"LIST" + struct.pack("<I", 4 + len(payload)) + b"INFO" + payload)
            _pad(stream, info.offset + 12 + len(payload), total - len(payload) - 20)
    return len(removed)


def _within(chunk: Chunk, info: _List) -> bool:
    return info.offset < chunk.offset < info.offset + 8 + info.size


def _pad(stream: BinaryIO, offset: int, size: int) -> None:
    stream.seek(offset)
    stream.write(b"JUNK" + struct.pack("<I", size))
    while size:
        size -= stream.write(_ZEROS[:size])
