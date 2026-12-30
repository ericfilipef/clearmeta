"""Everything that talks to FFmpeg and FFprobe."""

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from clearmeta import tools
from clearmeta.classify import classify
from clearmeta.model import PrivacyClass as C
from clearmeta.profiles import Profile

# The demuxer is forced from the detected content, so a playlist cannot pose as a video.
_DEMUXERS = {
    "mp4": "mov", "m4v": "mov", "mov": "mov", "heic": "mov", "avif": "mov",
    "mkv": "matroska", "webm": "matroska", "avi": "avi", "gif": "gif", "apng": "apng",
    "jpeg": "jpeg_pipe", "png": "png_pipe", "webp": "webp_pipe", "tiff": "tiff_pipe",
}  # fmt: skip


class Failed(Exception):
    pass


def _input(path: Path, format_: str) -> list[str]:
    return [
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        _DEMUXERS[format_],
        "-i",
        f"file:{path.resolve()}",
    ]


def _run(program: str, args: Sequence[str], size: int) -> bytes:
    done = tools.run(tools.find(program), args, timeout=tools.timeout_for(size))
    if done.returncode:
        raise Failed(f"{program} failed with exit code {done.returncode}. Check the media file.")
    return done.stdout


def probe(path: Path, format_: str) -> dict[str, Any]:
    args = ["-v", "error", "-show_streams", "-show_format", "-show_chapters"]
    args += ["-show_data_hash", "sha256", "-of", "json", *_input(path, format_)]
    output = _run("ffprobe", args, path.stat().st_size)
    data: dict[str, Any] = json.loads(output.decode("utf-8", "replace"))
    return data


def _key_name(key: str) -> str:
    """`creation_time` -> `CreationTime`, so one set of rules classifies both readers."""
    return "".join(part.capitalize() for part in key.replace("-", "_").split("_"))


def tags(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Container, stream and chapter tags, plus images attached to the file."""
    found = [(f"Format:{_key_name(k)}", str(v)) for k, v in data["format"].get("tags", {}).items()]
    for stream in data.get("streams", []):
        index = stream["index"]
        for key, value in stream.get("tags", {}).items():
            found.append((f"Stream{index}:{_key_name(key)}", str(value)))
        is_attachment = stream.get("codec_type") == "attachment"
        picture = is_attachment and str(stream.get("tags", {}).get("mimetype", "")).startswith(
            "image/"
        )
        if is_attachment and not picture:
            found.append(("Structure:Attachment", ""))
        if stream.get("codec_type") == "subtitle":
            found.append(("Structure:SubtitleTrack", ""))
        if stream.get("codec_type") == "data" and stream.get("codec_tag_string") != "tmcd":
            found.append(("Structure:DataTrack", ""))
        if picture or stream.get("disposition", {}).get("attached_pic"):
            found.append(("Structure:AttachedImage", ""))  # it may carry its own EXIF
    for number, chapter in enumerate(data.get("chapters", [])):
        for key, value in chapter.get("tags", {}).items():
            found.append((f"Chapter{number}:{_key_name(key)}", str(value)))
    return found


def clean(source: Path, target: Path, format_: str, profile: Profile) -> None:
    """Remux MKV/WebM without any metadata, then write back what the profile keeps."""
    data = probe(source, format_)
    keep_chapters = C.DESCRIPTIVE not in profile.remove

    def kept(key: str, value: str) -> bool:
        privacy = classify(f"Format:{_key_name(key)}", value)
        return privacy != C.TECHNICAL and privacy not in profile.remove

    args = ["-nostdin", "-hide_banner", "-loglevel", "error", *_input(source, format_)]
    args += ["-map", "0", "-c", "copy", "-copy_unknown", "-map_metadata", "-1"]
    args += ["-map_chapters", "0" if keep_chapters else "-1"]
    if any(s.get("codec_type") == "attachment" for s in data.get("streams", [])):
        args += ["-map_metadata:s:t", "0:s:t"]  # FFmpeg rejects this when nothing matches
    for key, value in data["format"].get("tags", {}).items():
        if kept(key, str(value)):
            args += ["-metadata", f"{key}={value}"]
    for position, stream in enumerate(data.get("streams", [])):
        if stream.get("codec_type") == "attachment":
            continue  # copied above with its file name and type
        for key, value in stream.get("tags", {}).items():
            if key.lower() in ("language", "alpha_mode", "stereo_mode") or kept(key, str(value)):
                args += [f"-metadata:s:{position}", f"{key}={value}"]
    args += ["-fflags", "+bitexact", "-f", "webm" if format_ == "webm" else "matroska"]
    _run("ffmpeg", [*args, f"file:{target.resolve()}"], source.stat().st_size)


def _media_digest(args: list[str], path: Path) -> bytes:
    output = _run("ffmpeg", args, path.stat().st_size)
    if not re.search(rb"(?m)^[ \t]*\d+[ \t]*,", output):
        raise Failed("FFmpeg produced no packets or decoded frames to verify.")
    return output


def packets(path: Path, format_: str) -> bytes:
    """Hash, timestamps and size of every packet, without decoding."""
    args = ["-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", *_input(path, format_)]
    args += ["-map", "0:v?", "-map", "0:a?", "-map", "0:s?", "-map", "0:d?", "-c", "copy"]
    args += ["-copy_unknown", "-f", "framehash", "-"]
    return _media_digest(args, path)


def decoded(path: Path, format_: str) -> bytes:
    """Hash and timing of every decoded frame and audio block."""
    args = ["-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", *_input(path, format_)]
    args += ["-map", "0:v?", "-map", "0:a?", "-f", "framemd5", "-"]
    return _media_digest(args, path)
