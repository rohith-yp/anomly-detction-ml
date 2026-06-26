#!/bin/bash
set -euo pipefail
cd ~/VIGIL
OUT=runtime/curated-library
rm -rf "$OUT"; mkdir -p "$OUT"

# Process media/violence and media/crash FIRST so the kept representative of each
# unique clip carries a violence/crash name (correct detector camera mapping);
# true_positives last for anything unique only there.
DIRS="backend/media/violence backend/media/crash backend/data/retraining/true_positives"

declare -A seen
vi=1; cr=1; ot=1; kept=0; skipped=0
for d in $DIRS; do
  [ -d "$d" ] || continue
  while IFS= read -r f; do
    m=$(md5sum "$f" | cut -d' ' -f1)
    if [ -n "${seen[$m]:-}" ]; then skipped=$((skipped+1)); continue; fi
    seen[$m]=1
    low=$(printf '%s' "$f" | tr 'A-Z' 'a-z')
    case "$low" in
      *violence*) printf -v name 'violence_%02d.mp4' "$vi"; vi=$((vi+1));;
      *crash*|*accident*) printf -v name 'crash_%02d.mp4' "$cr"; cr=$((cr+1));;
      *) printf -v name 'clip_%02d.mp4' "$ot"; ot=$((ot+1));;
    esac
    cp "$f" "$OUT/$name"
    kept=$((kept+1))
  done < <(find "$d" -type f \( -iname '*.mp4' -o -iname '*.avi' -o -iname '*.mov' -o -iname '*.mkv' \) | sort)
done

echo "kept=$kept (unique)  skipped=$skipped (duplicate content)"
echo "violence=$((vi-1))  crash=$((cr-1))  other=$((ot-1))"
echo "--- curated library ---"
ls -la "$OUT"
echo "--- sanity: confirm all curated files are unique content ---"
u=$(md5sum "$OUT"/* | awk '{print $1}' | sort -u | wc -l)
t=$(ls "$OUT" | wc -l)
echo "unique=$u total=$t"
