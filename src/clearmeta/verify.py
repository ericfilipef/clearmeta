"""Prove the media did not change. A check that cannot run counts as failed."""

import hashlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clearmeta import tools
from clearmeta.analysis import Analysis
from clearmeta.backends import exiftool, ffmpeg
from clearmeta.model import PROTECTED, Check, Tag
from clearmeta.model import PrivacyClass as C
from clearmeta.profiles import Profile

VIDEO = ("mp4", "m4v", "mov", "mkv", "webm", "avi")
# Technical tags that describe the file layout, not the picture.
_VOLATILE = frozenset(
    """
    MediaDataOffset MediaDataSize StripOffsets TileOffsets ExifByteOrder ExifVersion
    ComponentsConfiguration YCbCrPositioning FlashpixVersion ColorSpace WebP_Flags HandlerType
    HandlerClass HandlerVendorID FileTypeExtension MPFVersion NumberOfImages MPImageFlags
    MPImageFormat MPImageLength MPImageStart MPImageType DependentImage1EntryNumber
    DependentImage2EntryNumber FileType MIMEType
    """.split()
)
_STREAM_PROPERTIES = (
    "codec_type", "codec_name", "profile", "width", "height", "sample_aspect_ratio",
    "display_aspect_ratio", "r_frame_rate", "avg_frame_rate", "pix_fmt", "color_range",
    "color_space", "color_transfer", "color_primaries", "field_order", "channels",
    "channel_layout", "sample_rate", "sample_fmt", "disposition", "side_data_list",
    "extradata_hash",
)  # fmt: skip


def _digest(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _compare(name: str, read: Callable[[Path], bytes], before: Path, after: Path) -> Check:
    try:
        first, second = read(before), read(after)
    except (tools.ToolError, ffmpeg.Failed, exiftool.CorruptInput, OSError, KeyError, ValueError):
        return Check(name, False)
    if not first:
        return Check(name, False)  # nothing to compare proves nothing
    return Check(name, first == second, _digest(first), _digest(second))


def _image_hash(path: Path) -> bytes:
    args = ["-s3", "-api", "ImageHashType=SHA256", "-ImageDataHash", str(path.resolve())]
    return exiftool.run(args, size=path.stat().st_size).stdout.strip()


def _icc(path: Path) -> bytes:
    args = ["-b", "-icc_profile", str(path.resolve())]
    # A marker keeps "no profile on either side" from looking like a check that did not run.
    return b"icc:" + exiftool.run(args, size=path.stat().st_size).stdout


def _streams(format_: str) -> Callable[[Path], bytes]:
    def read(path: Path) -> bytes:
        data = ffmpeg.probe(path, format_)
        streams: list[dict[str, Any]] = []
        for stream in data["streams"]:
            properties = {key: stream.get(key) for key in _STREAM_PROPERTIES}
            # The muxer may change the case of a tag name.
            stream_tags = {k.lower(): v for k, v in stream.get("tags", {}).items()}
            properties["language"] = stream_tags.get("language", "und")
            properties["filename"] = stream_tags.get("filename")
            properties["mimetype"] = stream_tags.get("mimetype")
            properties["alpha_mode"] = stream_tags.get("alpha_mode")
            properties["stereo_mode"] = stream_tags.get("stereo_mode")
            streams.append(properties)
        return repr(streams).encode()

    return read


def _chapters(format_: str) -> Callable[[Path], bytes]:
    def read(path: Path) -> bytes:
        chapters = ffmpeg.probe(path, format_).get("chapters", [])
        return repr([(c["start_time"], c["end_time"]) for c in chapters]).encode()

    return read


def _missing(before: list[Tag], after: list[Tag]) -> list[str]:
    difference = Counter((t.name, t.value) for t in before) - Counter(
        (t.name, t.value) for t in after
    )
    return sorted({name for name, _ in difference})


def _must_survive(tag: Tag, format_: str) -> bool:
    name = tag.name.partition(":")[2]
    if tag.name.startswith(("XMP-hdrgm", "XMP-HDRGainMap")):
        return False  # only reached when the user accepted losing HDR rendering
    if tag.privacy == C.TECHNICAL:
        # Video properties are compared through FFprobe.
        return format_ not in VIDEO and name not in _VOLATILE and not tag.name.startswith("MP")
    # For Matroska the FFprobe tags cover these; a remux renames ExifTool's view.
    return not tag.name.startswith("Matroska:")


def dropped(source: Analysis, result: Analysis, profile: Profile) -> list[str]:
    """Tags the profile keeps but the backend could not write back."""
    kept = [
        t
        for t in source.tags
        if t.privacy not in profile.remove | PROTECTED and _must_survive(t, source.format)
    ]
    return _missing(kept, result.tags)


def media(
    before: Path,
    after: Path,
    source: Analysis,
    result: Analysis,
    profile: Profile,
    *,
    deep: bool,
) -> list[Check]:
    format_ = source.format
    demuxed = "apng" if format_ == "png" and source.animated else format_
    checks: list[Check] = []
    if format_ in VIDEO:
        checks.append(_compare("timeline", lambda p: ffmpeg.packets(p, format_), before, after))
        checks.append(_compare("properties", _streams(format_), before, after))
        if C.DESCRIPTIVE not in profile.remove:
            checks.append(_compare("chapters", _chapters(format_), before, after))
    else:
        # ImageDataHash has nothing for GIF and only sees the first frame of an APNG.
        frames = demuxed in ("gif", "apng")
        if not frames:
            checks.append(_compare("payload_hash", _image_hash, before, after))
        checks.append(_compare("color_profile", _icc, before, after))
        deep = deep or frames or format_ == "png"
    if deep:
        checks.append(_compare("decoded", lambda p: ffmpeg.decoded(p, demuxed), before, after))
    kept = [t for t in source.tags if t.privacy not in profile.remove and _must_survive(t, format_)]
    # Losing a title is reported as a warning; losing rights or a synthetic label is a failure.
    lost = _missing([t for t in kept if t.privacy in PROTECTED], result.tags)
    checks.append(Check("preserved_metadata", not lost, after=", ".join(lost) or None))
    return checks
