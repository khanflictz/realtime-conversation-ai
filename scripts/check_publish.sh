#!/bin/bash
# Fails if a tracked file should not be public: models, media, databases, big files, or somebody's home folder path.
set -euo pipefail
cd "$(dirname "$0")/.."
bad=0
while IFS= read -r -d '' f; do
  case "$f" in
    *.gguf|*.bin|*.npz|*.jit|*.onnx|*.sqlite*|*.mov|*.mp4|*.wav|*.m4a|*.mp3|*.heic|*.p12|*.pem|*.key|*.log|*api-token|.env*) echo "Not allowed: $f"; bad=1 ;;
  esac
  if [ "$(wc -c < "$f")" -gt 1000000 ]; then echo "Over 1 MB: $f"; bad=1; fi
done < <(git ls-files -z)
if git grep -nIE '/(Users|home)/[A-Za-z0-9._-]+/' -- . ':!scripts/check_publish.sh'; then echo "Personal path found"; bad=1; fi
[ "$bad" = 0 ] && echo "Nothing private or oversized is tracked."
exit "$bad"
