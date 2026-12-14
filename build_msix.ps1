param(
    [switch]$SelfSign,
    [switch]$RegenerateAssets,
    [string]$CertThumbprint = "",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$identityPath = Join-Path $PSScriptRoot "msix\msix_identity.json"
$manifestTemplatePath = Join-Path $PSScriptRoot "msix\AppxManifest.template.xml"
$assetsDir = Join-Path $PSScriptRoot "msix\Assets"

if (-not (Test-Path $identityPath)) {
    throw "Missing $identityPath"
}

$identity = Get-Content $identityPath -Raw | ConvertFrom-Json

# 1. Generate Store PNG assets if missing or requested
if ($RegenerateAssets -or -not (Test-Path (Join-Path $assetsDir "Square150x150Logo.png"))) {
    Write-Host "Generating Microsoft Store / MSIX PNG assets..." -ForegroundColor Cyan
    python "msix\generate_store_assets.py"
    if ($LASTEXITCODE -ne 0) { throw "Asset generation failed." }
}

# 2. Build PyInstaller --onedir bundle
Write-Host "Building PyInstaller --onedir bundle for MSIX..." -ForegroundColor Cyan
python -m PyInstaller --clean --noconfirm --distpath "dist\msix_bundle" --workpath "build\msix_work" reading_mask_msix.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller --onedir build failed." }

# 3. Stage MSIX package layout
$stagingDir = Join-Path $PSScriptRoot "build\msix_staging"
if (Test-Path $stagingDir) {
    Remove-Item $stagingDir -Recurse -Force
}
New-Item -ItemType Directory -Path $stagingDir | Out-Null

Copy-Item "dist\msix_bundle\ReadingMask" -Destination (Join-Path $stagingDir "ReadingMask") -Recurse
Copy-Item $assetsDir -Destination (Join-Path $stagingDir "Assets") -Recurse
# Remove listing-only 300x300 asset from MSIX payload
$listingIcon = Join-Path $stagingDir "Assets\StoreListingIcon_300x300.png"
if (Test-Path $listingIcon) {
    Remove-Item $listingIcon -Force
}

$manifestXml = Get-Content $manifestTemplatePath -Raw
$replacements = @{
    '${package_name}'           = [System.Security.SecurityElement]::Escape($identity.package_name)
    '${publisher}'              = [System.Security.SecurityElement]::Escape($identity.publisher)
    '${publisher_display_name}' = [System.Security.SecurityElement]::Escape($identity.publisher_display_name)
    '${display_name}'           = [System.Security.SecurityElement]::Escape($identity.display_name)
    '${description}'            = [System.Security.SecurityElement]::Escape($identity.description)
    '${version}'                = [System.Security.SecurityElement]::Escape($identity.version)
    '${architecture}'           = [System.Security.SecurityElement]::Escape($identity.architecture)
    '${min_version}'            = [System.Security.SecurityElement]::Escape($identity.min_version)
    '${max_version_tested}'     = [System.Security.SecurityElement]::Escape($identity.max_version_tested)
}
foreach ($key in $replacements.Keys) {
    $manifestXml = $manifestXml.Replace($key, $replacements[$key])
}
[System.IO.File]::WriteAllText((Join-Path $stagingDir "AppxManifest.xml"), $manifestXml, [System.Text.UTF8Encoding]::new($false))

Write-Host "MSIX staging ready at: $stagingDir" -ForegroundColor Green

# 4. Locate Windows SDK tools (makeappx.exe, signtool.exe) or MSIXHeroCLI.exe
function Find-SdkTool([string]$toolName) {
    $cmd = Get-Command $toolName -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $kitsRoot = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
    if (Test-Path $kitsRoot) {
        $found = Get-ChildItem -Path $kitsRoot -Recurse -Filter $toolName -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\x64\\" } |
            Sort-Object FullName -Descending |
            Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return $null
}

$makeappx = Find-SdkTool "makeappx.exe"
$msixHeroCli = (Get-Command "MSIXHeroCLI.exe" -ErrorAction SilentlyContinue).Source

if (-not $makeappx -and -not $msixHeroCli) {
    Write-Warning "Neither 'makeappx.exe' (Windows SDK) nor 'MSIXHeroCLI.exe' was found. Install MSIX Hero or Windows SDK and re-run .\build_msix.ps1."
    exit 0
}

$msixName = "ReadingMask_$($identity.version)_$($identity.architecture).msix"
$msixPath = Join-Path $PSScriptRoot "dist\$msixName"
if (Test-Path $msixPath) { Remove-Item $msixPath -Force }

if ($makeappx) {
    Write-Host "Packing MSIX with $makeappx..." -ForegroundColor Cyan
    & $makeappx pack /d $stagingDir /p $msixPath /o
    if ($LASTEXITCODE -ne 0) { throw "makeappx pack failed." }
} else {
    Write-Host "Packing MSIX with $msixHeroCli..." -ForegroundColor Cyan
    & $msixHeroCli pack -d $stagingDir -p $msixPath
    if ($LASTEXITCODE -ne 0) { throw "MSIXHeroCLI pack failed." }
}

if ($SelfSign -or $CertThumbprint) {
    $signtool = Find-SdkTool "signtool.exe"
    if (-not $signtool -and -not $msixHeroCli) {
        throw "Neither signtool.exe nor MSIXHeroCLI.exe was found; cannot sign MSIX."
    }

    if (-not $CertThumbprint) {
        $existing = Get-ChildItem Cert:\CurrentUser\My |
            Where-Object { $_.Subject -eq $identity.publisher -and $_.HasPrivateKey } |
            Select-Object -First 1
        if (-not $existing) {
            Write-Host "Creating local self-signed code-signing cert for $($identity.publisher)..." -ForegroundColor Yellow
            $existing = New-SelfSignedCertificate -Type Custom `
                -Subject $identity.publisher `
                -KeyUsage DigitalSignature `
                -FriendlyName "ReadingMask Local Dev Cert" `
                -CertStoreLocation "Cert:\CurrentUser\My" `
                -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
        }
        $CertThumbprint = $existing.Thumbprint
    }

    if ($signtool) {
        Write-Host "Signing MSIX with $signtool (cert $CertThumbprint)..." -ForegroundColor Cyan
        & $signtool sign /fd SHA256 /sha1 $CertThumbprint $msixPath
        if ($LASTEXITCODE -ne 0) { throw "signtool failed." }
    } else {
        Write-Host "Signing MSIX with $msixHeroCli (cert $CertThumbprint)..." -ForegroundColor Cyan
        & $msixHeroCli sign --sha1 $CertThumbprint --noPublisherUpdate -t $TimestampUrl $msixPath
        if ($LASTEXITCODE -ne 0) { throw "MSIXHeroCLI sign failed." }
    }
}

if ($identity.publisher -eq "CN=00000000-0000-0000-0000-000000000000") {
    Write-Warning "Update msix\msix_identity.json with your real Partner Center Package Name and Publisher ID before submitting to the Microsoft Store."
}

Write-Host "MSIX package created: $msixPath" -ForegroundColor Green
