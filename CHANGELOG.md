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

### Known limitations

- MP4 and MOV timed metadata tracks and chapter titles are not removed; the file is reported as `partial`.
- Unknown PNG and WebP chunks and GIF application extensions are reported, not removed.
- Data inside video bitstreams (such as encoder SEI messages) is left untouched.
- Tested only with synthetic files; no camera or phone samples yet.
