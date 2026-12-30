"""inspect, clean and verify. Never prints."""

import os
import stat
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from metalir import provenance, structure, tools
from metalir.backends import avi, exiftool
from metalir.classify import classify
from metalir.detect import EXTENSIONS, detect
from metalir.model import FileResult, Status, Tag
from metalir.profiles import BUILTIN, Profile

_LINK_TAGS = (
    (stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT) if os.name == "nt" else ()
)


class UsageError(Exception):
    pass


def is_link(path: Path) -> bool:
    """Symlinks and Windows junctions; other reparse points (cloud placeholders) are files."""
    if path.is_symlink():
        return True
    return os.name == "nt" and getattr(path.lstat(), "st_reparse_tag", 0) in _LINK_TAGS


def discover(
    paths: Sequence[Path], recursive: bool, exclude: Path | None = None
) -> Iterator[tuple[Path, Path]]:
    """Yield (file, path relative to the argument it came from)."""
    excluded = exclude.resolve() if exclude else None
    for path in paths:
        if is_link(path):
            raise UsageError(f"Links are not followed: {path}")
        if path.is_file():
            yield path, Path(path.name)
        elif path.is_dir():
            yield from _walk(path, path, recursive, excluded)
        else:
            raise UsageError(f"No such file or directory: {path}")


def _walk(
    directory: Path, root: Path, recursive: bool, excluded: Path | None
) -> Iterator[tuple[Path, Path]]:
    for entry in sorted(directory.iterdir()):
        if is_link(entry):
            continue
        if entry.is_dir():
            if recursive and entry.resolve() != excluded:
                yield from _walk(entry, root, recursive, excluded)
        elif entry.is_file() and entry.suffix.lower() in EXTENSIONS:
            yield entry, entry.relative_to(root)


@dataclass
class Analysis:
    format: str
    tags: list[Tag]
    warnings: list[str]
    animated: bool
    block: str | None  # reason code


def analyse(path: Path, format_: str) -> Analysis:
    metadata = exiftool.read(path)
    layout = structure.scan(path, format_)
    raw = [*metadata.tags, *((name, "") for name in layout.unknown)]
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


def failure(path: Path, format_: str | None, error: Exception) -> FileResult:
    reason = "tool_error" if isinstance(error, tools.ToolError) else "corrupt_input"
    if isinstance(error, OSError):
        reason = "io_error"
    return FileResult(str(path), Status.FAILED, format_, reason=reason, warnings=[str(error)])


# Errors that fail one file without stopping the batch.
FILE_ERRORS = (exiftool.CorruptInput, structure.Malformed, avi.Malformed, tools.ToolError, OSError)


def inspect_file(path: Path, profile: Profile) -> FileResult:
    format_ = None
    try:
        format_ = detect(path)
        if format_ is None:
            return FileResult(str(path), Status.UNSUPPORTED, reason="unsupported_format")
        found = analyse(path, format_)
    except tools.ToolMissing:
        raise
    except FILE_ERRORS as error:
        return failure(path, format_, error)
    removed, kept = split(found.tags, profile)
    return FileResult(
        str(path),
        Status.UNCHANGED,
        format_,
        reason=found.block,
        removed=removed,
        kept=kept,
        warnings=found.warnings,
    )


def inspect(
    paths: Sequence[Path], *, recursive: bool = False, profile: Profile = BUILTIN["standard"]
) -> list[FileResult]:
    return [inspect_file(path, profile) for path, _ in discover(paths, recursive)]


@dataclass(frozen=True)
class Dependency:
    name: str
    ok: bool
    detail: str


def doctor() -> list[Dependency]:
    return [_check_exiftool(), _check_ffmpeg(), _check_ffprobe()]


def _check_exiftool() -> Dependency:
    try:
        found = exiftool.version()
    except tools.ToolError as error:
        return Dependency("exiftool", False, str(error))
    text = ".".join(map(str, found))
    minimum = ".".join(map(str, exiftool.MIN_VERSION))
    if found < exiftool.MIN_VERSION:
        return Dependency("exiftool", False, f"version {text} is too old; {minimum} or newer")
    return Dependency("exiftool", True, f"version {text}")


def _check_ffmpeg() -> Dependency:
    try:
        program = tools.find("ffmpeg")
        muxers = tools.run(program, ["-hide_banner", "-muxers"]).stdout.decode("utf-8", "replace")
    except tools.ToolError as error:
        return Dependency("ffmpeg", False, str(error))
    words = set(muxers.split())
    missing = [
        name
        for name in ("framehash", "streamhash", "framemd5", "matroska", "webm")
        if name not in words
    ]
    if missing:
        return Dependency(
            "ffmpeg", False, f"{program} lacks: {', '.join(missing)}; use a full build"
        )
    return Dependency("ffmpeg", True, str(program))


def _check_ffprobe() -> Dependency:
    try:
        return Dependency("ffprobe", True, str(tools.find("ffprobe")))
    except tools.ToolError as error:
        return Dependency("ffprobe", False, str(error))
