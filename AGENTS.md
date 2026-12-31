# AGENTS.md

Shared instructions for coding agents and contributors working on ClearMeta.

## Project

ClearMeta is a local, offline command-line tool that removes personal metadata from images, video, and audio without re-encoding them, then verifies the result. It is written in Python 3.11+ with no runtime Python dependencies. ExifTool and FFmpeg run as external processes.

Maintainer notes may exist in `interno/` (Portuguese, git-ignored, main checkout only). If that folder is present, read `interno/HANDOFF.md` and `interno/PROGRESSO.md` before starting, and update `PROGRESSO.md` when you finish a task. Never copy its contents into public files.

## Layout

| Path | Role |
|---|---|
| `src/clearmeta/cli.py` | Arguments, human output, exit codes |
| `src/clearmeta/core.py` | `inspect`, `clean` and `verify` pipeline |
| `src/clearmeta/tools.py` | The only module allowed to use `subprocess` |
| `src/clearmeta/classify.py`, `profiles.py` | Privacy classes and profiles |
| `src/clearmeta/provenance.py` | C2PA and HDR gain map detection |
| `src/clearmeta/verify.py` | Media and residual-metadata checks |
| `src/clearmeta/report.py` | JSON output and redaction |
| `src/clearmeta/backends/` | ExifTool, FFmpeg and AVI writers |
| `skills/clearmeta/` | Skill for people who use ClearMeta through an agent |
| `tests/`, `docs/` | Tests and public documentation |

Nothing imports `cli`. `core` never prints.

## Commands

```bash
uv sync                          # set up
uv run pytest -m "not integration"   # fast tests
uv run pytest                    # all tests; needs ExifTool and FFmpeg
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run clearmeta doctor            # check external tools
```

## Hard rules

1. Never modify a source file. Write to a temporary file, verify it, then rename it.
2. Never deliver output that failed a media check. A check that could not run counts as failed.
3. Never re-encode media.
4. Never remove, alter or work around watermarks or synthetic-content labels stored outside Content Credentials (C2PA). Every profile removes C2PA; never deliver a rewritten file that still carries a manifest.
5. Never print or log sensitive values unless the user passed `--show-values`.
6. No network access, telemetry or shell execution. Pass arguments as lists and use absolute paths.
7. No new runtime dependency without maintainer approval.
8. Do not install software, push, publish or create releases without maintainer approval.
9. Test files must be synthetic or clearly licensed. No personal files, names, emails or local paths in the repository.

## Code

- Typed code, small functions, standard library first. Comments explain why, not what.
- Error messages say what happened and what to do next.
- CLI options, exit codes and JSON fields are a public contract. Changing them requires tests, docs and a changelog entry.
- Code, commits and public docs are in English. Use Conventional Commits.

## Definition of done

- Real tests pass, including a failing case for new behavior. A bug fix includes a regression test.
- Lint, formatting and type checks pass.
- Format support is claimed only when integration tests prove it.
- Docs, `README.pt-BR.md` and `CHANGELOG.md` match the change.
- Report skipped tests and known gaps. Never weaken a test or coverage target to make it pass.

## Working in parallel

One agent per set of files. Use a separate branch and worktree for parallel work. Check `git status` first and leave changes you did not make alone.
