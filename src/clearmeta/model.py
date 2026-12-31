"""Types shared by all layers. Values here are part of the JSON contract."""

from dataclasses import dataclass, field
from enum import StrEnum


class Status(StrEnum):
    CLEANED = "cleaned"
    UNCHANGED = "unchanged"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"
    PLANNED = "planned"


class PrivacyClass(StrEnum):
    LOCATION = "location"
    DEVICE = "device"
    PERSONAL = "personal"
    TIME = "time"
    SOFTWARE = "software"
    DESCRIPTIVE = "descriptive"
    PREVIEW = "preview"
    UNKNOWN = "unknown"
    TECHNICAL = "technical"
    RIGHTS = "rights"
    SYNTHETIC = "synthetic"
    PROVENANCE = "provenance"


# A profile may never remove these.
PROTECTED = frozenset({PrivacyClass.TECHNICAL, PrivacyClass.RIGHTS, PrivacyClass.SYNTHETIC})
# Every profile removes these: a rewrite would leave Content Credentials that no longer match.
ALWAYS_REMOVED = frozenset({PrivacyClass.PROVENANCE})


@dataclass(frozen=True)
class Tag:
    name: str  # "Group:Tag"
    value: str
    privacy: PrivacyClass = PrivacyClass.UNKNOWN


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    before: str | None = None
    after: str | None = None


@dataclass(frozen=True)
class MetadataComparison:
    removed: list[Tag]
    kept: list[Tag]


@dataclass
class FileResult:
    source: str
    status: Status
    format: str | None = None
    output: str | None = None
    reason: str | None = None
    removed: list[Tag] = field(default_factory=list)
    kept: list[Tag] = field(default_factory=list)
    remaining: list[Tag] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    comparison: MetadataComparison | None = None
