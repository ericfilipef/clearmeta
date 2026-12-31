"""Prove the media did not change. A check that cannot run counts as failed."""

import hashlib
import stat
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clearmeta import provenance, report, tools
from clearmeta.analysis import Analysis
from clearmeta.backends import exiftool, ffmpeg
from clearmeta.detect import AUDIO
from clearmeta.model import PROTECTED, Check, Tag
from clearmeta.model import PrivacyClass as C
from clearmeta.profiles import Profile

VIDEO = ("mp4", "m4v", "mov", "mkv", "webm", "avi")
TIMED_MEDIA = frozenset(VIDEO) | AUDIO
_READ_ERRORS = (
    tools.ToolError,
    ffmpeg.Failed,
    exiftool.CorruptInput,
    OSError,
    KeyError,
    ValueError,
)
# Technical tags that describe the file layout, not the picture.
_VOLATILE = frozenset(
    """
    MediaDataOffset MediaDataSize StripOffsets TileOffsets ExifByteOrder ExifVersion
    ComponentsConfiguration YCbCrPositioning FlashpixVersion ColorSpace WebP_Flags HandlerType
    HandlerClass HandlerVendorID FileTypeExtension MPFVersion NumberOfImages MPImageFlags
    MPImageFormat MPImageLength MPImageStart MPImageType DependentImage1EntryNumber
    DependentImage2EntryNumber FileType MIMEType ApplicationRecordVersion
    """.split()
)
_STREAM_PROPERTIES = (
    "codec_type", "codec_name", "profile", "width", "height", "sample_aspect_ratio",
    "display_aspect_ratio", "r_frame_rate", "avg_frame_rate", "pix_fmt", "color_range",
    "color_space", "color_transfer", "color_primaries", "field_order", "channels",
    "channel_layout", "sample_rate", "sample_fmt", "disposition", "side_data_list",
    "extradata_hash", "bits_per_sample", "bits_per_raw_sample",
)  # fmt: skip


def _digest(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _compare(name: str, read: Callable[[Path], bytes], before: Path, after: Path) -> Check:
    try:
        first, second = read(before), read(after)
    except _READ_ERRORS:
        return Check(name, False)
    return _compare_bytes(name, first, second)


def _compare_bytes(name: str, first: bytes, second: bytes) -> Check:
    if not first:
        return Check(name, False)  # nothing to compare proves nothing
    return Check(name, first == second, _digest(first), _digest(second))


def copied(before: Path, after: Path) -> Check:
    """Check the entire copy when no metadata rewrite was needed."""
    try:
        with before.open("rb") as original, after.open("rb") as copy:
            first = "sha256:" + hashlib.file_digest(original, "sha256").hexdigest()
            second = "sha256:" + hashlib.file_digest(copy, "sha256").hexdigest()
    except OSError:
        return Check("file_hash", False)
    return Check("file_hash", first == second, first, second)


def _sidecar_hash(path: Path) -> bytes | None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(mode):
        raise OSError("Expected a regular credential sidecar file.")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def protected_copy(before: Path, after: Path) -> list[Check]:
    """Verify byte preservation of a protected asset and its local sidecars."""
    asset = copied(before, after)
    if not asset.passed:
        return [asset]
    try:
        first = tuple(map(_sidecar_hash, provenance.sidecar_paths(before)))
        second = tuple(map(_sidecar_hash, provenance.sidecar_paths(after)))
    except OSError:
        return [asset, Check("credential_sidecars", False)]
    return [asset, Check("credential_sidecars", first == second)]


def _image_checks(before: Path, after: Path) -> list[Check]:
    try:
        old_hash, old_icc = exiftool.image_evidence(before)
        new_hash, new_icc = exiftool.image_evidence(after)
    except _READ_ERRORS:
        return [Check("payload_hash", False), Check("color_profile", False)]
    return [
        _compare_bytes("payload_hash", old_hash, new_hash),
        _compare_bytes("color_profile", b"icc:" + old_icc, b"icc:" + new_icc),
    ]


def _icc(path: Path) -> bytes:
    args = ["-b", "-icc_profile", str(path.resolve())]
    done = exiftool.run(args, size=path.stat().st_size)
    if done.returncode:
        raise exiftool.CorruptInput("ExifTool could not verify the color profile.")
    # A marker keeps "no profile on either side" from looking like a check that did not run.
    return b"icc:" + done.stdout


def _streams(format_: str) -> Callable[[Path], bytes]:
    def read(path: Path) -> bytes:
        data = ffmpeg.probe(path, format_)
        streams: list[dict[str, Any]] = []
        for stream in data["streams"]:
            properties = {key: stream.get(key) for key in _STREAM_PROPERTIES}
            # The muxer may change the case of a tag name.
            stream_tags = {k.lower(): v for k, v in stream.get("tags", {}).items()}
            properties["language"] = stream_tags.get("language", "und")
            # A Matroska audio or video stream can carry a free-form filename tag.
            if format_ not in ("mkv", "webm") or stream.get("codec_type") not in ("audio", "video"):
                properties["filename"] = stream_tags.get("filename")
            properties["mimetype"] = stream_tags.get("mimetype")
            properties["alpha_mode"] = stream_tags.get("alpha_mode")
            properties["stereo_mode"] = stream_tags.get("stereo_mode")
            streams.append(properties)
        if format_ in AUDIO:
            timing = tuple(data["format"].get(key) for key in ("start_time", "duration"))
            return repr((streams, timing)).encode()
        return repr(streams).encode()

    return read


def _chapters(format_: str) -> Callable[[Path], bytes]:
    def read(path: Path) -> bytes:
        chapters = ffmpeg.probe(path, format_).get("chapters", [])
        return repr([(c["start_time"], c["end_time"]) for c in chapters]).encode()

    return read


def _missing(before: list[Tag], after: list[Tag], format_: str) -> list[str]:
    difference = Counter((t.name, t.value) for t in before) - Counter(
        (t.name, t.value) for t in after
    )
    return sorted({report.display_name(name, format_=format_) for name, _ in difference})


def _must_survive(tag: Tag, format_: str) -> bool:
    name = tag.name.partition(":")[2]
    if tag.name.startswith(("XMP-hdrgm", "XMP-HDRGainMap")):
        return False  # only reached when the user accepted losing HDR rendering
    if tag.privacy == C.TECHNICAL:
        # Video properties are compared through FFprobe.
        return (
            format_ not in TIMED_MEDIA and name not in _VOLATILE and not tag.name.startswith("MP")
        )
    # For Matroska the FFprobe tags cover these; a remux renames ExifTool's view.
    return tag.privacy == C.SYNTHETIC or not tag.name.startswith("Matroska:")


def dropped(source: Analysis, result: Analysis, profile: Profile) -> list[str]:
    """Tags the profile keeps but the backend could not write back."""
    kept = [
        t
        for t in source.tags
        if t.privacy not in profile.remove | PROTECTED and _must_survive(t, source.format)
    ]
    return _missing(kept, result.tags, source.format)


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
    if any(item.block == "provenance_present" for item in (source, result)):
        return [Check("provenance", False)]
    if format_ in TIMED_MEDIA:
        checks.append(_compare("timeline", lambda p: ffmpeg.packets(p, format_), before, after))
        checks.append(_compare("properties", _streams(format_), before, after))
        if C.DESCRIPTIVE not in profile.remove:
            checks.append(_compare("chapters", _chapters(format_), before, after))
    else:
        # ImageDataHash has nothing for GIF and only sees the first frame of an APNG.
        frames = demuxed in ("gif", "apng")
        if frames:
            checks.append(_compare("color_profile", _icc, before, after))
        else:
            checks.extend(_image_checks(before, after))
        if source.animated != result.animated:
            checks.append(Check("properties", False))
        deep = deep or frames or format_ == "png"
    if deep or format_ in AUDIO:
        checks.append(_compare("decoded", lambda p: ffmpeg.decoded(p, demuxed), before, after))
    kept = [t for t in source.tags if t.privacy not in profile.remove and _must_survive(t, format_)]
    # Losing a title is reported as a warning; losing rights or a synthetic label is a failure.
    lost = _missing([t for t in kept if t.privacy in PROTECTED], result.tags, format_)
    if format_ not in TIMED_MEDIA:
        new_orientation = [
            tag
            for tag in result.tags
            if tag.privacy == C.TECHNICAL
            and tag.name.endswith(":Orientation")
            and tag.value != "Horizontal (normal)"
        ]
        lost = sorted(set(lost) | set(_missing(new_orientation, source.tags, format_)))
    checks.append(Check("preserved_metadata", not lost, after=", ".join(lost) or None))
    return checks
