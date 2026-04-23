# First Setup

## Supported Modes

- `demo_local`
  - easiest local start path
  - may generate a temporary auth secret
  - seeds the supported demo users
- `customer_local`
  - requires a real `AUTH_SECRET_KEY`
  - requires `DATABASE_URL` to point to PostgreSQL
  - does not allow public sign-up or demo fallbacks
- `pi_lite`
  - lightweight local control-plane profile
  - requires a real `AUTH_SECRET_KEY`
  - keeps the simulator disabled unless you enable it explicitly

## Prerequisites

- Python `3.10+`
- Node.js and npm on `PATH`
- FFmpeg on `PATH`
- For `customer_local`: a reachable PostgreSQL database

## Recommended Start Flow

### Demo

```powershell
.\start-vigil.ps1 -Mode demo_local
```

### Customer Local

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

Replace `<db_user>` and `<db_password>` with the real PostgreSQL credentials. Do not keep the angle brackets, and percent-encode reserved URL characters in the password such as `#` to `%23`.
`-SyncDefaultUsers` installs the supported local pilot accounts without enabling self-registration.
If you prefer a custom strong admin instead, use `-AdminEmail/-AdminPassword/-AdminName`.

### Pi Lite

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\start-vigil.ps1 -Mode pi_lite
```

## What The Launcher Does

1. installs backend dependencies
2. installs frontend dependencies
3. runs `python -m alembic upgrade head`
4. runs `python -m scripts.preflight run --mode ...`
5. seeds demo users when the mode is `demo_local`
6. starts the backend on `http://127.0.0.1:5000`
7. starts the frontend on `http://localhost:3000`

## Validation Checks

- Health endpoint: `http://127.0.0.1:5000/api/health`
- System stats: `http://127.0.0.1:5000/api/system-stats`
- Frontend: `http://localhost:3000`

## Demo Users

These are seeded automatically in `demo_local`, and can be installed explicitly in `customer_local` with `-SyncDefaultUsers`.

- `admin@vigil.com` / `admin123`
- `officer@vigil.com` / `officer123`
- `security@vigil.com` / `security123`

## Customer First Admin

For a manual bootstrap or an existing backend shell, you can create the first customer-local admin directly:

```powershell
python -m scripts.user_admin --mode customer_local sync-defaults
```

For a custom strong admin instead:

```powershell
python -m scripts.user_admin --mode customer_local ensure --email "you@example.com" --password "YourStrongPassword123!" --name "Local Admin"
```

## If Startup Fails

- Run preflight directly:

```powershell
python -m scripts.preflight run --mode demo_local
python -m scripts.preflight run --mode customer_local
python -m scripts.preflight run --mode pi_lite
```

- Fix the reported prerequisite and rerun the launcher.
