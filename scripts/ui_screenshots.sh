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
  local url="$BASE$2"
  url+="$([[ $url == *\?* ]] && echo '&' || echo '?')lang=en&theme=dark"
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$profile" \
    --force-device-scale-factor=1 --window-size="1440,${3:-1000}" --virtual-time-budget=10000 \
    --screenshot="$OUT/$1.png" "$url" >/dev/null 2>&1
  echo "$OUT/$1.png"
}

section() {  # name, path, page height, y, height: headless Chrome draws a scrolled page badly,
  OUT="$profile" shot page "$2" "$3" >/dev/null  # so take the whole page and crop the section.
  ffmpeg -loglevel error -y -i "$profile/page.png" -vf "crop=1200:$5:240:$4" "$OUT/$1.png"
  echo "$OUT/$1.png"
}

# Past answers come from traces (traces/*.jsonl), so the model does not need to run.
shot ui-overview "/" 1000
shot ui-team "/teams/Atl%C3%A9tico%20Madrid" 1000
section ui-team-pairs "/teams/Atl%C3%A9tico%20Madrid" 2400 1030 760
shot ui-player "/players/5503" 1000
section ui-player-form "/players/5503" 2200 730 520
shot ui-compare "/compare?ids=5503,5207,5246" 1000
shot ui-best-xi "/scenarios" 1150
section ui-fit "/scenarios" 2600 1150 1120
shot ui-ask-pairs "/ask?trace=${TRACE_PAIRS:-5bfccc8ecc1a436581e385f922c17e0f}" 1000
shot ui-ask-best-xi "/ask?trace=${TRACE_XI:-b9980945f758403eae43927135ab445a}" 1000
shot ui-ask-fit "/ask?trace=${TRACE_FIT:-e9931aa77f5c42f4889946594190f88a}" 1000
shot ui-ask-form "/ask?trace=${TRACE_FORM:-fcc9a1515fa94dc4b57dfb17125060a1}" 1000
shot ui-quality "/quality" 1000
section ui-judge "/quality" 3000 1270 720
