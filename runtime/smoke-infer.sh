#!/bin/bash
set -euo pipefail
cd ~/VIGIL
PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" \
  | grep -oP '"token":"\K[^"]+')
echo "token_len=${#TOKEN}"
F=$(find backend/media/crash -name '*.mp4' | head -1)
echo "clip=${F}"
echo "=== inference response (auto arbitration) ==="
curl -s -X POST http://127.0.0.1:5000/api/demo/webcam-clip \
  -H "Authorization: Bearer ${TOKEN}" \
  -F "file=@${F}" \
  -F "event_type=auto" \
  -F "persist_incident=false" \
  | python3 -m json.tool
