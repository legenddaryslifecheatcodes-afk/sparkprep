#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu RackNerd VPS for the SparkPrep server.
# Run as root:  curl -fsSL <raw url of this file> | bash
# Safe to run again.
set -euo pipefail
main() {
BRANCH="${SPARKPREP_BRANCH:-claude/racknerd-server}"
REPO="https://github.com/legenddaryslifecheatcodes-afk/sparkprep.git"
IP="$(curl -fsS -4 https://api.ipify.org || hostname -I | awk '{print $1}')"

echo "== SparkPrep server setup (this takes about 5 minutes) =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q ca-certificates curl git ufw fail2ban unattended-upgrades

if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi

# Swap: safety net so a big book doesn't crash the server when RAM runs short.
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 3G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

ufw allow 22/tcp >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
systemctl enable --now fail2ban >/dev/null 2>&1 || true

mkdir -p /opt/sparkprep/data /opt/sparkprep/caddy-data /opt/sparkprep/caddy-config
if [ ! -d /opt/sparkprep/app/.git ]; then
  git clone --depth 1 --branch "$BRANCH" "$REPO" /opt/sparkprep/app
fi
echo "$BRANCH" > /opt/sparkprep/branch
touch /opt/sparkprep/.env && chmod 600 /opt/sparkprep/.env
# Web addresses Caddy serves (HTTPS certificates are automatic).
grep -q '^SPARKPREP_HOSTS=' /opt/sparkprep/.env || \
  echo "SPARKPREP_HOSTS=api.sparkprep.legenddary.com, ${IP//./-}.sslip.io" >> /opt/sparkprep/.env

# Auto-update: every 2 minutes the server checks GitHub and redeploys when the code changed.
cat > /etc/systemd/system/sparkprep-update.service <<UNIT
[Unit]
Description=Update SparkPrep from GitHub
[Service]
Type=oneshot
ExecStart=/bin/bash /opt/sparkprep/app/deploy/racknerd/deploy.sh
UNIT
cat > /etc/systemd/system/sparkprep-update.timer <<UNIT
[Unit]
Description=Check GitHub for SparkPrep updates
[Timer]
OnBootSec=1min
OnUnitInactiveSec=2min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable sparkprep-update.timer >/dev/null

if ! grep -q '^MONGO_URL=' /opt/sparkprep/.env; then
  if [ -z "${SPARKPREP_NO_WIZARD:-}" ] && [ -r /dev/tty ]; then
    bash /opt/sparkprep/app/deploy/racknerd/env-wizard.sh < /dev/tty
  else
    echo "Next: run  bash /opt/sparkprep/app/deploy/racknerd/env-wizard.sh"
    exit 0
  fi
fi
systemctl start sparkprep-update.timer
bash /opt/sparkprep/app/deploy/racknerd/deploy.sh --force
echo
echo "== Done. SparkPrep test address: https://${IP//./-}.sslip.io/api/health =="
}
main "$@"
