# Changelog

All notable changes are recorded here. The project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- APNG verification with FFmpeg 8.0, which cannot decode files that carry metadata between frame chunks.

### Added

- Lossless cleaning and verification for MP3, WAV, AAC in ADTS, FLAC, and M4A audio.
- Before-and-after metadata comparison in clean and verify reports, with redaction and no change to schema version 1 fields.
- `inspect`, `clean`, `verify`, `profiles` and `doctor` commands.
- Cleaning without re-encoding for JPEG, PNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, M4V, MOV, MKV, WebM and AVI.
- Verification of media streams, frame timeline and kept metadata; a failed check delivers no output.
- Removal of embedded Content Credentials (C2PA) with every profile, checked by `credentials_removed`. They are reported with the `provenance` class.
- Blocking of files with HDR gain maps.
- `location`, `standard` and `strict` profiles, and user profiles in TOML.
- JSON output with redacted values.
- Agent skill and Claude Code plugin manifest.
- Detection and removal of data appended to JPEG, unknown JPEG segments, unknown MP4/MOV/HEIC/AVIF boxes and private AVI chunks.

### Fixed

- Clear inherited stream metadata explicitly during remuxing and preserve profile-selected fields.
- Distinguish an EXIF thumbnail's rendering tags from the main JPEG and exclude computed IPTC checksums from residual-metadata reporting.
- Verify byte-for-byte copies when no tags require rewriting.
- Redact file-defined metadata keys in reports and terminal output by default.
- Treat PNG chromaticity and transparency, MOV timecode references, and Matroska display dimensions as technical metadata.
- Allow removal of free-form filename tags on Matroska audio and video streams while verifying attachment filenames.
- Prevent reports from colliding with media output and verify that a source has remained stable before publishing.
- Redact external tool diagnostics and free-text technical fields, and reject incomplete tool reads.
- Protect synthetic labels across metadata key casing, flag data tracks, and verify PNG color settings, animation state, and orientation changes.
- Accept the removal of an Exif thumbnail together with its own resolution and compression tags, and of Exif copies of the image dimensions and chroma subsampling. Such JPEG files failed verification.

### Changed

- `standard` and `strict` remove AI generation prompts, parameters and workflows, now in the `personal` class. Synthetic-content labels are still kept.
- Files with Content Credentials (C2PA) are cleaned instead of blocked. The `provenance_present` reason no longer exists.
- Read an image's payload hash and ICC profile in one ExifTool process during verification.

### Known limitations

- MP4 and MOV timed metadata tracks and chapter titles are not removed; the file is reported as `partial`.
- Unknown PNG and WebP chunks and GIF application extensions are reported, not removed.
- Subtitle tracks, data tracks and attachments are not analysed or removed; the file is reported as `partial`.
- TIFF has no container scan: data outside its tags is not detected.
- Unknown boxes nested inside sample tables or item properties, and unreferenced media data, are not detected.
- Data inside video bitstreams (such as encoder SEI messages) is left untouched.
- Content Credentials in MKV and WebM are detected, but their removal is untested. If any remain, no output is delivered.
- Tested only with synthetic files; no camera or phone samples yet.
