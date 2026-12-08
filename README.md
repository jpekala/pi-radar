# pi-radar

![pi-radar: local mmWave dashboard for Raspberry Pi](docs/images/pi-radar-banner.svg)

**Try the radar dashboard without buying hardware.**

[**Open the interactive demo →**](https://jpekala.github.io/pi-radar/)

**Featured in RTL-SDR Blog:** [pi-radar: A Live Browser Dashboard for the HLK-LD2450](<https://www.rtl-sdr.com/pi-radar-a-live-browser-dashboard-for-the-hlk-ld2450-24-ghz-mmwave-radar-on-a-raspberry-pi-4/>).

![Two simulated targets moving as the dashboard switches between Tracking Desk, Amber Console, and Split Station](docs/images/pi-radar-demo.gif)

**A local dashboard for the HLK-LD2450 motion radar.** A Raspberry Pi 4 reads the sensor over GPIO serial and plots its targets in your browser. No cloud account, database, or Python packages required.

[Parts list](#amazon-bill-of-materials) · [Quick start](#quick-start) · [Run at boot](#run-at-boot) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Dashboard

### Tracking Desk

The default view shows a top-down plot, current target count, distance and signed speed, measured frame rate, and time since the last frame. Switch between meters and feet or turn the short-lived trails off.

![Tracking Desk with a blue room plot and two simulated targets](docs/images/tracking-desk.png)

### Classic Scope

Choose **Fullscreen Scope** for the green instrument view, then **Back to Desk** to return. If the browser does not support fullscreen, the Scope view still works in the tab. The sweep is decorative; the shaded sector shows nominal coverage.

![Classic Scope with green range rings, a decorative sweep and two simulated targets](docs/images/classic-scope.png)

*Both screenshots were rendered from the application with synthetic targets. They do not contain household measurements or network details.*

### Appearance gallery

Open **Appearance** to preview all six looks: Tracking Desk, Classic Scope, Amber Console, Paper Grid, Split Station, and Wall Display. **Apply theme** saves the look on this browser only; **Cancel** keeps the previous selection. **Reset to Tracking Desk** restores the original. The **Fullscreen Scope** shortcut still opens Classic Scope in native fullscreen when the browser allows it. Selecting Classic Scope in Appearance makes it your saved look without automatically entering native fullscreen.

The four additional layouts are distinct dashboards: **Amber Console** uses distance gauges, **Paper Grid** puts the X/Y table first, **Split Station** puts telemetry in a left rail, and **Wall Display** makes the live count and status readable at a distance.

![UI Gallery with Tracking Desk, Classic Scope, and four additional themes](docs/images/ui-gallery.png)

Themes are bundled with the application and work offline. To submit a theme for review, see [Contribute a UI theme](CONTRIBUTING.md).


### Rotate the plot

In **Appearance**, choose **Rotate view 90°** to turn the plot clockwise. The coverage, grid, targets, and trails rotate together while labels stay upright. **Reset rotation** restores 0°. The local dashboard saves the angle in this browser; the public demo does not. Rotation does not alter the sensor, measurements, or Raw Data.

### Raw Data

Select **Raw Data** next to **Dashboard** to see the latest decoded radar response as read-only JSON. It keeps the original field names and units and does not store or export readings. This is the response the app already receives, not a serial-byte capture.

## Amazon bill of materials

| Qty | Part | What we used |
|---:|---|---|
| 1 | [Raspberry Pi 4 Model B](https://www.amazon.com/dp/B07TC2BK1X) | Raspberry Pi 4 Model B. The link is the 4 GB variant. |
| 1 | [JMT Hi-Link HLK-LD2450 radar](https://www.amazon.com/dp/B0CGNMCTRC) | The actual sensor, not the original Arduino project’s RD-03D. |
| 1 | [iUniker Pi 4 case + 20 W USB-C supply](https://www.amazon.com/dp/B0963HHSWK) | Use the 5 V / 4 A bundle, not the case-only listing. |
| 1 | [JST-ZH 1.5 mm harness assortment](https://www.amazon.com/dp/B0DQZP5QD9) | Use one **4-pin** harness. Match the board labels, not the wire colors. |
| 1 | [40-pin GPIO screw-terminal breakout](https://www.amazon.com/dp/B08GKQMC72) | The build uses a screw-terminal breakout for the bare leads. The link is a compatible example, not a verified match for the board pictured in the build. |
| 1 | [32 GB SanDisk microSD card](https://www.amazon.com/dp/B08GY9NYRM) | Boot storage for Raspberry Pi OS. |

**Optional:** [ELEGOO jumper wires](https://www.amazon.com/dp/B01EV70C78) are not needed when connecting the harness leads directly to screw terminals. A [USB microSD reader](https://www.amazon.com/dp/B006T9B6R2) is only for flashing the card if your computer doesn’t have a reader.

## Quick start

**What you need:** Raspberry Pi 4, Raspberry Pi OS with Python 3 and Git, HLK-LD2450 module, a suitable harness or jumper wires, and a stable Pi power supply. The documented setup uses the Pi 4's 40-pin header and the LD2450's default **256000 baud, 8N1**. Other boards and sensor models are not covered by this guide.

### 1. Wire the sensor

Shut down and unplug the Pi before wiring. Use **physical header numbers** and the labels printed on the module; harness colors vary.

| Pi 4 physical pin | Pi signal | LD2450 terminal |
| --- | --- | --- |
| 2 | 5 V power | 5V |
| 6 | Ground | GND |
| 8 | GPIO14 / TXD | RX |
| 10 | GPIO15 / RXD | TX |

Check that all four connections are secure and no bare strands bridge terminals. The module uses a 5 V supply and 3.3 V serial signals. Do not put 5 V on a Pi GPIO signal pin.

### 2. Give the GPIO header a hardware UART

On Raspberry Pi OS with boot files in `/boot/firmware`, back up both files first:

```bash
backup="$HOME/radar-boot-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -m 700 "$backup"
sudo cp /boot/firmware/config.txt /boot/firmware/cmdline.txt "$backup/"
```

1. Open `sudoedit /boot/firmware/config.txt`. In the final `[all]` section, set `enable_uart=1` and add `dtoverlay=disable-bt`. If the file already assigns a UART or has a Bluetooth overlay, reconcile the existing assignment rather than adding a competing setting. **This method disables onboard Bluetooth.**
2. Open `sudoedit /boot/firmware/cmdline.txt`. Remove only the serial console argument if present, usually `console=serial0,115200` or `console=ttyS0,115200`. Leave `console=tty1` and all other arguments intact. Keep the file on **one line**.
3. If `systemctl list-unit-files hciuart.service` shows an installed service, run `sudo systemctl disable hciuart.service` so it does not try to initialize Bluetooth on the reassigned UART.
4. Reboot the Pi, then run:

```bash
readlink -f /dev/serial0
ls -l /dev/serial0 "$(readlink -f /dev/serial0)"
id -nG
```

The documented Pi 4 setup resolves to `/dev/ttyAMA0`. If the device belongs to `dialout` and your user is not in that group, run `sudo usermod -aG dialout "$USER"`, then log out and back in. Do not run the app as root to work around device permissions. See the [Raspberry Pi UART guide](https://www.raspberrypi.com/documentation/computers/configuration.html#configure-uarts) for other configurations.

### 3. Download, test, and run

If Git is missing on Raspberry Pi OS, install the prerequisites first with `sudo apt update && sudo apt install git python3`.

Clone the repository to your Pi:

```bash
git clone https://github.com/jpekala/pi-radar.git "$HOME/pi-radar"
cd "$HOME/pi-radar"
python3 -B -m unittest -v
python3 -B radar.py
```

From a phone or computer on the same home network, open `http://PI_ADDRESS:8080/`. Run `hostname -I` on the Pi to find its LAN address. The app listens on `0.0.0.0:8080` by default; use the Pi’s actual address in your browser.

The sensor should show **Receiving** even when nobody is moving. Walk across its view to check that the dot follows you. Press **Ctrl+C** before starting the service below.

## Run at boot

The included systemd **user** service runs without root, listens on `0.0.0.0:8080` by default, and expects the checkout in `~/pi-radar`. Log in as the runtime user rather than running these commands with sudo.

```bash
cd "$HOME/pi-radar"
install -Dm644 pi-radar.service "$HOME/.config/systemd/user/pi-radar.service"
systemctl --user daemon-reload
systemctl --user enable --now pi-radar.service
systemctl --user status pi-radar.service
```

To run before login and stay running after logout, enable lingering with `loginctl enable-linger "$USER"`. If authorization is required, a local administrator can run `sudo loginctl enable-linger "$USER"`.

If you want to override the address or port, create `~/.config/pi-radar/local.env` outside Git. Example values below must be adjusted for your installation:

```ini
RADAR_BIND=0.0.0.0
RADAR_PORT=8080
```

Apply changes with `systemctl --user restart pi-radar.service`. View diagnostics with `journalctl --user -u pi-radar.service -n 30 --no-pager`.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| No `/dev/serial0` | Confirm the boot files you edited are on the active boot partition. Check `enable_uart`, the overlay, and that the Pi was rebooted. |
| Permission denied opening the UART | Check the device owner and your session's groups. A new login is required after adding `dialout`. |
| **Connecting** or **Signal lost** | Check 5 V, common ground, crossed TX/RX, hardware UART selection, and baud. Stop other readers of the UART, including a serial login console. The app will not display stale dots. |
| **Receiving**, but zero targets | Walk across the front of the sensor. Check orientation, obstructions, and mounting. A still person can go undetected; this is not an occupancy or security alarm. |
| Page does not open from another device | Check the Pi’s LAN address, port 8080, and that both devices are on the same home network. |
| Service exits after logout | Check `loginctl show-user "$USER" -p Linger` and the service journal. |

- **Update:** `git pull --ff-only`, run the tests, then restart the user service.
- **Stop:** `systemctl --user disable --now pi-radar.service`.
- **Restore UART settings:** Restore the two preserved boot files only after checking for later changes, re-enable `hciuart.service` only if previously enabled, and reboot. Disabling lingering affects other user services, so leave it alone if anything else needs it.

## Version and contributing

The app version is in the dashboard footer and available with `python3 radar.py --version`. See the [changelog](CHANGELOG.md) and [contribution guidelines](CONTRIBUTING.md).

## Development

```bash
python3 -B -m unittest -v  # frame parser and manufacturer example
node ui-smoke.cjs         # optional UI tests with synthetic targets
```

`radar.py` parses serial frames and serves the read-only `/api/live` endpoint. `index.html` draws both views with no third-party frontend assets. Slots are sensor-reported observations, not persistent identities. Only short-lived data in memory is used; the app does not record positions.

Inspired by [Stevee87's Arduino ESP32 Radar Project](https://github.com/Stevee87/Arduino-ESP32-Radarproject). This implementation uses Pi GPIO serial and a browser rather than the original Arduino firmware or hotspot. See [Hi-Link's LD2450 documentation](https://hlktech.com/Goods-352.html) for the hardware and frame format.

## License

pi-radar is available under the [MIT License](LICENSE). See [upstream attribution and license](THIRD_PARTY_NOTICES.md) for the project that inspired this build.

To build the standalone, simulated gallery locally from the same app renderer, run node tools/build-gallery.cjs from the repository root and open release-gallery-draft/index.html. The gallery has no connection to a live sensor.
