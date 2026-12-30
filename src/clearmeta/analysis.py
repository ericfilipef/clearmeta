"""Read everything a file carries: what `inspect` shows and what `verify` re-checks."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from clearmeta import provenance, structure
from clearmeta.backends import exiftool, ffmpeg
from clearmeta.classify import classify
from clearmeta.model import Tag
from clearmeta.profiles import Profile

# ExifTool misses stream and custom tags in these containers.
_PROBED = ("mkv", "webm", "avi")
_QUICKTIME = ("mp4", "m4v", "mov")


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
    if format_ in _PROBED:
        raw += ffmpeg.tags(ffmpeg.probe(path, format_))
    elif format_ in _QUICKTIME:
        # Chapter titles live in a text track that ExifTool does not report.
        raw += [
            t
            for t in ffmpeg.tags(ffmpeg.probe(path, format_))
            if t[0].startswith(("Chapter", "Structure:"))
        ]
        # Telemetry tracks cannot be removed and often hold GPS: always say they are there.
        if any(name.endswith(":MetaFormat") for name, _ in metadata.tags):
            raw.append(("Structure:TimedMetadataTrack", ""))
    block = None
    if provenance.has_c2pa(path, raw):
        block = "provenance_present"
    elif provenance.has_gain_map(path, format_, raw):
        block = "hdr_gain_map"
    tags = [Tag(name, value, classify(name, value)) for name, value in raw]
    return Analysis(format_, tags, metadata.warnings, layout.animated, block)


def split(tags: Sequence[Tag], profile: Profile) -> tuple[list[Tag], list[Tag]]:
    """(to remove, to keep)."""
    remove = [tag for tag in tags if tag.privacy in profile.remove]
    return remove, [tag for tag in tags if tag.privacy not in profile.remove]
