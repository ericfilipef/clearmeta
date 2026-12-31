"""Find Content Credentials (C2PA) and HDR gain maps: both block a clean."""

import re
from collections.abc import Iterable
from pathlib import Path

_C2PA_UUID = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")
# A JUMBF superbox is immediately followed by its description box.
_JUMBF = re.compile(rb"jumb.{4}jumd", re.DOTALL)
_GAIN_MAP = re.compile(
    rb"ns\.adobe\.com/hdr-gain-map/|urn:iso:std:iso:ts:21496|aux:hdrgainmap", re.IGNORECASE
)
_BLOCK = 1 << 20
_OVERLAP = 128
_CREDENTIAL_TAGS = frozenset(
    {"provenance", "contentcredentials", "c2pamanifest", "digitalsignature"}
)


def _scan(path: Path, *needles: re.Pattern[bytes] | bytes) -> set[int]:
    """Indexes of the needles found anywhere in the file, reading it in blocks."""
    found: set[int] = set()
    tail = b""
    with open(path, "rb") as stream:
        while block := stream.read(_BLOCK):
            data = tail + block
            for index, needle in enumerate(needles):
                if needle.search(data) if isinstance(needle, re.Pattern) else needle in data:
                    found.add(index)
            tail = data[-_OVERLAP:]
    return found


def sidecar_paths(path: Path) -> tuple[Path, Path]:
    return path.with_suffix(".c2pa"), path.with_name(path.name + ".c2pa")


def credential_indicator(name: str) -> bool:
    group, _, tag = name.partition(":")
    return (
        group.startswith(("JUMBF", "C2PA"))
        or name == "Structure:PNGChunk-caBX"
        or re.sub(r"[ _-]", "", tag.lower()) in _CREDENTIAL_TAGS
    )


def has_c2pa(path: Path, tags: Iterable[tuple[str, str]]) -> bool:
    """Presence only: signatures are not validated."""
    if any(credential_indicator(name) for name, _ in tags):
        return True
    if any(sidecar.exists() for sidecar in sidecar_paths(path)):
        return True
    return bool(_scan(path, _JUMBF, _C2PA_UUID))


def has_gain_map(path: Path, format_: str, tags: Iterable[tuple[str, str]]) -> bool:
    if format_ not in ("jpeg", "heic", "avif"):
        return False
    if any(name.startswith(("XMP-hdrgm:", "XMP-HDRGainMap:")) for name, _ in tags):
        return True
    needles: list[re.Pattern[bytes] | bytes] = [_GAIN_MAP]
    if format_ != "jpeg":
        needles.append(re.compile(rb"infe.{4}\x00{0,2}.{2}\x00\x00tmap", re.DOTALL))
    return bool(_scan(path, *needles))
