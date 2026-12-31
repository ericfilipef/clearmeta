"""Generate every test file from scratch, with a unique canary in each sensitive field.

    python tests/fixtures.py OUTPUT_DIR

Needs ExifTool, FFmpeg (with lavfi, libx264, libx265, libmp3lame) and the dev dependencies.
"""

import datetime
import json
import re
import struct
import sys
import zlib
from pathlib import Path

import c2pa
import pillow_heif
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from PIL import Image, ImageCms

from clearmeta import tools

pillow_heif.register_heif_opener()

IMAGES = ("jpg", "png", "webp", "tif", "heic", "avif", "gif", "apng")
AI_SOURCE = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
CANARY = re.compile(r"CANARY-[A-Z0-9]+(?:-[0-9a-f]{4})?")
GPS_LOCATION = "+12.5000-045.2500/"

# Strings that must be gone after a `standard` clean.
SENSITIVE = [
    "-EXIF:Make=CANARY-MAKE-1a2b",
    "-EXIF:Model=CANARY-MODEL-2b3c",
    "-EXIF:Software=CANARY-SOFT-3c4d",
    "-EXIF:UserComment=CANARY-COMMENT-4d5e",
    "-XMP-dc:Title=CANARY-TITLE-5e6f",
    "-XMP-photoshop:City=CANARY-CITY-6f7a",
    "-Comment=CANARY-FILECOMMENT-7a8b",
    "-PNG:Parameters=CANARY-AIPARAMS-8f9a",
    "-EXIF:GPSLatitude=12.5",
    "-EXIF:GPSLatitudeRef=N",
    "-EXIF:DateTimeOriginal=2020:01:02 03:04:05",
]
# Values that must survive.
PRESERVED = [
    "-EXIF:Orientation#=6",
    "-EXIF:Copyright=KEEP-COPYRIGHT",
    "-EXIF:Artist=KEEP-ARTIST",
    f"-XMP-iptcExt:DigitalSourceType={AI_SOURCE}",
    "-XMP-dc:Rights=KEEP-RIGHTS",
]


def canaries_in(path: Path) -> set[str]:
    """Scan raw bytes, independently of the tool that did the cleaning."""
    data = path.read_bytes()
    found: set[str] = set()
    for encoding in ("latin-1", "utf-16-le", "utf-16-be"):
        found |= set(CANARY.findall(data.decode(encoding, "replace")))
    if GPS_LOCATION.encode() in data:
        found.add("CANARY-ISO6709")
    return found


def _tool(name: str, *args: str | Path, cwd: Path) -> None:
    done = tools.run(tools.find(name), [str(a) for a in args], cwd=cwd, timeout=600)
    if done.returncode:
        raise RuntimeError(f"{name} {args}: {done.stderr.decode('utf-8', 'replace')[-800:]}")


def _ffmpeg(cwd: Path, *args: str | Path) -> None:
    _tool("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args, cwd=cwd)


def _exiftool(cwd: Path, *args: str | Path) -> None:
    _tool("exiftool", "-config", "", *args, cwd=cwd)


def _picture(mode: str = "RGB") -> Image.Image:
    image = Image.new(mode, (64, 48))
    for x in range(64):
        for y in range(48):
            image.putpixel((x, y), (x * 4, y * 5, (x * y) % 256, 255 - x)[: len(mode)])
    return image


def images(out: Path) -> None:
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    raw = out / "raw"
    raw.mkdir(exist_ok=True)
    _picture().save(raw / "a.jpg", quality=90, icc_profile=icc, dpi=(300, 300))
    _picture("RGBA").save(raw / "a.png", icc_profile=icc, dpi=(300, 300))
    _picture("RGBA").save(raw / "a.webp", lossless=True, icc_profile=icc)
    _picture().save(
        raw / "a.tif",
        icc_profile=icc,
        dpi=(300, 300),
        compression="tiff_deflate",
        save_all=True,
        append_images=[_picture().rotate(180)],
    )
    _picture().save(raw / "a.heic", icc_profile=icc)
    _picture().save(raw / "a.avif", icc_profile=icc)
    frames = [_picture().rotate(i * 90).convert("P") for i in range(3)]
    frames[0].save(
        raw / "a.gif", save_all=True, append_images=frames[1:], duration=[100, 200, 300], loop=2
    )
    frames[0].save(
        raw / "a.apng",
        format="PNG",
        save_all=True,
        append_images=frames[1:],
        duration=[100, 200, 300],
        loop=2,
    )
    for ext in IMAGES:
        _exiftool(out, *SENSITIVE, *PRESERVED, "-o", out / f"photo.{ext}", raw / f"a.{ext}")
    # TIFF keeps these even after -all=; seed every page.
    _exiftool(
        out,
        "-IFD0:HostComputer=CANARY-HOST-8b9c",
        "-IFD0:DocumentName=CANARY-DOC-9c0d",
        "-IFD1:Make=CANARY-PAGE2-0d1e",
        "-overwrite_original",
        out / "photo.tif",
    )


def structure_leftovers(out: Path) -> None:
    """Data ExifTool neither reports nor removes."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    png = (out / "raw" / "a.png").read_bytes()
    private = chunk(b"prVt", b"CANARY-PNGCHUNK-1e2f")
    (out / "private-chunk.png").write_bytes(png[:33] + private + png[33:])
    webp = (out / "raw" / "a.webp").read_bytes()
    webp += b"XXXX" + struct.pack("<I", 22) + b"CANARY-WEBPCHUNK-2f3a\0"
    (out / "unknown-chunk.webp").write_bytes(webp[:4] + struct.pack("<I", len(webp) - 8) + webp[8:])
    gif = (out / "raw" / "a.gif").read_bytes()
    (out / "trailer.gif").write_bytes(gif + b"CANARY-GIFTRAIL-3a4b")


def gain_map(out: Path) -> None:
    def xmp(body: str) -> bytes:
        return (
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" '
            f"{body}/></rdf:RDF></x:xmpmeta>"
        ).encode()

    base, gain = _picture(), Image.new("L", (32, 24), 128)
    gain.info["xmp"] = xmp('hdrgm:Version="1.0" hdrgm:GainMapMax="2.0"')
    base.save(
        out / "ultrahdr.jpg",
        format="MPO",
        save_all=True,
        append_images=[gain],
        xmp=xmp('hdrgm:Version="1.0"'),
    )


VIDEO_METADATA = [
    "-metadata", "title=CANARY-TITLE-5e6f",
    "-metadata", "comment=CANARY-COMMENT-4d5e",
    "-metadata", "artist=KEEP-ARTIST",
    "-metadata", f"location={GPS_LOCATION}",
    "-metadata", "creation_time=2020-01-02T03:04:05Z",
    "-metadata:s:a:0", "language=por",
]  # fmt: skip
H264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-bf", "3"]


def videos(out: Path) -> None:
    src = [
        "-f", "lavfi", "-i", "testsrc=s=128x96:r=30000/1001:d=2",
        "-f", "lavfi", "-i", "sine=d=2",
    ]  # fmt: skip
    maps = ["-map", "0:v", "-map", "1:a"]

    def build(name: str, codec: list[str]) -> None:
        _ffmpeg(out, *src, *maps, *codec, "-c:a", "aac", *VIDEO_METADATA, out / name)

    build("clip.mp4", [*H264, "-movflags", "+faststart"])
    build("clip.m4v", H264)
    build("clip.mov", [*H264, "-movflags", "use_metadata_tags"])
    x265 = (
        "log-level=error:hdr10=1:max-cll=1000,400:master-display="
        "G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1)"
    )
    build(
        "hdr.mov",
        [
            "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-color_primaries", "bt2020",
            "-color_trc", "smpte2084", "-colorspace", "bt2020nc", "-x265-params", x265,
            "-tag:v", "hvc1", "-vf", "setsar=4/3",
        ],
    )  # fmt: skip
    _ffmpeg(
        out, "-display_rotation", "90", "-i", out / "clip.mp4",
        "-map", "0", "-c", "copy", "-map_metadata", "0", out / "rotated.mp4",
    )  # fmt: skip
    _exiftool(
        out,
        "-Keys:GPSCoordinates=12.5, -45.25",
        "-UserData:GPSCoordinates=12.5, -45.25",
        "-Keys:Make=CANARY-MAKE-1a2b",
        "-Keys:Copyright=KEEP-COPYRIGHT",
        f"-XMP-iptcExt:DigitalSourceType={AI_SOURCE}",
        "-overwrite_original",
        out / "clip.mov",
    )

    # A subtitle track relabelled as a GoPro-style timed metadata track.
    srt = out / "raw" / "telemetry.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nCANARY-TELEMETRY-5c6d\n", encoding="utf-8")
    _ffmpeg(
        out, *src, "-i", srt, *maps, "-map", "2:s", *H264,
        "-c:a", "aac", "-c:s", "mov_text", out / "telemetry.mp4",
    )  # fmt: skip
    data = (out / "telemetry.mp4").read_bytes()
    (out / "telemetry.mp4").write_bytes(data.replace(b"sbtl", b"meta").replace(b"tx3g", b"gpmd"))

    chapters = out / "raw" / "chapters.txt"
    chapters.write_text(
        ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1000\ntitle=CANARY-CHAPTER-8a9b\n",
        encoding="utf-8",
    )
    _ffmpeg(
        out, *src, "-i", chapters, *maps, "-map_chapters", "2", *H264,
        "-c:a", "aac", out / "chapters.mp4",
    )  # fmt: skip

    subs = out / "raw" / "plain.srt"
    subs.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    font = out / "raw" / "font.ttf"
    font.write_bytes(b"\0\1\0\0" + b"\0" * 60)
    for name, codec in (("movie.mkv", H264), ("movie.webm", ["-c:v", "libvpx-vp9"])):
        audio = "aac" if name.endswith("mkv") else "libopus"
        attach = (
            ["-attach", font, "-metadata:s:t", "mimetype=application/x-truetype-font"]
            if name.endswith("mkv")
            else []
        )
        sub = "srt" if name.endswith("mkv") else "webvtt"
        _ffmpeg(
            out, *src, "-i", subs, *maps, "-map", "2:s", *codec,
            "-c:a", audio, "-c:s", sub, *attach, *VIDEO_METADATA, out / name,
        )  # fmt: skip

    _ffmpeg(
        out, "-f", "lavfi", "-i", "testsrc=s=128x96:d=2", "-f", "lavfi", "-i", "sine=d=2",
        "-c:v", "mpeg4", "-bf", "2", "-c:a", "libmp3lame",
        "-metadata", "title=CANARY-TITLE-5e6f", "-metadata", "artist=KEEP-ARTIST",
        "-metadata", "comment=CANARY-COMMENT-4d5e",
        "-metadata:s:v:0", "title=CANARY-STRN-6d7e", out / "clip.avi",
    )  # fmt: skip
    _add_idit(out / "clip.avi")


def _add_idit(path: Path) -> None:
    """Turn a padding chunk into a capture date, as cameras write it."""
    data = bytearray(path.read_bytes())
    for match in re.finditer(rb"JUNK", bytes(data)):
        size = struct.unpack_from("<I", data, match.start() + 4)[0]
        if size >= 32:
            data[match.start() : match.start() + 4] = b"IDIT"
            payload = b"Thu Jan 02 CANARY-IDIT-7e8f\n\0".ljust(size, b"\0")
            data[match.start() + 8 : match.start() + 8 + size] = payload
            path.write_bytes(data)
            return
    raise RuntimeError("no JUNK chunk large enough for IDIT")


def _signer() -> "c2pa.Signer":
    """Throwaway certificate chain: the files only need to carry a well-formed manifest."""
    now = datetime.datetime.now(datetime.UTC)
    root_key = ec.generate_private_key(ec.SECP256R1())
    leaf_key = ec.generate_private_key(ec.SECP256R1())

    def name(common: str) -> x509.Name:
        return x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, common),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Test"),
            ]
        )

    def cert(common: str, key: ec.EllipticCurvePrivateKey, ca: bool) -> bytes:
        builder = (
            x509.CertificateBuilder()
            .subject_name(name(common))
            .issuer_name(name("root"))
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=ca, path_length=None), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), False
            )
            .add_extension(
                x509.KeyUsage(not ca, False, False, False, False, ca, ca, False, False), True
            )
        )
        if not ca:
            usage = x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION])
            builder = builder.add_extension(usage, False)
        return builder.sign(root_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    return c2pa.Signer.from_info(
        c2pa.C2paSignerInfo(
            alg=b"es256",
            sign_cert=cert("leaf", leaf_key, False) + cert("root", root_key, True),
            private_key=leaf_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
            ta_url=None,
        )
    )


def sign(mime: str, source: Path, target: Path) -> None:
    manifest = json.dumps(
        {
            "claim_generator_info": [{"name": "clearmeta-fixtures", "version": "1"}],
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [{"action": "c2pa.created", "digitalSourceType": AI_SOURCE}]
                    },
                }
            ],
        }
    )
    with open(source, "rb") as src, open(target, "w+b") as dst:
        c2pa.Builder(manifest).sign(_signer(), mime, src, dst)


def signed(out: Path) -> None:
    sources = {
        "jpg": ("image/jpeg", out / "photo.jpg"),
        "png": ("image/png", out / "photo.png"),
        "mp4": ("video/mp4", out / "clip.mp4"),
        "mov": ("video/quicktime", out / "clip.mov"),
        # The signer moves the offsets of an added Exif item twice, so this one has no Exif.
        "heic": ("image/heic", out / "raw" / "a.heic"),
        "avi": ("video/x-msvideo", out / "clip.avi"),
        **{
            e: (f"image/{t}", out / f"photo.{e}")
            for e, t in (
                ("tif", "tiff"),
                ("webp", "webp"),
                ("gif", "gif"),
                ("avif", "avif"),
            )
        },
    }
    for ext, (mime, source) in sources.items():
        sign(mime, source, out / f"signed.{ext}")


def generate(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()
    images(out)
    structure_leftovers(out)
    gain_map(out)
    videos(out)
    signed(out)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
