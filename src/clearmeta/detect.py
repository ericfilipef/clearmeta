"""Identify a file by its content, never by its extension."""

from pathlib import Path

AUDIO = frozenset({"mp3", "wav", "aac", "flac", "m4a"})

# Only used to decide what a directory scan picks up.
EXTENSIONS = frozenset(
    [
        ".jpg",
        ".jpeg",
        ".png",
        ".apng",
        ".webp",
        ".tif",
        ".tiff",
        ".heic",
        ".heif",
        ".avif",
        ".gif",
        ".mp4",
        ".m4v",
        ".mov",
        ".mkv",
        ".webm",
        ".avi",
    ]
) | frozenset(f".{format_}" for format_ in AUDIO)

_HEIC = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx"}
_MP4 = {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"dash", b"MSNV"}


def detect(path: Path) -> str | None:
    """Format name, or None when the content is not a supported one."""
    with open(path, "rb") as stream:
        head = stream.read(4096)
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith((b"II*\0", b"MM\0*")):
        # Canon CR2 and most raw formats are TIFF containers; rewriting them is unsafe.
        raw = head[8:10] == b"CR" or path.suffix.lower() in {".dng", ".nef", ".arw", ".cr2", ".orf"}
        return None if raw else "tiff"
    if head.startswith(b"RIFF"):
        return {b"WEBP": "webp", b"AVI ": "avi", b"WAVE": "wav"}.get(head[8:12])
    if head.startswith(b"RF64") and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        # DocType element (0x4282), then its length as a one-byte integer.
        if b"\x42\x82\x84webm" in head:
            return "webm"
        return "mkv" if b"\x42\x82\x88matroska" in head else None
    if head[4:8] == b"ftyp":
        return _from_brands(head, path.suffix.lower())
    if head[4:8] in (b"moov", b"mdat", b"wide"):
        return "mov"  # classic QuickTime has no ftyp box
    return _elementary_audio(path, head)


def _elementary_audio(path: Path, head: bytes) -> str | None:
    if head.startswith(b"ID3"):
        # The ID3 header does not identify the media. Read past consecutive tags,
        # including tags larger than the initial read, to find the real signature.
        offset = 0
        with path.open("rb") as stream:
            while head.startswith(b"ID3"):
                if len(head) < 10 or head[3] not in (2, 3, 4) or any(b >= 128 for b in head[6:10]):
                    return None
                size = int.from_bytes(head[6:10], "big")
                size = sum(((size >> (8 * i)) & 127) << (7 * i) for i in range(4))
                footer = 10 if head[3] == 4 and head[5] & 0x10 else 0
                offset += 10 + size + footer
                stream.seek(offset)
                head = stream.read(10)
    if head.startswith(b"fLaC"):
        return "flac"
    if len(head) < 7 or head[0] != 0xFF:
        return None
    if head[1] & 0xF6 == 0xF0 and (head[2] >> 2) & 15 < 13:
        return "aac"  # ADTS, with a valid sampling frequency index
    if (
        head[1] & 0xE6 == 0xE2  # MPEG Layer III
        and head[1] & 0x18 != 0x08
        and 0 < head[2] >> 4 < 15
        and head[2] & 0x0C != 0x0C
    ):
        return "mp3"
    return None


def _from_brands(head: bytes, suffix: str) -> str | None:
    size = min(int.from_bytes(head[:4], "big"), len(head))
    major = head[8:12]
    brands = {major} | {head[i : i + 4] for i in range(16, size - 3, 4)}
    if major in (b"avif", b"avis") or (major == b"mif1" and b"avif" in brands):
        return "avif"
    if major in _HEIC or (major in (b"mif1", b"msf1") and brands & _HEIC):
        return "heic"
    if major == b"qt  ":
        return "mov"
    if major == b"M4V ":
        return "m4v"
    if major in (b"M4A ", b"M4B "):
        return "m4a"
    if major in _MP4:
        return "m4v" if suffix == ".m4v" else "mp4"
    return None
