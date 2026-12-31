#!/usr/bin/env bash
set -euo pipefail

stage=$(mktemp -d "${RUNNER_TEMP:?}/clearmeta-tools.XXXXXXXX")
cd "$stage"

# FFmpeg comes from the official Ubuntu 26.04 amd64 archive; SHA-256 pins both downloads.
ffmpeg=ffmpeg_8.0.1-3ubuntu2_amd64.deb
curl --fail --silent --show-error --location --proto '=https' \
  --output "$ffmpeg" "https://archive.ubuntu.com/ubuntu/pool/universe/f/ffmpeg/$ffmpeg"
# Ubuntu ships ExifTool 13.50, which cannot remove Content Credentials from GIF.
exiftool=13.71.tar.gz
curl --fail --silent --show-error --location --proto '=https' \
  --output "$exiftool" "https://github.com/exiftool/exiftool/archive/refs/tags/$exiftool"
sha256sum --check <<CHECKSUMS
15056a9a2e0c2e85a2b9dd141334a2f4585666fee60d0219017bac2e6f33b14c  $ffmpeg
271030b6882de268b7a6b45d62289b549b1560bb2803df135c421b78f62856c7  $exiftool
CHECKSUMS

snapshot=20261201T000000Z
sudo apt-get -o "APT::Snapshot=$snapshot" update
sudo apt-get -o "APT::Snapshot=$snapshot" install -y --allow-downgrades "./$ffmpeg" perl
mkdir bin
tar -xzf "$exiftool"
ln -s "$stage/exiftool-13.71/exiftool" bin/exiftool
for tool in ffmpeg ffprobe; do
  ln -s "/usr/bin/$tool" "bin/$tool"
done
echo "$stage/bin" >> "$GITHUB_PATH"
