#!/bin/bash
set -euo pipefail
cd ~/VIGIL
PW=$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"admin@vigil.com\",\"password\":\"${PW}\"}" | grep -oP '"token":"\K[^"]+')
SRC="SRC-CAM-042-BUNDLED"
echo "=== starting $SRC ==="
curl -s -X POST "http://127.0.0.1:5000/api/sources/${SRC}/start" -H "Authorization: Bearer ${TOKEN}" -H 'Content-Type: application/json' \
 | python3 -c 'import sys,json;d=json.load(sys.stdin);print(json.dumps({k:d.get(k) for k in ("camera_id","state","hls_manifest_path","kind","uri","degraded","last_error")},indent=2))'
echo "=== waiting 12s for ffmpeg to produce HLS segments ==="
sleep 12
echo "=== camera/source state now ==="
curl -s "http://127.0.0.1:5000/api/sources/${SRC}" -H "Authorization: Bearer ${TOKEN}" \
 | python3 -c 'import sys,json;d=json.load(sys.stdin);s=d if isinstance(d,dict) else {};print("state=",s.get("state"),"degraded=",s.get("degraded"),"last_frame_at=",s.get("last_frame_at"),"manifest=",s.get("hls_manifest_path"),"err=",s.get("last_error"))'
echo "=== HLS files on disk for this camera ==="
sudo docker compose exec -T backend sh -c 'find /app/backend/media/live -name "*.m3u8" -o -name "*.ts" 2>/dev/null | head -10; echo "segment count:"; find /app/backend/media/live -name "*.ts" 2>/dev/null | wc -l'
echo "=== health: active sources ==="
curl -s http://127.0.0.1:5000/api/health | python3 -c 'import sys,json;d=json.load(sys.stdin);print("active=",d["summary"]["sources"]["active"],"byState=",d["summary"]["sources"]["byState"])'
