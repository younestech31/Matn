param(
    [switch]$SkipInstaller,
    [string]$SignCertPath = $env:MATN_SIGN_CERT_PATH,
    [string]$SignCertPassword = $env:MATN_SIGN_CERT_PASSWORD,
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    [switch]$AllowUnsignedDevBuild
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EngineDir = Resolve-Path (Join-Path $ScriptDir "..\..")
$RepoDir = Resolve-Path (Join-Path $EngineDir "..")

function Find-SignTool {
    $cmd = Get-Command signtool -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $kitsRoot = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
    if (Test-Path $kitsRoot) {
        $found = Get-ChildItem -Path $kitsRoot -Filter "signtool.exe" -Recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\x64\\signtool\.exe$" } |
            Sort-Object FullName -Descending |
            Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return $null
}

function Invoke-AuthenticodeSign {
    param([Parameter(Mandatory = $true)][string]$TargetPath)
    if ([string]::IsNullOrWhiteSpace($SignCertPath)) {
        if (-not $AllowUnsignedDevBuild) {
            throw "Authenticode signing and verification are mandatory for Matn release builds. Provide -SignCertPath / MATN_SIGN_CERT_PATH (or pass -AllowUnsignedDevBuild for local dev/CI smoke tests only)."
        }
        Write-Warning "UNSIGNED DEV BUILD: Skipping Authenticode signing for $(Split-Path -Leaf $TargetPath) (-AllowUnsignedDevBuild)."
        return
    }
    if (-not (Test-Path $SignCertPath)) {
        throw "Signing certificate file not found: $SignCertPath"
    }
    $signtool = Find-SignTool
    if (-not $signtool) {
        throw "signtool.exe not found in PATH or Windows Kits 10."
    }
    Write-Host "==> Signing $(Split-Path -Leaf $TargetPath) with SHA-256 Authenticode"
    $argsList = @("sign", "/fd", "SHA256", "/f", $SignCertPath)
    if (-not [string]::IsNullOrEmpty($SignCertPassword)) {
        $argsList += @("/p", $SignCertPassword)
    }
    if (-not [string]::IsNullOrWhiteSpace($TimestampUrl)) {
        $argsList += @("/tr", $TimestampUrl, "/td", "SHA256")
    }
    $argsList += $TargetPath
    & $signtool @argsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "==> Verifying Authenticode signature on $(Split-Path -Leaf $TargetPath)"
    & $signtool verify /pa /all $TargetPath
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "==> Building React IIFE UI bundle (npm run build:ui) and packaging offline HTML"
Push-Location $RepoDir
try {
    npm run build:ui
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python (Join-Path $RepoDir "web\build_web.py") --with-react-shell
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
    Invoke-AuthenticodeSign -TargetPath $ExePath

    $Artifacts = [System.Collections.Generic.List[string]]::new()
    $Artifacts.Add($ExePath)

    if (-not $SkipInstaller) {
        $Iscc = Get-Command iscc -ErrorAction SilentlyContinue
        if (-not $Iscc -and (Test-Path "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe")) {
            $Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        } elseif ($Iscc) {
            $Iscc = $Iscc.Source
        }

        if ($Iscc) {
            Write-Host "==> Building Windows installer (Inno Setup 6)"
            & $Iscc "/DDistDir=$($EngineDir)\dist\Matn" (Join-Path $ScriptDir "matn.iss")
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            $SetupFilter = "Matn-Setup-*.exe"
            $SetupExes = Get-ChildItem -Path (Join-Path $EngineDir "build\windows") -Filter $SetupFilter -ErrorAction SilentlyContinue
            if (-not $SetupExes) {
                throw "Expected Inno Setup installer EXE ($SetupFilter) missing under build\windows."
            }
            foreach ($setupExe in $SetupExes) {
                Invoke-AuthenticodeSign -TargetPath $setupExe.FullName
                $Artifacts.Add($setupExe.FullName)
            }
        } elseif (-not $AllowUnsignedDevBuild) {
            throw "ISCC.exe (Inno Setup 6) not found. Install Inno Setup 6 to produce a release installer (or pass -SkipInstaller / -AllowUnsignedDevBuild)."
        } else {
            Write-Warning "ISCC.exe (Inno Setup 6) not found; portable dist\Matn\Matn.exe built, setup EXE skipped."
        }
    }

    $SumsPath = Join-Path $EngineDir "dist\SHA256SUMS.txt"
    $Lines = foreach ($file in $Artifacts) {
        $hash = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLowerInvariant()
        "$hash  $(Split-Path -Leaf $file)"
    }
    Set-Content -Path $SumsPath -Value $Lines -Encoding UTF8
    Write-Host "==> Wrote checksums to $SumsPath"
} finally {
    Pop-Location
}
