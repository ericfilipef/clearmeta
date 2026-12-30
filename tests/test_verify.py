"""The verifier must reject sabotaged outputs (N1 to N9)."""

import shutil
import struct
from pathlib import Path

import pytest

from clearmeta import core, profiles, tools
from clearmeta.backends import exiftool
from clearmeta.model import Status

pytestmark = pytest.mark.integration


def cleaned(source: Path, folder: Path) -> Path:
    result = core.clean([source], folder, core.Options(profiles.load("strict")))[0]
    assert result.output, result
    return Path(result.output)


def failed_checks(original: Path, copy: Path) -> set[str]:
    result = core.verify_pair(original, copy, profiles.load("strict"))
    assert result.status == Status.FAILED, result
    return {check.name for check in result.checks if not check.passed}


def flip(path: Path, position: int) -> None:
    data = bytearray(path.read_bytes())
    data[position] ^= 1
    path.write_bytes(data)


def ffmpeg(*args: str | Path) -> None:
    done = tools.run(tools.find("ffmpeg"), ["-v", "error", "-y", *map(str, args)])
    assert done.returncode == 0, done.stderr


def exif(*args: str | Path) -> None:
    assert exiftool.run([*map(str, args), "-overwrite_original"]).returncode == 0


@pytest.mark.parametrize(
    ("name", "marker", "check"),
    [("photo.jpg", b"\xff\xda", "payload_hash"), ("photo.png", b"IDAT", "payload_hash"),
     ("clip.mp4", b"mdat", "timeline"), ("photo.apng", b"fdAT", "decoded")],
)  # fmt: skip
def test_changed_byte(fixtures: Path, tmp_path: Path, name: str, marker: bytes, check: str) -> None:
    copy = cleaned(fixtures / name, tmp_path)
    data = copy.read_bytes()
    position = data.rfind(marker) if marker == b"fdAT" else data.find(marker)
    flip(copy, position + 40)
    assert check in failed_checks(fixtures / name, copy)


def test_removed_stream(fixtures: Path, tmp_path: Path) -> None:
    copy = tmp_path / "video-only.mp4"
    ffmpeg("-i", fixtures / "clip.mp4", "-map", "0:v", "-c", "copy", copy)
    assert {"timeline", "properties"} <= failed_checks(fixtures / "clip.mp4", copy)


def test_shifted_timeline(fixtures: Path, tmp_path: Path) -> None:
    """Same packets, delayed audio: stream hashes alone would not notice."""
    copy = tmp_path / "late.mp4"
    source = fixtures / "clip.mp4"
    ffmpeg("-i", source, "-itsoffset", "0.5", "-i", source, "-map", "0:v", "-map", "1:a",
           "-c", "copy", copy)  # fmt: skip
    assert "timeline" in failed_checks(source, copy)


def test_lost_language(fixtures: Path, tmp_path: Path) -> None:
    copy = tmp_path / "nolang.mp4"
    ffmpeg("-i", fixtures / "clip.mp4", "-c", "copy", "-map_metadata", "-1", copy)
    assert "properties" in failed_checks(fixtures / "clip.mp4", copy)


@pytest.mark.parametrize(
    ("argument", "check"),
    [("-Orientation=", "preserved_metadata"), ("-icc_profile:all=", "color_profile")],
)
def test_lost_property(fixtures: Path, tmp_path: Path, argument: str, check: str) -> None:
    copy = cleaned(fixtures / "photo.jpg", tmp_path)
    exif(argument, copy)
    assert check in failed_checks(fixtures / "photo.jpg", copy)


def test_lost_rights(fixtures: Path, tmp_path: Path) -> None:
    copy = cleaned(fixtures / "photo.jpg", tmp_path)
    exif("-Copyright=", copy)
    assert "preserved_metadata" in failed_checks(fixtures / "photo.jpg", copy)


def test_leftover_metadata_is_partial(fixtures: Path, tmp_path: Path) -> None:
    copy = cleaned(fixtures / "photo.jpg", tmp_path)
    exif("-Make=CANARY-MAKE-1a2b", copy)
    result = core.verify_pair(fixtures / "photo.jpg", copy, profiles.load("strict"))
    assert result.status == Status.PARTIAL
    assert [tag.name for tag in result.remaining] == ["IFD0:Make"]


def test_check_that_cannot_run_fails(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> bytes:
        raise tools.ToolError("ffmpeg did not finish")

    monkeypatch.setattr(core.verify.ffmpeg, "packets", broken)
    result = core.clean([fixtures / "clip.mp4"], tmp_path / "out", core.Options())[0]
    assert (result.status, result.reason) == (Status.FAILED, "verification_failed")
    assert not list((tmp_path / "out").iterdir())


def test_different_format_is_rejected(fixtures: Path, tmp_path: Path) -> None:
    copy = tmp_path / "x.jpg"
    shutil.copy(fixtures / "photo.png", copy)
    result = core.verify_pair(fixtures / "photo.jpg", copy, profiles.load("standard"))
    assert result.reason == "format_mismatch"


def test_avi_neutralise_keeps_size_and_timeline(fixtures: Path, tmp_path: Path) -> None:
    """Regression for E5: remuxing an AVI changes its timeline, blanking chunks does not."""
    copy = cleaned(fixtures / "clip.avi", tmp_path)
    original = (fixtures / "clip.avi").read_bytes()
    assert len(copy.read_bytes()) == len(original)
    assert struct.unpack_from("<I", copy.read_bytes(), 4) == struct.unpack_from("<I", original, 4)
