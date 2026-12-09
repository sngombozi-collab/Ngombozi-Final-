# BUJURA User Server

New, isolated account-side service for BUJURA stream+.

## Scope

This service is intended for:
- user registration and login;
- account/profile operations;
- user activity and watch-history synchronization;\n- authenticated notification inbox and read receipts;
- background user notifications and related jobs.

Media delivery, movie upload, live streaming, downloads, and admin operations remain on the Oracle media server as planned. Cloudflare R2 remains the primary media object storage.

## Safety and compatibility

- This repository is separate from the legacy `TML-Backend-2026` repository.
- The existing Android APK and its current API base URL are not changed by this repository.
- No production database tables are created or migrated by the foundation.
- `/ready` performs only a read-only `SELECT 1` connection check.
- Registration and login use the existing `users` table and preserve the legacy Native token format (same signing salt, `user_id` payload, and 30-day expiry). Configure the same existing `TML_SECRET` on both servers in secure environment settings.
- Do not commit passwords, API tokens, private keys, or production environment files.

## Local run

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Check:
- `GET /health` — liveness
- `GET /ready` — read-only database readiness
- `GET /api/v1/status` — service identity/version

## Railway configuration

Create a separate Railway service for this repository in the BUJURA stream+ project. Set `DATABASE_URL` and `TML_SECRET` in Railway Variables using the existing shared Neon connection and the exact existing signing secret. The `TML_SECRET` value must match the Oracle media server and the current backend for token compatibility. Admin login and admin APIs remain on Oracle. Do not paste credentials into GitHub or chat. Before enabling registration, apply `migrations/001_user_services.sql` to Neon once after taking a backup. This migration adds only the new watch-history and activity tables.

Start command:
```
gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 --access-logfile -
```

Set the health check path to `/health`.

Do not attach this repository to or replace the legacy `web` service. Deploy as a separate service after review and explicit approval.
