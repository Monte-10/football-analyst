#!/usr/bin/env bash
exec "$(dirname "$0")/with_ollama.sh" uv run football-analyst eval "$@"
