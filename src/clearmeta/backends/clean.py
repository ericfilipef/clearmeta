"""Write a cleaned copy of `source` to `target`, a new file with an ASCII name."""

import os
import shutil
import tempfile
from pathlib import Path

from clearmeta.analysis import QUICKTIME, Analysis, split
from clearmeta.backends import avi, bmff, exiftool, ffmpeg
from clearmeta.detect import AUDIO
from clearmeta.model import PrivacyClass as C
from clearmeta.profiles import Profile

_DATES = [
    f"-QuickTime:{name}=0000:00:00 00:00:00"
    for prefix in ("", "Track", "Media")
    for name in (f"{prefix}CreateDate", f"{prefix}ModifyDate")
]
# Rendering information that `-all=` drops along with the rest.
_RENDERING = (
    "-EXIF:Orientation", "-EXIF:XResolution", "-EXIF:YResolution", "-EXIF:ResolutionUnit",
    "-ColorSpaceTags",
)  # fmt: skip
_PNG_RENDERING = ("-PNG-pHYs:all", "-PNG:Gamma", "-PNG:SRGBRendering")


def write(source: Path, target: Path, found: Analysis, profile: Profile) -> None:
    if found.format in ("mkv", "webm") or found.format in AUDIO - QUICKTIME:
        ffmpeg.clean(source, target, found.format, profile)
    elif found.format == "avi":
        shutil.copyfile(source, target)
        avi.neutralise(target, profile.remove)
    else:
        blank = found.format in bmff.FORMATS and C.UNKNOWN in profile.remove
        if blank and any(t.name == "Structure:BoxTrailer" for t in found.tags):
            # ExifTool refuses to write a file with trailing bytes: cut them from a copy first.
            with tempfile.TemporaryDirectory() as staging:
                copy = Path(staging) / target.name
                shutil.copyfile(source, copy)
                bmff.neutralise(copy)
                _exiftool(copy, target, found, profile)
        else:
            _exiftool(source, target, found, profile)
        if found.format in bmff.FORMATS:
            bmff.neutralise(target, credentials_only=not blank)


def _exiftool(source: Path, target: Path, found: Analysis, profile: Profile) -> None:
    removed, kept = split(found.tags, profile)
    quicktime = found.format in QUICKTIME
    args: list[str] = []
    # Removing unknown data means keeping only what is listed; otherwise delete just the targets.
    remove_all = C.UNKNOWN in profile.remove
    if remove_all:
        args += ["-all=", "--icc_profile:all"]
        if found.format == "jpeg":
            args += ["--JFIF:all", "-JFXX:all="]
        restore = [f"-{t.name}" for t in kept if t.privacy != C.TECHNICAL and _writable(t.name)]
        if found.format == "png":
            restore += _PNG_RENDERING
        args += ["-tagsfromfile", "@", *_RENDERING, *restore]
    elif quicktime and any(t.name.startswith("Keys:") for t in removed):
        # Some keys cannot be deleted one by one: drop the whole group and write back the rest.
        restore = [f"-{t.name}" for t in kept if t.name.startswith("Keys:")]
        args += ["-Keys:All=", *(["-tagsfromfile", "@", *restore] if restore else [])]
    if any(t.name == "Structure:JPEGTrailer" for t in removed):
        args.append("-trailer:all=")  # appended video or data, e.g. a motion photo
    if any(t.privacy == C.PROVENANCE for t in removed):
        args.append("-JUMBF:all=")
    args.append("-XMPToolkit=")
    # TIFF keeps several IFD tags through -all=, so each target is also named.
    args += [
        f"-{t.name}=" for t in removed if _writable(t.name) and not (quicktime and "Date" in t.name)
    ]
    if quicktime and C.TIME in profile.remove:
        args += _DATES
    _run(args, source, target)


def _run(args: list[str], source: Path, target: Path) -> None:
    # Windows cannot start a process in a directory longer than this: stage somewhere short.
    if os.name == "nt" and len(str(target.parent)) > 240:
        with tempfile.TemporaryDirectory() as staging:
            short = Path(staging) / target.name
            _write_copy(args, source, short)
            shutil.move(short, target)
    else:
        _write_copy(args, source, target)


def _write_copy(args: list[str], source: Path, target: Path) -> None:
    # -o expands % codes: only the generated relative name goes there.
    done = exiftool.run(
        [*args, "-o", target.name, str(source.resolve())],
        cwd=target.parent,
        size=source.stat().st_size,
    )
    if done.returncode or not target.is_file():
        raise exiftool.CorruptInput(
            "ExifTool could not write the cleaned copy. Check the file and output directory."
        )


_NOT_WRITABLE = (
    "Structure", "File", "ICC", "Format", "Stream", "Chapter",
    "JUMBF", "CBOR", "C2PA", "JSON", "Jpeg2000",
)  # fmt: skip


def _writable(name: str) -> bool:
    """Leave out what our own scanners report and what ExifTool only derives."""
    group = name.partition(":")[0]
    return not group.startswith(_NOT_WRITABLE) or name == "File:Comment"
