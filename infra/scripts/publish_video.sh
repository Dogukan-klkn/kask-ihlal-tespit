#!/usr/bin/env bash
# Publish a local video file as a looping RTSP stream to MediaMTX (PROJE.md 20.1).
# Usage: infra/scripts/publish_video.sh [video_path] [stream_name] [rtsp_host:port]
#   e.g. infra/scripts/publish_video.sh samples/cam01.mp4 cam01
#        infra/scripts/publish_video.sh samples/cam02.mp4 cam02
set -euo pipefail

VIDEO="${1:-samples/cam01.mp4}"
STREAM="${2:-cam01}"
RTSP_HOST="${3:-localhost:8554}"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ERROR: ffmpeg not found on PATH. Install it (Windows: 'winget install Gyan.FFmpeg')." >&2
  exit 1
fi

if [[ ! -f "$VIDEO" ]]; then
  echo "ERROR: video file not found: $VIDEO" >&2
  exit 1
fi

URL="rtsp://${RTSP_HOST}/${STREAM}"
echo "Publishing '$VIDEO' -> $URL (Ctrl+C to stop)"

# -rtsp_transport tcp: UDP publishing is unreliable through Docker Desktop port mapping.
exec ffmpeg -re -stream_loop -1 -i "$VIDEO" -c copy -rtsp_transport tcp -f rtsp "$URL"
