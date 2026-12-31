"""Which privacy classes a clean removes."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from clearmeta.model import ALWAYS_REMOVED, PROTECTED
from clearmeta.model import PrivacyClass as C


class ProfileError(Exception):
    pass


@dataclass(frozen=True)
class Profile:
    name: str
    remove: frozenset[C]


_LOCATION = ALWAYS_REMOVED | {C.LOCATION, C.PREVIEW}
_STANDARD = _LOCATION | {C.DEVICE, C.PERSONAL, C.TIME, C.SOFTWARE, C.UNKNOWN}

BUILTIN = {
    "location": Profile("location", _LOCATION),
    "standard": Profile("standard", _STANDARD),
    "strict": Profile("strict", _STANDARD | {C.DESCRIPTIVE}),
}


def load(name_or_path: str) -> Profile:
    """A built-in name, or the path of a TOML file."""
    if name_or_path in BUILTIN:
        return BUILTIN[name_or_path]
    path = Path(name_or_path)
    if path.suffix != ".toml" or not path.is_file():
        raise ProfileError(
            f"Unknown profile {name_or_path!r}. "
            f"Use {', '.join(BUILTIN)} or the path of a .toml file."
        )
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ProfileError(f"Could not read the profile {path}: {error}") from error
    if set(data) - {"name", "remove"} or not isinstance(data.get("remove"), list):
        raise ProfileError(f"{path}: a profile has `name` (optional) and `remove` (a list).")
    try:
        remove = frozenset(C(item) for item in data["remove"])
    except ValueError as error:
        raise ProfileError(f"{path}: {error}. Classes: {', '.join(C)}.") from error
    if protected := remove & PROTECTED:
        raise ProfileError(
            f"{path}: these classes are always kept: {', '.join(sorted(protected))}."
        )
    return Profile(str(data.get("name", path.stem)), remove | ALWAYS_REMOVED)
