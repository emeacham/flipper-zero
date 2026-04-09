# Prerequisites — Flipper Zero Captive Portal

Everything you need before deploying the captive portal. This covers hardware, firmware, and the software running on the ESP32 dev board.

---

## Hardware

### Flipper Zero

The base unit. Any hardware revision works — the Flipper itself manages the SD card and launches the portal app, but the actual WiFi work is done by the attached dev board.

- [Flipper Zero](https://flipperzero.one) — the official device
- A **microSD card** inserted in the Flipper (required for storing the HTML file and captured data)

### WiFi Dev Board (Required)

The Flipper Zero has no built-in WiFi. You need an ESP32-based dev board that connects to the Flipper's GPIO header. This is what creates the access point and serves the captive portal.

| Board | Chip | Notes |
|-------|------|-------|
| **Flipper Zero WiFi Dev Board** (official) | ESP32-S2 | Plugs directly into GPIO. Officially supported. Most common choice. |
| **Flipper Zero WiFi Dev Board v2** | ESP32-S3 | Updated revision with S3 chip. Faster, more RAM. Drop-in replacement. |
| **ESP32-WROOM DevKit** (generic) | ESP32-WROOM-32 | Requires wiring to Flipper GPIO (UART TX/RX, GND, 3.3V). Cheaper but less convenient. |
| **ESP32-S2 Mini / Lolin S2** | ESP32-S2 | Third-party S2 boards. Same chip as the official board. Needs manual wiring. |
| **ESP32-S3 DevKitC** (generic) | ESP32-S3 | Works with appropriate firmware builds. Manual wiring required. |

> **Recommendation:** The official Flipper WiFi Dev Board (v1 or v2) is the path of least resistance — no wiring, no pin mapping, firmware images built specifically for it.

### For Real-Time Forwarding (Optional)

If you want to use `server.py` to receive registrations in real time (instead of pulling the SD card after the event), you also need:

- A **laptop** or any device that can run Python 3 (Raspberry Pi, etc.)
- An **upstream WiFi network** for the ESP32 to station-connect to — this can be:
  - A phone hotspot
  - A portable travel router
  - Any local WiFi access point (internet access is **not** required — just LAN connectivity)

---

## Firmware — Flipper Zero Side

The Flipper Zero itself needs firmware that includes a captive portal app. Stock firmware does not ship with one — you need a third-party firmware or a sideloaded app.

### Third-Party Firmware (Recommended)

These are full firmware replacements that include Evil Portal and other WiFi tools pre-installed.

| Firmware | Evil Portal Included | Notes |
|----------|---------------------|-------|
| **Momentum** | Yes (app hub) | Active development. Stable. Most popular choice. Install Evil Portal from the app hub. |
| **Xtreme** | Yes (app hub) | Fork of Momentum. Also includes the app hub. |
| **RogueMaster** | Yes (built-in) | Includes many extra apps by default. Larger install. |
| **Unleashed** | Sideload | Clean and stable. Evil Portal can be installed manually as a `.fap` app. |

> **Recommendation:** Momentum firmware with Evil Portal installed from its built-in app hub. Straightforward, well-documented, actively maintained.

### Installing Third-Party Firmware

1. Download the firmware from its GitHub releases page
2. Use **qFlipper** (desktop app) or the **Flipper Mobile App** to flash it
3. Install Evil Portal from the firmware's app hub (if not pre-installed)

### Stock Firmware

The official Flipper Zero firmware does not include Evil Portal. You would need to:
1. Compile the Evil Portal `.fap` yourself from source
2. Copy it to `apps/GPIO/` on the SD card

This is not recommended unless you have a specific reason to stay on stock.

---

## Firmware — ESP32 Dev Board Side

The ESP32 dev board has its own firmware, separate from the Flipper. It must be flashed with firmware that supports captive portal functionality.

### Compatible ESP32 Firmware

| Firmware | Portal Support | AP+STA | Notes |
|----------|---------------|--------|-------|
| **Evil Portal ESP32** | Full | Yes | Purpose-built for the Evil Portal Flipper app. Recommended. |
| **ESP32 Marauder** | Yes (portal module) | Yes | Full-featured WiFi toolkit. Portal is one of many features. Heavier. |
| **FZ-Wifi-Marauder** | Yes | Yes | Marauder fork specifically for the Flipper WiFi dev board. |

> **Recommendation:** The **Evil Portal ESP32** firmware — it does one thing and does it well. Less overhead than Marauder if you only need the captive portal.

### Flashing the ESP32

The ESP32 dev board needs to be flashed separately from the Flipper:

**Option A — From the Flipper itself:**
Some firmware (Momentum, Xtreme) include a built-in ESP32 flasher app:
1. On the Flipper, go to **GPIO → ESP Flasher**
2. Select the Evil Portal firmware binary
3. Flash — the Flipper handles the rest over the GPIO connection

**Option B — From a computer via USB:**
1. Connect the ESP32 dev board directly to your computer via USB
2. Use [esptool.py](https://github.com/espressif/esptool) or the [ESP Web Flasher](https://esp.huhn.me/):
   ```bash
   pip install esptool
   esptool.py --port /dev/cu.usbmodem* write_flash 0x0 evil_portal_esp32.bin
   ```
3. Reconnect the dev board to the Flipper

> **Note:** When flashing via USB, the dev board must be disconnected from the Flipper. Some boards require holding the BOOT button while connecting USB to enter flash mode.

---

## Software — Laptop Side (Optional)

Only needed if you're using real-time data forwarding.

| Requirement | Version | Purpose |
|-------------|---------|---------|
| **Python 3** | 3.7+ | Runs `server.py`. No third-party packages required — stdlib only. |

Verify Python is installed:

```bash
python3 --version
```

That's it. The server uses only the Python standard library (`http.server`, `json`, `urllib.parse`, `threading`).

---

## SD Card File Layout

After setup, your Flipper's SD card should look like this:

```
SD Card/
├── apps/
│   └── GPIO/
│       └── evil_portal.fap         ← the app (if sideloaded)
└── apps_data/
    └── evil_portal/
        ├── index.html              ← captive portal page (this project)
        ├── ap.config.txt           ← AP+STA and webhook config (this project)
        └── logs/
            └── portal-logs.txt     ← captured data (created at runtime)
```

> **Paths may vary** slightly depending on firmware and app version. Check the Evil Portal app's documentation or GitHub repo if files aren't being detected.

---

## Quick Compatibility Check

Before heading to the event, verify everything works:

1. **Flipper powers on** and shows the third-party firmware splash screen
2. **Evil Portal app** appears in the GPIO apps menu
3. **ESP32 dev board** is recognized — Evil Portal shows "Board Connected" or similar
4. **Select `index.html`** — the app should let you pick it from the SD card
5. **Start the AP** — connect a phone to the WiFi network and confirm the portal loads
6. **Check the log file** — submit a test entry and verify it appears in `portal-logs.txt`
7. **(Optional) Test forwarding** — start `server.py` on your laptop, configure AP+STA, and confirm entries arrive in real time

If all seven steps pass, you're ready to deploy.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Evil Portal app not in menu | Not installed | Install from app hub or sideload the `.fap` |
| "Board not connected" | ESP32 not flashed or not seated | Reflash ESP32 firmware; reseat the dev board on GPIO |
| Portal page doesn't load | `index.html` in wrong path | Check your app's expected SD card path |
| Blank page loads | HTML too large or malformed | Ensure the file is under ~20KB; validate HTML |
| Form submits but no log file | Firmware doesn't support POST logging | Verify ESP32 firmware is Evil Portal (not stock AT firmware) |
| AP+STA won't connect upstream | Wrong credentials in config | Double-check `STA_SSID` and `STA_PASSWORD` in `ap.config.txt` |
| Server not receiving data | Wrong IP or port in webhook URL | Run `ifconfig`/`ip addr`, confirm laptop IP matches config |
