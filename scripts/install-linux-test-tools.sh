#!/usr/bin/env bash
set -euo pipefail

stage=$(mktemp -d "${RUNNER_TEMP:?}/clearmeta-tools.XXXXXXXX")
cd "$stage"

# Packages and SHA-256 values from the official Ubuntu 26.04 amd64 archive.
ffmpeg=ffmpeg_8.0.1-3ubuntu2_amd64.deb
exiftool=libimage-exiftool-perl_13.50+dfsg-1_all.deb
curl --fail --silent --show-error --location --proto '=https' \
  --output "$ffmpeg" "https://archive.ubuntu.com/ubuntu/pool/universe/f/ffmpeg/$ffmpeg"
curl --fail --silent --show-error --location --proto '=https' \
  --output "$exiftool" "https://archive.ubuntu.com/ubuntu/pool/universe/libi/libimage-exiftool-perl/$exiftool"
sha256sum --check <<CHECKSUMS
15056a9a2e0c2e85a2b9dd141334a2f4585666fee60d0219017bac2e6f33b14c  $ffmpeg
3d052a521302fa24f7166b1554859aa0e9df241839edd3f290887e678e0bf603  $exiftool
CHECKSUMS

snapshot=20261201T000000Z
sudo apt-get -o "APT::Snapshot=$snapshot" update
sudo apt-get -o "APT::Snapshot=$snapshot" install -y --allow-downgrades "./$ffmpeg" "./$exiftool"
mkdir bin
for tool in exiftool ffmpeg ffprobe; do
  ln -s "/usr/bin/$tool" "bin/$tool"
done
echo "$stage/bin" >> "$GITHUB_PATH"
