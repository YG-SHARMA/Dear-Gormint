# Dear Gormint

**Turn rough rides into a record.** Dear Gormint is a mobile-friendly ride
tracker that uses your device's GPS and motion sensors to log routes, detect
impacts, and keep a ride history you can review and export.

## What it does

- Records ride duration, GPS route, and distance.
- Detects impacts from real device motion samples using the project's
  motorcycle impact rules.
- Summarizes detected events and estimated protest totals.
- Saves ride history and motion/location CSV files locally.
- Lets you review, export, and delete saved rides from the dashboard.

The app does not invent impact events. If motion sensors are unavailable or
permission is denied, no motion samples or impacts are recorded.

## Run locally

Requires Python 3.10 or newer.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000> in a supported mobile browser. Location and motion
access require a secure context: use `localhost` during local development, or
HTTPS after deployment. Your browser may ask you to grant sensor permissions
when you start a ride.

Ride data is stored outside the repository. By default, the app uses the
current user's local application-data directory. Set `DEARGORMINT_DATA_DIR` to
choose a different directory:

```powershell
$env:DEARGORMINT_DATA_DIR = "C:\path\to\deargormint-data"
python app.py
```

The original desktop interface is also available with:

```powershell
python desktop_app.py
```

## Deploy

The included `Procfile` runs the Flask application with Gunicorn, listening on
the port supplied by the hosting platform. Connect the GitHub repository to a
Python-compatible host that supports Procfiles, or configure:

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `gunicorn --workers 1 --bind 0.0.0.0:$PORT "app:create_app()"`
- **Health check:** `/api/status`
- **Python:** 3.10 or newer

Set `DEARGORMINT_DATA_DIR` to a writable, persistent volume on the host. Without
a persistent volume, ride history may be lost when the host restarts or
redeploys. This app stores history in local JSON files and is intended to run
as a single instance with one Gunicorn worker; it is not designed for
multi-instance or multi-worker deployments.

> **Privacy and access:** ride history includes precise location data, and the
> app currently has no login or access control. Do not expose a deployment to
> the public internet with real ride data. Use a private deployment or put it
> behind an authenticated access-control layer.

## Development

Run the test suite with:

```powershell
python -m unittest discover -s tests -v
```
