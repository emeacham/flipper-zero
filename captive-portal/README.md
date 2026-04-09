# Flipper Zero Captive Portal — Private Event Guest Registration

A self-contained captive portal for the Flipper Zero WiFi Dev Board (ESP32). When guests connect to the Flipper's WiFi access point, this page appears automatically, collecting their email and invitation PIN for a prize drawing.

Built for a private cabin retreat with limited connectivity. Works fully offline (SD card logging) or with real-time forwarding to a web server when an upstream network is available.

---

## Files

| File | Purpose |
|------|---------|
| `index.html` | The captive portal page served by the ESP32 |
| `ap.config.txt` | Evil Portal config for AP+STA mode and webhook forwarding |
| `server.py` | Python web server that receives and stores registrations in real time |
| `PREREQUISITES.md` | Hardware, firmware, and software requirements |

---

## What It Does

1. Guests connect to the Flipper Zero's WiFi access point from their phone or laptop
2. The captive portal page opens automatically (or on first browser navigation)
3. They enter their **email address** and the **unique PIN** printed on their invitation
4. Data is submitted and saved to a log file on the Flipper's SD card
5. A confirmation screen lets them know they're registered
6. After the event, you pull the SD card and process the entries for winner selection

## How It Works

The entire portal is a **single `index.html` file** — HTML, CSS, and JavaScript all inline. This is a hard constraint of the Flipper Zero's ESP32 captive portal: only one file is served.

### Design

- **Resort aesthetic** — dark background, cream card, gold (#c9a96e) accents
- **Pure CSS pine tree logo** — no images or external assets needed
- **Mobile-first** — sized and touch-optimized for phones (420px max-width card)
- **Two states**: registration form and success confirmation

### Form Fields

| Field | Type | Description |
|-------|------|-------------|
| Email Address | `email` | Guest's email, validated client-side |
| Invitation PIN | `text` | Alphanumeric unique ID from their printed invitation |

### Data Submission

The form sends a standard `application/x-www-form-urlencoded` POST request to `/register`:

```
email=guest%40example.com&pin=ABC-1234
```

The portal firmware (Evil Portal, etc.) intercepts this and appends the data to a log file on the SD card. No internet connection is needed — everything stays local on the Flipper.

### Error Handling

The success screen is shown regardless of the server response (load, error, or timeout). This is intentional — the ESP32 may not send a proper HTTP response, and guests should never be stuck on a loading screen at your event.

---

## Setup

### Prerequisites

- Flipper Zero with WiFi Dev Board (ESP32-based)
- A captive portal app installed on the Flipper (e.g., **Evil Portal** from the Momentum or Xtreme firmware app store)
- A microSD card in the Flipper

### Installation

1. Connect your Flipper Zero to your computer (USB or qFlipper)

2. Copy `index.html` to the portal app's directory on the SD card:

   ```
   SD Card/
   └── apps_data/
       └── evil_portal/
           └── index.html
   ```

   > **Note:** The exact path depends on your firmware and portal app. Common locations:
   > - Momentum/Xtreme Evil Portal: `apps_data/evil_portal/`
   > - Marauder portal: `apps_data/esp32_marauder/`
   > - Check your specific app's documentation if unsure

3. On the Flipper, open the portal app and select the HTML file

4. Start the access point — the portal is now live

### Configuring the Access Point Name

Most portal apps let you set the WiFi network name (SSID). Choose something your guests will recognize, for example:

- `Cabin WiFi`
- `Event Registration`
- `Guest Network`

---

## Real-Time Data Forwarding (Optional)

Instead of waiting until after the event to pull the SD card, you can forward registrations to a web server in real time. This requires the ESP32 to run in **AP+STA mode** — it serves the captive portal to guests (AP) while connected to an upstream network (STA) for data forwarding.

### How It Works

```
Guest Phone ──WiFi──▶ ESP32 (Access Point) ──WiFi──▶ Upstream Network
                        │                                  │
                        │  POST /register                  │
                        ▼                                  ▼
                    SD Card log              Laptop running server.py
                    (backup)                 saves to entries.json
```

### Setup

#### 1. Configure the upstream network

Edit `ap.config.txt` with your upstream WiFi credentials and your laptop's IP:

```
STA_SSID=YourHotspotName
STA_PASSWORD=YourHotspotPassword
WEBHOOK_URL=http://192.168.4.100:8080/register
```

Copy it to the Flipper SD card:

```
SD Card/
└── apps_data/
    └── evil_portal/
        ├── index.html
        └── ap.config.txt
```

The upstream network can be a **phone hotspot**, a **travel router**, or any local WiFi — it does not need internet access, just LAN connectivity between the ESP32 and your laptop.

#### 2. Start the receiving server

On your laptop (connected to the same upstream network):

```bash
python3 server.py
```

Options:

```
--port 8080          # default port
--out entries.json   # output file (default: entries.json)
--host 0.0.0.0      # bind address (default: all interfaces)
```

#### 3. Find your laptop's IP

```bash
# macOS
ifconfig | grep "inet " | grep -v 127.0.0.1

# Linux
ip addr | grep "inet " | grep -v 127.0.0.1
```

Put this IP in `ap.config.txt` as the `WEBHOOK_URL` host.

### Server Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/register` | POST | Receives form data from the ESP32 webhook |
| `/status` | GET | Returns server status and entry count |
| `/entries` | GET | Returns all collected entries as JSON |

### Monitoring

While the server runs, each registration prints to your terminal:

```
  [  1] 2026-04-08T18:30:12+00:00  alice@example.com  PIN=INV-0042
  [  2] 2026-04-08T18:31:45+00:00  bob@example.com    PIN=INV-0117
```

Hit `http://<your-ip>:8080/entries` from any browser on the network to see all entries as JSON.

### Offline Fallback

The ESP32 always logs to the SD card regardless of whether the webhook succeeds. If the upstream network drops or the server goes down, no data is lost — the SD card is the source of truth, and the server is a convenience layer.

---

## Collected Data

The portal firmware writes submitted form data to a log file on the SD card (typically `portal-logs.txt` or similar). Each entry contains:

- **email** — the guest's email address
- **pin** — their unique invitation PIN

### Processing for Winner Selection

After the event, pull the SD card and extract the log file. The entries will be in URL-encoded format, one submission per line. You can parse them into JSON for the drawing:

```bash
# Example: convert the log to JSON (adjust filename to match your firmware)
cat portal-logs.txt | python3 -c "
import sys, json, urllib.parse
entries = []
for line in sys.stdin:
    line = line.strip()
    if line and 'email=' in line:
        params = dict(urllib.parse.parse_qsl(line))
        entries.append(params)
print(json.dumps(entries, indent=2))
" > entries.json
```

This produces a clean JSON file like:

```json
[
  { "email": "alice@example.com", "pin": "INV-0042" },
  { "email": "bob@example.com", "pin": "INV-0117" }
]
```

---

## Customization

Everything is in `index.html`. Common tweaks:

| What | Where | Default |
|------|-------|---------|
| Event name | `<h1>` tag in `.header` | "Private Estate Gathering" |
| Subtitle | `<p>` tag in `.header` | "Guest Registration" |
| Welcome message | `.welcome-msg` paragraph | "Welcome to the retreat..." |
| Gold accent color | `--gold` CSS variable | `#c9a96e` |
| Background color | `--darker` CSS variable | `#111` |
| Card background | `--cream` CSS variable | `#faf6f0` |
| Button text | `.btn` element | "Register & Enter Drawing" |
| Success message | `#successView` section | "You're All Set" |
| PIN hint text | `.hint` element | "Located on your printed invitation" |

---

## Technical Notes

- **Zero external dependencies** — no CDN fonts, no images, no JavaScript libraries. Everything renders from the single HTML file.
- **Pure CSS logo** — the pine tree is built from CSS border triangles. Swap it by editing the `.logo` div in the HTML.
- **Form validation** — client-side email regex and required-field checks with inline error messages.
- **Graceful degradation** — the success screen triggers on any POST outcome (success, error, timeout) so guests are never stuck.
- **5-second timeout** — if the ESP32 doesn't respond within 5 seconds, the success screen shows anyway.
- **No cookies or local storage** — nothing is persisted on the guest's device.
