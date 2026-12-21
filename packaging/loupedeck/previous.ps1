# Extract the known previous editor for the isolated upgrade fixture.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$previous = (Get-Content -Raw -LiteralPath "$PSScriptRoot/release.json" | ConvertFrom-Json).previous
if ($previous.tag -cnotmatch '^loupedeck-(\d+\.\d+\.\d+(?:-r\d+)?)$') { throw 'Check previous tag' }
$name = "greycard-Loupedeck-Plus-$($Matches[1])-x64-Setup.exe"
$setup = Join-Path $env:RUNNER_TEMP $name
Invoke-WebRequest -Uri "https://github.com/johnnyboyc/greycard-loupedeck/releases/download/$($previous.tag)/$name" -OutFile $setup
if ((Get-FileHash -LiteralPath $setup).Hash -ne $previous.setup_sha256) { throw 'Previous installer changed' }
$bundle = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($setup))
$stream = $bundle.GetManifestResourceStream('gui')
$gzip = [IO.Compression.GZipStream]::new($stream, [IO.Compression.CompressionMode]::Decompress)
try {
    $out = [IO.File]::Open($Destination, [IO.FileMode]::CreateNew)
    try { $gzip.CopyTo($out) } finally { $out.Dispose() }
} finally { $gzip.Dispose() }
if ((Get-FileHash -LiteralPath $Destination).Hash -ne $previous.editor_sha256) { throw 'Previous editor changed' }
