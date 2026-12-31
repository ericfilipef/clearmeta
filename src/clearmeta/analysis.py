"""Read everything a file carries: what `inspect` shows and what `verify` re-checks."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from clearmeta import provenance, structure
from clearmeta.backends import exiftool, ffmpeg
from clearmeta.classify import classify
from clearmeta.detect import AUDIO
from clearmeta.model import MetadataComparison, Tag
from clearmeta.model import PrivacyClass as C
from clearmeta.profiles import Profile

# ExifTool misses stream and custom tags in these containers.
_PROBED = ("mkv", "webm", "avi")
QUICKTIME = frozenset(("mp4", "m4v", "mov", "m4a"))


@dataclass
class Analysis:
    format: str
    tags: list[Tag]
    warnings: list[str]
    animated: bool
    block: str | None  # reason code


def analyse(path: Path, format_: str) -> Analysis:
    metadata = exiftool.read(path, png=format_ == "png")
    layout = structure.scan(path, format_)
    raw = [*metadata.tags, *((name, "") for name in layout.unknown)]
    if format_ in _PROBED or format_ in AUDIO - QUICKTIME:
        raw += ffmpeg.tags(ffmpeg.probe(path, format_))
    elif format_ in QUICKTIME:
        # Chapter titles live in a text track that ExifTool does not report.
        raw += [
            t
            for t in ffmpeg.tags(ffmpeg.probe(path, format_))
            if format_ == "m4a" or t[0].startswith(("Chapter", "Structure:"))
        ]
        # Telemetry tracks cannot be removed and often hold GPS: always say they are there.
        if any(name.endswith(":MetaFormat") for name, _ in metadata.tags):
            raw.append(("Structure:TimedMetadataTrack", ""))
    # Found in the bytes, so a manifest that ExifTool cannot parse or remove is still noticed.
    if "Structure:ContentCredentials" not in layout.unknown and provenance.has_c2pa(path):
        raw.append(("Structure:ContentCredentials", ""))
    warnings = list(metadata.warnings)
    if provenance.has_sidecar(path):
        warnings.append("The .c2pa sidecar next to this file is not copied to a cleaned output.")
    block = "hdr_gain_map" if provenance.has_gain_map(path, format_, raw) else None
    # Next to an Exif thumbnail, IFD1 describes that thumbnail and goes away with it.
    thumbnail = format_ == "jpeg" and any(name == "IFD1:ThumbnailImage" for name, _ in raw)
    tags = []
    for name, value in raw:
        privacy = classify(name, value)
        if thumbnail and name.startswith("IFD1:") and privacy == C.TECHNICAL:
            privacy = C.PREVIEW
        tags.append(Tag(name, value, privacy))
    return Analysis(format_, tags, warnings, layout.animated, block)


def split(tags: Sequence[Tag], profile: Profile) -> tuple[list[Tag], list[Tag]]:
    """(to remove, to keep)."""
    remove = [tag for tag in tags if tag.privacy in profile.remove]
    return remove, [tag for tag in tags if tag.privacy not in profile.remove]


def compare(source: Analysis, result: Analysis, profile: Profile) -> MetadataComparison:
    """Compare observed tag instances without treating policy targets as proof of removal."""
    present = Counter((tag.name, tag.value) for tag in result.tags)
    removed, kept = [], []
    for tag in source.tags:
        key = (tag.name, tag.value)
        if present[key]:
            present[key] -= 1
            if tag.privacy not in profile.remove:
                kept.append(tag)
        elif tag.privacy in profile.remove:
            removed.append(tag)
    return MetadataComparison(removed, kept)
