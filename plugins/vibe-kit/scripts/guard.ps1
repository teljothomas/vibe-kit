#!/usr/bin/env pwsh
$py = if (Get-Command python3 -EA SilentlyContinue) { "python3" } else { "python" }
& $py (Join-Path $PSScriptRoot "guard.py")
exit $LASTEXITCODE
