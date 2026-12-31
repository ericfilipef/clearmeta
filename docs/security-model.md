# Security and provenance

ClearMeta processes local files with ExifTool and FFmpeg. It uses fixed tool arguments, local input protocols, process timeouts, and output limits. Media output is staged in a temporary file and published after verification.

## Privacy boundaries

- Originals stay at their existing paths. Use a separate output directory.
- Reports show file paths and redact sensitive tag names and values by default. Treat reports as local files, particularly when using `inspect --show-values`.
- A status of `partial` means that targeted metadata remains. Opaque tracks, embedded content, attachments, and unknown container blocks can hold additional information.
- The tool works on metadata and verifies media preservation. Content that appears in the pixels, audio, subtitles, or other media streams may still identify a person or place.

## Provenance and protected content

`inspect` lists conventional metadata and protects recognized credential indicators from the removal plan. `clean` blocks rewriting when it detects embedded manifests, recognized references, or adjacent sidecars. The blocked result lists the targeted fields that remain on the source.

For a pair with detected credentials, `verify` compares the entire asset and the recognized local sidecars byte for byte. A matching pair with targeted metadata is `partial`. Differing bytes or sidecars fail verification. These checks establish copy integrity. Cryptographic validation of the credentials and their trust chain requires a C2PA validator. [C2PA FAQ](https://c2pa.org/faqs/)

C2PA can record edits by linking a signed manifest for a new asset to its source ingredient. Such a workflow needs an authorized signing identity and preserves the original as the source of the derivative. [C2PA implementation guidance](https://spec.c2pa.org/specifications/specifications/2.3/guidance/Guidance.html)

Profiles protect rights and synthetic-content metadata. A gain map can also block cleaning because removing it can change HDR rendering. `--allow-hdr-change` changes only how gain maps are handled.

## Report a problem

Follow [the security reporting policy](../SECURITY.md) if a report exposes sensitive metadata or marks a file clean despite residual data targeted by the profile.
