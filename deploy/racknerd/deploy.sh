#!/usr/bin/env bash
# Pull the latest main and restart the SparkPrep server. Run on the VPS as root.
set -euo pipefail
# Wrapped in a function so bash reads it all before git updates this file.
main() {
cd /opt/sparkprep/app
git fetch --depth 1 origin main
git reset --hard origin/main
cd deploy/racknerd
docker compose up -d --build
docker image prune -f >/dev/null
# Wait for the health check
for i in $(seq 1 40); do
  if docker compose exec -T app python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=5)" 2>/dev/null; then
    echo "SparkPrep is up"; exit 0
  fi
  sleep 5
done
echo "SparkPrep did not come up in time"; docker compose logs --tail 80 app; exit 1
}
main "$@"
