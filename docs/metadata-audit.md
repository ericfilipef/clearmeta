# Metadata cleanup audit

The prior pipeline used ExifTool for images and QuickTime media, stream copying for Matroska and WebM, and a RIFF writer for AVI. It already verified edited media and blocked detected Content Credentials. Standalone audio lacked format detection and a cleaning path. The cleanup report showed the profile's targets, while verification showed residual data without identifying which input entries had disappeared. Copies that needed no rewrite could be published without comparing their bytes.

## Findings and changes

| Metadata | Treatment and evidence |
|---|---|
| EXIF, XMP, IPTC | The image writer edits recognized fields and checks profile-preserved values. People, GPS, device identity, capture dates, software history, and comments are removable where the writer supports them. A JPEG regression removes IPTC keywords while preserving the byline and treating an IPTC record version and computed digest as structural and derived data, respectively. |
| Titles, captions, keywords | `standard` keeps descriptive text and `strict` targets it. The fixtures distinguish descriptive text and protected rights from comments and other privacy canaries. |
| Container and custom fields | ExifTool reports recognized container fields and FFprobe adds stream and container tags for the audio remuxers and M4A. FFmpeg clears implicit stream metadata and writes back fields selected by the profile. Tests compare raw canary bytes separately from reader output. |
| Render and playback properties | ICC profiles, image orientation and color fields, transparency, applicable chapters, stream layouts, timing and codec parameters are checked. Audio checks compare packets, container timing, and decoded samples after a rewrite. MP3 headers and FLAC stream information describe the audio, while an arbitrary vendor string can identify software. |
| Previews, covers, and opaque data | The JPEG test verifies removal of an EXIF thumbnail that has its own orientation while checking the main image separately. Cover art, unknown blocks, thumbnails with dependent image data, captions, or timed tracks may require a conservative `partial`, `blocked`, or `failed` result. |
| Provenance, signatures, labels, and watermarks | Recognized credentials block cleaning. Rights and detected synthetic-content labels must survive a successful rewrite. A content watermark can be part of the pixels, samples, or encoded payload. The tool checks preservation of that payload and has no generic proprietary watermark detector. |

The JSON `comparison` object reports observed removals and preserved entries. The policy fields remain available for existing JSON readers. The `remaining` list identifies entries still targeted by the profile. When a clean requires no rewrite, the tool checks an SHA-256 hash of the entire copy. Image metadata is read again with ExifTool after the write. FFmpeg independently decodes the formats that require pixel checks and can also decode for `--deep` where the installed build supports it.

## Technology decisions

- ExifTool remains the image and QuickTime metadata writer. It supports direct tag editing and reports where its writer has format-specific limits. [ExifTool file support and writer limitations](https://github.com/exiftool/exiftool/blob/master/html/index.html#supported)
- FFmpeg uses stream copying for Matroska, WebM, MP3, WAV, ADTS AAC, and FLAC. The ADTS muxer can write selected ID3 metadata. FFprobe supplies an independent reader for M4A and a second reader alongside ExifTool for audio remuxing. FFmpeg and FFprobe share demuxing libraries. [FFmpeg streamcopy](https://ffmpeg.org/ffmpeg.html#Streamcopy) · [FFmpeg muxer options](https://ffmpeg.org/ffmpeg-formats.html) · [FFprobe](https://ffmpeg.org/ffprobe.html)
- Sharp, Pillow, and ImageMagick are useful for image decoding and conversion. Using their normal save paths would make compressed payload preservation harder to verify. Sharp's default output can also convert color and discard ICC, which this pipeline checks explicitly. Pillow remains a test fixture generator. [Sharp output options](https://sharp.pixelplumbing.com/api-output/) · [Pillow image formats](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html) · [ImageMagick options](https://imagemagick.org/command-line-options/#strip)
- Canvas exports a new image from pixels. WebAssembly can run a metadata-aware parser in a browser, with the same need to verify its parser, writer, and coverage per format. ClearMeta retains its offline CLI. [Canvas `toBlob()`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/toBlob) · [WebAssembly](https://developer.mozilla.org/en-US/docs/WebAssembly)
- The Camaraux reference describes local browser processing, batch image export, and potential changes to compression. Its public page does not establish compressed payload identity. [Camaraux image metadata tool](https://camaraux.com.br/ferramentas/removedor-metadados-imagens/)

## Test scope and remaining coverage

The audio and metadata audit collected 314 passing test cases across Windows runs with ExifTool 13.71 and FFmpeg/FFprobe 9.0.2. The suite covers individual and batch operations, unchanged originals, and rejection of modified media. Sandbox differences required targeted reruns for temporary directories, long paths, and process-tree termination. Ruff, mypy, and the JSON schema check passed.

The [format matrix](formats.md) lists the tested containers. Fixtures are generated locally from synthetic images, clips, and audio tones using conventional encoders. A separate ImageGen export carried real Content Credentials. The strict profile blocked that PNG without publishing a copy, and the source SHA-256 matched before and after. Synthetic fixtures with explicit AI labels test that those values survive when the container can be edited.

Media packet and decoded-signal checks do not inspect proprietary metadata inside an encoded bitstream. The readers can also miss vendor-specific data or interpret custom fields differently. Future test coverage can add consented camera and smartphone samples, AI-generated video and audio, broadcast WAV and RF64, alternate AAC transports, and more cases with embedded covers and opaque tracks. Running the matrix on Linux would establish platform coverage.
