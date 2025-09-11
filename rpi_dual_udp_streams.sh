#!/usr/bin/env bash
set -euo pipefail

JETSON_IP="10.10.10.2"

# 1) Ensure nothing else is using the cameras
pkill -f rpicam-vid || true
pkill -f libcamera- || true

# 2) Optional: short settle time after cleanup
sleep 0.5

# 3) Start cam0 first
/usr/bin/rpicam-vid -t 0 -n \
  --camera 0 \
  --low-latency \
  --codec libav --libav-format mpegts \
  --libav-video-codec-opts "profile=baseline" \
  -o "udp://${JETSON_IP}:5000?pkt_size=1316" &
PID0=$!

# 4) Small delay to avoid init races, then start cam1
sleep 1
/usr/bin/rpicam-vid -t 0 -n \
  --camera 1 \
  --low-latency \
  --codec libav --libav-format mpegts \
  --libav-video-codec-opts "profile=baseline" \
  -o "udp://${JETSON_IP}:5002?pkt_size=1316" &
PID1=$!

trap 'kill $PID0 $PID1 2>/dev/null || true' INT TERM
wait -n
