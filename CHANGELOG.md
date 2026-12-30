# Changelog

All notable changes are recorded here. The project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `inspect`, `clean`, `verify`, `profiles` and `doctor` commands.
- Cleaning without re-encoding for JPEG, PNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, M4V, MOV, MKV, WebM and AVI.
- Verification of media streams, frame timeline and kept metadata; a failed check delivers no output.
- Blocking of files with Content Credentials (C2PA) or HDR gain maps.
- `location`, `standard` and `strict` profiles, and user profiles in TOML.
- JSON output with redacted values.
- Agent skill and Claude Code plugin manifest.
- Detection and removal of data appended to JPEG, unknown JPEG segments, unknown MP4/MOV/HEIC/AVIF boxes and private AVI chunks.

### Known limitations

- MP4 and MOV timed metadata tracks and chapter titles are not removed; the file is reported as `partial`.
- Unknown PNG and WebP chunks and GIF application extensions are reported, not removed.
- Subtitle tracks, data tracks and attachments are not analysed or removed; the file is reported as `partial`.
- TIFF has no container scan: data outside its tags is not detected.
- Unknown boxes nested inside sample tables or item properties, and unreferenced media data, are not detected.
- Without `--show-values`, values are hidden but tag names taken from the file are not.
- Data inside video bitstreams (such as encoder SEI messages) is left untouched.
- Tested only with synthetic files; no camera or phone samples yet.
