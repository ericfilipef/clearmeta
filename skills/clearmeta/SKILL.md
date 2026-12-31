---
name: clearmeta
description: Remove personal metadata from images, video, and audio with the ClearMeta command-line tool without re-encoding. Use when the user wants to clean or verify metadata before sharing media files.
---

# ClearMeta

ClearMeta runs locally and offline. It writes cleaned copies; it never changes an original.

## Sequence

1. `clearmeta doctor` — ExifTool and FFmpeg must be available. If not, tell the user what is missing. Do not install anything without their approval.
2. `clearmeta inspect PATH --json` — see which metadata each file carries. Add `-r` for subfolders.
3. `clearmeta clean PATH --dry-run --json` — show what would be removed and kept.
4. `clearmeta clean PATH -o DIR --json` — write the cleaned copies (default `./clearmeta-output/`).

Profiles (`-p`): `location` removes GPS and previews; `standard` (default) also removes device, personal, date, software and unknown data; `strict` also removes titles and descriptions. Copyright, author, licence and synthetic-content labels are always kept.

## Exit codes

| Code | Meaning | What to report |
|---|---|---|
| 0 | Done | What was cleaned and where |
| 2 | Wrong usage | Fix the command |
| 3 | External tool missing or too old | The `doctor` output |
| 4 | A file failed or did not pass verification | Which file and why; no output was delivered for it |
| 5 | A file was blocked or is not supported | The reason; nothing was written for it |
| 6 | Delivered, but some metadata remains | The `remaining` entries, so the user can decide |

Read `status` and `reason` per file in the JSON. Use `comparison` for observed removals and preserved tags, and `remaining` for unresolved metadata. Never describe a `partial` file as fully clean.

## Rules

- Do not pass `--show-values` unless the user asks to see the values.
- Do not work around a block. `provenance_present` means ClearMeta detected Content Credentials or another credential indicator.
- `hdr_gain_map` means cleaning would lose HDR rendering. Use `--allow-hdr-change` only if the user accepts that.
- Do not write your own metadata-removal scripts or call ExifTool/FFmpeg to clean files yourself.
- Report the checks that ran for each file and their results.
