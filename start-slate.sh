#!/bin/sh
# Starts Slate on Linux and macOS, which starts its engines itself, and starts it again after a crash. Ctrl+C ends everything.
# ./start-slate.sh quiet: without opening the browser, for example at every login.
# SLATE_PORT=7980 ./start-slate.sh: another port than 7860.
cd "$(dirname "$0")" || exit 1
here=http://127.0.0.1:${SLATE_PORT:-7860}; open=--open; [ "$1" = quiet ] && open=
if curl -sf -o /dev/null --max-time 3 "$here/health"; then
  [ -z "$open" ] || "$(command -v xdg-open || echo open)" "$here"  # macOS has open
  exit 0
fi
py=.venv/bin/python
if ! [ -x $py ]; then
  echo "Preparing Slate Studio for its first start. This takes a few minutes..."
  if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || ! python3 -m venv .venv; then
    rm -rf .venv
    echo "Slate Studio needs Python 3.11 or newer with venv. On Ubuntu and Debian: sudo apt install python3-venv. On a Mac: python.org/downloads"
    exit 1
  fi
fi
trap 'exit 0' INT TERM
while :; do
  if ! $py -I -c "import cv2,fastapi,imageio_ffmpeg,multipart,numpy,psutil,pypdf,uharfbuzz,uvicorn,vtracer" 2>/dev/null && ! $py -I -m pip install -r requirements.txt; then
    echo "The packages that Slate Studio needs could not be installed. Check your internet connection and start Slate Studio again."
    exit 1
  fi
  $py -I -s -X utf8 backend/server.py $open && exit 0
  open=
  echo "Slate Studio ended with an error and starts again in 5 seconds. The end of data/slate.log says why. Press Ctrl+C to end it."
  sleep 5
done
