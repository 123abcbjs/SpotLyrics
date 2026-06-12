$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$sdkRoot = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$adb = Join-Path $sdkRoot "platform-tools\adb.exe"
$apk = Join-Path $root "dist\android\SpotLyrics-Android-1.0.0-release.apk"

if (-not (Test-Path $adb)) {
    throw "Android Platform Tools not found. Run .\build-android.ps1 first."
}
if (-not (Test-Path $apk)) {
    & (Join-Path $root "build-android.ps1")
}

$devices = & $adb devices
$online = @($devices | Select-String -Pattern "^[^\s]+\s+device$")
if ($online.Count -eq 0) {
    throw "No authorized Android device is connected. Enable USB debugging, connect the tablet, and approve the computer."
}
if ($online.Count -gt 1) {
    throw "Multiple Android devices are connected. Disconnect all but the target tablet."
}

& $adb install -r $apk
if ($LASTEXITCODE -ne 0) {
    throw "APK installation failed."
}
& $adb shell am start -n "com.spotlyrics.android/.MainActivity"
if ($LASTEXITCODE -ne 0) {
    throw "SpotLyrics launch failed."
}

Write-Host "SpotLyrics installed and launched on the connected Android device."
