#!/bin/bash
set -euo pipefail
cd ~/VIGIL
echo "=== sync log lines ==="
sudo docker compose logs backend 2>&1 | grep -i 'Bundled repo videos synced' | tail -3 || echo "(no sync line found)"
echo
PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" | grep -oP '"token":"\K[^"]+')
echo "=== health: sources by kind ==="
curl -s http://127.0.0.1:5000/api/health | python3 -c 'import sys,json;d=json.load(sys.stdin);print(json.dumps(d["summary"]["sources"],indent=2))'
echo
echo "=== bundled (upload_mp4) stream sources assigned to cameras ==="
curl -s http://127.0.0.1:5000/api/sources -H "Authorization: Bearer ${TOKEN}" \
 | python3 -c 'import sys,json
d=json.load(sys.stdin)
items=d if isinstance(d,list) else d.get("sources") or d.get("items") or []
b=[s for s in items if str(s.get("kind"))=="upload_mp4"]
print("upload_mp4 sources:",len(b))
for s in b[:15]:
    print(" ", s.get("camera_id"), "|", s.get("state"), "|", s.get("label"))'
