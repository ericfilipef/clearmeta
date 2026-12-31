# JSON output

`--json` makes `inspect`, `clean` and `verify` print one JSON document on stdout. The schema is [report.schema.json](report.schema.json). Progress and errors go to stderr.

- `status`: `cleaned`, `unchanged`, `partial`, `blocked`, `unsupported`, `failed`, `planned`.
- `reason`: a stable code: `unsupported_format`, `provenance_present`, `hdr_gain_map`, `verification_failed`, `format_mismatch`, `corrupt_input`, `tool_error`, `io_error`, `output_exists`, `unsafe_destination`, `disk_full`, `source_changed`.
- Sensitive values are `null` with `"redacted": true`. `inspect --show-values` reveals them.
- Groups that can contain file-defined keys use a placeholder such as `PNG:(custom key)` in the `tag` field. `inspect --show-values` also reveals the key names.
- Free-text technical values, such as ICC descriptions, are hidden by default. Tool warnings describe the failed operation without including raw diagnostics.
- `inspect` reports `removed` and `kept` as the `standard` profile would treat them. A `reason` there tells why `clean` would block the file.
- If credentials block `clean`, `remaining` lists the targeted tags from the source and `output` is `null`. An identical protected pair in `verify` reports `unchanged` or `partial` depending on whether targeted tags remain. `verification` in that result reports byte equality and carries no claim about signature validity.
- Successful `clean` and `verify` results can include `comparison`. Its `removed` entries are targeted tag instances absent from the output, and `kept` entries are profile-preserved instances found with the same name and value. `remaining` lists output tags that the profile targets. The comparison uses the readers' tag names and values, so a rewritten key or value can appear as a disappearance even if equivalent information survives elsewhere. It uses the same redaction as the top-level fields.
- File paths appear in the report.

New fields may appear within schema version 1. Removing a field or changing its meaning requires version 2.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Everything completed |
| 1 | Unexpected internal error |
| 2 | Wrong usage |
| 3 | External tool missing or too old |
| 4 | At least one file failed or did not pass verification |
| 5 | No failure, but a file was blocked or is not supported |
| 6 | None of the above, but metadata the profile should remove remains |

In batches the order of precedence is 4, 5, 6, 0.
