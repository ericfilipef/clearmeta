---
name: clearmeta
description: Remove personal metadata (GPS location, device, author details, dates) from photos and videos with the ClearMeta command-line tool, without re-encoding, and verify the result. Use when the user wants to clean, anonymise or check the metadata of images or videos before sharing them.
---

# ClearMeta

ClearMeta runs locally and offline. It writes cleaned copies; it never changes an original.

## Sequence

1. `clearmeta doctor` — ExifTool and FFmpeg must be available. If not, tell the user what is missing. Do not install anything without their approval.
2. `clearmeta inspect PATH --json` — see which metadata each file carries. Add `-r` for subfolders.
3. `clearmeta clean PATH --dry-run --json` — show what would be removed and kept.
4. `clearmeta clean PATH -o DIR --json` — write the cleaned copies (default `./clearmeta-output/`).

Profiles (`-p`): `location` removes GPS and previews; `standard` (default) also removes device, personal (including AI prompts and generation parameters), date, software and unknown data; `strict` also removes titles and descriptions. Every profile removes Content Credentials (C2PA). Copyright, author, licence and synthetic-content labels stored elsewhere are always kept.

## Exit codes

| Code | Meaning | What to report |
|---|---|---|
| 0 | Done | What was cleaned and where |
| 2 | Wrong usage | Fix the command |
| 3 | External tool missing or too old | The `doctor` output |
| 4 | A file failed or did not pass verification | Which file and why; no output was delivered for it |
| 5 | A file was blocked or is not supported | The reason; nothing was written for it |
| 6 | Delivered, but some metadata remains | The `remaining` entries, so the user can decide |

Read `status` and `reason` per file in the JSON. Never describe a `partial` file as fully clean.

## Rules

- Do not pass `--show-values` unless the user asks to see the values.
- If `removed` contains the `provenance` class, tell the user: the copy loses its Content Credentials (C2PA), including any proof of origin or AI-generation statement. The original keeps them.
- Do not work around a block.
- `hdr_gain_map` means cleaning would lose HDR rendering. Use `--allow-hdr-change` only if the user accepts that.
- Do not write your own metadata-removal scripts or call ExifTool/FFmpeg to clean files yourself.
- Verification confirms the media streams are identical. Do not claim more than that.
