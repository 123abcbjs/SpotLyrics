$ErrorActionPreference = "Stop"

$sdkRoot = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$toolsZip = Join-Path $env:TEMP "commandlinetools-win-14742923_latest.zip"
$extractRoot = Join-Path $env:TEMP "spotlyrics-android-commandline-tools"
$sdkManager = Join-Path $sdkRoot "cmdline-tools\latest\bin\sdkmanager.bat"

if (-not (Test-Path $sdkManager)) {
    New-Item -ItemType Directory -Force -Path $sdkRoot | Out-Null
    curl.exe -L --fail --progress-bar -o $toolsZip `
        "https://dl.google.com/android/repository/commandlinetools-win-14742923_latest.zip"
    if (Test-Path $extractRoot) {
        Remove-Item -LiteralPath $extractRoot -Recurse -Force
    }
    Expand-Archive -LiteralPath $toolsZip -DestinationPath $extractRoot
    New-Item -ItemType Directory -Force -Path (Join-Path $sdkRoot "cmdline-tools") | Out-Null
    Move-Item -LiteralPath (Join-Path $extractRoot "cmdline-tools") `
        -Destination (Join-Path $sdkRoot "cmdline-tools\latest")
}

$env:ANDROID_SDK_ROOT = $sdkRoot
1..30 | ForEach-Object { "y" } | & $sdkManager --licenses | Out-Null
& $sdkManager "platform-tools" "platforms;android-36" "build-tools;36.0.0" `
    "emulator" "system-images;android-36;google_apis;x86_64"

Write-Host "Android SDK ready: $sdkRoot"
