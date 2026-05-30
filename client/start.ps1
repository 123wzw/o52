$env:CLIPSYNC_USER_ID = "default_user"
$env:CLIPSYNC_WS_URL = "ws://localhost:8000/ws"
$env:CLIPSYNC_API_URL = "http://localhost:8000"

Write-Host "Starting ClipSync client..." -ForegroundColor Cyan
npm start
