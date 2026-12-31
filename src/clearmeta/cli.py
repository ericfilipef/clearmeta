"""Arguments, human output and exit codes."""

import argparse
import json
import os
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path

from clearmeta import __version__, core, profiles, report, tools
from clearmeta.model import FileResult, Status

OK, INTERNAL, USAGE, DEPENDENCY, FAILED, BLOCKED, PARTIAL = range(7)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print one JSON document")
    common.add_argument("-q", "--quiet", action="store_true", help="only report problems")
    common.add_argument("-v", "--verbose", action="store_true", help="show tool warnings")

    parser = argparse.ArgumentParser(
        prog="clearmeta",
        description="Remove personal metadata from images, video and audio without re-encoding.",
    )
    parser.add_argument("--version", action="version", version=f"clearmeta {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    inspect = commands.add_parser("inspect", parents=[common], help="list metadata")
    inspect.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    inspect.add_argument("-r", "--recursive", action="store_true")
    inspect.add_argument("--show-values", action="store_true", help="print sensitive values")

    clean = commands.add_parser("clean", parents=[common], help="write cleaned copies")
    clean.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    clean.add_argument("-r", "--recursive", action="store_true")
    clean.add_argument("-p", "--profile", default="standard", help="name or .toml file")
    clean.add_argument("-o", "--output", type=Path, default=Path("clearmeta-output"), metavar="DIR")
    clean.add_argument("--dry-run", action="store_true", help="show the plan, write nothing")
    clean.add_argument("--overwrite", action="store_true", help="replace earlier outputs")
    clean.add_argument("--report", type=Path, metavar="FILE", help="also write the JSON report")
    clean.add_argument("--deep", action="store_true", help="also compare decoded frames")
    clean.add_argument(
        "--allow-hdr-change", action="store_true", help="clean files even if HDR rendering is lost"
    )
    clean.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), metavar="N")

    check = commands.add_parser("verify", parents=[common], help="compare a file with its copy")
    check.add_argument("original", type=Path, metavar="ORIGINAL")
    check.add_argument("cleaned", type=Path, metavar="CLEANED")
    check.add_argument("-p", "--profile", default="standard", help="name or .toml file")
    check.add_argument("--deep", action="store_true", help="also compare decoded frames")

    listing = commands.add_parser("profiles", parents=[common], help="list what profiles remove")
    listing.add_argument("name", nargs="?", metavar="NAME")

    commands.add_parser("doctor", parents=[common], help="check external tools")
    return parser


def exit_code(results: Sequence[FileResult]) -> int:
    statuses = {result.status for result in results}
    if Status.FAILED in statuses:
        return FAILED
    if statuses & {Status.BLOCKED, Status.UNSUPPORTED}:
        return BLOCKED
    return PARTIAL if Status.PARTIAL in statuses else OK


def _emit(document: object) -> None:
    print(json.dumps(document, indent=2, ensure_ascii=False))


def _is_report(path: Path) -> bool:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return False
    return (
        isinstance(document, dict)
        and document.get("schema_version") == report.SCHEMA_VERSION
        and isinstance(document.get("clearmeta_version"), str)
        and document.get("command") == "clean"
        and isinstance(document.get("files"), list)
        and isinstance(document.get("summary"), dict)
    )


def _report_destination(path: Path, overwrite: bool) -> None:
    if not os.path.lexists(path):
        return
    if not overwrite:
        raise core.UsageError(f"The report already exists: {path}. Use --overwrite.")
    if core.is_link(path) or not _is_report(path):
        raise core.UsageError(f"Not a ClearMeta report, not overwriting: {path}")


def _write_report(
    path: Path, document: object, media_paths: list[Path], *, overwrite: bool
) -> None:
    # A new file renamed over the old one never writes through a hard link.
    temporary = path.parent / f".clearmeta-{secrets.token_hex(8)}.json"
    try:
        temporary.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        if path.exists() and any(media.exists() and path.samefile(media) for media in media_paths):
            raise core.UsageError("The report and media need different paths.")
        _report_destination(path, overwrite)
        try:
            core.publish(temporary, path, overwrite=overwrite)
        except FileExistsError as error:
            raise core.UsageError(f"The report already exists: {path}.") from error
    finally:
        temporary.unlink(missing_ok=True)


def _printable(text: str) -> str:
    """Names and values come from files: keep their control characters off the terminal."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


def _print_file(result: FileResult, show_values: bool, verbose: bool) -> None:
    detail = f" [{result.reason}]" if result.reason else ""
    print(f"{_printable(result.source)}: {result.format or 'unknown'}, {result.status}{detail}")
    credential_block = result.status == Status.BLOCKED and result.reason == "provenance_present"
    for label, tags in (
        ("removed", result.comparison.removed)
        if result.comparison
        else ("remove", [] if credential_block else result.removed),
        ("kept", result.comparison.kept) if result.comparison else ("keep", result.kept),
        ("remaining", result.remaining),
    ):
        for tag in tags:
            if label in ("keep", "kept") and tag.privacy == "technical" and not verbose:
                continue
            value = report.display_value(tag, show_values, format_=result.format)
            shown = "(hidden)" if value is None else value
            name = report.display_name(tag.name, show_values, format_=result.format)
            print(_printable(f"  {label:9} {tag.privacy:11} {name}: {shown}"))
    for check in result.checks:
        if not check.passed:
            print(f"  failed check: {check.name}", file=sys.stderr)
    if result.output and result.status != Status.FAILED:
        print(f"  output: {_printable(result.output)}")
    if verbose or result.status == Status.FAILED or result.reason == "provenance_present":
        for warning in result.warnings:
            print(f"  warning: {_printable(warning)}", file=sys.stderr)


def _inspect(args: argparse.Namespace) -> int:
    results = core.inspect(args.paths, recursive=args.recursive)
    if args.json:
        _emit(report.build("inspect", results, profile="standard", show_values=args.show_values))
    else:
        for result in results:
            if not args.quiet or result.status in (Status.FAILED, Status.UNSUPPORTED):
                _print_file(result, args.show_values, args.verbose)
    # Inspecting a blocked file is not an error.
    return exit_code(results)


_QUIET = (Status.FAILED, Status.UNSUPPORTED, Status.BLOCKED, Status.PARTIAL)


def _clean(args: argparse.Namespace) -> int:
    if args.jobs < 1:
        raise core.UsageError("--jobs must be 1 or more.")
    if args.report:
        _report_destination(args.report, args.overwrite)
    profile = profiles.load(args.profile)
    options = core.Options(profile, args.dry_run, args.overwrite, args.deep, args.allow_hdr_change)

    def progress(result: FileResult, number: int, total: int) -> None:
        if total > 1 and not (args.quiet or args.json):
            print(f"[{number}/{total}] {result.status}", file=sys.stderr)

    results = core.clean(
        args.paths, args.output, options,
        recursive=args.recursive, jobs=args.jobs, progress=progress, report_path=args.report,
    )  # fmt: skip
    document = report.build("clean", results, profile=profile.name, dry_run=args.dry_run)
    if args.report:
        media_paths = [Path(name) for r in results for name in (r.source, r.output) if name]
        _write_report(args.report, document, media_paths, overwrite=args.overwrite)
    if args.json:
        _emit(document)
    else:
        for result in results:
            if not args.quiet or result.status in _QUIET:
                _print_file(result, False, args.verbose)
    return exit_code(results)


def _verify(args: argparse.Namespace) -> int:
    profile = profiles.load(args.profile)
    result = core.verify_pair(args.original, args.cleaned, profile, deep=args.deep)
    if args.json:
        _emit(report.build("verify", [result], profile=profile.name))
    elif not args.quiet or result.status != Status.CLEANED:
        _print_file(result, False, args.verbose)
    return exit_code([result])


def _profiles(args: argparse.Namespace) -> int:
    selected = [profiles.load(args.name)] if args.name else list(profiles.BUILTIN.values())
    listing = {profile.name: sorted(map(str, profile.remove)) for profile in selected}
    if args.json:
        _emit(listing)
    else:
        for name, removed in listing.items():
            print(f"{name}: removes {', '.join(removed)}")
    return OK


def _doctor(args: argparse.Namespace) -> int:
    checks = core.doctor()
    if args.json:
        _emit([{"name": c.name, "ok": c.ok, "detail": c.detail} for c in checks])
    else:
        for check in checks:
            if not (args.quiet and check.ok):
                print(f"{'ok  ' if check.ok else 'FAIL'} {check.name}: {check.detail}")
    return OK if all(check.ok for check in checks) else DEPENDENCY


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "inspect": _inspect,
        "clean": _clean,
        "verify": _verify,
        "profiles": _profiles,
        "doctor": _doctor,
    }
    if args.command is None:
        parser.print_help()
        return USAGE
    try:
        return handlers[args.command](args)
    except (core.UsageError, profiles.ProfileError) as error:
        print(f"clearmeta: {error}", file=sys.stderr)
        return USAGE
    except tools.ToolMissing as error:
        print(f"clearmeta: {error}", file=sys.stderr)
        return DEPENDENCY
    except KeyboardInterrupt:
        return INTERNAL
    except Exception as error:
        print(f"clearmeta: unexpected error: {type(error).__name__}: {error}", file=sys.stderr)
        return INTERNAL
