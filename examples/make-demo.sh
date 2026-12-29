#!/usr/bin/env bash
# Generate a deliberately flawed demo video (quiet audio, black opening)
# so you can watch the inspectors catch it. Requires ffmpeg.
set -euo pipefail
ffmpeg -hide_banner -nostats -y \
  -f lavfi -i "color=black:size=720x1280:rate=30:duration=1" \
  -f lavfi -i "testsrc2=size=720x1280:rate=30:duration=9" \
  -f lavfi -i "sine=frequency=440:duration=10" \
  -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a]volume=0.03[a]" \
  -map "[v]" -map "[a]" -c:v libx264 -pix_fmt yuv420p -c:a aac demo-flawed.mp4
echo "Wrote demo-flawed.mp4 — now run: ten-inspectors check demo-flawed.mp4"
