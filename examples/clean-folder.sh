#!/usr/bin/env sh
# Preview, then clean every supported file in a folder.
set -eu
input="$1"
output="${2:-metalir-output}"

metalir clean "$input" -r -o "$output" --dry-run
metalir clean "$input" -r -o "$output" --report "$output.report.json"
