# Stop the yt-dlp studio server and the Cloudflare tunnel.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\stop-public.ps1

$port = 8010

$listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
foreach ($pid in ($listeners.OwningProcess | Sort-Object -Unique)) {
    Write-Host "Stopping API process $pid ..."
    taskkill /PID $pid /F /T | Out-Null
}

Get-Process cloudflared -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "Stopping cloudflared process $($_.Id) ..."
    taskkill /PID $_.Id /F /T | Out-Null
}

Write-Host 'Stopped. downloader.humza.website will show a Cloudflare 1033 error until you start again.'
