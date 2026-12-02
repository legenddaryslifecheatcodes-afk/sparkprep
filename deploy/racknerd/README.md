# SparkPrep server on RackNerd

Plain-English summary: the SparkPrep server runs in Docker on a RackNerd VPS.
Caddy sits in front and handles HTTPS for `api.sparkprep.legenddary.com`.

- `setup.sh` — one-time setup of a new server (Docker, swap, firewall, folders).
- `deploy.sh` — pull the newest `main` and restart. GitHub runs it after each merge
  (`.github/workflows/deploy-racknerd.yml`).
- Secrets live only on the server in `/opt/sparkprep/.env` (never in this repo).
- Book files live in `/opt/sparkprep/data` (same as Render's `/var/data`).

DNS (Namecheap): `api.sparkprep` A record → the VPS IP address.

GitHub repository secrets used by the deploy workflow:
`RACKNERD_HOST` (IP address) and `RACKNERD_SSH_KEY` (private key for root).
Until both are set, the workflow skips itself.
