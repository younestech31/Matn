param(
    [switch]$SkipInstaller,
    [ValidateSet("production", "qa")]
    [string]$BuildChannel = "production",
    [string]$QaPublicKeyB64 = $env:MATN_QA_PUBLIC_KEY_B64,
    [string]$SignCertPath = $env:MATN_SIGN_CERT_PATH,
    [string]$SignCertPassword = $env:MATN_SIGN_CERT_PASSWORD,
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    [switch]$AllowUnsignedDevBuild
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EngineDir = Resolve-Path (Join-Path $ScriptDir "..\..")
$RepoDir = Resolve-Path (Join-Path $EngineDir "..")

if ($BuildChannel -eq "qa") {
    if ([string]::IsNullOrWhiteSpace($QaPublicKeyB64)) {
        throw "QA build requires -QaPublicKeyB64 or MATN_QA_PUBLIC_KEY_B64 (generate offline with contract-engine/tools/matn_license_issuer.py keygen)."
    }
    if (-not [string]::IsNullOrWhiteSpace($env:GITHUB_REF) -and $env:GITHUB_REF -like "refs/tags/*") {
        throw "Release tag builds ($($env:GITHUB_REF)) must use -BuildChannel production."
    }
} elseif (-not [string]::IsNullOrWhiteSpace($QaPublicKeyB64)) {
    Write-Warning "Ignoring MATN_QA_PUBLIC_KEY_B64 for production build channel."
    $QaPublicKeyB64 = ""
}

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

Write-Host "==> Building self-contained Web UI (web/dist/index.html)"
Push-Location $RepoDir
try {
    python (Join-Path $RepoDir "web\build_web.py")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "==> Freezing Matn desktop binary via PyInstaller (matn_desktop.spec, channel=$BuildChannel)"
Push-Location $EngineDir
$prevChannel = $env:MATN_BUILD_CHANNEL
$prevQaPub = $env:MATN_QA_PUBLIC_KEY_B64
try {
    $env:MATN_BUILD_CHANNEL = $BuildChannel
    if ($BuildChannel -eq "qa") {
        $env:MATN_QA_PUBLIC_KEY_B64 = $QaPublicKeyB64.Trim()
    } else {
        Remove-Item Env:MATN_QA_PUBLIC_KEY_B64 -ErrorAction SilentlyContinue
    }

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
            Write-Host "==> Building Windows installer (Inno Setup 6 — channel=$BuildChannel)"
            & $Iscc "/DDistDir=$($EngineDir)\dist\Matn" "/DBuildChannel=$BuildChannel" (Join-Path $ScriptDir "matn.iss")
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            $SetupFilter = if ($BuildChannel -eq "qa") { "Matn-QA-Setup-*.exe" } else { "Matn-Setup-*.exe" }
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
    if ($null -eq $prevChannel) { Remove-Item Env:MATN_BUILD_CHANNEL -ErrorAction SilentlyContinue } else { $env:MATN_BUILD_CHANNEL = $prevChannel }
    if ($null -eq $prevQaPub) { Remove-Item Env:MATN_QA_PUBLIC_KEY_B64 -ErrorAction SilentlyContinue } else { $env:MATN_QA_PUBLIC_KEY_B64 = $prevQaPub }
    Pop-Location
}
