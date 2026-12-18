Set-Location -LiteralPath $PSScriptRoot
& "$PSScriptRoot\run.bat" @args
exit $LASTEXITCODE
