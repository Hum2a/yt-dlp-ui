<#
.SYNOPSIS
    Automatically sort old yt-dlp Studio downloads into Music/Videos and clear stale cache/metadata.

.DESCRIPTION
    Safe to run on a schedule (e.g. the "yt-dlp studio cleanup" daily Windows Scheduled Task):
    - Moves completed audio files older than -MinAgeMinutes into -MusicDir
    - Moves completed video files older than -MinAgeMinutes into -VideosDir
    - Deletes stale partial/temp files (.part, .ytdl, .temp) older than -TempMaxAgeHours
    - Deletes stale sidecar metadata (.info.json, .description, .vtt, .srt, thumbnails) older than -MetadataMaxAgeDays
    - Deletes per-job .log files older than -LogMaxAgeDays (keeps mcp-audit.jsonl intact)
    - Logs summary to %LOCALAPPDATA%\ytdlp-studio\logs\cleanup.log
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string] $DownloadDir = '',
    [string] $MusicDir = (Join-Path ([Environment]::GetFolderPath('MyMusic')) 'yt-dlp Imports'),
    [string] $VideosDir = (Join-Path ([Environment]::GetFolderPath('MyVideos')) 'yt-dlp Imports'),
    [int] $MinAgeMinutes = 60,
    [int] $TempMaxAgeHours = 24,
    [int] $MetadataMaxAgeDays = 7,
    [int] $LogMaxAgeDays = 7
)

$ErrorActionPreference = 'Stop'

$repo = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $repo 'web\server\.env'

if (-not $DownloadDir) {
    if (Test-Path -LiteralPath $envFile) {
        $match = Select-String -LiteralPath $envFile -Pattern '^\s*YTDLP_DOWNLOAD_DIR\s*=\s*(.+)$' | Select-Object -First 1
        if ($match) {
            $DownloadDir = $match.Matches[0].Groups[1].Value.Trim().Trim('"').Trim("'")
        }
    }
    if (-not $DownloadDir) {
        $DownloadDir = Join-Path $repo 'web\server\data\downloads'
    }
}

$logDir = Join-Path $env:LOCALAPPDATA 'ytdlp-studio\logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$cleanupLog = Join-Path $logDir 'cleanup.log'

function Write-CleanupLog {
    param([string] $Message)
    $stamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    $line = "[$stamp] $Message"
    Write-Output $line
    Add-Content -LiteralPath $cleanupLog -Value $line -Encoding UTF8
}

if (-not (Test-Path -LiteralPath $DownloadDir)) {
    Write-CleanupLog "DownloadDir not found: $DownloadDir (nothing to do)"
    exit 0
}

# Check for active jobs so we never touch files mid-download.
$hasActiveJobs = $false
$jobsFile = Join-Path $DownloadDir '.logs\jobs.json'
if (Test-Path -LiteralPath $jobsFile) {
    try {
        $jobs = Get-Content -LiteralPath $jobsFile -Raw | ConvertFrom-Json
        $active = @($jobs | Where-Object { $_.status -in @('queued', 'running') })
        if ($active.Count -gt 0) {
            $hasActiveJobs = $true
            Write-CleanupLog "Active jobs detected ($($active.Count)); skipping temp/partial cleanup."
        }
    } catch {
        Write-CleanupLog "Warning: could not parse jobs.json: $($_.Exception.Message)"
    }
}

$audioExts = @('.mp3', '.m4a', '.opus', '.ogg', '.flac', '.wav', '.aac')
$videoExts = @('.mp4', '.mkv', '.mov', '.avi', '.flv')
$tempExts = @('.part', '.ytdl', '.temp', '.aria2')
$metaExts = @('.json', '.description', '.vtt', '.srt', '.lrc', '.jpg', '.jpeg', '.png', '.webp')

$now = Get-Date
$moveCutoff = $now.AddMinutes(-$MinAgeMinutes)
$tempCutoff = $now.AddHours(-$TempMaxAgeHours)
$metaCutoff = $now.AddDays(-$MetadataMaxAgeDays)
$logCutoff = $now.AddDays(-$LogMaxAgeDays)

$ffmpegExe = $null
$pythonExe = Join-Path $repo 'web\server\.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $pythonExe) {
    try {
        $probe = & $pythonExe -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())" 2>$null
        if ($probe -and (Test-Path -LiteralPath $probe.Trim())) {
            $ffmpegExe = $probe.Trim()
        }
    } catch {
        $ffmpegExe = $null
    }
}

function Test-HasVideoStream {
    param([string] $Path)
    if (-not $ffmpegExe) { return $false }
    try {
        $stderr = & $ffmpegExe -hide_banner -i $Path 2>&1 | Out-String
        return ($stderr -match 'Stream #\d+:\d+.*Video:')
    } catch {
        return $false
    }
}

function Move-Unique {
    param([System.IO.FileInfo] $File, [string] $TargetDir)
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    $dest = Join-Path $TargetDir $File.Name
    if (Test-Path -LiteralPath $dest) {
        $i = 2
        while (Test-Path -LiteralPath (Join-Path $TargetDir "$($File.BaseName) ($i)$($File.Extension)")) {
            $i++
        }
        $dest = Join-Path $TargetDir "$($File.BaseName) ($i)$($File.Extension)"
    }
    if ($PSCmdlet.ShouldProcess($File.FullName, "Move to $dest")) {
        Move-Item -LiteralPath $File.FullName -Destination $dest
    }
}

$movedMusic = 0
$movedVideos = 0
$deletedTemp = 0
$deletedMeta = 0
$deletedLogs = 0

Get-ChildItem -LiteralPath $DownloadDir -File | Where-Object { $_.Name -notlike '.*' } | ForEach-Object {
    $file = $_
    $ext = $file.Extension.ToLowerInvariant()

    if ($tempExts -contains $ext) {
        if (-not $hasActiveJobs -and $file.LastWriteTime -lt $tempCutoff) {
            if ($PSCmdlet.ShouldProcess($file.FullName, 'Delete stale temp file')) {
                Remove-Item -LiteralPath $file.FullName -Force
                $deletedTemp++
            }
        }
        return
    }

    if ($metaExts -contains $ext) {
        if ($file.LastWriteTime -lt $metaCutoff) {
            if ($PSCmdlet.ShouldProcess($file.FullName, 'Delete stale metadata file')) {
                Remove-Item -LiteralPath $file.FullName -Force
                $deletedMeta++
            }
        }
        return
    }

    if ($file.LastWriteTime -ge $moveCutoff) {
        return
    }

    if ($audioExts -contains $ext) {
        Move-Unique -File $file -TargetDir $MusicDir
        $movedMusic++
    } elseif ($videoExts -contains $ext) {
        Move-Unique -File $file -TargetDir $VideosDir
        $movedVideos++
    } elseif ($ext -eq '.webm') {
        if (Test-HasVideoStream -Path $file.FullName) {
            Move-Unique -File $file -TargetDir $VideosDir
            $movedVideos++
        } else {
            Move-Unique -File $file -TargetDir $MusicDir
            $movedMusic++
        }
    }
}

# Prune old per-job logs (never delete mcp-audit.jsonl or jobs.json).
$jobsLogsDir = Join-Path $DownloadDir '.logs'
if (Test-Path -LiteralPath $jobsLogsDir) {
    Get-ChildItem -LiteralPath $jobsLogsDir -Filter '*.log' -File | Where-Object { $_.LastWriteTime -lt $logCutoff } | ForEach-Object {
        if ($PSCmdlet.ShouldProcess($_.FullName, 'Delete old job log')) {
            Remove-Item -LiteralPath $_.FullName -Force
            $deletedLogs++
        }
    }
}

Write-CleanupLog "Done: moved_music=$movedMusic moved_videos=$movedVideos deleted_temp=$deletedTemp deleted_meta=$deletedMeta deleted_logs=$deletedLogs"
