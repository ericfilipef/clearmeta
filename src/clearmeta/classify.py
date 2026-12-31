"""Map an ExifTool `Group:Tag` to a privacy class."""

import re

from clearmeta.model import PrivacyClass as C
from clearmeta.provenance import credential_indicator

# Describe how the media is encoded or laid out. Nothing here identifies anyone.
_TECHNICAL = frozenset(
    """
    AV1ConfigurationVersion AlphaIsUsed AlphaMode AnimationFrames AnimationIterations AnimationPlays
    AttachedFileData AttachedFileMIMEType AttachedFileName AttachedFileUID AudioBitsPerSample
    AudioChannels AudioCodec AudioFormat AudioSampleCount AudioSampleRate AverageBitrate
    AverageFrameRate AvgBytesPerSec BMPVersion BackgroundColor Balance BitDepth BitDepthChroma
    BitDepthLuma BitsPerPixel BitsPerSample BufferSize ChromaFormat ChromaSamplePosition
    CleanAperture CleanApertureDimensions CodecID ColorComponents ColorPrimaries ColorProfiles
    ColorResolutionDepth ColorSpace ColorType CompatibleBrands ComponentsConfiguration
    Compression CompressorID ConstantFrameRate ConstraintIndicatorFlags CurrentTime
    DefaultDuration DependentImage1EntryNumber DependentImage2EntryNumber DocType
    DocTypeReadVersion DocTypeVersion Duration EBMLReadVersion EBMLVersion
    EncodedPixelsDimensions Encoding EncodingProcess ExifByteOrder ExifImageHeight
    ExifImageWidth ExifVersion ExtraSamples FileType FileTypeExtension Filter FlashpixVersion
    FontName FontTable FrameCount FrameRate GIFVersion GenBalance GenFlags GenGraphicsMode
    GenMediaVersion GenOpColor GenProfileCompatibilityFlags GeneralLevelIDC GeneralProfileIDC
    GeneralProfileSpace GeneralTierFlag GraphicsMode HEVCConfigurationVersion HandlerClass
    HandlerType HasColorMap ImageHeight ImageLength ImagePixelDepth ImageSpatialExtent
    ImageWidth Interlace JFIFVersion LayoutFlags MIMEType MPFVersion MPImageFlags MPImageFormat
    MPImageLength MPImageStart MPImageType MajorBrand MatrixCoefficients MatrixStructure
    MaxBitrate MaxDataRate MediaDataOffset MediaDataSize MediaDuration MediaHeaderVersion
    MediaLanguageCode MediaTimeScale MetaFormat MinSpatialSegmentationIDC MinorVersion
    MovieHeaderVersion NextTrackID NumChannels NumColors NumImportantColors NumTemporalLayers
    NumberOfImages OpColor Orientation OtherFormat Palette ParallelismType
    PhotometricInterpretation PixelAspectRatio PixelUnits PixelsPerMeterX PixelsPerMeterY
    PixelsPerUnitX PixelsPerUnitY PlanarConfiguration Planes PosterTime Predictor PreferredRate
    PreferredVolume PreviewDuration PreviewTime PrimaryItemReference
    ProductionApertureDimensions ProfileName PurchaseFileFormat Quality ResolutionUnit Rotation
    RowsPerStrip SampleDuration SampleFormat SampleRate SampleSize SampleTime SamplesPerPixel
    SelectionDuration SelectionTime SourceImageHeight SourceImageWidth Stereo3DMode StreamCount
    StreamType
    StripByteCounts StripOffsets SubfileType TagTrackUID TemporalIDNested TextColor TextFace
    TextFont TextSize TileByteCounts TileLength TileOffsets TileWidth TimeScale TimecodeScale
    TrackDefault TrackDuration TrackHeaderVersion TrackID TrackLanguage TrackLayer TrackNumber
    TrackType TrackUID TrackVolume TransferCharacteristics TransparentColor VideoCodec
    VideoFieldOrder VideoFrameCount VideoFrameRate VideoFullRangeFlag VideoScanType WebP_Flags
    HorizontalScale VP8Version VerticalScale XResolution YCbCrPositioning YCbCrSubSampling
    YResolution
    """.split()
)

# First match wins: CreatorTool is software, Creator is rights.
_RULES: tuple[tuple[str, C], ...] = (
    (r"(?i:DigitalSourceType|^AIGenerated$|^SyntheticContent$)", C.SYNTHETIC),
    # What an image generator was asked for: typed by someone, and often holds local paths.
    (r"(?i:^(Parameters|Prompt|Workflow)$)", C.PERSONAL),
    (r"GPS|Location|^City$|State|Country|Sublocation|Province", C.LOCATION),
    (r"Thumbnail|Preview|^MPImage\d+$", C.PREVIEW),
    (
        r"Software|Encoder|CreatorTool|Toolkit|History|MuxingApp|WritingApp|CompressorName",
        C.SOFTWARE,
    ),
    (r"^Make$|^Model$|Serial|Lens|MakerNote|Firmware|Camera|HostComputer|DeviceName", C.DEVICE),
    (
        r"^(Artist|AlbumArtist|Creator|Copyright|CopyrightNotice|CopyrightOwnerName|Rights|Credit"
        r"|License|LicensorName|UsageTerms|WebStatement|Marked|Author|XPAuthor|By-line)"
        r"(-[a-z]{2,3}(-[A-Z]{2})?)?$",
        C.RIGHTS,
    ),
    (
        r"Owner|Contact|Person|Comment|Email|Phone|Address|PostalCode|CreatorWork|CreatorCity"
        r"|Licens[oe]|Face|Region|Path|FileName",
        C.PERSONAL,
    ),
    (r"DocumentName|PageName", C.PERSONAL),
    (r"Date|Time", C.TIME),
    (
        r"Title|Keyword|Subject|Description|Caption|Headline|Chapter|StreamName|UserData_des",
        C.DESCRIPTIVE,
    ),
)
# PNG puts header fields and free text keys in one group: only these are header fields.
_PNG_HEADER = frozenset(
    """
    AnimationFrames AnimationPlays BackgroundColor BitDepth BlueX BlueY ColorType Compression
    Filter Gamma GreenX GreenY ImageHeight ImageWidth Interlace Palette PixelUnits PixelsPerUnitX
    PixelsPerUnitY ProfileName RedX RedY SRGBRendering Transparency WhitePointX WhitePointY
    """.split()
)
_FFMPEG_NAME = re.compile(r"Lav[fc](\d+(\.\d+)*)?( [A-Za-z0-9_-]+)?")
_COMPILED = tuple((re.compile(pattern), privacy) for pattern, privacy in _RULES)

# Handler names written by common muxers; anything else may have been typed by someone.
_GENERIC_HANDLERS = frozenset(
    ("VideoHandler", "SoundHandler", "SubtitleHandler", "DataHandler", "Core Media Video",
     "Core Media Audio", "Apple Video Media Handler", "Apple Sound Media Handler", "")
)  # fmt: skip
# ExifTool splits a C2PA manifest into these groups, besides those `credential_indicator` knows.
_PROVENANCE_GROUPS = ("CBOR", "JSON", "Jpeg2000")


# Content that is not analysed and often holds GPS counts as location: every profile says so.
_STRUCTURE = {
    "AVIDate": C.TIME,
    "Attachment": C.LOCATION,
    "ContentCredentials": C.PROVENANCE,
    "AVIChunk-C2PA": C.PROVENANCE,
    "GIFApplication-C2PA_GIF\x01\x00\x00": C.PROVENANCE,
    "PNGChunk-caBX": C.PROVENANCE,
    "WebPChunk-C2PA": C.PROVENANCE,
    "DataTrack": C.LOCATION,
    "JPEGTrailer": C.LOCATION,
    "SubtitleTrack": C.LOCATION,
    "TimedMetadataTrack": C.LOCATION,
}

# These are fixed codec headers. An arbitrary Vorbis vendor string can still identify software.
_AUDIO_HEADERS = {
    "AAC": {"Channels", "ProfileType"},
    "FLAC": {
        "BlockSizeMin", "BlockSizeMax", "FrameSizeMin", "FrameSizeMax", "Channels",
        "TotalSamples", "MD5Signature",
    },
    "MPEG": {
        "MPEGAudioVersion", "AudioLayer", "AudioBitrate", "ChannelMode", "MSStereo",
        "IntensityStereo", "CopyrightFlag", "OriginalMedia", "Emphasis", "VBRFrames",
        "VBRBytes", "VBRScale",
    },
    "File": {"ID3Size"},
}  # fmt: skip


def _fixed_vocabulary(group: str, tag: str) -> bool:
    """False where anyone can invent a tag name, so the name proves nothing."""
    if group in ("PNG", "PNGText"):
        return group == "PNG" and png_header_name(tag)
    if group.startswith("XMP"):
        return group in ("XMP-tiff", "XMP-exif")
    return group != "Keys" and not group.startswith(("Format", "Chapter"))


def png_header_name(tag: str) -> bool:
    return tag in _PNG_HEADER


def classify(name: str, value: str) -> C:
    group, _, tag = name.partition(":")
    if group.startswith("ICC"):
        return C.TECHNICAL
    if group.startswith(_PROVENANCE_GROUPS) or credential_indicator(name):
        return C.PROVENANCE
    if group == "Structure":
        return _STRUCTURE.get(tag, C.UNKNOWN)
    if name == "IPTC:ApplicationRecordVersion":
        return C.TECHNICAL
    if tag in _AUDIO_HEADERS.get(group, ()) or (name == "Vorbis:Vendor" and value == "ffmpeg"):
        return C.TECHNICAL
    if group == "PNG" and png_header_name(tag):
        return C.TECHNICAL
    if re.fullmatch(r"Track[0-9]+", group) and tag in (
        "DisplayHeight", "DisplayWidth", "PlaybackFrameRate", "TimecodeTrack",
    ):  # fmt: skip
        return C.TECHNICAL
    if group.startswith(("XMP-hdrgm", "XMP-HDRGainMap")):
        return C.TECHNICAL  # rendering parameters; their presence blocks the clean
    if tag == "Text" and group.startswith("Track"):
        return C.DESCRIPTIVE  # a chapter title
    if tag in ("HandlerDescription", "HandlerName"):
        return C.TECHNICAL if value.strip() in _GENERIC_HANDLERS else C.UNKNOWN
    # FFmpeg always writes its own name into the containers it produces.
    if tag in ("Encoder", "MuxingApp", "WritingApp", "Software") and _FFMPEG_NAME.fullmatch(value):
        return C.TECHNICAL
    # Keys as FFprobe names them.
    if group.startswith("Stream") and tag in ("Mimetype", "Language", "AlphaMode", "StereoMode"):
        return C.TECHNICAL
    if group.startswith("Chapter") and tag == "Language":
        return C.TECHNICAL
    if group == "Format" and tag in ("MajorBrand", "CompatibleBrands", "MinorVersion"):
        return C.TECHNICAL
    # Four-character codec vendor codes, part of the sample description.
    if tag in ("VendorID", "VendorId", "HandlerVendorID"):
        return C.TECHNICAL
    if tag == "CompressorName" and (
        _FFMPEG_NAME.fullmatch(value) or value.startswith(("H.264", "HEVC", "Apple ProRes"))
    ):
        return C.TECHNICAL
    if tag in _TECHNICAL and _fixed_vocabulary(group, tag):
        return C.TECHNICAL
    for pattern, privacy in _COMPILED:
        if pattern.search(tag):
            return privacy
    return C.UNKNOWN
