$ErrorActionPreference = 'Stop'

function Expand-VerifiedTool($url, $sha256, $destination) {
    $archive = "$destination.zip"
    Invoke-WebRequest -Uri $url -OutFile $archive
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha256) {
        throw "Checksum mismatch for $url"
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $destination
}

$tools = Join-Path $env:RUNNER_TEMP 'clearmeta-tools'
New-Item -ItemType Directory -Path $tools | Out-Null

# SHA-256 values published with the two Windows x64 releases.
$exifUrl = 'https://github.com/obetz/ExifTool_Installer/releases/download/v13.71/exiftool-13.71_64.zip'
$exifHash = '2A53803A3F4B6DE180D65F3FCBADE9E98BD952C8EE4FCF5D6E43482A74C6E3B7'
$ffmpegUrl = 'https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-full_build.zip'
$ffmpegHash = '759D0A9831C436A0EB331AD36F236C06CB04AAA0005DA46571F0E9D3D9206F6B'
Expand-VerifiedTool $exifUrl $exifHash (Join-Path $tools 'exiftool')
Expand-VerifiedTool $ffmpegUrl $ffmpegHash (Join-Path $tools 'ffmpeg')

$exif = @(Get-ChildItem -LiteralPath (Join-Path $tools 'exiftool') -Recurse -File |
    Where-Object { $_.Name -in 'exiftool.exe', 'exiftool(-k).exe' })
$ff = @(Get-ChildItem -LiteralPath (Join-Path $tools 'ffmpeg') -Recurse -File -Filter 'ffmpeg.exe')
if ($exif.Count -ne 1 -or $ff.Count -ne 1) {
    throw 'Expected one ExifTool executable and one FFmpeg executable in the verified archives.'
}
if ($exif[0].Name -ne 'exiftool.exe') {
    Rename-Item -LiteralPath $exif[0].FullName -NewName 'exiftool.exe'
}
Add-Content -LiteralPath $env:GITHUB_PATH -Value @($exif[0].DirectoryName, $ff[0].DirectoryName)
