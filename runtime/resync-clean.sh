#!/bin/bash
set -euo pipefail
cd ~/VIGIL

echo "=== clearing old duplicated staging from the media volume ==="
sudo docker compose exec -T backend sh -lc 'rm -rf /app/backend/media/violence /app/backend/media/crash /app/backend/media/video /app/backend/media/live/* 2>/dev/null; echo cleared'

echo "=== recreating backend with curated library ==="
sudo docker compose up -d backend
for i in $(seq 1 36); do
  st=$(sudo docker inspect -f '{{.State.Health.Status}}' vigil-backend 2>/dev/null)
  if [ "$st" = "healthy" ]; then echo "healthy"; break; fi
  sleep 5
done

echo "=== sync result ==="
sudo docker compose logs backend 2>&1 | grep -i 'Bundled repo videos synced' | tail -1

PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" | grep -oP '"token":"\K[^"]+')
echo "=== each camera's assigned file (should ALL be different) ==="
curl -s "http://127.0.0.1:5000/api/sources" -H "Authorization: Bearer ${TOKEN}" > /tmp/src2.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/src2.json'))
items=d if isinstance(d,list) else d.get('sources') or d.get('items') or []
b=[s for s in items if str(s.get('kind'))=='upload_mp4']
b.sort(key=lambda s: str(s.get('camera_id')))
uris=[s.get('uri') for s in b]
for s in b:
    print(" ", s.get('camera_id'), '->', s.get('uri'))
print("distinct files: %d / %d cameras" % (len(set(uris)), len(uris)))
PY
echo "=== content distinctness in volume ==="
sudo docker compose exec -T backend sh -lc 'cd /app/backend/media; t=$(find violence crash video -type f 2>/dev/null | wc -l); u=$(find violence crash video -type f -exec md5sum {} \; 2>/dev/null | awk "{print \$1}" | sort -u | wc -l); echo "staged_files=$t unique_content=$u"'
