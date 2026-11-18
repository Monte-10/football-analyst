#!/usr/bin/env bash
# Runs the eval with Ollama alive only for the run: it stops whatever this script started.
set -euo pipefail

started=""
cleanup() { [ -n "$started" ] && kill "$started" 2>/dev/null || true; }
trap cleanup EXIT INT TERM HUP

if ! curl -sf -m 2 localhost:11434/api/version >/dev/null; then
  ollama serve >"${TMPDIR:-/tmp}/football-analyst-ollama.log" 2>&1 &
  started=$!
  for _ in $(seq 60); do
    curl -sf -m 2 localhost:11434/api/version >/dev/null && break
    sleep 1
  done
fi

caffeinate -i -w $$ &
uv run football-analyst eval "$@"
