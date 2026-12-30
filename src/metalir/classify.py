"""Map an ExifTool `Group:Tag` to a privacy class."""

import re

from metalir.model import PrivacyClass as C

# Describe how the media is encoded or laid out. Nothing here identifies anyone.
_TECHNICAL = frozenset(
    """
    AV1ConfigurationVersion AlphaIsUsed AnimationFrames AnimationIterations AnimationPlays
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
    SelectionDuration SelectionTime SourceImageHeight SourceImageWidth StreamCount StreamType
    StripByteCounts StripOffsets SubfileType TagTrackUID TemporalIDNested TextColor TextFace
    TextFont TextSize TileByteCounts TileLength TileOffsets TileWidth TimeScale TimecodeScale
    TrackDefault TrackDuration TrackHeaderVersion TrackID TrackLanguage TrackLayer TrackNumber
    TrackType TrackUID TrackVolume TransferCharacteristics TransparentColor VideoCodec
    VideoFieldOrder VideoFrameCount VideoFrameRate VideoFullRangeFlag VideoScanType WebP_Flags
    XResolution YCbCrPositioning YCbCrSubSampling YResolution
    """.split()
)

# First match wins: CreatorTool is software, Creator is rights.
_RULES: tuple[tuple[str, C], ...] = (
    (r"DigitalSourceType|^Parameters$|^Prompt$", C.SYNTHETIC),
    (r"GPS|Location|^City$|State|Country|Sublocation|Province", C.LOCATION),
    (r"Thumbnail|Preview|^MPImage\d+$", C.PREVIEW),
    (
        r"Software|Encoder|CreatorTool|Toolkit|History|MuxingApp|WritingApp|CompressorName",
        C.SOFTWARE,
    ),
    (r"^Make$|^Model$|Serial|Lens|MakerNote|Firmware|Camera|HostComputer|DeviceName", C.DEVICE),
    (
        r"Artist|Creator|Copyright|Rights|Credit|License|Licensor|UsageTerms|WebStatement"
        r"|^Author$|XPAuthor|By-line",
        C.RIGHTS,
    ),
    (r"Owner|Contact|Person|Comment|Email|Phone|Face|Region|Path|FileName", C.PERSONAL),
    (r"DocumentName|PageName", C.PERSONAL),
    (r"Date|Time", C.TIME),
    (
        r"Title|Keyword|Subject|Description|Caption|Headline|Chapter|StreamName|UserData_des",
        C.DESCRIPTIVE,
    ),
)
_COMPILED = tuple((re.compile(pattern), privacy) for pattern, privacy in _RULES)

# Handler names written by common muxers; anything else may have been typed by someone.
_GENERIC_HANDLERS = frozenset(
    ("VideoHandler", "SoundHandler", "SubtitleHandler", "DataHandler", "Core Media Video",
     "Core Media Audio", "Apple Video Media Handler", "Apple Sound Media Handler", "")
)  # fmt: skip
_PROVENANCE_GROUPS = ("JUMBF", "CBOR", "C2PA", "Jpeg2000")


def classify(name: str, value: str) -> C:
    group, _, tag = name.partition(":")
    if group.startswith("ICC"):
        return C.TECHNICAL
    if group.startswith(_PROVENANCE_GROUPS):
        return C.SYNTHETIC
    if group == "Structure":
        return {"AVIDate": C.TIME, "TimedMetadataTrack": C.LOCATION}.get(tag, C.UNKNOWN)
    if group.startswith(("XMP-hdrgm", "XMP-HDRGainMap")):
        return C.TECHNICAL  # rendering parameters; their presence blocks the clean
    if tag == "Text" and group.startswith("Track"):
        return C.DESCRIPTIVE  # a chapter title
    if tag in ("HandlerDescription", "HandlerName"):
        return C.TECHNICAL if value.strip() in _GENERIC_HANDLERS else C.UNKNOWN
    # FFmpeg always writes its own name into the containers it produces.
    if tag in ("Encoder", "MuxingApp", "WritingApp", "Software") and value.startswith("Lav"):
        return C.TECHNICAL
    # Keys as FFprobe names them.
    if tag in ("Filename", "Mimetype", "Language", "MajorBrand", "CompatibleBrands"):
        return C.TECHNICAL
    # Four-character codec vendor codes, part of the sample description.
    if tag in ("VendorID", "VendorId", "HandlerVendorID"):
        return C.TECHNICAL
    if tag == "CompressorName" and value.startswith(("Lav", "H.264", "HEVC", "Apple ProRes")):
        return C.TECHNICAL
    if tag in _TECHNICAL:
        return C.TECHNICAL
    for pattern, privacy in _COMPILED:
        if pattern.search(tag):
            return privacy
    return C.UNKNOWN
