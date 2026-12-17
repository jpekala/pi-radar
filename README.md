# pi-radar

![pi-radar: local mmWave dashboard for Raspberry Pi](docs/images/pi-radar-banner.svg)

**Try the radar dashboard without buying hardware.**

[**Open the interactive demo →**](https://jpekala.github.io/pi-radar/)

**Featured in RTL-SDR Blog:** [pi-radar: A Live Browser Dashboard for the HLK-LD2450](<https://www.rtl-sdr.com/pi-radar-a-live-browser-dashboard-for-the-hlk-ld2450-24-ghz-mmwave-radar-on-a-raspberry-pi-4/>).

[View the 0.1.0 simulated dashboard animation](docs/images/pi-radar-demo.gif).

**A local dashboard for the HLK-LD2450 motion radar.** A Raspberry Pi 4 reads the sensor over GPIO serial and plots its targets in your browser. The dashboard runs with Python’s standard library. Optional MQTT support adds one dependency.

[Parts list](#amazon-bill-of-materials) · [Quick start](#quick-start) · [Run at boot](#run-at-boot) · [Home Assistant](#home-assistant) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Dashboard

### Meridian and Full Scope

Meridian starts with **one front sensor**. It shows motion, distance, signed speed, and the age of the latest decoded frame. **Quiet** means frames are arriving without moving targets. Waiting for the first frame, stale data, and disconnection are separate states. A still person can go undetected.

![Meridian with simulated Front and Rear targets, coverage wedges and blind areas](docs/images/meridian-dual.png)

Choose **Fullscreen Scope** for a centered instrument and **Exit Full Scope** to return. Shaded wedges show nominal sensor coverage. The grid, rings, and sweep can complete a full circle even where neither module can detect motion. Front and rear tracks are independent observations and cannot establish identity or headcount.

### Appearance gallery

**Appearance** offers Meridian, Classic Scope, Amber Console, Paper Grid, Split Station, and Wall Display. Preview a theme, then apply it to this browser or cancel. Classic Scope remains selectable independently of the Full Scope shortcut.

The four additional layouts are distinct dashboards: **Amber Console** uses distance gauges, **Paper Grid** puts the X/Y table first, **Split Station** puts telemetry in a left rail, and **Wall Display** makes the live count and status readable at a distance.

[Explore the layouts with simulated targets](https://jpekala.github.io/pi-radar/). Open **Config** in the demo to simulate a second module. The demo never connects to a Pi.

Themes are bundled with the application and work offline. To submit a theme for review, see [Contribute a UI theme](CONTRIBUTING.md).


### Rotate the plot

In **Appearance**, choose **Rotate view 90°** to turn the plot clockwise. The coverage, grid, targets, and trails rotate together while labels stay upright. **Reset rotation** restores 0°. The local dashboard saves the angle in this browser; the public demo does not. Rotation does not alter the sensor, measurements, or Raw Data.

### Raw Data

Select **Raw Data** next to **Dashboard** to see the latest decoded radar response as read-only JSON. In dual mode the Front and Rear reports have separate labels. It keeps the original field names and units and does not store or export readings. This is the response the app already receives, not a serial-byte capture.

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

A connected, reporting sensor should show **Quiet** when there are no motion targets. Walk across its view to check that the dot follows you. Press **Ctrl+C** before starting the service below.

## Optional rear radar

For dual mode, add a second matching HLK-LD2450 and a second four-pin harness. Mount it facing the opposite direction. Each module needs its own configured, available hardware UART. Use the documented single-module setup unchanged if you only have one sensor.

With power disconnected, verify the second UART's pin assignment, voltage compatibility, supply capacity and common ground for your particular board and overlay. See the [Raspberry Pi UART documentation](https://www.raspberrypi.com/documentation/computers/configuration.html#configure-uarts). Do not connect two sensor TX outputs to the same Pi RX. The application does not configure boot overlays.

The default rear device is `/dev/ttyAMA3`. For another configured UART, start the app with `python3 -B radar.py --rear-device /dev/YOUR_REAR_UART`, or set `RADAR_REAR_DEVICE` in the service environment file described below. Stop any other reader of that UART first. If both paths resolve to the same device, the app stays in single mode and refuses to enable rear acquisition.

Open the dashboard at its numeric LAN address and select **Config → Dual Radar**. The app saves the setting under `~/.config/pi-radar/dual.json`. Turning it off removes rear data and releases the rear reader. The front keeps reporting when the rear feed stops. **Raw Data** shows each sensor's decoded coordinates before plot rotation. If you use a hostname, start the app with `--origin http://YOUR_HOSTNAME:8080` matching the browser exactly. For systemd, set `RADAR_ORIGIN=http://radar.local:8080` in `~/.config/pi-radar/local.env` before upgrading if you use that hostname. Substitute your hostname and actual dashboard port without a path or slash. An explicit `--origin` overrides this option. Other aliases will no longer serve pages or JSON. Direct IPv4 access remains available. Keep SSH forwarding on the same numeric loopback address and admin port at both ends. Host validation does not authenticate dashboard visitors. Use only on a trusted local network.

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
# Optional, for an already configured second UART
RADAR_REAR_DEVICE=/dev/ttyAMA3
```

Apply changes with `systemctl --user restart pi-radar.service`. View diagnostics with `journalctl --user -u pi-radar.service -n 30 --no-pager`.

## Home Assistant

**Optional MQTT integration.** The dashboard works on its own. For motion in Home Assistant, use an existing local MQTT broker with MQTT discovery enabled in Home Assistant. The optional publisher reads the same decoded snapshots as the dashboard. It opens no serial ports. It publishes motion and availability only. Select TLS on 8883 (recommended) or explicitly allow unencrypted MQTT on 1883. Use this option only on a trusted network with an account restricted to the needed topics.

### Enable local setup

From the checkout on the Pi, install the optional dependency in a virtual environment. On Raspberry Pi OS, install `python3-venv` first if needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-mqtt.txt
```

For a foreground run, stop the existing service first to free the serial ports, then run `.venv/bin/python -B radar.py --mqtt-admin-port 18087`. For the included user service instead, create a dedicated drop-in at `~/.config/systemd/user/pi-radar.service.d/30-mqtt.conf` under your own account. Preserve any existing overrides and use the location of your checkout.

```ini
[Service]
ExecStart=
ExecStart=%h/pi-radar/.venv/bin/python -B %h/pi-radar/radar.py --bind ${RADAR_BIND} --port ${RADAR_PORT} --rear-device ${RADAR_REAR_DEVICE} --mqtt-admin-port 18087
```

Run `systemctl --user daemon-reload` and `systemctl --user restart pi-radar.service`. The extra port listens on the Pi's loopback interface. Choose an unused port distinct from the dashboard port. Match that port at both ends of the tunnel.

The local settings listener also requires an independent admin key. In your private SSH session as the service user, read `$XDG_STATE_HOME/pi-radar/mqtt-admin` (default `~/.local/state/pi-radar/mqtt-admin`). Enter it only in **Unlock MQTT settings** through your verified loopback tunnel. Never share it or put it in a URL. Reload to lock the page. Service startup rotates the key. If the owner-only directory or key cannot be created, controls stay disabled. The dashboard and existing saved publisher run independently. Correct service permissions before restarting.

1. On your computer, open a terminal and run `ssh -N -L 127.0.0.1:18087:127.0.0.1:18087 USER@PI_ADDRESS` using your Pi account and verified SSH host. Keep the terminal open during setup.
2. Open `http://127.0.0.1:18087/#config`. Enter a local broker host such as `broker.local` without a scheme or port. Choose the connection, then enter the username and password. Review the Home Assistant Recorder settings for these sensors before connecting. The history choice acknowledges your settings. It cannot configure Recorder.
3. Click **Connect**. In Home Assistant, check the MQTT device for **Motion**, **Front motion**, and **Rear motion**. Rear is unavailable when Dual Radar is off. Use **Disconnect** to stop publishing. Closing the browser leaves publishing active. By default, restarting Pi Radar clears the login and requires a new connection.

#### Optional reboot reconnect (0.3.1)

**8883 — TLS (recommended)** verifies the broker certificate chain and DNS or IP subject alternative name using TLS 1.2 or newer. There is no fallback to port 1883.

**1883 — Unencrypted** sends the username, password and motion data in cleartext and cannot authenticate the broker. Select this only for a trusted network with a dedicated, restricted account. Acknowledge the warning before connecting or resuming. Remember encrypts the login on disk, but each reconnect still transmits the login without encryption.

**Migration and changes** — Older unmarked logins pause without connecting. Unlock Config, choose a mode, enter fresh credentials, check Remember and select **Replace and connect**. Confirm the saved status and motion entities. To resume a paused login, select its original mode. The encrypted profile binds the mode and address. Changing modes needs a new login. Use Forget to remove an old profile.

In TLS mode the service defaults to system trust. For a dedicated private CA, have the service operator install the public PEM certificate bundle as `mqtt-ca.pem` beside `mqtt-id`, owned by the service user or root and not writable by group or others. Never install a private key there. The dedicated bundle replaces system trust for this connection. Changing or removing it requires explicit replacement of the saved login. Restart or replace the connection after changing trust. The dashboard cannot select arbitrary certificate files.

**Trusted LAN only.** Use a dedicated, restricted account and reserve the broker address.

On a supported Linux host, use **Remember login on this Pi** before connecting. Verify **Saved login enabled** after broker authentication. The first successful login pins the resolved local IP and port. Use a reserved IP. If the address changes, enter the new details, check Remember and choose **Replace and connect**. In TLS mode the original broker name is verified on each connection to the pinned IP. Before downgrading, forget and verify removal of any saved login. Never restore an older active plaintext profile.

- Requires [systemd-creds](https://manpages.debian.org/trixie/systemd/systemd-creds.1.en.html) 256 or later with user credentials, an existing system host key and permission for unattended encryption and decryption. The service must start on boot under the same account with its MQTT admin option and persistent state directory. A version check alone cannot establish support. If the host key is absent, leave saving off. Host key provisioning is a separate administrator decision.
- The login is encrypted for this machine, user and installation ID. Only an encrypted blob and its activation state are stored in the private file beside `mqtt-id` named `mqtt-login`. This protects a copy of that file alone. Anyone controlling the service account, root or a full unencrypted disk image may recover the login. Use a dedicated restricted broker account.
- **Disconnect** pauses automatic reconnect even after a reboot. **Resume saved login** uses the original endpoint. A memory-only connection pauses a saved login. A failed broker replacement leaves the prior encrypted login paused. Network failures retry with increasing delays up to 60 seconds. After authentication rejection wait 30 seconds, then explicitly retry or replace. If the store is unavailable or corrupt, MQTT stays off and the dashboard keeps running.
- **Forget login** stops publishing and removes the local login. Verify **No saved login**. If removal fails, the old login may reconnect on restart. Revoke it at the broker before restarting. Removing a local login does not erase backup copies. Before downgrading, forget it and preserve the installation ID. Otherwise a future upgrade may restore the saved profile. The previous version needs manual login.

4. Optionally install [Pi Radar Card](https://github.com/jpekala/pi-radar-card) through Marketplace using the link in its README. Choose **Front motion** and optionally **Rear motion** in the editor. The card uses Home Assistant entities directly.

The publisher generates an installation ID in `$XDG_STATE_HOME/pi-radar/mqtt-id` (default `~/.local/state/pi-radar/mqtt-id`). Keep the ID on upgrade. Each installation needs a separate state directory. With the default discovery prefix the publisher writes retained discovery to `homeassistant/device/pi_radar_<id>/config`, subscribes to `homeassistant/status`, and publishes non-retained states under `pi-radar/v1/<id>/`. The `motion` topic carries ON or OFF. The `direction` topic reports Front and Rear separately, for example `{"front":"ON","rear":"OFF"}`. Availability is sent under `availability/`.

A healthy stream clears after five seconds of quiet. A stale enabled source makes that direction and combined motion unavailable. The other direction continues reporting. An interruption can take up to the 15-second expiry window to appear. Home Assistant can record motion states under its own history policy.

### Disable or roll back

Disconnect first. Remove only the MQTT drop-in you added or omit the admin flag on the next foreground start. Reload the user manager and restart the service. To revert the app, restore your previous checkout and startup settings, then verify the radar feed. Removing the card is independent of the publisher. If retiring a device permanently, remove its exact retained discovery entry on the broker after disconnecting. Preserve other installations.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| No `/dev/serial0` | Confirm the boot files you edited are on the active boot partition. Check `enable_uart`, the overlay, and that the Pi was rebooted. |
| Permission denied opening the UART | Check the device owner and your session's groups. A new login is required after adding `dialout`. |
| **Connecting** or **Signal lost** | Check 5 V, common ground, crossed TX/RX, hardware UART selection, and baud. Stop other readers of the UART, including a serial login console. The app will not display stale dots. |
| **Quiet**, but no motion targets | Walk across the front of the sensor. Check orientation, obstructions, and mounting. A still person can go undetected; this is not an occupancy or security alarm. |
| Page does not open from another device | Check the Pi’s LAN address, port 8080, and that both devices are on the same home network. |
| Service exits after logout | Check `loginctl show-user "$USER" -p Linger` and the service journal. |

- **Update:** `git pull --ff-only`, run the tests, then restart the user service.
- **Stop:** `systemctl --user disable --now pi-radar.service`.
- **Restore UART settings:** Restore the two preserved boot files only after checking for later changes, re-enable `hciuart.service` only if previously enabled, and reboot. Disabling lingering affects other user services, so leave it alone if anything else needs it.

## Version and contributing

The app version is in the dashboard footer and available with `python3 radar.py --version`. See the [changelog](CHANGELOG.md) and [contribution guidelines](CONTRIBUTING.md).

## Development

```bash
python3 -B -m unittest -v  # parser and synthetic serial tests on Linux
node tests/ui-smoke.cjs         # optional UI tests with synthetic targets
```

`radar.py` parses serial frames and serves the read-only `/api/live` endpoint. `index.html` draws both views with no third-party frontend assets. Slots are sensor-reported observations, not persistent identities. Only short-lived data in memory is used; the app does not record positions.

Inspired by [Stevee87's Arduino ESP32 Radar Project](https://github.com/Stevee87/Arduino-ESP32-Radarproject). This implementation uses Pi GPIO serial and a browser rather than the original Arduino firmware or hotspot. See [Hi-Link's LD2450 documentation](https://hlktech.com/Goods-352.html) for the hardware and frame format.

## License

pi-radar is available under the [MIT License](LICENSE). See [upstream attribution and license](THIRD_PARTY_NOTICES.md) for the project that inspired this build.

To build the standalone, simulated gallery locally from the same app renderer, run node tools/build-gallery.cjs from the repository root and open release-gallery-draft/index.html. The gallery has no connection to a live sensor.

### HTTP resource limits

The dashboard handles up to 16 requests at once. Local MQTT administration has four separate slots. Each connection accepts one request with a three-second idle timeout and an eight-second network deadline. Request lines and individual headers are limited to 4 KiB each and 16 KiB in total. Config accepts 128 bytes and MQTT setup accepts 8 KiB. A busy listener can close new connections. Refresh later and verify status before retrying a change.

### Home Assistant rediscovery

The publisher combines pending Home Assistant startup notifications, spaces rediscovery by five seconds per connection and checks output completion before sending another batch. After six seconds of stalled output it closes that connection and waits three seconds before rebuilding it. Entities can temporarily show unavailable. Recovery samples the current feed again. Keep write access to the Home Assistant status topic limited to Home Assistant.
