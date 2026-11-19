#!/usr/bin/env bash
# Web UI with the local model: Ctrl-C stops the server and the Ollama this script started.
exec "$(dirname "$0")/with_ollama.sh" uv run football-analyst serve "$@"
