# Preview, then clean every supported file in a folder.
param(
    [Parameter(Mandatory)] [string] $InputDir,
    [string] $OutputDir = "clearmeta-output"
)

clearmeta clean $InputDir -r -o $OutputDir --dry-run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
clearmeta clean $InputDir -r -o $OutputDir --report "$OutputDir.report.json"
exit $LASTEXITCODE
