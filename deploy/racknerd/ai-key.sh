#!/usr/bin/env bash
# Saves the AI key on the server and restarts SparkPrep. The key is typed in by the owner and is never in this repo.
set -euo pipefail
main() {
  local ENV="${SPARKPREP_ENV:-/opt/sparkprep/.env}" APP="${SPARKPREP_DEPLOY:-/opt/sparkprep/app/deploy/racknerd/deploy.sh}" K
  if [ ! -f "$ENV" ]; then echo "This is not the SparkPrep server window. Nothing was changed."; exit 1; fi
  echo
  echo "Paste the AI key, then press Enter. Nothing will show on the screen. That is normal."
  read -rs K < "${SPARKPREP_TTY:-/dev/tty}" || true
  K="$(printf %s "$K" | tr -cd 'A-Za-z0-9_-')"
  if [[ "$K" != sk-ant-* ]] || [ "${#K}" -lt 60 ]; then echo "That is not the whole key. Nothing was changed. You can run this again."; exit 1; fi
  grep -v '^ANTHROPIC_API_KEY=' "$ENV" > "$ENV.tmp" || true
  printf '\nANTHROPIC_API_KEY=%s\n' "$K" >> "$ENV.tmp"
  chmod 600 "$ENV.tmp"; mv "$ENV.tmp" "$ENV"
  echo "Key saved. Restarting SparkPrep. This can take a few minutes..."
  bash "$APP" --force
}
main "$@"
