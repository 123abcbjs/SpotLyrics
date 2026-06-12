$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$androidRoot = Join-Path $root "android"
$sdkRoot = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$signingRoot = Join-Path $env:USERPROFILE ".spotlyrics-android"
$buildJunction = Join-Path $signingRoot "workspace"
$output = Join-Path $root "dist\android"

if (-not (Test-Path (Join-Path $sdkRoot "platforms\android-36\android.jar"))) {
    & (Join-Path $root "scripts\setup-android-sdk.ps1")
}
& (Join-Path $root "scripts\setup-release-signing.ps1")

New-Item -ItemType Directory -Force -Path $signingRoot | Out-Null
$resolvedTarget = (Resolve-Path $androidRoot).Path
if (Test-Path $buildJunction) {
    $existing = Get-Item -LiteralPath $buildJunction -Force
    if ($existing.LinkType -ne "Junction" -or $existing.Target -notcontains $resolvedTarget) {
        throw "Unexpected path already exists at $buildJunction"
    }
}
else {
    New-Item -ItemType Junction -Path $buildJunction -Target $resolvedTarget | Out-Null
}

$env:ANDROID_SDK_ROOT = $sdkRoot
Push-Location $buildJunction
try {
    & ".\gradlew.bat" clean testDebugUnitTest lintDebug assembleRelease
    if ($LASTEXITCODE -ne 0) {
        throw "Android build failed."
    }
}
finally {
    Pop-Location
}

$releaseApk = Join-Path $androidRoot "app\build\outputs\apk\release\app-release.apk"
if (-not (Test-Path $releaseApk)) {
    throw "Release APK was not produced: $releaseApk"
}
New-Item -ItemType Directory -Force -Path $output | Out-Null
$destination = Join-Path $output "SpotLyrics-Android-1.0.0-release.apk"
Copy-Item -LiteralPath $releaseApk -Destination $destination -Force
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $destination).Hash.ToLowerInvariant()
$hashFile = "$destination.sha256"
"$hash  $(Split-Path -Leaf $destination)" | Set-Content -LiteralPath $hashFile -Encoding ASCII

Write-Host "Android release build complete: $destination"
Write-Host "SHA-256: $hash"
