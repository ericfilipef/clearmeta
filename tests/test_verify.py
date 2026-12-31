"""The verifier must reject sabotaged outputs (N1 to N9)."""

import shutil
import struct
from collections.abc import Sequence
from pathlib import Path

import pytest
from c2pa import Context, Reader
from PIL import Image

from clearmeta import core, profiles, provenance, report, tools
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
    assert result.comparison is not None
    assert "IFD0:Make" not in {tag.name for tag in result.comparison.removed}
    assert "IFD0:Model" in {tag.name for tag in result.comparison.removed}
    assert "IFD0:Orientation" in {tag.name for tag in result.comparison.kept}
    comparison = report.build("verify", [result], profile="strict")["files"][0]["comparison"]
    sensitive = next(tag for tag in comparison["removed"] if tag["tag"] == "IFD0:Model")
    assert sensitive["value"] is None and sensitive["redacted"]


@pytest.mark.parametrize("name", ["signed.jpg", "signed.png", "signed.mp4"])
def test_signed_copy_is_comparable_without_rewriting(
    fixtures: Path, tmp_path: Path, name: str
) -> None:
    original = fixtures / name
    copy = tmp_path / name
    profile = profiles.BUILTIN["strict"]
    before = original.read_bytes()
    ctx = Context.from_dict({"verify": {"remote_manifest_fetch": False, "ocsp_fetch": False}})
    with Reader(str(original), context=ctx) as reader:
        assert reader.get_validation_state() == "Valid", reader.get_validation_results()
    shutil.copyfile(original, copy)

    inspected = core.inspect_file(original, profile)
    assert inspected.status == Status.UNCHANGED
    assert any(tag.value.startswith("CANARY-") for tag in inspected.removed)
    assert any(provenance.credential_indicator(tag.name) for tag in inspected.kept)
    assert all(not provenance.credential_indicator(tag.name) for tag in inspected.removed)
    blocked = core.clean([original], tmp_path / "out", core.Options(profile))[0]
    assert blocked.status == Status.BLOCKED
    assert blocked.remaining == inspected.removed and blocked.output is None
    assert not (tmp_path / "out").exists()

    result = core.verify_pair(original, copy, profile)
    assert (result.status, result.reason) == (Status.PARTIAL, "provenance_present"), result
    assert result.remaining == inspected.removed
    assert result.comparison is not None and not result.comparison.removed
    assert [(check.name, check.passed) for check in result.checks] == [
        ("file_hash", True), ("credential_sidecars", True),
    ]  # fmt: skip
    with Reader(str(copy), context=ctx) as reader:
        assert reader.get_validation_state() == "Valid", reader.get_validation_results()
    assert original.read_bytes() == copy.read_bytes() == before


def test_signed_pair_rejects_different_asset_bytes(fixtures: Path) -> None:
    assert failed_checks(fixtures / "signed.jpg", fixtures / "photo.jpg") == {"file_hash"}


def test_check_that_cannot_run_fails(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> bytes:
        raise tools.ToolError("ffmpeg did not finish")

    monkeypatch.setattr(core.verify.ffmpeg, "packets", broken)
    result = core.clean([fixtures / "clip.mp4"], tmp_path / "out", core.Options())[0]
    assert (result.status, result.reason) == (Status.FAILED, "verification_failed")
    assert not list((tmp_path / "out").iterdir())


def test_empty_comparison_is_not_evidence(tmp_path: Path) -> None:
    check = core.verify._compare("timeline", lambda path: b"", tmp_path / "a", tmp_path / "b")
    assert not check.passed


def test_failed_color_profile_read_is_not_an_absent_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "image.gif"
    Image.new("RGB", (16, 8), "blue").save(source)
    run = exiftool.run

    def broken(
        args: Sequence[str], *, cwd: Path | None = None, size: int = 0, executions: int = 1
    ) -> tools.Completed:
        if "-icc_profile" in args:
            return tools.Completed(1, b"", b"")
        return run(args, cwd=cwd, size=size, executions=executions)

    monkeypatch.setattr(exiftool, "run", broken)
    assert "color_profile" in failed_checks(source, source)


@pytest.mark.parametrize("with_icc", [True, False])
def test_image_evidence_matches_separate_reads(
    fixtures: Path, tmp_path: Path, with_icc: bool
) -> None:
    source = tmp_path / "cor-árvore.jpg"
    shutil.copyfile(fixtures / "photo.jpg", source)
    if not with_icc:
        exif("-icc_profile:all=", source)
    expected_hash = exiftool.run(
        ["-s3", "-api", "ImageHashType=SHA256", "-ImageDataHash", str(source)]
    ).stdout.strip()
    expected_icc = exiftool.run(["-b", "-icc_profile", str(source)]).stdout
    assert expected_hash and bool(expected_icc) is with_icc
    assert exiftool.image_evidence(source) == (expected_hash, expected_icc)


def test_incomplete_image_evidence_prevents_delivery(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = exiftool.run

    def truncated(
        args: Sequence[str], *, cwd: Path | None = None, size: int = 0, executions: int = 1
    ) -> tools.Completed:
        if "-execute" in args:
            boundary = args[args.index("-echo3") + 1].encode("ascii")
            return tools.Completed(0, b"0" * 64 + b"\n" + boundary + b"\n", b"")
        return run(args, cwd=cwd, size=size, executions=executions)

    monkeypatch.setattr(exiftool, "run", truncated)
    result = core.clean([fixtures / "photo.jpg"], tmp_path / "out", core.Options())[0]
    assert (result.status, result.reason) == (Status.FAILED, "verification_failed")
    assert {"payload_hash", "color_profile"} <= {c.name for c in result.checks if not c.passed}
    assert not list((tmp_path / "out").iterdir())


def test_different_format_is_rejected(fixtures: Path, tmp_path: Path) -> None:
    copy = tmp_path / "x.jpg"
    shutil.copy(fixtures / "photo.png", copy)
    result = core.verify_pair(fixtures / "photo.jpg", copy, profiles.load("standard"))
    assert result.reason == "format_mismatch"


def test_new_orientation_is_a_media_change(tmp_path: Path) -> None:
    source = tmp_path / "original.jpg"
    copy = tmp_path / "rotated.jpg"
    Image.new("RGB", (16, 8), "blue").save(source)
    shutil.copyfile(source, copy)
    exif("-Orientation#=6", copy)
    assert "preserved_metadata" in failed_checks(source, copy)


def test_added_animation_is_a_media_change(tmp_path: Path) -> None:
    source = tmp_path / "still.png"
    copy = tmp_path / "animated.png"
    first = Image.new("RGB", (16, 8), "blue")
    first.save(source)
    first.save(
        copy, save_all=True, append_images=[Image.new("RGB", first.size, "red")], duration=100
    )
    assert "properties" in failed_checks(source, copy)


def test_avi_neutralise_keeps_size_and_timeline(fixtures: Path, tmp_path: Path) -> None:
    """Regression for E5: remuxing an AVI changes its timeline, blanking chunks does not."""
    copy = cleaned(fixtures / "clip.avi", tmp_path)
    original = (fixtures / "clip.avi").read_bytes()
    assert len(copy.read_bytes()) == len(original)
    assert struct.unpack_from("<I", copy.read_bytes(), 4) == struct.unpack_from("<I", original, 4)
