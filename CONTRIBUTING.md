# Contributing to ClearMeta

Install Python 3.11 or later, uv, ExifTool, and a complete FFmpeg build. Run these commands in the repository.

```text
uv sync
uv run clearmeta doctor
uv run pytest -m "not integration"
```

Run the relevant test file while developing. Before submitting, run the full suite with ExifTool and FFmpeg available, then run Ruff and mypy.

```text
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

## Fixtures and classification

Generate fixtures with Pillow, FFmpeg's synthetic sources, or the helpers in `tests/fixtures.py`. Include a synthetic canary and test both the cleanup and whether the media stays unchanged. Use the [format matrix](docs/formats.md) to record results that integration tests establish.

When adding a tag rule, identify which format or metadata family defines the tag. Test how the rule treats similarly named free-form fields. Preserve rendering data, rights, provenance, and synthetic-content labels.

## Review

Add a regression test for a bug fix. Changes to options, exit codes, or JSON fields need matching tests, documentation, and a changelog entry. Use Conventional Commits in English. Include the external tool versions you used when reporting results.

Read the [code of conduct](CODE_OF_CONDUCT.md). Report security problems privately using the [security policy](SECURITY.md).
