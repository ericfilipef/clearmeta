# Format test results

These results describe synthetic fixtures exercised on Windows with ExifTool 13.71 and the complete FFmpeg 9.0.2 Gyan build. Format recognition uses file contents. Directory discovery uses known file extensions.

The Linux CI uses ExifTool 13.71 and FFmpeg 8.0.1. ExifTool 13.50, the version packaged by Ubuntu 26.04, cannot remove Content Credentials from GIF and fails some PNG and JPEG cases; ClearMeta then reports the file as failed and delivers no output.

| Input | Main fixture | Conditions demonstrated in tests |
|---|---|---|
| JPG, JPEG | Cleaned and verified | Both extensions identify the same JPEG format. A JPEG gain map blocks cleaning by default. |
| PNG | Cleaned and verified | Rendering fields and transparency are checked. Unknown chunks can result in `partial`. |
| APNG | Cleaned and verified | Decoded frame comparison catches a change beyond the first frame. |
| WebP | Cleaned and verified | An unknown chunk can result in `partial`. |
| TIFF | Cleaned and verified | The suite includes a multipage fixture. |
| HEIC | Cleaned and verified | The suite uses a synthetic still image. |
| AVIF | Cleaned and verified | The suite uses a synthetic still image. |
| GIF | Cleaned and verified | Decoded frames are checked. Bytes after the terminator can result in `partial`. |
| MP4, M4V, MOV | Cleaned and verified | The suite covers rotation, HDR, and MOV timecode. Chapter titles and opaque data tracks can remain. |
| MKV, WebM | Verified with remnants | Main fixtures contain subtitles or attachments that remain in the output. |
| AVI | Cleaned and verified | Recognized private RIFF blocks are handled on a copy. |
| MP3 | Cleaned and verified | LAME test tones with ID3, including a variable-bitrate input. The encoded packets and decoded signal are compared. |
| WAV | Cleaned and verified | PCM fixture with a comment. A test that changes a PCM byte must fail verification. |
| AAC | Cleaned and verified | ADTS fixture with leading ID3, including tag data beyond the initial header read. |
| FLAC | Cleaned and verified | FLAC fixture with a Vorbis comment and separate tests for copyright and synthetic-content tags. |
| M4A | Cleaned and verified | AAC and ALAC in an M4A-branded ISO base media container. |

Removal of C2PA is tested in JPEG, PNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, MOV, AVI, MP3, WAV, FLAC, and M4A. Variants such as animated AVIF or WebP, Apple HEIC gain maps, RF64, broadcast WAV, and alternate AAC transports fall outside the tested cases above. Status is reported per file and profile.

See [verification](quality-verification.md) for the comparison methods, [the metadata audit](metadata-audit.md) for the scope, and [usage](usage.md) for commands.
