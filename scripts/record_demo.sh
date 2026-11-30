#!/usr/bin/env bash
# Records docs/demo.mp4 with the live local model. Ollama and the server run only for the recording.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${OUT:-build/demo}"
export OUT

record() {
  uv run football-analyst serve --port 8765 >"$OUT.server.log" 2>&1 &
  local srv=$!
  trap 'kill $srv 2>/dev/null; pkill -f "football-analyst serve --port 8765" 2>/dev/null || true' EXIT
  for _ in $(seq 60); do curl -sf localhost:8765/api/health >/dev/null && break; sleep 1; done
  # Load the model before the first question, so the recorded wait is the answer, not the load.
  curl -sf localhost:11434/api/generate -d '{"model":"qwen3-8b-16k","prompt":"hi","stream":false,"options":{"num_predict":1}}' >/dev/null
  uv run --with playwright python scripts/demo/record.py --base http://localhost:8765 --out "$OUT"
}
export -f record
mkdir -p "$(dirname "$OUT")"
scripts/with_ollama.sh bash -c record
uv run python scripts/demo/edit.py "$OUT" docs/demo.mp4
