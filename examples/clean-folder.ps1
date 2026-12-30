# Preview, then clean every supported file in a folder.
param(
    [Parameter(Mandatory)] [string] $InputDir,
    [string] $OutputDir = "metalir-output"
)

metalir clean $InputDir -r -o $OutputDir --dry-run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
metalir clean $InputDir -r -o $OutputDir --report "$OutputDir.report.json"
exit $LASTEXITCODE
