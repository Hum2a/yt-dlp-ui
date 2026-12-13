# Start the yt-dlp studio server and expose it at https://downloader.humza.website
#
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\start-public.ps1
#         (or run it from the "yt-dlp studio" scheduled task, which starts it at logon)
#
# Logs go to %LOCALAPPDATA%\ytdlp-studio\logs.

$ErrorActionPreference = 'Stop'

$repo = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $env:LOCALAPPDATA 'ytdlp-studio\logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$python = Join-Path $repo 'web\server\.venv\Scripts\python.exe'
$cloudflared = Join-Path $env:USERPROFILE 'Tools\cloudflared\cloudflared.exe'
$tunnelName = 'ytdlp-studio'
$port = 8010

function Test-Port {
    param([int] $Port)
    return [bool] (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

if (-not (Test-Path $python)) {
    throw "Python venv missing at $python. Run 'npm run web:venv' first."
}

if (-not (Test-Port $port)) {
    Write-Host "Starting API on http://127.0.0.1:$port ..."
    Start-Process -FilePath $python `
        -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port" `
        -WorkingDirectory (Join-Path $repo 'web\server') `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir 'server.log') `
        -RedirectStandardError (Join-Path $logDir 'server.err.log')
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-Port $port) { break }
    }
    if (-not (Test-Port $port)) { throw "API did not come up on port $port. See $logDir\server.err.log" }
    Write-Host 'API is up.'
} else {
    Write-Host "API already listening on port $port."
}

if (-not (Test-Path $cloudflared)) {
    throw "cloudflared missing at $cloudflared."
}

if (Get-Process cloudflared -ErrorAction SilentlyContinue) {
    Write-Host 'cloudflared already running; leaving it alone.'
} else {
    Write-Host "Opening tunnel '$tunnelName' for downloader.humza.website ..."
    Start-Process -FilePath $cloudflared `
        -ArgumentList 'tunnel', 'run', $tunnelName `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir 'tunnel.log') `
        -RedirectStandardError (Join-Path $logDir 'tunnel.err.log')
}

Write-Host ''
Write-Host 'yt-dlp studio is live at https://downloader.humza.website'
Write-Host "Logs: $logDir"
