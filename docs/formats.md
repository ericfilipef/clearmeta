# Format test results

These results describe synthetic fixtures exercised on Windows with ExifTool 13.71 and the complete FFmpeg 9.0.2 Gyan build. Format recognition uses file contents. Directory discovery uses known file extensions.

| Input | Main fixture | Conditions demonstrated in tests |
|---|---|---|
| JPEG | Cleaned and verified | Embedded metadata removed. A JPEG gain map blocks cleaning by default. |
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

Removal of C2PA is tested in JPEG, PNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, MOV, and AVI. Variants such as animated AVIF or WebP and Apple HEIC gain maps fall outside the tested cases above. Status is reported per file and profile.

See [verification](quality-verification.md) for the comparison methods and [usage](usage.md) for commands.
