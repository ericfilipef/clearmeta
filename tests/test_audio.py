"""Exercise lossless audio cleaning with real encoded files and raw metadata canaries."""

import hashlib
from pathlib import Path

import pytest
from fixtures import _ffmpeg, sign

from clearmeta import core, profiles
from clearmeta.detect import detect
from clearmeta.model import Status

FORMATS = {"mp3": "libmp3lame", "wav": "pcm_s16le", "aac": "aac", "flac": "flac", "m4a": "aac"}
CANARY = b"CANARY-AUDIO-COMMENT"
STRICT = profiles.BUILTIN["strict"]


def _id3(text: bytes, padding: int = 0) -> bytes:
    body = b"TIT2" + (len(text) + 1).to_bytes(4, "big") + b"\0\0\x03" + text + bytes(padding)
    size = bytes((len(body) >> shift) & 127 for shift in (21, 14, 7, 0))
    return b"ID3\x03\x00\x00" + size + body


@pytest.fixture(scope="module")
def audio(fixtures: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("audio")
    for ext, codec in FORMATS.items():
        target = out / f"test.{ext}"
        _ffmpeg(
            out, "-f", "lavfi", "-i", "sine=frequency=431:sample_rate=48000:duration=0.53",
            "-c:a", codec, "-metadata", f"comment={CANARY.decode()}", target,
        )  # fmt: skip
        if ext == "aac":
            target.write_bytes(_id3(CANARY, padding=5000) + target.read_bytes())
    return out


@pytest.mark.integration
@pytest.mark.parametrize("ext", FORMATS)
def test_audio_clean_and_verify(audio: Path, tmp_path: Path, ext: str) -> None:
    source = audio / f"test.{ext}"
    original = hashlib.sha256(source.read_bytes()).digest()
    assert CANARY in source.read_bytes()
    assert detect(source) == ext

    result = core.clean([source], tmp_path, core.Options(STRICT))[0]
    assert result.status == Status.CLEANED, result
    assert result.comparison is not None
    assert any(tag.value == CANARY.decode() for tag in result.comparison.removed)
    target = tmp_path / source.name
    assert CANARY not in target.read_bytes()
    assert hashlib.sha256(source.read_bytes()).digest() == original
    assert {check.name for check in result.checks if check.passed} >= {
        "timeline", "properties", "decoded", "preserved_metadata",
    }  # fmt: skip
    assert core.verify_pair(source, target, STRICT).status == Status.CLEANED
    again = core.clean([target], tmp_path / "second", core.Options(STRICT))[0]
    assert again.status == Status.UNCHANGED, again
    assert any(check.name == "file_hash" and check.passed for check in again.checks)


@pytest.mark.integration
def test_audio_batch_and_credential_sidecar(audio: Path, tmp_path: Path) -> None:
    source = tmp_path / "input"
    source.mkdir()
    for path in audio.iterdir():
        (source / path.name).write_bytes(path.read_bytes())
    (source / "test.flac.c2pa").write_bytes(b"sidecar presence sentinel")
    results = core.clean([source], tmp_path / "out", core.Options(STRICT), jobs=2)
    assert {r.format: r.status for r in results} == dict.fromkeys(FORMATS, Status.CLEANED), results
    warned = [r.format for r in results if any(".c2pa sidecar" in w for w in r.warnings)]
    assert warned == ["flac"]
    assert not (tmp_path / "out" / "test.flac.c2pa").exists()


@pytest.mark.integration
@pytest.mark.parametrize("profile", ["location", "standard", "strict"])
@pytest.mark.parametrize(
    ("ext", "mime"),
    [("mp3", "audio/mpeg"), ("wav", "audio/wav"), ("flac", "audio/flac"), ("m4a", "audio/mp4")],
)
def test_audio_credentials_are_removed(
    audio: Path, tmp_path: Path, ext: str, mime: str, profile: str
) -> None:
    source = tmp_path / f"signed.{ext}"
    sign(mime, audio / f"test.{ext}", source)
    assert b"jumb" in source.read_bytes()
    options = core.Options(profiles.BUILTIN[profile])
    result = core.clean([source], tmp_path / "out", options)[0]
    assert result.status == Status.CLEANED, result
    assert any(c.name == "credentials_removed" and c.passed for c in result.checks)
    data = Path(result.output or "").read_bytes()
    assert b"jumb" not in data and b"c2pa" not in data.lower()


def test_id3_alone_does_not_identify_audio(tmp_path: Path) -> None:
    fake = tmp_path / "fake.mp3"
    fake.write_bytes(_id3(b"ID3 is metadata") + b"arbitrary payload")
    assert detect(fake) is None


@pytest.mark.integration
def test_flac_keeps_rights_and_synthetic_label(audio: Path, tmp_path: Path) -> None:
    source = tmp_path / "labels.flac"
    _ffmpeg(
        tmp_path, "-i", audio / "test.flac", "-c", "copy", "-metadata", "title=Test tone",
        "-metadata", "copyright=Fixture rights", "-metadata", "ai_generated=yes", source,
    )  # fmt: skip
    for profile, keep_title in ((profiles.BUILTIN["standard"], True), (STRICT, False)):
        result = core.clean([source], tmp_path / profile.name, core.Options(profile))[0]
        assert result.status == Status.CLEANED, result
        assert result.output is not None
        data = Path(result.output).read_bytes()
        assert b"Fixture rights" in data and b"ai_generated=yes" in data.lower()
        assert (b"Test tone" in data) == keep_title
        assert CANARY not in data


@pytest.mark.integration
def test_adts_restores_profile_selected_tags(audio: Path, tmp_path: Path) -> None:
    source = tmp_path / "labels.aac"
    _ffmpeg(
        tmp_path, "-i", audio / "test.aac", "-c", "copy", "-write_id3v2", "1",
        "-metadata", "title=Test tone", "-metadata", "copyright=Fixture rights",
        "-metadata", f"comment={CANARY.decode()}", source,
    )  # fmt: skip
    result = core.clean([source], tmp_path / "out", core.Options())[0]
    assert result.status == Status.CLEANED, result
    assert result.output is not None
    data = Path(result.output).read_bytes()
    assert b"Fixture rights" in data and b"Test tone" in data and CANARY not in data


@pytest.mark.integration
def test_verify_detects_changed_pcm(audio: Path, tmp_path: Path) -> None:
    source = audio / "test.wav"
    output = tmp_path / "different.wav"
    data = bytearray(source.read_bytes())
    data[-20] ^= 1
    output.write_bytes(data)
    result = core.verify_pair(source, output, STRICT)
    assert result.status == Status.FAILED, result
    assert {check.name for check in result.checks if not check.passed} == {"timeline", "decoded"}


@pytest.mark.integration
@pytest.mark.parametrize(
    ("name", "encoding"),
    [("vbr.mp3", ("libmp3lame", "-q:a", "2")), ("lossless.m4a", ("alac",))],
)
def test_audio_codec_variants(tmp_path: Path, name: str, encoding: tuple[str, ...]) -> None:
    source = tmp_path / name
    _ffmpeg(
        tmp_path, "-f", "lavfi", "-i", "sine=frequency=613:sample_rate=44100:duration=1.6",
        "-c:a", *encoding, "-metadata", f"comment={CANARY.decode()}", source,
    )  # fmt: skip
    original = source.read_bytes()
    result = core.clean([source], tmp_path / "out", core.Options(STRICT))[0]
    assert result.status == Status.CLEANED, result
    assert result.output is not None
    assert CANARY in original and CANARY not in Path(result.output).read_bytes()
    assert source.read_bytes() == original


@pytest.mark.integration
def test_unchanged_audio_copy_must_match(
    audio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = audio / "test.wav"
    before = source.read_bytes()

    def incomplete_copy(original: Path, target: Path) -> None:
        target.write_bytes(original.read_bytes()[:-1])

    monkeypatch.setattr(core.shutil, "copyfile", incomplete_copy)
    options = core.Options(profiles.BUILTIN["location"])
    result = core.clean([source], tmp_path, options)[0]
    assert (result.status, result.reason, result.output) == (
        Status.FAILED,
        "verification_failed",
        None,
    )
    assert [(check.name, check.passed) for check in result.checks] == [("file_hash", False)]
    assert source.read_bytes() == before and not list(tmp_path.iterdir())
