"""The JSON contract, and the only place that decides which values may be shown."""

import re
from collections.abc import Sequence
from typing import Any

from clearmeta import __version__
from clearmeta.classify import png_header_name
from clearmeta.model import FileResult, Status, Tag
from clearmeta.model import PrivacyClass as C

SCHEMA_VERSION = "1"
# Only these say nothing about a person, a place or a history.
_SHOWN = frozenset((C.TECHNICAL, C.PREVIEW))
_MAX_VALUE = 200
_CUSTOM_KEY = "(custom key)"
_STRUCTURAL_IDS = ("AVIChunk-", "GIFApplication-", "PNGChunk-", "WebPChunk-")
_FREE_TEXT = frozenset(
    {
        "AttachedFileName", "CompressorName", "FontName", "HandlerVendorID",
        "ProfileName", "VendorID", "VendorId",
    }
)  # fmt: skip


def display_name(name: str, show_values: bool = False, *, format_: str | None = None) -> str:
    group, _, tag = name.partition(":")
    if show_values:
        return f"PNG:{tag}" if group == "PNGText" else name
    if group == "Structure":
        for prefix in _STRUCTURAL_IDS:
            if tag.startswith(prefix):
                return f"{group}:{prefix}{_CUSTOM_KEY}"
        return name
    if group in ("PNG", "PNGText") and (group == "PNGText" or not png_header_name(tag)):
        return f"PNG:{_CUSTOM_KEY}"
    if group.startswith("XMP"):
        return f"XMP:{_CUSTOM_KEY}"
    if group in ("Keys", "Matroska", "Format") or re.fullmatch(r"(Stream|Chapter)\d+", group):
        return f"{group}:{_CUSTOM_KEY}"
    if format_ in ("mkv", "webm") and re.fullmatch(r"Track\d+", group):
        return f"{group}:{_CUSTOM_KEY}"
    return name


def display_value(tag: Tag, show_values: bool, *, format_: str | None = None) -> str | None:
    """None when the value is redacted."""
    if not show_values and (
        tag.privacy not in _SHOWN
        or display_name(tag.name, format_=format_) != tag.name
        or tag.name.startswith("ICC")
        or tag.name.partition(":")[2] in _FREE_TEXT
    ):
        return None
    return tag.value if len(tag.value) <= _MAX_VALUE else tag.value[:_MAX_VALUE] + "…"


def _tags(tags: Sequence[Tag], show_values: bool, format_: str | None) -> list[dict[str, Any]]:
    return [
        {
            "tag": display_name(tag.name, show_values, format_=format_),
            "class": str(tag.privacy),
            "value": (value := display_value(tag, show_values, format_=format_)),
            "redacted": value is None,
        }
        for tag in tags
    ]


def _file(result: FileResult, show_values: bool) -> dict[str, Any]:
    checks = [
        {"name": c.name, "passed": c.passed, "before": c.before, "after": c.after}
        for c in result.checks
    ]
    rendered = {
        "source": result.source,
        "output": result.output,
        "format": result.format,
        "status": str(result.status),
        "reason": result.reason,
        "removed": _tags(result.removed, show_values, result.format),
        "kept": _tags(result.kept, show_values, result.format),
        "remaining": _tags(result.remaining, show_values, result.format),
        "warnings": result.warnings,
        "verification": {"passed": all(c.passed for c in result.checks), "checks": checks}
        if checks
        else None,
    }
    if result.comparison is not None:
        rendered["comparison"] = {
            "removed": _tags(result.comparison.removed, show_values, result.format),
            "kept": _tags(result.comparison.kept, show_values, result.format),
        }
    return rendered


def build(
    command: str,
    results: Sequence[FileResult],
    *,
    profile: str,
    dry_run: bool = False,
    show_values: bool = False,
) -> dict[str, Any]:
    summary = {"total": len(results), **{str(status): 0 for status in Status}}
    for result in results:
        summary[str(result.status)] += 1
    return {
        "schema_version": SCHEMA_VERSION,
        "clearmeta_version": __version__,
        "command": command,
        "profile": profile,
        "dry_run": dry_run,
        "summary": summary,
        "files": [_file(result, show_values) for result in results],
    }
