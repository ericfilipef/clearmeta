"""The JSON contract, and the only place that decides which values may be shown."""

from collections.abc import Sequence
from typing import Any

from clearmeta import __version__
from clearmeta.model import FileResult, Status, Tag
from clearmeta.model import PrivacyClass as C

SCHEMA_VERSION = "1"
# Only these say nothing about a person, a place or a history.
_SHOWN = frozenset((C.TECHNICAL, C.PREVIEW))
_MAX_VALUE = 200


def display_value(tag: Tag, show_values: bool) -> str | None:
    """None when the value is redacted."""
    if not show_values and tag.privacy not in _SHOWN:
        return None
    return tag.value if len(tag.value) <= _MAX_VALUE else tag.value[:_MAX_VALUE] + "…"


def _tags(tags: Sequence[Tag], show_values: bool) -> list[dict[str, Any]]:
    return [
        {
            "tag": tag.name,
            "class": str(tag.privacy),
            "value": (value := display_value(tag, show_values)),
            "redacted": value is None,
        }
        for tag in tags
    ]


def _file(result: FileResult, show_values: bool) -> dict[str, Any]:
    checks = [
        {"name": c.name, "passed": c.passed, "before": c.before, "after": c.after}
        for c in result.checks
    ]
    return {
        "source": result.source,
        "output": result.output,
        "format": result.format,
        "status": str(result.status),
        "reason": result.reason,
        "removed": _tags(result.removed, show_values),
        "kept": _tags(result.kept, show_values),
        "remaining": _tags(result.remaining, show_values),
        "warnings": result.warnings,
        "verification": {"passed": all(c.passed for c in result.checks), "checks": checks}
        if checks
        else None,
    }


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
