#!/usr/bin/env bash
export CLIPSYNC_USER_ID="${CLIPSYNC_USER_ID:-default_user}"
export CLIPSYNC_WS_URL="${CLIPSYNC_WS_URL:-ws://localhost:8000/ws}"
export CLIPSYNC_API_URL="${CLIPSYNC_API_URL:-http://localhost:8000}"

echo -e "\033[36mStarting ClipSync client...\033[0m"
npm start
