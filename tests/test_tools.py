import sys
import time
from pathlib import Path

import pytest

from clearmeta import tools

PYTHON = Path(sys.executable)


def test_find_returns_absolute_path() -> None:
    assert tools.find(PYTHON.name).is_absolute()


def test_find_missing_program() -> None:
    with pytest.raises(tools.ToolMissing, match="doctor"):
        tools.find("clearmeta-no-such-program")


def test_find_refuses_program_in_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = "planted.exe" if sys.platform == "win32" else "planted"
    (tmp_path / name).write_bytes(b"")
    (tmp_path / name).chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(tools.ToolMissing, match="current directory"):
        tools.find("planted")


def test_run_passes_stdin_and_does_not_use_a_shell() -> None:
    code = "import sys; sys.stdout.write(sys.argv[1] + sys.stdin.read())"
    done = tools.run(PYTHON, ["-c", code, "$(x);&"], stdin=b"in")
    assert (done.returncode, done.stdout) == (0, b"$(x);&in")


def test_timeout_kills_the_process_tree(tmp_path: Path) -> None:
    marker = tmp_path / "child-survived"
    child = f"import time, pathlib; time.sleep(3); pathlib.Path({str(marker)!r}).touch()"
    parent = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"
    )
    with pytest.raises(tools.ToolError, match="did not finish"):
        tools.run(PYTHON, ["-c", parent], timeout=1)
    time.sleep(4)
    assert not marker.exists()


def test_output_limit() -> None:
    with pytest.raises(tools.ToolError, match="more than"):
        tools.run(PYTHON, ["-c", "print('x' * 100)"], max_output=10)


def test_timeout_scales_with_size() -> None:
    assert tools.timeout_for(0) == tools.MIN_TIMEOUT
    assert tools.timeout_for(10**10) > tools.MIN_TIMEOUT
