# 在 PowerShell 執行：.\start-mobile.ps1
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$origin = Read-Host '輸入 Tailscale Serve 給此電腦的 HTTPS 網址，例如 https://裝置名稱.tailnet名稱.ts.net'
if ($origin -notmatch '^https://[A-Za-z0-9.-]+(?::[0-9]+)?/?$') { throw '請輸入完整 HTTPS 網址，不包含路徑。' }
$passSecure = Read-Host '設定管理密碼（至少 12 字元；輸入不顯示）' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($passSecure)
try { $passText = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
if ($passText.Length -lt 12) { throw '密碼至少需要 12 字元。' }
$env:SOCIAL_PASSWORD_HASH = $passText | python -c "import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.readline().rstrip('\r\n')))"
$passText = $null
$env:SOCIAL_PUBLIC_ORIGIN = $origin.TrimEnd('/')
$env:SOCIAL_HOST = '127.0.0.1'
$env:SOCIAL_PORT = '8768'
$env:SOCIAL_DB_PATH = Join-Path $PSScriptRoot 'data/v2/platform.db'
Write-Host '服務即將在本機啟動。請在另一個視窗設定 Tailscale Serve，並用手機的 Tailscale 連線。按 Ctrl+C 停止。'
python app.py
