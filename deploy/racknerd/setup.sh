#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 RackNerd VPS for the SparkPrep server.
# Run as root. Safe to run again.
set -euo pipefail

apt-get update
apt-get install -y ca-certificates curl git ufw

# Docker
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi

# Swap: a safety net so a big book doesn't crash the server when RAM runs short.
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Firewall: only SSH and web.
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

mkdir -p /opt/sparkprep/data /opt/sparkprep/caddy-data /opt/sparkprep/caddy-config
if [ ! -d /opt/sparkprep/app/.git ]; then
  git clone https://github.com/legenddaryslifecheatcodes-afk/sparkprep.git /opt/sparkprep/app
fi
touch /opt/sparkprep/.env
chmod 600 /opt/sparkprep/.env

# Automatic security updates
apt-get install -y unattended-upgrades
echo "Setup done. Fill /opt/sparkprep/.env, then run deploy.sh"
