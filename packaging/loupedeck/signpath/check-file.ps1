# The same metadata check runs before submitting and after downloading.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('editor','setup')][string]$Kind,
    [Parameter(Mandatory)][string]$File,
    [ValidateSet('unsigned','test-signing','release-signing')][string]$Policy = 'unsigned',
    [string]$Original
)
$ErrorActionPreference = 'Stop'
$pin = Get-Content -LiteralPath "$PSScriptRoot/../release.json" -Raw | ConvertFrom-Json
$version = $pin.version
if ($version -cnotmatch '^\d+\.\d+\.\d+$') { throw 'Invalid release version' }
$name = if ($Kind -eq 'editor') { 'greycard-ui.exe' } else { "greycard-Loupedeck-Plus-$version-x64-Setup.exe" }
$item = Get-Item -LiteralPath $File
if ($item.PSIsContainer -or $item.Name -cne $name) { throw "Expected $name" }
$metadata = $item.VersionInfo
if ($metadata.ProductName -cne 'greycard with Loupedeck+' -or
    $metadata.ProductVersion -cne $version -or $metadata.FileVersion -cne $version) {
    throw "Wrong fork product or version on $name"
}
$signature = Get-AuthenticodeSignature -LiteralPath $item.FullName
if ($Policy -eq 'unsigned') {
    if ($signature.Status -ne 'NotSigned' -or $Original) { throw "Expected an unsigned input for $name" }
} else {
    if (-not $Original) { throw 'Original build required for comparison' }
    & "$PSScriptRoot/../../../scripts/windows-signature.ps1" -Policy $Policy -Signed $item.FullName -Unsigned $Original
    if ($signature.SignatureType -ne 'Authenticode') { throw 'An embedded Authenticode signature is required' }
    if ($Policy -eq 'release-signing') {
        $signer = $signature.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
        if ($signer -ne 'SIGNPATH FOUNDATION') { throw "Unexpected publisher for $name" }
    } elseif ($signature.Status -notin @('NotTrusted','UnknownError','Valid')) {
        throw "Unexpected test signature status for $name"
    }
}
Write-Host "Checked $name ($version, $Policy)"
