# Architecture

ClearMeta is a Python CLI with no runtime Python dependencies. The application runs ExifTool, FFmpeg, and FFprobe as external programs.

| Area | Responsibility |
|---|---|
| `cli.py` | Argument parsing, terminal output, and exit codes |
| `core.py` | Input discovery, batch planning, staging, and publication |
| `detect.py`, `analysis.py`, `structure.py` | Format detection, reader orchestration, and container checks |
| `classify.py`, `profiles.py` | Privacy classification and removal policy |
| `provenance.py` | Detection of C2PA indicators and HDR gain maps |
| `backends/` | Format-specific writes to temporary copies |
| `verify.py` | Payload and property checks |
| `report.py` | JSON reports and redaction |
| `tools.py` | External process execution |

The CLI calls the core, which orchestrates the format-specific backends. Metadata is collected before cleaning so the core can block a file with an HDR gain map and determine what to remove. The CLI and JSON formatter apply redaction when presenting results.

ExifTool handles image formats and QuickTime containers, including M4A. FFmpeg remuxes Matroska, WebM, MP3, WAV, ADTS AAC, and FLAC with stream copying. The AVI backend edits recognized RIFF metadata in a temporary copy. See [the format results](formats.md) and [verification checks](quality-verification.md).
