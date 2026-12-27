# Build TGChatManager.exe and its compatibility copy TGDeleter.exe.
#   Run:  .\build.ps1
#
# Use -Preview for dist/ui-preview or -PythonExe to reuse a separate clean venv.
param(
    [string]$PythonExe,
    [switch]$Preview
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if ($PythonExe) { $PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path }

Push-Location -LiteralPath $root
try {
    if (-not (Test-Path -LiteralPath "tools/check_exe.py" -PathType Leaf)) {
        throw "Missing tools/check_exe.py"
    }
    if (-not $PythonExe) {
        $PythonExe = Join-Path $root ".venv\Scripts\python.exe"
        if (-not (Test-Path -LiteralPath $PythonExe)) {
            $PythonExe = Join-Path $root "venv\Scripts\python.exe"
        }
        if (-not (Test-Path -LiteralPath $PythonExe)) {
            python -m venv venv
            if ($LASTEXITCODE -ne 0) { throw "Cannot create venv" }
        }
    }

    & $PythonExe -m pip --disable-pip-version-check install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw "Failed to install build requirements" }
    & $PythonExe -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Inconsistent build dependencies" }

    $buildArgs = @("build_exe.py")
    $output = $root
    if ($Preview) {
        $buildArgs += "--preview"
        $output = Join-Path $root "dist/ui-preview"
    }
    & $PythonExe @buildArgs
    if ($LASTEXITCODE -ne 0) { throw "build_exe.py failed ($LASTEXITCODE)" }

    $version = (Get-Content -LiteralPath "VERSION" -Raw).Trim()
    $expectedHash = $null
    foreach ($name in "TGChatManager.exe", "TGDeleter.exe") {
        $path = Join-Path $output $name
        $info = (Get-Item -LiteralPath $path).VersionInfo
        if ($info.FileVersion -cne $version -or $info.ProductVersion -cne $version) {
            throw "Version mismatch for $name (expected $version)"
        }
        $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
        if ($expectedHash -and $hash -ne $expectedHash) {
            throw "Compatibility copy does not match TGChatManager.exe"
        }
        $expectedHash = $hash
        Write-Host "[build] $name $version SHA256 $hash"
    }
}
finally {
    Pop-Location
}
