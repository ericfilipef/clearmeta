# Privacy profiles

Profiles choose the privacy classes to remove. Use `clearmeta profiles` to list built-in profiles and `clearmeta profiles strict` to inspect one.

| Class | Examples | `location` | `standard` | `strict` |
|---|---|---|---|---|
| `location` | GPS, place names, opaque data tracks flagged as potentially location-bearing | Remove | Remove | Remove |
| `preview` | Embedded thumbnails | Remove | Remove | Remove |
| `device` | Camera, model, lens, serial number | Keep | Remove | Remove |
| `personal` | Contact fields, comments, file or document names, AI generation prompts, parameters and workflows | Keep | Remove | Remove |
| `time` | Creation and capture dates | Keep | Remove | Remove |
| `software` | Editing history and software identifiers | Keep | Remove | Remove |
| `unknown` | Metadata with an undetermined purpose | Keep | Remove | Remove |
| `descriptive` | Titles, captions, keywords | Keep | Keep | Remove |
| `technical` | Orientation, color profiles, codec information | Keep | Keep | Keep |
| `rights` | Copyright, credits and licences | Keep | Keep | Keep |
| `synthetic` | Synthetic content labels, such as `DigitalSourceType` | Keep | Keep | Keep |
| `provenance` | Content Credentials (C2PA) | Remove | Remove | Remove |

When a format retains data the profile targets, the result is `partial`. Recognized container requirements, such as standard muxer markers, may be classed as technical.

## Custom profile

Save a TOML file and pass its path using `--profile`.

```toml
name = "sharing"
remove = ["location", "device", "personal", "preview", "unknown"]
```

```text
clearmeta clean photo.jpg --profile sharing.toml -o cleaned
```

Technical, rights, and synthetic-content classes are protected. Content Credentials (C2PA) are always removed, including with a custom profile that does not list `provenance`.
