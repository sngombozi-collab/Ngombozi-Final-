# Account API contract

All endpoints use JSON and are versioned under `/api/v1`. Authenticated requests use:

```
Authorization: Bearer <token>
```

Tokens preserve the existing Native token contract: itsdangerous URLSafeTimedSerializer, salt `bujura-native-api-v1`, payload `{"user_id": ...}`, and 30-day max age. The same configured `TML_SECRET` must be used by Railway and Oracle.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Process liveness |
| GET | `/ready` | Read-only Neon connection check |
| GET | `/api/v1/status` | Service version |
| POST | `/api/v1/register` | Create standard user account |
| POST | `/api/v1/login` | Standard user login |
| GET | `/api/v1/me` | Current account profile |
| GET | `/api/v1/notifications` | Current user's notifications |
| POST | `/api/v1/notifications/{id}/read` | Mark own notification read |
| GET | `/api/v1/watch-history?limit=30` | Recent watch positions |
| POST | `/api/v1/watch-history` | Save/resume watch position |
| POST | `/api/v1/activity` | Record allow-listed user activity |
| GET | `/api/v1/activity?limit=30` | Recent account activity |

## Registration payload

```json
{"username":"newuser","email":"user@example.com","password":"at-least-6-characters"}
```

Email is optional. Registration always creates role `user`; clients cannot submit an admin role.

## Watch-history payload

```json
{"movie_id":123,"watched_seconds":420,"duration_seconds":1800}
```

The server verifies the movie exists, calculates progress, and upserts one row per user/movie.

## Activity payload

```json
{"activity_type":"movie_play","entity_type":"movie","entity_id":123,"metadata":{"source":"native"}}
```

Allowed activity types: `app_open`, `movie_open`, `movie_play`, `movie_complete`, `download_start`, `download_complete`, `live_open`. Metadata is limited to a small JSON object. Do not send passwords, payment credentials, tokens, or other secrets.

Admin login and admin routes intentionally remain on the Oracle media server.
