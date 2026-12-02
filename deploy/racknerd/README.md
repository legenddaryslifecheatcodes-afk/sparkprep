# SparkPrep server on RackNerd

Plain-English summary: the SparkPrep server runs in Docker on a RackNerd VPS.
Caddy sits in front and handles HTTPS.

- `setup.sh` — one-time setup of a new server (Docker, swap, firewall, folders,
  auto-update timer). It ends by running `env-wizard.sh`.
- `env-wizard.sh` — asks for each setting (copied from Render) and saves them in
  `/opt/sparkprep/.env` on the server. Secrets are never in this repo.
- `deploy.sh` — pulls the newest code and restarts if it changed. The
  `sparkprep-update` systemd timer runs it every 2 minutes, so merging to the
  branch in `/opt/sparkprep/branch` (normally `main`) deploys automatically.
  No SSH keys or GitHub secrets needed.
- Book files live in `/opt/sparkprep/data` (same as Render's `/var/data`).

Addresses: `SPARKPREP_HOSTS` in `.env` (default `api.sparkprep.legenddary.com`
plus an `<ip>.sslip.io` test address). DNS at Namecheap: `api.sparkprep` A record
-> the VPS IP.
