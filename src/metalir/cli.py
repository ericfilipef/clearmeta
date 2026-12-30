"""Arguments, human output and exit codes."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from metalir import __version__, core, profiles, report, tools
from metalir.model import FileResult, Status

OK, INTERNAL, USAGE, DEPENDENCY, FAILED, BLOCKED, PARTIAL = range(7)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print one JSON document")
    common.add_argument("-q", "--quiet", action="store_true", help="only report problems")
    common.add_argument("-v", "--verbose", action="store_true", help="show tool warnings")

    parser = argparse.ArgumentParser(
        prog="metalir",
        description="Remove personal metadata from images and videos without re-encoding.",
    )
    parser.add_argument("--version", action="version", version=f"metalir {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    inspect = commands.add_parser("inspect", parents=[common], help="list metadata")
    inspect.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    inspect.add_argument("-r", "--recursive", action="store_true")
    inspect.add_argument("--show-values", action="store_true", help="print sensitive values")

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


def _print_file(result: FileResult, show_values: bool, verbose: bool) -> None:
    detail = f" [{result.reason}]" if result.reason else ""
    print(f"{result.source}: {result.format or 'unknown'}, {result.status}{detail}")
    for label, tags in (
        ("remove", result.removed),
        ("keep", result.kept),
        ("remaining", result.remaining),
    ):
        for tag in tags:
            if label == "keep" and tag.privacy == "technical" and not verbose:
                continue
            value = report.display_value(tag, show_values)
            shown = "(hidden)" if value is None else value
            print(f"  {label:9} {tag.privacy:11} {tag.name}: {shown}")
    for warning in result.warnings if verbose or result.status == Status.FAILED else []:
        print(f"  warning: {warning}", file=sys.stderr)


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
    handlers = {"inspect": _inspect, "profiles": _profiles, "doctor": _doctor}
    if args.command is None:
        parser.print_help()
        return USAGE
    try:
        return handlers[args.command](args)
    except (core.UsageError, profiles.ProfileError) as error:
        print(f"metalir: {error}", file=sys.stderr)
        return USAGE
    except tools.ToolMissing as error:
        print(f"metalir: {error}", file=sys.stderr)
        return DEPENDENCY
    except KeyboardInterrupt:
        return INTERNAL
    except Exception as error:
        print(f"metalir: unexpected error: {type(error).__name__}: {error}", file=sys.stderr)
        return INTERNAL
