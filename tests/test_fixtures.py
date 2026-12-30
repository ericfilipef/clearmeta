"""The fixtures must really contain what later tests expect to be removed."""

from pathlib import Path

import pytest
from fixtures import IMAGES, canaries_in

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "name",
    [
        *(f"photo.{ext}" for ext in IMAGES),
        "clip.mp4",
        "clip.m4v",
        "clip.mov",
        "hdr.mov",
        "rotated.mp4",
        "movie.mkv",
        "movie.webm",
        "clip.avi",
        "telemetry.mp4",
        "private-chunk.png",
        "unknown-chunk.webp",
        "trailer.gif",
    ],
)
def test_fixture_has_canaries(fixtures: Path, name: str) -> None:
    assert canaries_in(fixtures / name)


@pytest.mark.parametrize("name", ["signed.jpg", "signed.png", "signed.mp4"])
def test_signed_fixture_has_manifest(fixtures: Path, name: str) -> None:
    data = (fixtures / name).read_bytes()
    assert b"jumb" in data and b"c2pa" in data
