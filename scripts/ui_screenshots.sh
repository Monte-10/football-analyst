#!/usr/bin/env bash
# Screenshots of the web UI for the docs, with headless Chrome and a throwaway profile.
# Needs the server running (scripts/serve.sh or `uv run football-analyst serve`).
set -euo pipefail

CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
BASE="${BASE:-http://localhost:8000}"
OUT="${OUT:-docs/img}"
profile="$(mktemp -d)"
trap 'rm -rf "$profile"' EXIT

shot() {  # name, path, height
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$profile" \
    --force-device-scale-factor=1 --window-size="1440,${3:-1000}" --virtual-time-budget=10000 \
    --screenshot="$OUT/$1.png" "$BASE$2" >/dev/null 2>&1
  echo "$OUT/$1.png"
}

shot v0.5-overview "/?lang=en&theme=light" 1100
shot v0.5-team "/teams/Atl%C3%A9tico%20Madrid?lang=en&theme=dark" 1250
shot v0.5-player "/players/5503?lang=en&theme=light" 1150
shot v0.5-compare "/compare?ids=5503,5207,5246&lang=en&theme=dark" 950
shot v0.5-scenarios-es "/scenarios?lang=es&theme=dark" 1300
shot v0.5-ask "/ask?trace=${ASK_TRACE:-5bfccc8ecc1a436581e385f922c17e0f}&lang=en&theme=light" 1100
shot v0.5-quality "/quality?lang=en&theme=dark" 1150
