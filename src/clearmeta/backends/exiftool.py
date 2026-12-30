"""Everything that talks to ExifTool."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from clearmeta import tools

# 12.24 fixes CVE-2021-22204.
MIN_VERSION = (12, 24)
# File system facts and values ExifTool derives from other tags.
_SKIPPED_GROUPS = ("System", "ExifTool", "Composite")
_ZERO_DATE = "0000:00:00 00:00:00"


class CorruptInput(Exception):
    pass


@dataclass(frozen=True)
class Metadata:
    tags: list[tuple[str, str]]  # ("Group:Tag", value)
    warnings: list[str]


def run(args: Sequence[str], *, cwd: Path | None = None, size: int = 0) -> tools.Completed:
    """Arguments go through stdin: Windows would mangle non-ASCII names on the command line."""
    if any("\n" in arg or "\r" in arg for arg in args):
        raise CorruptInput("Paths with line breaks are not supported. Rename the file.")
    # -config "" must come first, or a .ExifTool_config in HOME would run as code.
    return tools.run(
        tools.find("exiftool"),
        ["-config", "", "-@", "-"],
        stdin="\n".join(["-charset", "filename=utf8", *args]).encode(),
        cwd=cwd,
        timeout=tools.timeout_for(size),
    )


def version() -> tuple[int, ...]:
    text = run(["-ver"]).stdout.decode("ascii", "replace").strip()
    return tuple(int(part) for part in re.findall(r"\d+", text))


def _message(text: str) -> str:
    """ExifTool appends the path to its messages; reports already carry it."""
    return re.sub(r" - .*$", "", text.strip())


def read(path: Path) -> Metadata:
    size = path.stat().st_size
    done = run(
        ["-j", "-G1", "-a", "-ee", "-api", "largefilesupport=1", str(path.resolve())], size=size
    )
    try:
        data = json.loads(done.stdout.decode("utf-8", "replace"))[0]
    except (json.JSONDecodeError, IndexError) as error:
        raise CorruptInput("ExifTool could not read this file.") from error
    tags: list[tuple[str, str]] = []
    warnings: list[str] = []
    for key, value in data.items():
        group, separator, tag = key.partition(":")
        if not separator:
            continue
        text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        # ExifTool reports its own messages under these groups. Elsewhere the name is a
        # key someone typed: a PNG text key may be called Error or Warning.
        message = group == "ExifTool" or group.startswith("Track")
        if message and tag == "Error":
            raise CorruptInput(_message(text))
        if message and tag == "Warning":
            warnings.append(_message(text))
        elif group not in _SKIPPED_GROUPS and text != _ZERO_DATE:
            tags.append((key, text))
    return Metadata(tags, warnings)
