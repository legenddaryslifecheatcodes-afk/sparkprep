#!/usr/bin/env bash
# Pull the newest code and restart SparkPrep if it changed. --force always rebuilds.
# Run on the VPS as root (the sparkprep-update timer runs it every 2 minutes).
set -euo pipefail
# Wrapped in a function so bash reads it all before git updates this file.
main() {
exec 9>/opt/sparkprep/deploy.lock
flock 9
BRANCH="$(cat /opt/sparkprep/branch 2>/dev/null || echo main)"
cd /opt/sparkprep/app
OLD="$(git rev-parse HEAD)"
git fetch -q --depth 1 origin "$BRANCH"
NEW="$(git rev-parse FETCH_HEAD)"
if [ "$OLD" = "$NEW" ] && [ "${1:-}" != "--force" ]; then exit 0; fi
git reset -q --hard FETCH_HEAD
export SPARKPREP_HOSTS="$(grep '^SPARKPREP_HOSTS=' /opt/sparkprep/.env | cut -d= -f2-)"
cd deploy/racknerd
docker compose up -d --build --remove-orphans
docker image prune -f >/dev/null
for i in $(seq 1 60); do
  if docker compose exec -T app python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=5)" 2>/dev/null; then
    echo "SparkPrep is up ($(git rev-parse --short HEAD))"; return 0
  fi
  sleep 5
done
echo "SparkPrep did not come up in time"; docker compose logs --tail 80 app; return 1
}
main "$@"
