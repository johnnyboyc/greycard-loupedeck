# Prepare the files only after the two signing requests (if any) completed.
# Never carry the wrapper checksum from before signing into the release.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('unsigned','test-signing','release-signing')][string]$Policy,
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$BuiltEditor
)
$ErrorActionPreference = 'Stop'
$version = (Get-Content -LiteralPath "$PSScriptRoot/../release.json" -Raw | ConvertFrom-Json).version
$setupName = "greycard-Loupedeck-Plus-$version-x64-Setup.exe"
$profileName = 'greycard-Loupedeck-Plus.lp5'
$original = Join-Path $Root "dist/$setupName"
$profile = Join-Path $Root "dist/$profileName"
$setup = $original
$editor = $BuiltEditor
$check = Join-Path $PSScriptRoot 'check-file.ps1'
& $check -Kind editor -File $BuiltEditor
& $check -Kind setup -File $original
if ($Policy -ne 'unsigned') {
    $editor = Join-Path $Root 'signed-editor/greycard-ui.exe'
    $setup = Join-Path $Root "signed-setup/$setupName"
    & $check -Kind editor -File $editor -Policy $Policy -Original $BuiltEditor
    & $check -Kind setup -File $setup -Policy $Policy -Original $original
}
$test = Start-Process -FilePath (Resolve-Path -LiteralPath $setup).Path -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
if ($test.ExitCode -ne 0) { throw "Setup self-test failed with code $($test.ExitCode)" }
$editorHash = (Get-FileHash -LiteralPath $editor -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host "Embedded editor SHA-256 for the next release.json pin: $editorHash"
if ($Policy -eq 'test-signing') {
    Write-Host 'Test certificate only. No distribution folder will be created.'
    return
}
$out = Join-Path $Root "verified-$Policy"
if (Test-Path -LiteralPath $out) { throw "Use a fresh output directory for $Policy" }
New-Item -ItemType Directory -Path $out | Out-Null
$lines = foreach ($source in @($setup, $profile)) {
    $name = Split-Path $source -Leaf
    $dest = Join-Path $out $name
    Copy-Item -LiteralPath $source -Destination $dest
    $hash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
    if ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -ne $hash) { throw "Copy failed for $name" }
    "$hash  $name"
}
[IO.File]::WriteAllText((Join-Path (Resolve-Path -LiteralPath $out).Path 'SHA256SUMS'), (($lines -join [char]10) + [char]10), [Text.Encoding]::ASCII)
