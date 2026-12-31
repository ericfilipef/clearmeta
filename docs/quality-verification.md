# Quality verification

ClearMeta writes the cleaned copy to a temporary path. It publishes the file after the media checks pass and the source is revalidated. A failed or incomplete comparison prevents publication.

| Check | What it compares |
|---|---|
| `payload_hash` | ExifTool SHA-256 image payload hashes for formats that use this check |
| `color_profile` | Exact ICC bytes or verified absence of an ICC profile |
| `decoded` | Decoded frames and audio where applicable. Required after GIF, PNG, and audio rewrites and available with `--deep`. |
| `timeline` | FFmpeg packet hashes, timestamps, durations, and sizes as reported by its demuxer |
| `properties` | Relevant stream properties, including codec, dimensions, color information, channel layout, language, and disposition. Audio formats also compare the container's reported start and duration. |
| `chapters` | Chapter timing when the selected profile preserves descriptive metadata |
| `preserved_metadata` | Required rendering, rights, and synthetic-content metadata |
| `file_hash` | SHA-256 of the complete original and copy when no metadata rewrite is needed or when `verify` detects credentials |
| `credential_sidecars` | Matching local sidecar presence and bytes for protected pairs whose asset bytes match |
| `provenance` | A staged rewrite fails when it carries a credential indicator. |

These are checks of selected properties and media data. Absolute timestamp origin and data inside opaque attachments or streams are outside their coverage. Use `verify ORIGINAL COPY --profile NAME --json` to run the checks independently. When credentials are detected, `verify` compares full-file and sidecar bytes even with `--deep`. A `partial` result means the checks passed and metadata targeted by the profile remains. Credential authenticity is outside the byte comparison's scope.
