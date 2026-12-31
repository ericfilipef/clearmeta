# Use ClearMeta with coding agents

Install ClearMeta and run `clearmeta doctor` before asking a coding agent to use it. The agent needs local access to the input files and the intended output directory.

## Claude Code

Open the repository in Claude Code and point it to [the ClearMeta skill](../skills/clearmeta/SKILL.md). The repository includes plugin manifests under `.claude-plugin/`.

Example request: “Use the ClearMeta skill to inspect these photos, then show me a dry run with the standard profile.”

## Codex

Ask Codex to read [the ClearMeta skill](../skills/clearmeta/SKILL.md) before running the CLI. Give it the inputs, profile, and a separate output directory.

Example request: “Run ClearMeta on the JPEGs in `photos`. Use standard, write copies to `cleaned`, and report blocked or partial files.”

## Read the result

Use `--json` when automating a batch. Read each file's `status`, `reason`, `remaining`, and `verification` before summarizing the outcome. Keep values hidden in shared reports. A blocked input requires a separate user decision about how to handle the original. Tell the user when `removed` contains the `provenance` class: the copy no longer carries Content Credentials.

ClearMeta is not affiliated with or endorsed by Anthropic or OpenAI.
