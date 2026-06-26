#!/bin/bash
set -euo pipefail
cd ~/VIGIL
PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" | grep -oP '"token":"\K[^"]+')

echo "=== stopping CAM-042 test feed (back to clean ready state) ==="
curl -s -X POST "http://127.0.0.1:5000/api/sources/SRC-CAM-042-BUNDLED/stop" -H "Authorization: Bearer ${TOKEN}" >/dev/null && echo "stopped"

echo "=== cameras: playable stream_url per camera ==="
curl -s "http://127.0.0.1:5000/api/cameras" -H "Authorization: Bearer ${TOKEN}" \
 | python3 -c 'import sys,json
d=json.load(sys.stdin)
cams=d if isinstance(d,list) else d.get("cameras") or d.get("items") or []
have=0
for c in cams:
    su=c.get("stream_url") or c.get("video") or ""
    if su: have+=1
    print(f"  {c.get(\"id\") or c.get(\"camera_id\"):<10} playback={c.get(\"playback\",\"?\"):<5} {su[:70]}")
print(f"--- {have}/{len(cams)} cameras have a playable URL ---")'

echo "=== verify one recorded clip is served over PUBLIC HTTPS (with token) ==="
F=$(curl -s "http://127.0.0.1:5000/api/cameras" -H "Authorization: Bearer ${TOKEN}" | grep -oP '"stream_url":"\K[^"]+' | grep -i '\.mp4' | head -1)
echo "clip url: $F"
code=$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "https://vigil-nu.duckdns.org${F}?token=${TOKEN}" 2>/dev/null || true)
echo "HTTPS fetch -> $code"
