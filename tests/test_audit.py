"""Regression tests for the F7.4 audit findings (container canaries and typed key names)."""

import struct
from pathlib import Path

import pytest
from fixtures import _exiftool, _ffmpeg
from PIL import Image, PngImagePlugin

from clearmeta import core, profiles
from clearmeta.classify import classify
from clearmeta.cli import main
from clearmeta.model import FileResult, Status
from clearmeta.model import PrivacyClass as C

SECRET = b"AUDIT-CANARY-12.5,-45.25"


def _box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", len(payload) + 8, kind) + payload


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return kind + struct.pack("<I", len(payload)) + payload + bytes(len(payload) & 1)


def _clean(source: Path, out: Path, profile: str = "strict") -> FileResult:
    options = core.Options(profiles.load(profile), deep=False)
    return core.clean([source], out, options)[0]


@pytest.mark.parametrize(
    "name",
    [
        "XMP-iptcCore:CreatorWorkEmail",
        "XMP-iptcCore:CreatorWorkTelephone",
        "XMP-iptcCore:CreatorAddress",
        "XMP-iptcCore:CreatorPostalCode",
        "XMP-iptcCore:CreatorWorkURL",
        "XMP-plus:LicensorEmail",
        "XMP-plus:LicensorStreetAddress",
        "XMP-x:RightsEmail",
        "XMP-x:OwnerCredit",
    ],
)
def test_contact_data_is_not_a_right(name: str) -> None:
    assert classify(name, "v") == C.PERSONAL


@pytest.mark.parametrize(
    "name", ["EXIF:Artist", "XMP-dc:Creator", "XMP-dc:Rights-en", "IPTC:By-line"]
)
def test_rights_names_are_kept(name: str) -> None:
    assert classify(name, "v") == C.RIGHTS


@pytest.mark.parametrize(
    "name",
    [
        "PNG:Filename",
        "PNG:Duration",
        "PNG:Language",
        "PNG:Quality",
        "XMP-x:Encoding",
        "Keys:Duration",
        "Format:Filename",
        "Format:Duration",
    ],
)
def test_typed_key_names_are_not_technical(name: str) -> None:
    assert classify(name, "v") != C.TECHNICAL


def test_lav_prefix_is_not_enough() -> None:
    assert classify("Format:Encoder", "Lavf61.7.100") == C.TECHNICAL
    assert classify("Stream0:Encoder", "Lavc61.19.100 libx264") == C.TECHNICAL
    assert classify("Format:Encoder", "Lavf by someone at home") == C.SOFTWARE


@pytest.fixture
def jpeg(tmp_path: Path) -> Path:
    path = tmp_path / "a.jpg"
    Image.new("RGB", (32, 32), (200, 30, 40)).save(path)
    return path


@pytest.fixture
def video(tmp_path: Path) -> Path:
    _ffmpeg(tmp_path, "-f", "lavfi", "-i", "testsrc=s=64x64:d=1:r=5", "-c:v", "libx264", "v.mp4")
    return tmp_path / "v.mp4"


@pytest.mark.integration
@pytest.mark.parametrize("kind", ["trailer", "segment"])
def test_jpeg_data_exiftool_does_not_list(tmp_path: Path, jpeg: Path, kind: str) -> None:
    data = jpeg.read_bytes()
    segment = b"\xff\xe9" + struct.pack(">H", len(SECRET) + 2) + SECRET
    jpeg.write_bytes(data + SECRET if kind == "trailer" else data[:2] + segment + data[2:])
    result = _clean(jpeg, tmp_path / "out")
    assert result.status == Status.CLEANED, result
    assert SECRET not in Path(str(result.output)).read_bytes()


@pytest.mark.integration
def test_motion_photo_video_is_removed_by_location(tmp_path: Path, jpeg: Path, video: Path) -> None:
    _exiftool(tmp_path, "-overwrite_original", "-UserData:GPSCoordinates=12.5, -45.25", video.name)
    jpeg.write_bytes(jpeg.read_bytes() + video.read_bytes())
    result = _clean(jpeg, tmp_path / "out", "location")
    assert result.status == Status.CLEANED, result
    assert b"+12.5" not in Path(str(result.output)).read_bytes()


@pytest.mark.integration
@pytest.mark.parametrize(
    "extra",
    [
        _box(b"free", SECRET),
        _box(b"uuid", bytes(16) + SECRET),
        _box(b"zzzz", SECRET),
        SECRET,
    ],
    ids=["free", "uuid", "unknown", "trailer"],
)
def test_mp4_boxes_are_blanked(tmp_path: Path, video: Path, extra: bytes) -> None:
    video.write_bytes(video.read_bytes() + extra)
    result = _clean(video, tmp_path / "out")
    assert result.status == Status.CLEANED, result
    assert SECRET not in Path(str(result.output)).read_bytes()


@pytest.mark.integration
@pytest.mark.parametrize("where", ["unknown", "xmp", "trailer"])
def test_avi_private_blocks_are_blanked(tmp_path: Path, where: str) -> None:
    _ffmpeg(tmp_path, "-f", "lavfi", "-i", "testsrc=s=64x64:d=1:r=5", "-c:v", "mpeg4", "a.avi")
    source = tmp_path / "a.avi"
    data = source.read_bytes()
    if where == "trailer":
        data += SECRET
    else:
        data += _chunk(b"PRVT" if where == "unknown" else b"_PMX", SECRET)
        data = data[:4] + struct.pack("<I", len(data) - 8) + data[8:]
    source.write_bytes(data)
    result = _clean(source, tmp_path / "out")
    assert result.status == Status.CLEANED, result
    assert SECRET not in Path(str(result.output)).read_bytes()


@pytest.mark.integration
def test_webm_keeps_alpha_mode(tmp_path: Path) -> None:
    _ffmpeg(
        tmp_path, "-f", "lavfi", "-i", "color=red@0.4:s=64x64:d=1:r=5,format=yuva420p",
        "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
        "-metadata", "title=T", "a.webm",
    )  # fmt: skip
    result = _clean(tmp_path / "a.webm", tmp_path / "out")
    assert result.status == Status.CLEANED, result
    assert b"\x53\xc0\x81\x01" in Path(str(result.output)).read_bytes()


@pytest.mark.integration
@pytest.mark.parametrize("kind", ["attachment", "subtitle"])
def test_mkv_content_that_is_not_analysed_is_partial(
    tmp_path: Path, video: Path, kind: str
) -> None:
    (tmp_path / "s.srt").write_text("1\n00:00:00,000 --> 00:00:00,500\nhome\n", encoding="utf-8")
    extra = (
        ["-attach", "s.srt", "-metadata:s:t", "mimetype=text/plain"]
        if kind == "attachment"
        else ["-i", "s.srt", "-c:s", "srt"]
    )
    order = ["-i", "v.mp4", *extra] if kind == "attachment" else ["-i", "v.mp4", *extra[:2]]
    codecs = ["-c", "copy"] if kind == "attachment" else ["-c:v", "copy", "-c:s", "srt"]
    _ffmpeg(tmp_path, *order, *codecs, "a.mkv")
    for profile in ("location", "strict"):
        assert _clean(tmp_path / "a.mkv", tmp_path / profile, profile).status == Status.PARTIAL


@pytest.mark.integration
def test_verify_sees_a_changed_palette(tmp_path: Path) -> None:
    for name, colour in (("a.png", (255, 0, 0)), ("b.png", (0, 255, 0))):
        image = Image.new("P", (16, 16))
        image.putpalette(colour * 256)
        image.save(tmp_path / name)
    result = core.verify_pair(tmp_path / "a.png", tmp_path / "b.png", profiles.load("standard"))
    assert result.status == Status.FAILED


@pytest.mark.integration
def test_png_key_called_error_is_an_ordinary_tag(tmp_path: Path) -> None:
    info = PngImagePlugin.PngInfo()
    info.add_text("Error", "AUDIT-CANARY")
    Image.new("RGB", (8, 8)).save(tmp_path / "e.png", pnginfo=info)
    result = core.inspect([tmp_path / "e.png"])[0]
    assert result.status != Status.FAILED
    assert not any("AUDIT-CANARY" in warning for warning in result.warnings)


@pytest.mark.integration
def test_webp_with_only_exif_is_cleaned(tmp_path: Path) -> None:
    Image.new("RGB", (16, 16)).save(tmp_path / "w.webp")
    _exiftool(tmp_path, "-overwrite_original", "-EXIF:Make=X", "w.webp")
    assert _clean(tmp_path / "w.webp", tmp_path / "out").status == Status.CLEANED


@pytest.mark.integration
def test_report_never_writes_over_a_file(tmp_path: Path, jpeg: Path) -> None:
    original = jpeg.read_bytes()
    link = tmp_path / "rep.json"
    link.hardlink_to(jpeg)
    other = tmp_path / "notes.txt"
    other.write_text("mine", encoding="utf-8")
    for report in (link, other):
        args = ["clean", str(jpeg), "-o", str(tmp_path / "out"), "--overwrite"]
        assert main([*args, "--report", str(report)]) == 2
    assert jpeg.read_bytes() == original
    assert other.read_text(encoding="utf-8") == "mine"


@pytest.mark.integration
def test_terminal_output_has_no_control_characters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Image.new("P", (8, 8)).save(tmp_path / "x.gif")
    data = (tmp_path / "x.gif").read_bytes()
    name = b"\x1b]0;owned\x07\x1b["
    block = b"!\xff" + bytes([len(name)]) + name + b"\x00;"
    (tmp_path / "x.gif").write_bytes(data[:-1] + block)
    main(["inspect", str(tmp_path / "x.gif")])
    out = capsys.readouterr().out
    assert "\x1b" not in out and "\x07" not in out
