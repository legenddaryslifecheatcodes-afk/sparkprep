#!/usr/bin/env bash
# Asks for each SparkPrep setting one at a time and saves them in /opt/sparkprep/.env.
# Copy each value from Render -> sparkprep -> Environment. Press Enter to skip one.
set -euo pipefail
main() {
ENV=/opt/sparkprep/.env
touch "$ENV"; chmod 600 "$ENV"
echo
echo "== SparkPrep settings =="
echo "Open Render -> sparkprep -> Environment. For each name below, copy its value"
echo "from Render, paste it here (right-click pastes), and press Enter."
echo "If Render doesn't have that name, just press Enter to skip."
echo
for KEY in MONGO_URL MONGODB_URL DB_NAME JWT_SECRET STRIPE_API_KEY STRIPE_WEBHOOK_SECRET \
           ANTHROPIC_API_KEY OPENAI_API_KEY FRONTEND_URL ADMIN_EMAIL ADMIN_SEED_PASSWORD \
           OWNER_RESET_TOKEN_SHA256 TRAFFIC_SALT FREE_AUDIT FREE_AUDIT_END \
           RESEND_API_KEY EMAIL_FROM \
           OPEN_HOUSE OPEN_HOUSE_START OPEN_HOUSE_END SPARKPREP_PRICING_MODEL; do
  read -r -p "$KEY: " VAL || true
  VAL="$(printf '%s' "$VAL" | tr -d '\r')"
  if [ -n "$VAL" ]; then
    grep -v "^$KEY=" "$ENV" > "$ENV.tmp" || true
    printf '%s=%s\n' "$KEY" "$VAL" >> "$ENV.tmp"
    mv "$ENV.tmp" "$ENV"; chmod 600 "$ENV"
  fi
done
echo
echo "Anything else Render lists? Paste lines like NAME=value, one per line."
echo "Press Enter on an empty line when finished."
while read -r LINE && [ -n "$LINE" ]; do
  LINE="$(printf '%s' "$LINE" | tr -d '\r')"
  case "$LINE" in *=*) KEY="${LINE%%=*}"; grep -v "^$KEY=" "$ENV" > "$ENV.tmp" || true
    printf '%s\n' "$LINE" >> "$ENV.tmp"; mv "$ENV.tmp" "$ENV"; chmod 600 "$ENV";; esac
done
echo "Saved $(grep -c '=' "$ENV") settings."
}
main "$@"
