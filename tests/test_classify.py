from pathlib import Path

import pytest

from clearmeta import profiles
from clearmeta.classify import classify
from clearmeta.model import PROTECTED
from clearmeta.model import PrivacyClass as C


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        ("GPS:GPSLatitude", "1", C.LOCATION),
        ("XMP-photoshop:City", "x", C.LOCATION),
        ("Keys:GPSCoordinates", "x", C.LOCATION),
        ("IFD0:Make", "x", C.DEVICE),
        ("ExifIFD:UserComment", "x", C.PERSONAL),
        ("File:Comment", "x", C.PERSONAL),
        ("ExifIFD:DateTimeOriginal", "x", C.TIME),
        ("QuickTime:TimeScale", "1", C.TECHNICAL),
        ("IFD0:Software", "x", C.SOFTWARE),
        ("XMP-xmp:CreatorTool", "x", C.SOFTWARE),
        ("XMP-dc:Creator", "x", C.RIGHTS),
        ("IFD0:Copyright", "x", C.RIGHTS),
        ("XMP-dc:Title", "x", C.DESCRIPTIVE),
        ("IFD1:ThumbnailImage", "x", C.PREVIEW),
        ("XMP-iptcExt:DigitalSourceType", "x", C.SYNTHETIC),
        ("PNG:Parameters", "x", C.PERSONAL),
        ("PNG:Prompt", "x", C.PERSONAL),
        ("PNG:Workflow", "x", C.PERSONAL),
        ("IFD0:Orientation", "1", C.TECHNICAL),
        ("ICC-header:ProfileDateTime", "x", C.TECHNICAL),
        ("Track1:HandlerDescription", "VideoHandler", C.TECHNICAL),
        ("Track1:HandlerDescription", "Ann's phone", C.UNKNOWN),
        ("Track1:Encoder", "Lavc63", C.TECHNICAL),
        ("Structure:PNGChunk-prVt", "", C.UNKNOWN),
        ("XMP-x:SomethingNew", "x", C.UNKNOWN),
    ],
)
def test_classify(name: str, value: str, expected: C) -> None:
    assert classify(name, value) == expected


def test_builtin_profiles_never_remove_protected_classes() -> None:
    for profile in profiles.BUILTIN.values():
        assert not profile.remove & PROTECTED
    assert C.DESCRIPTIVE in profiles.load("strict").remove
    assert C.DEVICE not in profiles.load("location").remove


def test_user_profile(tmp_path: Path) -> None:
    path = tmp_path / "news.toml"
    path.write_text('name = "news"\nremove = ["location"]\n', encoding="utf-8")
    assert profiles.load(str(path)).remove == {C.LOCATION, C.PROVENANCE}


@pytest.mark.parametrize(
    "body",
    ['remove = ["rights"]', 'remove = ["nope"]', "remove = 3", "other = 1\nremove = []", "[["],
)
def test_bad_user_profile(tmp_path: Path, body: str) -> None:
    path = tmp_path / "bad.toml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(profiles.ProfileError):
        profiles.load(str(path))


def test_unknown_profile_name() -> None:
    with pytest.raises(profiles.ProfileError):
        profiles.load("everything")
