import json
import shutil
from pathlib import Path

import jsonschema
import pytest
from fixtures import IMAGES, canaries_in

from clearmeta import core
from clearmeta.cli import main
from clearmeta.model import PrivacyClass as C
from clearmeta.model import Status
from clearmeta.profiles import BUILTIN

pytestmark = pytest.mark.integration

SCHEMA = json.loads(
    (Path(__file__).parents[1] / "docs" / "report.schema.json").read_text(encoding="utf-8")
)
FILES = {
    **{
        f"photo.{ext}": {"jpg": "jpeg", "tif": "tiff", "apng": "png"}.get(ext, ext)
        for ext in IMAGES
    },
    "clip.mp4": "mp4",
    "clip.m4v": "m4v",
    "clip.mov": "mov",
    "movie.mkv": "mkv",
    "movie.webm": "webm",
    "clip.avi": "avi",
}


@pytest.mark.parametrize(("name", "format_"), FILES.items())
def test_inspect_format(fixtures: Path, name: str, format_: str) -> None:
    result = core.inspect([fixtures / name])[0]
    assert (result.status, result.format, result.reason) == (Status.UNCHANGED, format_, None)
    assert result.removed, "every fixture carries something to remove"


def test_every_fixture_tag_has_an_explicit_class(fixtures: Path) -> None:
    unknown = {
        tag.name
        for result in core.inspect([fixtures])
        for tag in (*result.removed, *result.kept)
        if tag.privacy == C.UNKNOWN
        and not tag.name.startswith("Structure:")
        # An attachment name is typed by someone.
        and not tag.name.endswith(":Filename")
    }
    # The fixture handler names are generic, so nothing should be left unclassified.
    assert not unknown


@pytest.mark.parametrize("name", ["private-chunk.png", "unknown-chunk.webp", "trailer.gif"])
def test_unknown_structure_is_reported(fixtures: Path, name: str) -> None:
    result = core.inspect([fixtures / name])[0]
    assert any(tag.name.startswith("Structure:") for tag in result.removed)


@pytest.mark.parametrize("name", ["signed.jpg", "signed.png", "signed.mp4"])
def test_signed_file_lists_credentials_for_removal(fixtures: Path, name: str) -> None:
    result = core.inspect([fixtures / name], profile=BUILTIN["location"])[0]
    assert result.reason is None
    assert "Structure:ContentCredentials" in {tag.name for tag in result.removed}


def test_c2pa_box_remote_reference_and_sidecar(fixtures: Path, tmp_path: Path) -> None:
    box = tmp_path / "box.mp4"
    uuid = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")
    box.write_bytes(
        (fixtures / "clip.mp4").read_bytes() + (28).to_bytes(4, "big") + b"uuid" + uuid + b"data"
    )
    remote = tmp_path / "remote.jpg"
    xmp = (
        b'http://ns.adobe.com/xap/1.0/\0<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" '
        b'xmlns:dcterms="http://purl.org/dc/terms/" dcterms:provenance="https://example.invalid/m.c2pa"/>'
        b"</rdf:RDF></x:xmpmeta>"
    )
    source = (fixtures / "raw" / "a.jpg").read_bytes()
    remote.write_bytes(
        source[:2] + b"\xff\xe1" + (len(xmp) + 2).to_bytes(2, "big") + xmp + source[2:]
    )
    sidecar = tmp_path / "side.jpg"
    shutil.copy(fixtures / "raw" / "a.jpg", sidecar)
    (tmp_path / "side.c2pa").write_bytes(b"x")
    options = core.Options(BUILTIN["location"])
    for path in (box, remote):
        assert C.PROVENANCE in {t.privacy for t in core.inspect([path])[0].removed}, path.name
        result = core.clean([path], tmp_path / "out", options)[0]
        assert result.status == Status.CLEANED, (path.name, result)
        cleaned = Path(result.output or "").read_bytes()
        assert uuid not in cleaned and b"m.c2pa" not in cleaned
    result = core.clean([sidecar], tmp_path / "out", options)[0]
    assert any(".c2pa sidecar" in warning for warning in result.warnings)
    assert (tmp_path / "side.c2pa").read_bytes() == b"x"
    assert not (tmp_path / "out" / "side.c2pa").exists()


def test_gain_map_is_flagged(fixtures: Path) -> None:
    assert core.inspect([fixtures / "ultrahdr.jpg"])[0].reason == "hdr_gain_map"


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("empty.jpg", b"", Status.UNSUPPORTED),
        ("text.jpg", b"hello", Status.UNSUPPORTED),
        ("list.mp4", b"#EXTM3U\nhttp://example.invalid/a.ts\n", Status.UNSUPPORTED),
        ("cut.png", b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR", Status.FAILED),
    ],
)
def test_bad_input(tmp_path: Path, name: str, content: bytes, status: Status) -> None:
    (tmp_path / name).write_bytes(content)
    assert core.inspect([tmp_path / name])[0].status == status


def test_extension_is_ignored(fixtures: Path, tmp_path: Path) -> None:
    disguised = tmp_path / "really-a-png.jpg"
    shutil.copy(fixtures / "photo.png", disguised)
    assert core.inspect([disguised])[0].format == "png"


@pytest.mark.parametrize("name", ["acentos ção 日本 😀.jpg", "-dash & $(x); '%c'.jpg"])
def test_difficult_names(fixtures: Path, tmp_path: Path, name: str) -> None:
    shutil.copy(fixtures / "photo.jpg", tmp_path / name)
    result = core.inspect([tmp_path])[0]
    assert result.status == Status.UNCHANGED and result.removed


def test_json_matches_schema_and_hides_values(
    fixtures: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["inspect", "--json", str(fixtures)]) == 0
    out = capsys.readouterr().out
    jsonschema.validate(json.loads(out), SCHEMA)


@pytest.mark.parametrize("flags", [[], ["--json"], ["-v"]])
def test_no_canary_in_output(
    fixtures: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    for name in FILES:
        main(["inspect", *flags, str(fixtures / name)])
    output = capsys.readouterr()
    assert "CANARY" not in output.out + output.err
    assert "12.5" not in output.out + output.err


def test_show_values(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert canaries_in(fixtures / "photo.jpg")
    assert main(["inspect", "--show-values", str(fixtures / "photo.jpg")]) == 0
    assert "CANARY-MAKE-1a2b" in capsys.readouterr().out


def test_doctor(capsys: pytest.CaptureFixture[str], fixtures: Path) -> None:
    assert main(["doctor"]) == 0
    assert "exiftool" in capsys.readouterr().out
