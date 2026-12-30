"""Find data in image and video containers that ExifTool may not report or cannot remove."""

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from clearmeta.backends import avi, bmff

_PNG_KNOWN = frozenset(
    b"IHDR PLTE IDAT IEND tRNS cHRM gAMA iCCP sBIT sRGB cICP mDCv cLLi bKGD hIST pHYs sPLT "
    b"tIME tEXt zTXt iTXt eXIf acTL fcTL fdAT oFFs sTER".split()
)
_WEBP_KNOWN = frozenset(
    (b"VP8 ", b"VP8L", b"VP8X", b"ANIM", b"ANMF", b"ALPH", b"ICCP", b"EXIF", b"XMP ")
)
# Netscape looping, XMP and ICC; ExifTool handles all three.
_GIF_APPS = frozenset((b"NETSCAPE2.0", b"ANIMEXTS1.0", b"XMP DataXMP", b"ICCRGBG1012"))


@dataclass
class Structure:
    unknown: list[str] = field(default_factory=list)  # "Structure:..." tag names
    animated: bool = False  # APNG: ImageDataHash only covers the first frame


class Malformed(Exception):
    pass


def scan(path: Path, format_: str) -> Structure:
    walker = {"jpeg": _jpeg, "png": _png, "webp": _webp, "gif": _gif}.get(format_)
    result = Structure()
    if format_ == "avi":
        _avi(path, result)
    elif format_ in bmff.FORMATS:
        result.unknown += dict.fromkeys(f"Structure:{box.label}" for box in bmff.foreign(path))
    if walker:
        with open(path, "rb") as stream:
            walker(stream, path.stat().st_size, result)
    return result


def _read(stream: BinaryIO, count: int) -> bytes:
    data = stream.read(count)
    if len(data) != count:
        raise Malformed("the file ends in the middle of a block")
    return data


def _label(kind: bytes) -> str:
    return kind.decode("latin-1").strip() if kind.isalnum() or kind.isascii() else kind.hex()


def _avi(path: Path, result: Structure) -> None:
    for chunk in avi.private_chunks(path):
        if chunk.kind == b"IDIT":
            result.unknown.append("Structure:AVIDate")
        elif chunk.foreign:
            result.unknown.append(f"Structure:AVIChunk-{_label(chunk.kind)}")
    if avi.has_stream_text(path):
        result.unknown.append("Structure:AVIStreamData")


_JPEG_SEGMENTS = {
    0xE0: (b"JFIF\0", b"JFXX\0"),
    0xE1: (b"Exif\0", b"http://ns.adobe.com/xap/", b"http://ns.adobe.com/xmp/"),
    0xE2: (b"ICC_PROFILE\0", b"MPF\0"),
    0xEB: (b"JP",),
    0xED: (b"Photoshop 3.0\0",),
    0xEE: (b"Adobe",),
}


def _jpeg_image(data: bytes, position: int, result: Structure) -> int | None:
    """The offset after the EOI of the image that starts here; None if it cannot be followed."""
    position += 2
    while position + 2 <= len(data) and data[position] == 0xFF:
        marker = data[position + 1]
        if marker == 0xFF:
            position += 1
            continue
        position += 2
        if marker == 0xD9:
            return position
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            continue
        length = int.from_bytes(data[position : position + 2], "big")
        payload = data[position + 2 : position + length]
        if 0xE0 <= marker <= 0xEF and not payload.startswith(_JPEG_SEGMENTS.get(marker, ())):
            result.unknown.append(f"Structure:JPEGSegment-APP{marker - 0xE0}")
        position += max(length, 2)
        if marker == 0xDA:  # entropy-coded data runs to the next real marker
            while (position := data.find(b"\xff", position)) >= 0:
                following = data[position + 1 : position + 2]
                if following and following != b"\x00" and not b"\xd0" <= following <= b"\xd7":
                    break
                position += 2
            if position < 0:
                return None
    return None


def _jpeg(stream: BinaryIO, size: int, result: Structure) -> None:
    data = stream.read()
    if not data.startswith(b"\xff\xd8"):
        return
    end = _jpeg_image(data, 0, result)
    # MPF files append more JPEG images; anything else after the last one is a trailer.
    while end is not None and b"MPF\0" in data[:end] and data.startswith(b"\xff\xd8", end):
        end = _jpeg_image(data, end, result)
    if end is None:
        result.unknown.append("Structure:JPEGUnparsed")
    elif data[end:].strip(b"\0"):
        result.unknown.append("Structure:JPEGTrailer")
    result.unknown[:] = dict.fromkeys(result.unknown)


def _png(stream: BinaryIO, size: int, result: Structure) -> None:
    stream.seek(8)
    while True:
        length, kind = struct.unpack(">I4s", _read(stream, 8))
        if stream.tell() + length + 4 > size:
            raise Malformed("a PNG chunk is longer than the file")
        if kind == b"acTL":
            result.animated = True
        if kind not in _PNG_KNOWN:
            result.unknown.append(f"Structure:PNGChunk-{_label(kind)}")
        stream.seek(length + 4, 1)
        if kind == b"IEND":
            break
    if stream.tell() < size:
        result.unknown.append("Structure:PNGTrailer")


def _webp(stream: BinaryIO, size: int, result: Structure) -> None:
    end = 8 + struct.unpack("<4xI", _read(stream, 8))[0]
    if end > size:
        raise Malformed("the WebP header declares more data than the file holds")
    stream.seek(12)
    while stream.tell() + 8 <= end:
        kind, length = struct.unpack("<4sI", _read(stream, 8))
        if stream.tell() + length > end:
            raise Malformed("a WebP chunk is longer than the file")
        if kind not in _WEBP_KNOWN:
            result.unknown.append(f"Structure:WebPChunk-{_label(kind)}")
        stream.seek(length + (length & 1), 1)
    if end < size:
        result.unknown.append("Structure:WebPTrailer")


def _sub_blocks(stream: BinaryIO) -> None:
    while length := _read(stream, 1)[0]:
        _read(stream, length)


def _gif(stream: BinaryIO, size: int, result: Structure) -> None:
    flags = _read(stream, 13)[10]
    if flags & 0x80:
        _read(stream, 3 * 2 ** ((flags & 7) + 1))
    while (marker := _read(stream, 1)) != b";":
        if marker == b",":
            flags = _read(stream, 9)[8]
            if flags & 0x80:
                _read(stream, 3 * 2 ** ((flags & 7) + 1))
            _read(stream, 1)
            _sub_blocks(stream)
        elif marker == b"!":
            label = _read(stream, 1)[0]
            if label == 0xFF:
                name = _read(stream, _read(stream, 1)[0])
                if name not in _GIF_APPS:
                    result.unknown.append(f"Structure:GIFApplication-{name.decode('latin-1')}")
            elif label not in (0xF9, 0xFE):  # graphic control, comment
                result.unknown.append(f"Structure:GIFExtension-{label:02x}")
            _sub_blocks(stream)
        else:
            raise Malformed("unexpected GIF block")
    if stream.tell() < size:
        result.unknown.append("Structure:GIFTrailer")
