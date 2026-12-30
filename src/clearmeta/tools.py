"""Locate and run external programs. The only module allowed to use subprocess."""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

MIN_TIMEOUT = 60.0
_ASSUMED_BYTES_PER_SECOND = 5_000_000
MAX_OUTPUT = 64 * 1024 * 1024


class ToolError(Exception):
    """An external program is missing or could not be run to completion."""


class ToolMissing(ToolError):
    pass


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: bytes
    stderr: bytes


def find(name: str) -> Path:
    """Absolute path of a program on PATH, never one inside the current directory."""
    found = shutil.which(name)
    if found is None:
        raise ToolMissing(f"{name} was not found on PATH. Install it and run `clearmeta doctor`.")
    path = Path(found).resolve()
    # On Windows which() searches the current directory first: a planted binary must not win.
    if path.parent == Path.cwd().resolve():
        raise ToolMissing(f"Refusing to run {name} from the current directory: {path}")
    return path


def timeout_for(size: int) -> float:
    return max(MIN_TIMEOUT, size / _ASSUMED_BYTES_PER_SECOND)


def run(
    program: Path,
    args: Sequence[str],
    *,
    stdin: bytes = b"",
    cwd: Path | None = None,
    timeout: float = MIN_TIMEOUT,
    max_output: int = MAX_OUTPUT,
) -> Completed:
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                [str(program), *args],
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=err,
                cwd=cwd,
                shell=False,
                start_new_session=sys.platform != "win32",
            )
        except OSError as error:
            raise ToolError(f"Could not start {program.name}: {error}") from error
        try:
            process.communicate(stdin, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise ToolError(f"{program.name} did not finish within {timeout:.0f} s.") from error
        finally:
            if process.poll() is None:
                _kill_tree(process)
        return Completed(
            process.returncode,
            _read_capped(out, max_output, program.name),
            _read_capped(err, max_output, program.name),
        )


def _read_capped(stream: "tempfile._TemporaryFileWrapper[bytes]", limit: int, name: str) -> bytes:
    stream.seek(0)
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ToolError(f"{name} produced more than {limit} bytes of output.")
    return data


def _kill_tree(process: "subprocess.Popen[bytes]") -> None:
    if sys.platform == "win32":
        taskkill = Path(os.environ["SYSTEMROOT"]) / "System32" / "taskkill.exe"
        # Fixed program and arguments; the only variable is our own child's PID.
        # nosemgrep: dangerous-subprocess-use-tainted-env-args
        subprocess.run(
            [str(taskkill), "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.kill()
    process.wait()
