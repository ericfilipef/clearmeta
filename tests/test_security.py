"""Hostile paths and configuration (S2, S5, S9)."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from clearmeta import core

pytestmark = pytest.mark.integration


def long_form(path: Path) -> str:
    """Let the test itself create paths over 260 characters on Windows."""
    return f"\\\\?\\{path}" if sys.platform == "win32" else str(path)


def test_path_longer_than_260_characters(fixtures: Path, tmp_path: Path) -> None:
    folder = tmp_path
    while len(str(folder)) < 280:
        folder = folder / ("long" * 8)
    os.makedirs(long_form(folder))
    shutil.copy(fixtures / "photo.jpg", long_form(folder / "photo.jpg"))
    result = core.clean([folder / "photo.jpg"], folder / "out", core.Options())[0]
    assert result.status == "cleaned", result


def link_directory(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))  # needs no privilege
    else:
        link.symlink_to(target, target_is_directory=True)


def test_links_in_the_input_are_not_followed(fixtures: Path, tmp_path: Path) -> None:
    secret, source = tmp_path / "secret", tmp_path / "in"
    secret.mkdir()
    source.mkdir()
    shutil.copy(fixtures / "photo.jpg", secret / "private.jpg")
    link_directory(source / "shortcut", secret)
    assert core.clean([source], tmp_path / "out", core.Options(), recursive=True) == []
    with pytest.raises(core.UsageError, match="Links are not followed"):
        core.inspect([source / "shortcut"])


def test_link_as_output_is_refused(fixtures: Path, tmp_path: Path) -> None:
    (tmp_path / "elsewhere").mkdir()
    link_directory(tmp_path / "out", tmp_path / "elsewhere")
    with pytest.raises(core.UsageError, match="real directory"):
        core.clean([fixtures / "photo.jpg"], tmp_path / "out", core.Options())
    assert not list((tmp_path / "elsewhere").iterdir())


def test_link_below_the_output_cannot_escape_it(fixtures: Path, tmp_path: Path) -> None:
    source, out, outside = tmp_path / "in", tmp_path / "out", tmp_path / "outside"
    (source / "sub").mkdir(parents=True)
    out.mkdir()
    outside.mkdir()
    shutil.copy(fixtures / "photo.jpg", source / "sub" / "photo.jpg")
    link_directory(out / "sub", outside)
    result = core.clean([source], out, core.Options(), recursive=True)[0]
    assert result.reason == "unsafe_destination"
    assert not list(outside.iterdir())


@pytest.mark.parametrize("where", ["HOME", "EXIFTOOL_HOME", "cwd"])
def test_malicious_exiftool_config_is_ignored(
    fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    marker = tmp_path / "executed"
    (tmp_path / ".ExifTool_config").write_text(
        f"BEGIN {{ open(my $f, '>', '{marker.as_posix()}'); }}\n1;\n", encoding="utf-8"
    )
    if where == "cwd":
        monkeypatch.chdir(tmp_path)
    else:
        monkeypatch.setenv(where, str(tmp_path))
    assert core.inspect([fixtures / "photo.jpg"])[0].removed
    assert not marker.exists()
