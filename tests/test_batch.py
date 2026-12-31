"""Batches, exit codes and the JSON stream (L1 to L6)."""

import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from clearmeta.cli import main

pytestmark = pytest.mark.integration

SCHEMA = json.loads(
    (Path(__file__).parents[1] / "docs" / "report.schema.json").read_text(encoding="utf-8")
)


def test_mixed_batch(fixtures: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "in"
    (source / "sub").mkdir(parents=True)
    shutil.copy(fixtures / "photo.jpg", source / "good.jpg")
    shutil.copy(fixtures / "ultrahdr.jpg", source / "sub" / "ultrahdr.jpg")
    (source / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
    out, report = tmp_path / "out", tmp_path / "report.json"
    code = main(["clean", str(source), "-r", "-o", str(out), "--json", "--report", str(report)])
    document = json.loads(capsys.readouterr().out)
    jsonschema.validate(document, SCHEMA)
    assert code == 4
    assert document["summary"]["cleaned"] == 1
    assert document["summary"]["blocked"] == 1
    assert document["summary"]["failed"] == 1
    assert sorted(p.name for p in out.rglob("*") if p.is_file()) == ["good.jpg"]
    assert json.loads(report.read_text(encoding="utf-8")) == document


@pytest.mark.parametrize(
    ("name", "code"), [("photo.jpg", 0), ("signed.jpg", 0), ("ultrahdr.jpg", 5)]
)
def test_exit_codes(fixtures: Path, tmp_path: Path, name: str, code: int) -> None:
    assert main(["clean", str(fixtures / name), "-o", str(tmp_path)]) == code


def test_partial_exit_code(fixtures: Path, tmp_path: Path) -> None:
    assert main(["clean", str(fixtures / "trailer.gif"), "-o", str(tmp_path)]) == 6


@pytest.mark.parametrize(
    "arguments",
    [["clean", "no-such-file"], ["clean", ".", "-p", "nope"], ["clean", ".", "--jobs", "0"]],
)
def test_usage_errors(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert main(arguments) == 2
    assert capsys.readouterr().err.startswith("clearmeta: ")


def test_missing_tool(fixtures: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert main(["clean", str(fixtures / "photo.jpg"), "-o", str(tmp_path / "out")]) == 3
    assert main(["doctor"]) == 3


def test_verify_command(fixtures: Path, tmp_path: Path) -> None:
    source = str(fixtures / "photo.jpg")
    assert main(["clean", source, "-o", str(tmp_path)]) == 0
    assert main(["verify", source, str(tmp_path / "photo.jpg")]) == 0
    assert main(["verify", source, source]) == 6
    assert main(["verify", source, str(fixtures / "photo.png")]) == 4


def test_dry_run_and_values_stay_hidden(
    fixtures: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["clean", str(fixtures), "-o", str(out), "--dry-run", "-v"]) == 5
    output = capsys.readouterr()
    assert "CANARY" not in output.out + output.err
    assert not out.exists()


def test_parallel_results_match_serial(
    fixtures: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "in"
    source.mkdir()
    for number in range(12):
        name = ("photo.jpg", "photo.png", "clip.mp4")[number % 3]
        shutil.copy(fixtures / name, source / f"{number:02}-{name}")
    summaries = []
    for jobs in ("1", "4"):
        out = tmp_path / f"out{jobs}"
        main(["clean", str(source), "-o", str(out), "--jobs", jobs, "--json"])
        document = json.loads(capsys.readouterr().out)
        summaries.append([(Path(f["source"]).name, f["status"]) for f in document["files"]])
    assert summaries[0] == summaries[1]
