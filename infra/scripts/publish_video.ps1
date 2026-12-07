# Publish a local video file as a looping RTSP stream to MediaMTX (PROJE.md 20.1).
# Usage: .\infra\scripts\publish_video.ps1 [-Video samples\cam01.mp4] [-Stream cam01] [-RtspHost localhost:8554]
#   e.g. .\infra\scripts\publish_video.ps1 -Video samples\cam02.mp4 -Stream cam02
param(
    [string]$Video = "samples/cam01.mp4",
    [string]$Stream = "cam01",
    [string]$RtspHost = "localhost:8554"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Error "ffmpeg not found on PATH. Install it with: winget install Gyan.FFmpeg"
    exit 1
}

if (-not (Test-Path -LiteralPath $Video -PathType Leaf)) {
    Write-Error "Video file not found: $Video"
    exit 1
}

$url = "rtsp://$RtspHost/$Stream"
Write-Host "Publishing '$Video' -> $url (Ctrl+C to stop)"

# -rtsp_transport tcp: UDP publishing is unreliable through Docker Desktop port mapping.
& ffmpeg -re -stream_loop -1 -i $Video -c copy -rtsp_transport tcp -f rtsp $url
exit $LASTEXITCODE
