<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <img alt="ClearMeta" src="assets/logo-light.svg" width="300">
</picture>

**Clean. Simple. Private.**

ClearMeta removes personal metadata from images, video, and audio without re-encoding them, then checks the cleaned copy. It runs locally, keeps the original, and provides JSON for scripts and coding agents.

[Português (Brasil)](README.pt-BR.md)

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-0B7A53)](LICENSE)
![Python 3.11 or later](https://img.shields.io/badge/Python-3.11%2B-0F172A)

![ClearMeta inspects hidden GPS tags, writes a cleaned JPEG and confirms verification](assets/demo.gif)

[Reproduce the demonstration](docs/usage.md#reproduce-the-demonstration)

## Install from a checkout

ClearMeta is in development. With Python 3.11 or later and [uv](https://docs.astral.sh/uv/) available, run these commands in the repository.

```powershell
winget install OliverBetz.ExifTool
winget install Gyan.FFmpeg
uv tool install .
clearmeta doctor
```

On Linux, install ExifTool and FFmpeg through your distribution, then run `uv tool install .` and `clearmeta doctor`. The [format results](docs/formats.md) come from Windows tests.

## Quick start

```text
clearmeta doctor
clearmeta inspect photo.jpg
clearmeta clean photo.jpg -o cleaned
clearmeta verify photo.jpg cleaned/photo.jpg --json
```

Inspection hides sensitive values by default. The cleaning command writes a separate copy and checks the media before publishing it to the output folder. A result of `partial` means the copy passed the media checks and still contains metadata targeted by the chosen profile.

## Privacy profiles

| Profile | What it removes |
|---|---|
| `location` | Location metadata and embedded previews |
| `standard` | Location, previews, device and personal data, dates, software history, and unknown tags |
| `strict` | Everything in `standard`, plus descriptive tags such as titles and captions |

Profiles preserve technical, rights, and synthetic-content metadata. [Profiles and custom TOML](docs/profiles.md)

## Formats exercised in tests

| Windows fixture result | Formats |
|---|---|
| Cleaned and checked | JPEG, PNG, APNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, M4V, MOV, AVI |
| Audio cleaned and checked | MP3, WAV, AAC (ADTS), FLAC, M4A |
| Checked with remaining metadata in the main fixtures | MKV and WebM with subtitles or attachments |

Results depend on what each file contains. See the [tested cases and limitations](docs/formats.md) for details.

## How quality is verified

ClearMeta compares image payload hashes where available, color profiles, and preserved properties. GIF and APNG use decoded frame checks. Video checks compare packet hashes, timing, and stream properties. `--deep` adds a decoded comparison for formats where it is optional. [Verification details](docs/quality-verification.md)

## Folders and automation

```text
clearmeta clean media --recursive --dry-run --json
clearmeta clean media --recursive --profile strict -o cleaned --json --report report.json
```

The report distinguishes a successful clean, a copy with remnants, a blocked input, and a verification failure. Use the exit code and file statuses together in batch workflows. [JSON schema and exit codes](docs/json-output.md)

## Coding agents

ClearMeta provides a [skill](skills/clearmeta/SKILL.md) and a CLI workflow for Claude Code and Codex.

**Claude Code** · “Read the ClearMeta skill, inspect this folder, and show me the standard-profile dry run.”

**Codex** · “Use ClearMeta to clean these images into a separate folder. Report blocked and partial files.”

[Agent setup and result handling](docs/agents.md). ClearMeta is not affiliated with or endorsed by Anthropic or OpenAI.

## When to use another tool

| Tool | When it fits |
|---|---|
| [ExifTool](https://exiftool.org/) | You want to inspect or edit specific metadata tags directly. |
| [FFmpeg](https://ffmpeg.org/ffmpeg.html#Streamcopy) | You need explicit control over streams, containers, or remuxing. |
| [MAT2](https://github.com/jvoisin/mat2/blob/main/doc/mat2.1) | You also need to handle documents. |

References checked on 2026-12-30.

## Security and limitations

- Processing is offline. Reports include file paths, even when tag values are hidden.
- Cleaning removes embedded Content Credentials (C2PA) with every profile, including any AI-generation statement inside them. The copy can no longer prove its origin; the original keeps its credentials. Synthetic-content labels stored elsewhere are preserved. [Security model](docs/security-model.md)
- Subtitles, attachments, timed data, and material embedded in media may remain. Review `partial` results before sharing a file.
- HDR gain maps can block cleaning. `--allow-hdr-change` can change how an image displays.
- The tests use synthetic fixtures. Camera-specific metadata and real-world variants may behave differently.

## Project

[Usage](docs/usage.md) · [Architecture](docs/architecture.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Security reports](SECURITY.md) · [License](LICENSE)

ClearMeta calls [ExifTool](https://exiftool.org/) and [FFmpeg](https://ffmpeg.org/) as separate programs. The package does not include their binaries.
The wordmark uses outlines from [Manrope](https://github.com/googlefonts/manrope).
