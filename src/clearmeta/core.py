"""inspect, clean and verify. Never prints."""

import os
import secrets
import shutil
import stat
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from clearmeta import structure, tools, verify
from clearmeta.analysis import Analysis, analyse, compare, split
from clearmeta.backends import avi, exiftool, ffmpeg
from clearmeta.backends import clean as backend
from clearmeta.detect import EXTENSIONS, detect
from clearmeta.model import FileResult, Status
from clearmeta.profiles import BUILTIN, Profile

_LINK_TAGS = (
    (stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT) if os.name == "nt" else ()
)
_SUFFIXES = {"jpeg": ".jpg", "tiff": ".tif"}
# Errors that fail one file without stopping the batch.
FILE_ERRORS = (
    exiftool.CorruptInput,
    ffmpeg.Failed,
    structure.Malformed,
    avi.Malformed,
    tools.ToolError,
    OSError,
)

Progress = Callable[[FileResult, int, int], None]
_CREDENTIAL_SCOPE = "Credential authenticity was not validated."


class UsageError(Exception):
    pass


@dataclass(frozen=True)
class Options:
    profile: Profile = BUILTIN["standard"]
    dry_run: bool = False
    overwrite: bool = False
    deep: bool = False
    allow_hdr_change: bool = False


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
        if not os.path.lexists(path):
            raise UsageError(f"No such file or directory: {path}")
        if is_link(path):
            raise UsageError(f"Links are not followed: {path}. Pass the real path.")
        if path.is_dir():
            yield from _walk(path, path, recursive, excluded)
        else:
            yield path, Path(path.name)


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


def failure(path: Path, format_: str | None, error: Exception) -> FileResult:
    reason = "corrupt_input"
    if isinstance(error, tools.ToolError):
        reason = "tool_error"
    elif isinstance(error, OSError):
        reason = "io_error"
    return FileResult(str(path), Status.FAILED, format_, reason=reason, warnings=[str(error)])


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
    warnings = [*found.warnings]
    if found.block == "provenance_present":
        warnings.append(_CREDENTIAL_SCOPE)
    return FileResult(
        str(path),
        Status.UNCHANGED,
        format_,
        reason=found.block,
        removed=removed,
        kept=kept,
        warnings=warnings,
    )


def inspect(
    paths: Sequence[Path], *, recursive: bool = False, profile: Profile = BUILTIN["standard"]
) -> list[FileResult]:
    return [inspect_file(path, profile) for path, _ in discover(paths, recursive)]


def plan(
    paths: Sequence[Path], output: Path, recursive: bool, *, report_path: Path | None = None
) -> list[tuple[Path, Path]]:
    """Pair every input with its destination, refusing ambiguous or destructive plans."""
    if os.path.lexists(output) and (is_link(output) or not output.is_dir()):
        raise UsageError(f"The output must be a real directory: {output}")
    root = output.resolve()
    jobs = [(src, root / relative) for src, relative in discover(paths, recursive, output)]
    # normcase does not fold case on macOS, so compare case-insensitively everywhere.
    seen: dict[str, Path] = {}
    inputs = {str(src.resolve()).casefold() for src, _ in jobs}
    report_key = str(report_path.resolve()).casefold() if report_path is not None else None
    if report_key in inputs:
        raise UsageError("The report would overwrite an input.")
    for src, destination in jobs:
        key = str(destination).casefold()
        if key == report_key or (
            report_path is not None
            and destination.exists()
            and report_path.exists()
            and destination.samefile(report_path)
        ):
            raise UsageError("The report and media output need different paths.")
        if key in seen:
            raise UsageError(f"{seen[key]} and {src} would both write {destination}.")
        seen[key] = src
        if key in inputs:
            raise UsageError(f"The output would overwrite an input: {destination}. Use another -o.")
    return jobs


def clean_file(source: Path, destination: Path, root: Path, options: Options) -> FileResult:
    format_ = None
    try:
        before = source.stat()
        format_ = detect(source)
        if format_ is None:
            return FileResult(str(source), Status.UNSUPPORTED, reason="unsupported_format")
        found = analyse(source, format_)
        removed, kept = split(found.tags, options.profile)
        result = FileResult(
            str(source), Status.PLANNED, format_, removed=removed, kept=kept,
            warnings=found.warnings,
        )  # fmt: skip
        if found.block == "provenance_present" or (
            found.block == "hdr_gain_map" and not options.allow_hdr_change
        ):
            result.status, result.reason = Status.BLOCKED, found.block
            if found.block == "provenance_present":
                result.remaining = list(removed)
                result.warnings.append(_CREDENTIAL_SCOPE)
            return result
        if options.dry_run:
            return result
        _write(source, destination, root, found, options, result, before)
        return result
    except tools.ToolMissing:
        raise
    except FILE_ERRORS as error:
        return failure(source, format_, error)


def _write(
    source: Path,
    destination: Path,
    root: Path,
    found: Analysis,
    options: Options,
    result: FileResult,
    before: os.stat_result,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    # A link below the output directory could lead outside it.
    if not destination.parent.resolve().is_relative_to(root) or (
        os.path.lexists(destination) and is_link(destination)
    ):
        result.status, result.reason = Status.FAILED, "unsafe_destination"
        return
    if destination.exists() and (not options.overwrite or destination.samefile(source)):
        result.status, result.reason = Status.FAILED, "output_exists"
        result.warnings.append("Use --overwrite to replace an earlier output.")
        return
    if shutil.disk_usage(destination.parent).free < source.stat().st_size * 2:
        result.status, result.reason = Status.FAILED, "disk_full"
        return
    suffix = _SUFFIXES.get(found.format, f".{found.format}")
    temporary = destination.parent / f".clearmeta-{secrets.token_hex(8)}{suffix}"
    produced = found
    try:
        if result.removed:
            backend.write(source, temporary, found, options.profile)
            produced = analyse(temporary, found.format)
            result.checks = verify.media(
                source, temporary, found, produced, options.profile, deep=options.deep
            )
            result.remaining, _ = split(produced.tags, options.profile)
            result.status = Status.PARTIAL if result.remaining else Status.CLEANED
        else:
            shutil.copyfile(source, temporary)
            result.status = Status.UNCHANGED
            result.checks = [verify.copied(source, temporary)]
            if options.deep and result.checks[0].passed:
                result.checks.extend(
                    verify.media(source, temporary, found, produced, options.profile, deep=True)
                )
        if not all(check.passed for check in result.checks):
            result.status, result.reason = Status.FAILED, "verification_failed"
            return
        if result.removed and (lost := verify.dropped(found, produced, options.profile)):
            result.warnings.append(f"Could not keep: {', '.join(lost)}")
        try:
            after = source.stat()
        except FileNotFoundError:
            result.status, result.reason = Status.FAILED, "source_changed"
            return
        if not os.path.samestat(before, after) or (
            before.st_size, before.st_mtime_ns, before.st_ctime_ns
        ) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):  # fmt: skip
            result.status, result.reason = Status.FAILED, "source_changed"
            return
        if not destination.parent.resolve().is_relative_to(root) or (
            os.path.lexists(destination) and is_link(destination)
        ):
            result.status, result.reason = Status.FAILED, "unsafe_destination"
            return
        if destination.exists() and os.path.samestat(destination.stat(), before):
            result.status, result.reason = Status.FAILED, "output_exists"
            return
        try:
            publish(temporary, destination, overwrite=options.overwrite)
        except FileExistsError:
            result.status, result.reason = Status.FAILED, "output_exists"
            result.warnings.append("Use --overwrite to replace an earlier output.")
            return
        result.output = str(destination)
        result.comparison = compare(found, produced, options.profile)
    finally:
        temporary.unlink(missing_ok=True)


def publish(temporary: Path, destination: Path, *, overwrite: bool) -> None:
    if overwrite:
        os.replace(temporary, destination)
    elif os.name == "nt":
        os.rename(temporary, destination)
    else:
        # POSIX rename replaces an existing name. A hard link publishes without replacing it.
        os.link(temporary, destination)


def clean(
    paths: Sequence[Path],
    output: Path,
    options: Options,
    *,
    recursive: bool = False,
    jobs: int = 1,
    progress: Progress | None = None,
    report_path: Path | None = None,
) -> list[FileResult]:
    planned = plan(paths, output, recursive, report_path=report_path)
    root = output.resolve()
    results: list[FileResult] = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(clean_file, src, dst, root, options) for src, dst in planned]
        try:
            for number, future in enumerate(futures, 1):
                results.append(future.result())
                if progress:
                    progress(results[-1], number, len(futures))
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    return results


def verify_pair(
    original: Path, cleaned: Path, profile: Profile, *, deep: bool = False
) -> FileResult:
    for path in (original, cleaned):
        if not path.is_file():
            raise UsageError(f"Not a file: {path}")
    format_ = None
    try:
        format_ = detect(original)
        if format_ is None or detect(cleaned) != format_:
            return FileResult(
                str(original), Status.FAILED, format_, str(cleaned), reason="format_mismatch"
            )
        source, produced = analyse(original, format_), analyse(cleaned, format_)
        protected = any(item.block == "provenance_present" for item in (source, produced))
        checks = (
            verify.protected_copy(original, cleaned)
            if protected
            else verify.media(original, cleaned, source, produced, profile, deep=deep)
        )
    except tools.ToolMissing:
        raise
    except FILE_ERRORS as error:
        return failure(original, format_, error)
    remaining, kept = split(produced.tags, profile)
    result = FileResult(
        str(original), Status.CLEANED, format_, str(cleaned), kept=kept, remaining=remaining,
        checks=checks,
    )  # fmt: skip
    if not all(check.passed for check in checks):
        result.status, result.reason = Status.FAILED, "verification_failed"
    elif remaining:
        result.status = Status.PARTIAL
    elif protected:
        result.status = Status.UNCHANGED
    if protected:
        result.warnings.append(_CREDENTIAL_SCOPE)
        if result.status != Status.FAILED:
            result.reason = "provenance_present"
    if result.status != Status.FAILED:
        result.comparison = compare(source, produced, profile)
    return result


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
        return Dependency("exiftool", False, f"version {text} is too old; install {minimum}+")
    return Dependency("exiftool", True, f"version {text}")


def _check_ffmpeg() -> Dependency:
    try:
        program = tools.find("ffmpeg")
        muxers = tools.run(program, ["-hide_banner", "-muxers"]).stdout.decode("utf-8", "replace")
    except tools.ToolError as error:
        return Dependency("ffmpeg", False, str(error))
    words = set(muxers.split())
    needed = ("framehash", "framemd5", "matroska", "webm", "mp3", "wav", "adts", "flac")
    if missing := [name for name in needed if name not in words]:
        detail = f"{program} lacks {', '.join(missing)}; install a full build"
        return Dependency("ffmpeg", False, detail)
    return Dependency("ffmpeg", True, str(program))


def _check_ffprobe() -> Dependency:
    try:
        return Dependency("ffprobe", True, str(tools.find("ffprobe")))
    except tools.ToolError as error:
        return Dependency("ffprobe", False, str(error))
