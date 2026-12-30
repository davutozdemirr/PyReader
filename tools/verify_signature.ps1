param([Parameter(Mandatory)][string]$File)
$ErrorActionPreference = 'Stop'
$auth = Get-AuthenticodeSignature -LiteralPath $File
if ($auth.Status -ne 'Valid' -or $auth.SignatureType -ne 'Authenticode' -or !$auth.TimeStamperCertificate) {
    throw 'Expected a valid embedded, timestamped Authenticode signature.'
}
if (!$env:EXPECTED_SIGNER -or $auth.SignerCertificate.Subject -cne $env:EXPECTED_SIGNER) {
    throw 'Unexpected signing identity.'
}
$info = (Get-Item -LiteralPath $File).VersionInfo
if ($info.ProductName -cne 'PyReader' -or !$env:VERSION -or $info.ProductVersion -ne $env:VERSION) {
    throw 'Unexpected product or version.'
}
