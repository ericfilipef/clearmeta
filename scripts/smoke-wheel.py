"""Exercise the installed entry point against a synthetic PNG in an empty directory."""

import hashlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import clearmeta
from clearmeta import tools


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def write_fixture(path: Path) -> None:
    header = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    pixels = (b"\0" + bytes((20, 80, 60)) * 8) * 8
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"tEXt", b"Comment\0SYNTHETIC-CI-CANARY")
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


def invoke(executable: Path, directory: Path, *args: str) -> bytes:
    result = tools.run(executable, args, cwd=directory)
    if result.returncode:
        raise SystemExit(f"clearmeta {args[0]} exited {result.returncode}: {result.stderr!r}")
    return result.stdout


def main() -> None:
    installed = Path(clearmeta.__file__).resolve()
    # uv layers --with packages from its cache, outside sys.prefix: only rule out the checkout.
    assert not installed.is_relative_to(Path(__file__).resolve().parents[1] / "src"), installed
    launch_name = "clearmeta.exe" if os.name == "nt" else "clearmeta"
    executable = Path(sys.executable).with_name(launch_name)
    with TemporaryDirectory(prefix="clearmeta-smoke-") as temporary:
        directory = Path(temporary)
        source = directory / "sample.png"
        write_fixture(source)
        original = hashlib.sha256(source.read_bytes()).digest()

        assert invoke(executable, directory, "--version").decode().strip().startswith("clearmeta ")
        invoke(executable, directory, "doctor", "--json")
        inspection = invoke(executable, directory, "inspect", source.name, "--json")
        assert b"SYNTHETIC-CI-CANARY" not in inspection
        assert json.loads(inspection)["files"][0]["removed"]

        document = json.loads(
            invoke(executable, directory, "clean", source.name, "-o", "cleaned", "--json")
        )
        assert document["files"][0]["status"] == "cleaned"
        output = directory / "cleaned" / source.name
        assert b"SYNTHETIC-CI-CANARY" not in output.read_bytes()
        assert hashlib.sha256(source.read_bytes()).digest() == original

        verification = json.loads(
            invoke(executable, directory, "verify", source.name, str(output), "--json")
        )
        assert verification["files"][0]["verification"]["passed"] is True

    print("Installed wheel passed doctor, inspect, clean and verify.")


if __name__ == "__main__":
    main()
