# Demo Reset

## Goal

Return `demo_local` to a clean, repeatable operator state without affecting normal customer-mode usage.

## What The Reset Does

The supported reset path:

- clears incidents
- clears incident actions and artifacts
- clears demo requests
- clears health snapshots
- resets source runtime counters and last-error fields
- reseeds the supported demo users

It can also clear generated media and reports when you ask for it.

## Supported Command

```powershell
python -m scripts.demo_data --mode demo_local reset --include-media --include-reports
```

Use the lighter version if you only want the DB-backed demo state reset:

```powershell
python -m scripts.demo_data --mode demo_local reset
```

## Demo User Seed Only

If you only need to restore the supported demo logins:

```powershell
python -m scripts.demo_data --mode demo_local seed
```

## After Reset

Start the app again:

```powershell
.\start-vigil.ps1 -Mode demo_local
```

Expected demo logins:

- `admin@vigil.com` / `admin123`
- `officer@vigil.com` / `officer123`
- `security@vigil.com` / `security123`

## Safety Note

These reset commands are intentionally guarded for `demo_local`.

Do not use them against customer data unless you deliberately override the guard and understand the consequences.
