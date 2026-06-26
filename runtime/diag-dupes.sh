#!/bin/bash
set -euo pipefail
cd ~/VIGIL
PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" | grep -oP '"token":"\K[^"]+')

echo "=== each camera's assigned bundled file ==="
curl -s "http://127.0.0.1:5000/api/sources" -H "Authorization: Bearer ${TOKEN}" > /tmp/src.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/src.json'))
items=d if isinstance(d,list) else d.get('sources') or d.get('items') or []
b=[s for s in items if str(s.get('kind'))=='upload_mp4']
b.sort(key=lambda s: str(s.get('camera_id')))
for s in b:
    print(s.get('camera_id'), '->', s.get('uri'))
PY

echo
echo "=== content de-dup across staged folders (inside container) ==="
sudo docker compose exec -T backend sh -lc '
cd /app/backend/media
total=$(find violence crash video -type f 2>/dev/null | wc -l)
uniq=$(find violence crash video -type f -exec md5sum {} \; 2>/dev/null | awk "{print \$1}" | sort -u | wc -l)
echo "total_staged_files=$total  unique_content=$uniq"
echo "--- duplicate groups (same md5, >1 copy) ---"
find violence crash video -type f -exec md5sum {} \; 2>/dev/null | sort | awk "{c[\$1]++; n[\$1]=n[\$1]\"  \"\$2} END {for (k in c) if (c[k]>1) print c[k]\" copies:\"n[k]}" | head -20
'
