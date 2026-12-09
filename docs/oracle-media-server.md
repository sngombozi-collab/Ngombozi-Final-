# Oracle Linux 9 media server rollout

This is a deployment runbook, not an automatic deployment. It intentionally does not change the existing APK or the legacy repository.

## Target role

Oracle VM runs the existing BUJURA media/admin backend unchanged:
- movie upload and R2 multipart operations;
- movie watch/download URL signing;
- live streams;
- admin dashboard and admin operations.

Railway's new `Ngombozi-Final-` service handles account registration/login, profile, notifications, watch-history sync, and user activity. Neon remains the shared database. Cloudflare R2 remains the only primary media object store.

## Before rollout

1. Take a Neon backup/snapshot.
2. Confirm the Oracle VM firewall allows inbound TCP 22 from your IP and TCP 80/443 publicly. Do not expose PostgreSQL or the Gunicorn port publicly.
3. Confirm the domain DNS points to the Oracle public IP before enabling TLS.
4. Confirm the existing backend repository is accessible to the VM owner.
5. Copy required runtime values into the VM locally. Never paste secrets into GitHub, this document, or chat.

## Install runtime (Oracle Linux 9)

Run as `opc`:

```bash
sudo dnf update -y
sudo dnf install -y python3 python3-pip git nginx
sudo useradd --system --create-home --shell /sbin/nologin bujura || true
sudo mkdir -p /opt/bujura /etc/bujura
sudo chown -R bujura:bujura /opt/bujura
```

Clone the legacy backend as the source snapshot for the Oracle media server. Do not push edits to that repository:

```bash
sudo -u bujura git clone https://github.com/sngombozi-collab/TML-Backend-2026.git /opt/bujura/app
sudo -u bujura python3 -m venv /opt/bujura/venv
sudo -u bujura /opt/bujura/venv/bin/pip install --upgrade pip
sudo -u bujura /opt/bujura/venv/bin/pip install -r /opt/bujura/app/requirements.txt
```

If the repository requires GitHub authentication, authenticate on the VM using GitHub CLI or a deploy key. Do not put a GitHub token in a clone URL.

## Environment file

Create `/etc/bujura/bujura.env` locally with an editor:

```bash
sudo nano /etc/bujura/bujura.env
```

Populate it using the verified production values from the current backend, without changing or rotating them during this rollout. At minimum review:
- `DATABASE_URL` — same Neon database;
- `TML_SECRET` — exact same signing secret as current backend and Railway account service;
- `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_ENDPOINT`, `R2_REGION`;
- `STORAGE_PROVIDER` — Cloudflare R2;
- `PUBLIC_BASE_URL` — Oracle public HTTPS domain after TLS is active;
- any existing payment, TMDB, mail, and app configuration variables actually required by the current backend.

Protect the file:

```bash
sudo chown root:bujura /etc/bujura/bujura.env
sudo chmod 640 /etc/bujura/bujura.env
```

Do not copy Railway-only or unused variables blindly. Verify the exact variable names against the backend's configuration before starting.

## systemd service

Create `/etc/systemd/system/bujura-media.service`:

```ini
[Unit]
Description=BUJURA Oracle Media and Admin API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=bujura
Group=bujura
WorkingDirectory=/opt/bujura/app
EnvironmentFile=/etc/bujura/bujura.env
ExecStart=/opt/bujura/venv/bin/gunicorn app:app --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 300 --access-logfile -
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

Start only after the environment file is reviewed:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now bujura-media
sudo systemctl status bujura-media --no-pager
sudo journalctl -u bujura-media -n 100 --no-pager
```

## Nginx reverse proxy

Configure Nginx to proxy HTTPS traffic to `127.0.0.1:8000`. Keep Gunicorn private. Add TLS only after DNS points to the VM and the certificate has been issued. Do not route production traffic to this VM until health checks and admin login have been tested.

## Cutover checklist

- [ ] Neon backup confirmed.
- [ ] Shared `TML_SECRET` verified on old backend, Oracle and Railway.
- [ ] R2 credentials and bucket verified; no media copy to Railway storage.
- [ ] Oracle `/api/status` returns expected BUJURA version.
- [ ] Native user login and admin login tested against Oracle.
- [ ] Movie listing, signed watch URL, download and live stream tested.
- [ ] Admin upload tested with a small file, then a larger test file.
- [ ] Railway account service deployed separately and tested with a real test account.
- [ ] New watch-history/activity migration applied once to Neon after backup.
- [ ] Only after all checks pass: update the APK API routing and publish a new APK with explicit approval.

Rollback: keep the current Render/Railway endpoints and APK unchanged until cutover is accepted. If Oracle fails, continue using the existing backend URL; do not delete old services or data during the initial rollout.
