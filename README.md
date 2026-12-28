# Dear Gormint

A Python ride tracker with a browser-based HTML, CSS, and JavaScript interface.
Flask serves the frontend and API; the existing Python modules handle ride
recording, impact detection, and local history.

## Features

- Responsive ride dashboard and ride recording UI
- Browser device location, ride route, and GPS-based distance calculation
- Impact detection with the original rule and thresholds
- Ride history persisted as JSON
- Motion and location CSV export
- Ride detail summary and delete flow

## Run the web app

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in a supported mobile browser. Starting a ride asks
for device location and motion permission; GPS fixes and motion samples are
stored with the ride. Geolocation and motion events require localhost or HTTPS.
The web app does not synthesize bumps: if the browser has no motion sensor or
permission is denied, it records no impacts.

The previous Tkinter interface remains available with:

```powershell
python desktop_app.py
```

## Tests

```powershell
python -m unittest discover -s tests -v
```
