"""Everything that talks to ExifTool."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from clearmeta import tools
from clearmeta.classify import png_header_name

# 12.24 fixes CVE-2021-22204.
MIN_VERSION = (12, 24)
# File system facts and values ExifTool derives from other tags.
_SKIPPED_GROUPS = ("System", "ExifTool", "Composite")
_ZERO_DATE = "0000:00:00 00:00:00"
_PNG_CHUNK_IDS = {
    "Gamma": "gAMA",
    "SRGBRendering": "sRGB",
    "Transparency": "tRNS",
    "BackgroundColor": "bKGD",
    "Palette": "PLTE",
    "ProfileName": "iCCP-name",
}


class CorruptInput(Exception):
    pass


@dataclass(frozen=True)
class Metadata:
    tags: list[tuple[str, str]]  # ("Group:Tag", value)
    warnings: list[str]


def run(
    args: Sequence[str], *, cwd: Path | None = None, size: int = 0, executions: int = 1
) -> tools.Completed:
    """Arguments go through stdin: Windows would mangle non-ASCII names on the command line."""
    if any("\n" in arg or "\r" in arg for arg in args):
        raise CorruptInput("Paths with line breaks are not supported. Rename the file.")
    # -config "" must come first, or a .ExifTool_config in HOME would run as code.
    return tools.run(
        tools.find("exiftool"),
        ["-config", "", "-@", "-"],
        stdin="\n".join(["-charset", "filename=utf8", *args]).encode(),
        cwd=cwd,
        timeout=tools.timeout_for(size) * executions,
    )


def version() -> tuple[int, ...]:
    text = run(["-ver"]).stdout.decode("ascii", "replace").strip()
    return tuple(int(part) for part in re.findall(r"\d+", text))


def image_evidence(path: Path) -> tuple[bytes, bytes]:
    """Read the image hash and exact ICC bytes in one ExifTool process."""
    absolute = str(path.resolve())
    # A profile can contain arbitrary bytes, including text that resembles a delimiter.
    request = uuid4().hex
    start, end = f"ICC-start-{request}", f"ICC-end-{request}"
    args = [
        "-api", "ImageHashType=SHA256", "-s3", "-ImageDataHash", absolute,
        "-echo3", start,
        "-execute",
        "-charset", "filename=utf8", "-b", "-icc_profile", absolute,
        "-echo3", end,
    ]  # fmt: skip
    done = run(args, size=path.stat().st_size, executions=2)
    # Newlines in the profile itself are part of its bytes.
    digest, _, rest = done.stdout.partition(b"\n")
    boundary, _, rest = rest.partition(b"\n")
    icc, complete, ending = rest.rpartition(end.encode("ascii"))
    digest = digest.removesuffix(b"\r")
    if (
        done.returncode
        or boundary.removesuffix(b"\r") != start.encode("ascii")
        or not complete
        or ending not in (b"\n", b"\r\n")
        or not re.fullmatch(rb"[0-9a-fA-F]{64}", digest)
    ):
        raise CorruptInput("ExifTool could not verify the image payload and color profile.")
    return digest, icc


def read(path: Path, *, png: bool = False) -> Metadata:
    size = path.stat().st_size
    # PNG text keywords can have the same name as a binary field. Include tag IDs
    # and duplicate instances so the text entry cannot masquerade as that field.
    groups = ["-G0:1:4", "-D"] if png else ["-G0:1"]
    done = run(
        ["-j", *groups, "-a", "-ee", "-api", "largefilesupport=1", str(path.resolve())], size=size
    )
    read_error = "ExifTool could not read metadata. Check that the file is complete and readable."
    try:
        records = json.loads(done.stdout)
    except (json.JSONDecodeError, UnicodeError) as error:
        raise CorruptInput(read_error) from error
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
        raise CorruptInput(read_error)
    data = records[0]
    if not isinstance(data.get("SourceFile"), str) or "File:FileType" not in data:
        raise CorruptInput(read_error)
    # ExifTool counts a PNG text keyword literally named Error as a file error.
    png_keyword = data.get("PNG:Error")
    text_error = (
        png
        and done.returncode == 1
        and isinstance(png_keyword, dict)
        and png_keyword.get("id") == "Error"
        and all(key.startswith("PNG:") for key in data if key.endswith(":Error"))
    )
    if done.returncode and not text_error:
        raise CorruptInput(read_error)
    tags: list[tuple[str, str]] = []
    warnings: list[str] = []
    for key, value in data.items():
        parts = key.split(":")
        if len(parts) == 1:
            continue
        family = parts[0]
        if png and re.fullmatch(r"Copy\d+", parts[-2]):
            del parts[-2]
        group, tag = parts[-2:]
        if png:
            if not isinstance(value, dict) or "id" not in value or "val" not in value:
                raise CorruptInput(read_error)
            tag_id = value["id"]
            value = value["val"]
            # ExifTool identifies binary offsets numerically and chunks by their FourCC.
            if (
                group == "PNG"
                and png_header_name(tag)
                and isinstance(tag_id, str)
                and tag_id != _PNG_CHUNK_IDS.get(tag)
            ):
                group = "PNGText"
        text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        if family == "ExifTool" and tag == "Error":
            raise CorruptInput(read_error)
        if family == "ExifTool" and tag == "Warning":
            warnings.append("ExifTool reported a warning while reading metadata.")
        elif (
            group not in _SKIPPED_GROUPS
            and (group, tag) != ("File", "CurrentIPTCDigest")
            and text != _ZERO_DATE
        ):
            tags.append((f"{group}:{tag}", text))
    return Metadata(tags, warnings)
