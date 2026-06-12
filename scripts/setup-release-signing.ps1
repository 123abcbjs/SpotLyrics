$ErrorActionPreference = "Stop"

$signingRoot = Join-Path $env:USERPROFILE ".spotlyrics-android"
$keystore = Join-Path $signingRoot "spotlyrics-release.jks"
$properties = Join-Path $signingRoot "keystore.properties"

if ((Test-Path $keystore) -and (Test-Path $properties)) {
    Write-Host "Release signing already configured: $keystore"
    exit 0
}

function New-RandomPassword {
    $bytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }
    return ([Convert]::ToBase64String($bytes) -replace "[^A-Za-z0-9]", "").Substring(0, 32)
}

New-Item -ItemType Directory -Force -Path $signingRoot | Out-Null
$storePassword = New-RandomPassword
$keyPassword = $storePassword
$alias = "spotlyrics-release"

& keytool.exe -genkeypair -v `
    -keystore $keystore `
    -storepass $storePassword `
    -keypass $keyPassword `
    -alias $alias `
    -keyalg RSA `
    -keysize 4096 `
    -validity 10000 `
    -dname "CN=SpotLyrics Android, OU=Personal Release, O=SpotLyrics, L=Beijing, ST=Beijing, C=CN"

if ($LASTEXITCODE -ne 0) {
    throw "Failed to create Android release keystore."
}

$escapedKeystore = $keystore -replace "\\", "/"
@"
storeFile=$escapedKeystore
storePassword=$storePassword
keyAlias=$alias
keyPassword=$keyPassword
"@ | Set-Content -LiteralPath $properties -Encoding ASCII

Write-Host "Release signing created outside the repository: $keystore"
Write-Host "Back up spotlyrics-release.jks and keystore.properties securely. Losing them prevents upgrade-compatible releases."
