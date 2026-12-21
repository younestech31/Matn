param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EngineDir = Resolve-Path (Join-Path $ScriptDir "..\..")
$RepoDir = Resolve-Path (Join-Path $EngineDir "..")

Write-Host "==> Building self-contained Web UI (web/dist/index.html)"
Push-Location $RepoDir
try {
    python (Join-Path $RepoDir "web\build_web.py")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "==> Freezing Matn desktop binary via PyInstaller (matn_desktop.spec)"
Push-Location $EngineDir
try {
    python -m PyInstaller --clean -y (Join-Path $EngineDir "installer\matn_desktop.spec")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $ExePath = Join-Path $EngineDir "dist\Matn\Matn.exe"
    if (-not (Test-Path $ExePath)) {
        throw "Expected PyInstaller binary missing: $ExePath"
    }

    if (-not $SkipInstaller) {
        $Iscc = Get-Command iscc -ErrorAction SilentlyContinue
        if (-not $Iscc -and (Test-Path "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe")) {
            $Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        } elseif ($Iscc) {
            $Iscc = $Iscc.Source
        }

        if ($Iscc) {
            Write-Host "==> Building Windows installer (Inno Setup)"
            & $Iscc "/DDistDir=$($EngineDir)\dist\Matn" (Join-Path $ScriptDir "matn.iss")
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        } else {
            Write-Warning "ISCC.exe (Inno Setup 6) not found; portable dist\Matn\Matn.exe built, setup EXE skipped."
        }
    }
} finally {
    Pop-Location
}
