# Usage

Run `clearmeta doctor` after installing ExifTool and FFmpeg. On Windows, make sure the first FFmpeg installation on your PATH includes FFprobe and the required demuxers.

## Inspect and clean a file

```text
clearmeta inspect photo.jpg
clearmeta clean photo.jpg --dry-run --json
clearmeta clean photo.jpg -o cleaned
clearmeta verify photo.jpg cleaned/photo.jpg --json
```

`inspect` describes what the standard profile would keep or remove. Use `inspect --show-values` only when the resulting sensitive values can be displayed safely. File names and paths appear even with values hidden.

`clean` defaults to the `standard` profile and the `clearmeta-output` directory. Use `-p strict` to remove descriptive tags too. See [profiles](profiles.md) for the complete policy.

## Reproduce the demonstration

From a checkout with the development environment set up, create a new synthetic JPEG. These commands expect the example file names to be unused.

```text
uv run python -c "from pathlib import Path; from PIL import Image, ImageCms; icc = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes(); Image.effect_noise((400, 300), 24).convert('RGB').save(Path('demo-input.jpg').open('xb'), format='JPEG', icc_profile=icc)"
exiftool -o photo.jpg -GPSLatitude=12.5 -GPSLatitudeRef=N -GPSLongitude=45.25 -GPSLongitudeRef=W demo-input.jpg
clearmeta inspect photo.jpg
clearmeta clean photo.jpg -o cleaned
clearmeta verify photo.jpg cleaned/photo.jpg --json
```

The recording shows selected lines from the CLI output. The JPEG and its coordinates are synthetic.

## Process a directory

```text
clearmeta clean media -r --jobs 4 -p standard -o cleaned --json --report report.json
```

`--recursive` preserves the relative paths of files below the input directories. The scan uses known file extensions, and the reader identifies the format from the contents. Keep the output in a separate folder. The report and media outputs need separate paths.

Use `--overwrite` only to replace earlier outputs. The command validates a cleaned copy before publishing it. An unchanged input is copied to the output folder without editing its bytes.

## Interpret the result

- `cleaned` means the media checks passed and the reader found no remaining tags targeted by the profile.
- `partial` means the media checks passed but some targeted data remains.
- `blocked` means a protection, such as the one for HDR gain maps, prevented cleaning.
- `failed` means cleaning or verification could not complete successfully.
- `unsupported` means the tool could not identify a supported input format.

Use the same profile for `clean` and a later `verify` run. `--deep` adds decoded media checks where they are optional. See [JSON fields and exit codes](json-output.md) for batch automation.
