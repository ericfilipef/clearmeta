# Security and provenance

ClearMeta processes local files with ExifTool and FFmpeg. It uses fixed tool arguments, local input protocols, process timeouts, and output limits. Media output is staged in a temporary file and published after verification.

## Privacy boundaries

- Originals stay at their existing paths. Use a separate output directory.
- Reports show file paths and redact sensitive tag names and values by default. Treat reports as local files, particularly when using `inspect --show-values`.
- A status of `partial` means that targeted metadata remains. Opaque tracks, embedded content, attachments, and unknown container blocks can hold additional information.
- The tool works on metadata and verifies media preservation. Content that appears in the pixels, audio, subtitles, or other media streams may still identify a person or place.

## Provenance and protected content

Every profile removes embedded Content Credentials (C2PA) and recognized references to them. A manifest is bound to the bytes it signed, so one left in a rewritten file would no longer match. If any credential remains in the copy, verification fails and no output is delivered.

Removal discards everything inside the manifest, including authorship and AI-generation statements. The copy can no longer prove its origin. Keep the original, which ClearMeta does not change. An adjacent `.c2pa` sidecar stays where it is, is not copied, and produces a warning. Signatures are not validated.

Profiles protect rights and synthetic-content metadata stored outside the manifest. A gain map can also block cleaning because removing it can change HDR rendering. `--allow-hdr-change` changes only how gain maps are handled.

## Report a problem

Follow [the security reporting policy](../SECURITY.md) if a report exposes sensitive metadata or marks a file clean despite residual data targeted by the profile.
