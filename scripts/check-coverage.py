"""Enforce the project branch coverage targets using coverage.py JSON."""

import json
import sys
from pathlib import Path

_CRITICAL = {"avi.py", "classify.py", "provenance.py", "report.py", "verify.py"}


def main() -> None:
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    entries = {
        Path(path).name: item["summary"]
        for path, item in report["files"].items()
        if Path(path).name in _CRITICAL
    }
    if entries.keys() != _CRITICAL:
        raise SystemExit(f"Missing coverage for: {', '.join(sorted(_CRITICAL - entries.keys()))}")
    entries["total"] = report["totals"]
    failed = []
    for name, summary in sorted(entries.items()):
        count = summary["num_branches"]
        percent = 100 * summary["covered_branches"] / count if count else 0
        threshold = 85 if name == "total" else 95
        print(f"{name}: {percent:.1f}% branch coverage (minimum {threshold}%)")
        if percent < threshold:
            failed.append(name)
    if failed:
        raise SystemExit(f"Branch coverage below target: {', '.join(failed)}")


if __name__ == "__main__":
    main()
