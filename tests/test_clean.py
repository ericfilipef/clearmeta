"""Every format, every profile: clean, check the bytes, and prove the source did not move."""

import hashlib
import shutil
import struct
import zlib
from pathlib import Path

import pytest
from fixtures import IMAGES, canaries_in

from clearmeta import core, profiles
from clearmeta.backends import exiftool
from clearmeta.model import FileResult, Status

pytestmark = pytest.mark.integration

VIDEOS = [
    "clip.mp4", "clip.m4v", "clip.mov", "hdr.mov", "rotated.mp4",
    "movie.mkv", "movie.webm", "clip.avi",
]  # fmt: skip
NAMES = [*(f"photo.{ext}" for ext in IMAGES), *VIDEOS]
# `standard` keeps descriptive text on purpose.
DESCRIPTIVE = {"CANARY-TITLE-5e6f", "CANARY-STRN-6d7e"}


# Subtitles and an attached font: content that is not analysed, so never "fully clean".
NOT_ANALYSED = ("movie.mkv", "movie.webm")
_LEFT = ("Structure:SubtitleTrack", "Structure:Attachment", "Stream3:Filename")


def done(name: str, result: FileResult) -> bool:
    if name not in NOT_ANALYSED:
        return result.status == Status.CLEANED
    return result.status == Status.PARTIAL and all(t.name in _LEFT for t in result.remaining)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(source: Path, output: Path, profile: str = "standard", **options: bool) -> FileResult:
    before = sha(source)
    chosen = core.Options(profiles.load(profile), **options)
    result = core.clean([source], output, chosen)[0]
    assert sha(source) == before, "the source was modified"
    assert not list(output.glob(".clearmeta-*")), "a temporary file was left behind"
    return result


def describe(result: FileResult) -> str:
    failed = [c for c in result.checks if not c.passed]
    return f"{result.status} {result.reason} {failed} {result.remaining} {result.warnings}"


@pytest.mark.parametrize("name", NAMES)
def test_strict_removes_every_canary(fixtures: Path, tmp_path: Path, name: str) -> None:
    result = run(fixtures / name, tmp_path, "strict")
    assert done(name, result), describe(result)
    assert not canaries_in(Path(result.output or "")), describe(result)


def test_jpeg_extension_in_batch(fixtures: Path, tmp_path: Path) -> None:
    source = tmp_path / "inputs"
    source.mkdir()
    for name in ("photo.jpg", "photo.jpeg"):
        shutil.copyfile(fixtures / "photo.jpg", source / name)
    output = tmp_path / "outputs"
    results = core.clean([source], output, core.Options(profiles.BUILTIN["strict"]), jobs=2)
    assert [(r.format, r.status) for r in results] == [("jpeg", Status.CLEANED)] * 2
    assert {path.name for path in output.iterdir()} == {"photo.jpg", "photo.jpeg"}
    assert all(not canaries_in(path) for path in output.iterdir())


def test_strict_removes_iptc_keywords_and_exif_thumbnail(fixtures: Path, tmp_path: Path) -> None:
    source = tmp_path / "preview.jpg"
    shutil.copyfile(fixtures / "photo.jpg", source)
    tiny = fixtures / "raw" / "a.jpg"
    written = exiftool.run([
        "-overwrite_original", "-IPTC:Keywords=CANARY-KEYWORD", "-IPTC:By-line=KEEP-BYLINE",
        f"-ThumbnailImage<={tiny}", "-IFD1:Orientation#=3", str(source),
    ])  # fmt: skip
    assert written.returncode == 0
    profile = profiles.BUILTIN["strict"]
    before = core.inspect_file(source, profile)
    targets = {"IPTC:Keywords", "IFD1:ThumbnailImage"}
    assert targets <= {tag.name for tag in before.removed}

    result = run(source, tmp_path / "out", "strict")
    assert result.status == Status.CLEANED, describe(result)
    assert result.output is not None
    data = Path(result.output).read_bytes()
    assert b"CANARY-KEYWORD" not in data and b"KEEP-BYLINE" in data
    assert result.comparison is not None
    assert targets <= {tag.name for tag in result.comparison.removed}


@pytest.mark.parametrize("name", NAMES)
def test_standard_keeps_only_descriptive_text(fixtures: Path, tmp_path: Path, name: str) -> None:
    result = run(fixtures / name, tmp_path)
    assert done(name, result), describe(result)
    assert canaries_in(Path(result.output or "")) <= DESCRIPTIVE, describe(result)


@pytest.mark.parametrize("name", NAMES)
def test_location_removes_only_location(fixtures: Path, tmp_path: Path, name: str) -> None:
    result = run(fixtures / name, tmp_path, "location")
    assert result.status == Status.UNCHANGED or done(name, result), describe(result)
    left = canaries_in(Path(result.output or ""))
    assert not {c for c in left if "CITY" in c or "ISO6709" in c}, describe(result)


@pytest.mark.parametrize("name", [f"photo.{e}" for e in IMAGES] + ["clip.mp4", "movie.mkv"])
def test_rights_and_synthetic_labels_survive(fixtures: Path, tmp_path: Path, name: str) -> None:
    result = run(fixtures / name, tmp_path, "strict")
    output = Path(result.output or "").read_bytes()
    assert b"KEEP-" in output, describe(result)


@pytest.mark.parametrize("name", NAMES)
def test_second_clean_is_unchanged_and_verify_agrees(
    fixtures: Path, tmp_path: Path, name: str
) -> None:
    first = run(fixtures / name, tmp_path / "one", "strict")
    again = run(Path(first.output or ""), tmp_path / "two", "strict")
    if name in NOT_ANALYSED:
        assert done(name, again), describe(again)
    else:
        assert again.status == Status.UNCHANGED, f"{again.removed} {describe(again)}"
    checked = core.verify_pair(
        fixtures / name, Path(first.output or ""), profiles.load("strict"), deep=True
    )
    assert done(name, checked), describe(checked)


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("ultrahdr.jpg", "hdr_gain_map"),
    ],
)
def test_blocked_files_get_no_output(
    fixtures: Path, tmp_path: Path, name: str, reason: str
) -> None:
    result = run(fixtures / name, tmp_path / "out")
    assert (result.status, result.reason, result.output) == (Status.BLOCKED, reason, None)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("profile", ["location", "standard", "strict"])
def test_exif_thumbnail_and_copied_dimensions(fixtures: Path, tmp_path: Path, profile: str) -> None:
    source = tmp_path / "camera.jpg"
    shutil.copy(fixtures / "signed.jpg", source)
    written = exiftool.run(
        [
            "-overwrite_original", f"-ThumbnailImage<={fixtures / 'raw' / 'a.jpg'}",
            "-IFD1:XResolution=72", "-ExifImageWidth=64", "-ExifImageHeight=48",
            "-IFD0:YCbCrSubSampling#=2 2", str(source),
        ]
    )  # fmt: skip
    assert written.returncode == 0
    names = {tag.name for tag in core.inspect_file(source, profiles.load(profile)).removed}
    assert {"IFD1:ThumbnailImage", "IFD1:XResolution"} <= names
    result = run(source, tmp_path / "out", profile)
    assert result.status == Status.CLEANED, describe(result)


@pytest.mark.parametrize("profile", ["location", "standard", "strict"])
@pytest.mark.parametrize(
    "ext", ["jpg", "png", "mp4", "mov", "avi", "tif", "webp", "gif", "heic", "avif"]
)
def test_content_credentials_are_removed(
    fixtures: Path, tmp_path: Path, ext: str, profile: str
) -> None:
    source = fixtures / f"signed.{ext}"
    result = run(source, tmp_path, profile)
    assert result.status == Status.CLEANED, describe(result)
    assert any(c.name == "credentials_removed" and c.passed for c in result.checks)
    assert not any("Structure:" in w for w in result.warnings), describe(result)
    data = Path(result.output or "").read_bytes()
    assert b"jumb" in source.read_bytes()
    assert b"jumb" not in data and b"c2pa" not in data


def test_credentials_left_behind_fail(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(core.backend, "write", lambda src, dst, *_: shutil.copyfile(src, dst))
    result = run(fixtures / "signed.jpg", tmp_path)
    assert (result.status, result.reason) == (Status.FAILED, "verification_failed")
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(("profile", "kept"), [("location", True), ("standard", False)])
def test_generation_parameters(fixtures: Path, tmp_path: Path, profile: str, kept: bool) -> None:
    data = (fixtures / "photo.png").read_bytes()
    chunks = b""
    for key in (b"prompt", b"workflow", b"parameters"):
        body = b"tEXt" + key + b"\0CANARY-GEN"
        chunks += struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body))
    source = tmp_path / "generated.png"
    source.write_bytes(data[:33] + chunks + data[33:])  # right after IHDR
    result = run(source, tmp_path / "out", profile)
    assert result.status == Status.CLEANED, describe(result)
    output = Path(result.output or "").read_bytes()
    assert (b"CANARY-GEN" in output) == kept
    assert b"trainedAlgorithmicMedia" in output, "the synthetic-content label must survive"


def test_hdr_override(fixtures: Path, tmp_path: Path) -> None:
    result = run(fixtures / "ultrahdr.jpg", tmp_path, allow_hdr_change=True)
    assert result.status == Status.CLEANED, describe(result)


@pytest.mark.parametrize(
    "name",
    ["private-chunk.png", "unknown-chunk.webp", "trailer.gif", "telemetry.mp4", "chapters.mp4"],
)
def test_what_cannot_be_removed_is_reported(fixtures: Path, tmp_path: Path, name: str) -> None:
    result = run(fixtures / name, tmp_path, "strict")
    assert result.status == Status.PARTIAL, describe(result)
    assert result.remaining, describe(result)


@pytest.mark.parametrize("name", ["acentos ção 日本 😀.jpg", "-dash & $(x); '%c %f'.jpg"])
def test_difficult_names(fixtures: Path, tmp_path: Path, name: str) -> None:
    folder = tmp_path / "100% %d sure"
    folder.mkdir()
    shutil.copy(fixtures / "photo.jpg", folder / name)
    result = run(folder / name, folder / "out %f")
    assert result.status == Status.CLEANED, describe(result)
    assert Path(result.output or "").name == name


def test_dry_run_writes_nothing(fixtures: Path, tmp_path: Path) -> None:
    result = run(fixtures / "photo.jpg", tmp_path / "out", dry_run=True)
    assert result.status == Status.PLANNED and result.removed
    assert not (tmp_path / "out").exists()


def test_existing_output_is_refused(fixtures: Path, tmp_path: Path) -> None:
    (tmp_path / "photo.jpg").write_bytes(b"mine")
    result = run(fixtures / "photo.jpg", tmp_path)
    assert (result.status, result.reason) == (Status.FAILED, "output_exists")
    assert (tmp_path / "photo.jpg").read_bytes() == b"mine"
    assert run(fixtures / "photo.jpg", tmp_path, overwrite=True).status == Status.CLEANED


def test_output_over_input_is_refused(fixtures: Path, tmp_path: Path) -> None:
    shutil.copy(fixtures / "photo.jpg", tmp_path / "photo.jpg")
    with pytest.raises(core.UsageError, match="overwrite an input"):
        core.plan([tmp_path / "photo.jpg"], tmp_path, False)


def test_destinations_that_differ_only_in_case(tmp_path: Path) -> None:
    for folder, name in (("a", "x.jpg"), ("b", "X.jpg")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_bytes(b"")
    with pytest.raises(core.UsageError, match="both write"):
        core.plan([tmp_path / "a" / "x.jpg", tmp_path / "b" / "X.jpg"], tmp_path / "out", False)


def test_interruption_leaves_no_output(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(core.verify, "media", interrupt)
    with pytest.raises(KeyboardInterrupt):
        core.clean([fixtures / "photo.jpg"], tmp_path, core.Options())
    assert not list(tmp_path.iterdir())
