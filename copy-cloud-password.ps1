$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$credentialPath = Join-Path $PSScriptRoot 'data/topic-radar-cloud-admin.dpapi'
$protected = [IO.File]::ReadAllBytes($credentialPath)
$plain = [Security.Cryptography.ProtectedData]::Unprotect(
    $protected, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
try {
    Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString($plain))
    Write-Host '議題雷達管理密碼已複製。登入後請清除剪貼簿。'
} finally {
    [Array]::Clear($plain, 0, $plain.Length)
}
