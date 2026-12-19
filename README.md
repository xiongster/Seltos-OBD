# Seltos Connect

A read-only Android OBD-II dashboard for the **Kia Seltos**, with a built-in **Fuel Log**.
Plug an ELM327 Bluetooth adapter into the car and get live gauges, a health check, trip and mileage tracking,
and a log of every fill-up with real km/L worked out from your pump receipts.

**Android 8+ (arm64)** · **any ELM327 Bluetooth Classic adapter** · **read-only: never writes to the car**

## Fuel Log (Trips → Fuel Log)

Log each fill-up: date, odometer, litres, price per litre (or total paid), and whether you filled to full.

- **Real mileage, full tank to full tank.** The only accurate way to measure fuel economy at the pump. Part-fills
  count towards the next full tank, and a fill-up you forgot to log can be marked so one gap doesn't spoil the averages.
- **Summary:** average and last-tank km/L, cost per km, this month's spend, estimated range on a full tank.
- **Chart** of km/L for each of your last tanks, **spend by month**, and a full history you can **edit or delete**.
- **CSV export and import** (open it in Excel or Sheets; fill-ups already in the log are skipped on import).
- **Typo guard:** a stretch that works out to an impossible km/L is flagged "Check the numbers" and left out of the averages.
- **Talks to the live dashboard.** The odometer you enter updates the app's odometer, and a full fill-up resets the
  fuel gauge. If the app was connected for the whole stretch (it checks this against your odometer), the pump's litres
  are also used to correct the app's own fuel estimate, so trip fuel and cost get more accurate over time.

Your fuel log is stored on the phone next to your trips (`fuel_log.json`) and is never sent anywhere.

## Seltos notes

- Pick your engine in **My Car → Car settings**: 1.5 petrol (manual / IVT), 1.5 Turbo GDi (DCT), 1.5 CRDi diesel (manual / automatic).
  The choice sets engine size and fuel type for the fuel estimates. Set today's petrol/diesel price there too.
- **Standard OBD-II data** (speed, RPM, temperatures, load, fault codes, and so on) works on any OBD-II car.
- **Fuel level and odometer:** many cars don't report these over standard OBD. If the Seltos doesn't, enter them once
  (or just log a fill-up) and the app keeps them up to date. This has not been tested on a real Seltos yet.
- **Diesel:** diesel engines burn lean, so the app's fuel *estimate* is rougher than for petrol until a few fill-ups
  have corrected it. The Fuel Log's km/L does not depend on this: it comes straight from your pump and odometer.
- **Experimental → Under the Hood / Hidden Data** were built for VW-group engine computers and are unlikely to work on a Kia.
- **Photos:** the car picture is a placeholder. To use your own, add `static/seltos-<colour-id>.jpg`
  (for example `seltos-imperial-blue.jpg`); the colour ids are in `cars/seltos.json`.

## Get started

1. Build the APK (see **[myreadme.md](myreadme.md)**: Android Studio or Gradle, JDK 17). Remember that the Python files
   at the repository root are copied into the app by `copyDashboard` in `android/app/build.gradle.kts`.
2. Install it. Plug the adapter into the OBD port under the dashboard, switch the ignition on, and pair it in
   Android's Bluetooth settings (PIN usually `1234` or `0000`).
3. Open **Seltos OBD**, allow Bluetooth and notifications.

### Try it on a laptop (no car needed)

```
python -m venv .venv
.venv/bin/pip install obd==0.7.3 pyserial==3.5 numpy        # Windows: .venv\Scripts\pip ...
.venv/bin/python obd_dashboard.py --demo                     # then open http://127.0.0.1:8327
```
With a real adapter: `obd_dashboard.py --port COM5` (Windows) or `--port /dev/cu.OBDII` (Mac).

## How it fits together

| Part | Where | Does |
| --- | --- | --- |
| Bluetooth link, service, Android Auto | `android/app/src/main/java/com/carobd/kushaq/` | Connects to the adapter, runs in the background, car-screen tiles, widgets |
| OBD engine | `obd_dashboard.py`, `cars.py`, `trips.py` | Decodes readings, trips, fuel estimate, local web API on `127.0.0.1:8327` (runs inside the app via Chaquopy) |
| **Fuel Log** | `fuel_log.py` + the `/api/fuel…` routes in `obd_dashboard.py` + the *Fuel Log* tab in `dashboard.html` | Fill-up storage, full-to-full mileage maths, CSV |
| Screen | `dashboard.html` | The whole UI (no build step) |
| Car profile | `cars/seltos.json` | Engine variants, tank size, fuel price, colours |

(The Java package keeps its original name `com.carobd.kushaq` internally; the installed app id is `com.carobd.seltos`.)

## Credits and licence

Built on [Skoda-Kushaq-Connect](https://github.com/Deep0902/Skoda-Kushaq-Connect) by Deep0902, which is based on
[CAR OBD Dashboard AI](https://github.com/navyansh1/CAR-OBD-Dashboard-AI) by Navyansh Kothari, and uses
[python-OBD](https://github.com/brendan-w/python-OBD). MIT licensed, see `LICENSE`.

Use at your own risk. Don't look at the phone while driving.
