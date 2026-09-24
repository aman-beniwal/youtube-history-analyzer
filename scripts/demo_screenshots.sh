#!/usr/bin/env bash
# Rebuild the synthetic demo dashboard and refresh the README screenshots (macOS + Chrome).
set -euo pipefail
cd "$(dirname "$0")/.."
uv run yth all --demo > /dev/null
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PAGE="file://$PWD/demo/out/output/my-youtube-year.html"
shot() { "$CHROME" --headless=new --disable-gpu --hide-scrollbars --virtual-time-budget=5000 --window-size="1280,$1" --screenshot="$2" "$PAGE" 2>/dev/null; }
shot 700 docs/demo-stories.png
shot 3900 docs/demo-full.png
echo "Screenshots refreshed in docs/"
