# Changelog

## 0.3.2

- MQTT now defaults to TLS on port 8883 with broker certificate verification. There is no automatic fallback to plaintext. For a private CA, install the public CA bundle separately as described in the README.
- Unencrypted MQTT on port 1883 remains available for trusted networks and requires explicit acknowledgment. A login saved before this update stays paused until you unlock Config and re-enter it with your chosen transport. Keep the installation ID to retain your Home Assistant entities.
- Make MQTT administration require an independent key, limit discovery refresh and HTTP request resources, and allow only the configured dashboard HTTP authorities.
- Pi Radar Card is installed separately. This release does not change Home Assistant catalog availability.

## 0.3.1

- **Trusted LAN only.** MQTT sends credentials in plaintext and cannot verify the broker. Automatic reconnect sends them again without prompting. Reserve the broker address and use a dedicated account with limited permissions.
- Choose **Remember login on this Pi** in local Config to reconnect MQTT automatically after a service restart or reboot. By default, the login stays in memory and expires when Pi Radar stops.
- Saved logins require systemd 256 or newer, a provisioned host key and permission to decrypt without a prompt. Pi Radar never falls back to saving plaintext. Anyone with control of the service account, root access or a full disk copy may recover the login.
- **Disconnect** pauses automatic reconnect across restarts. **Resume saved login** reconnects to the saved address. To change credentials or the broker address, choose **Replace and connect**. After **Forget login**, verify **No saved login**. If removal fails, the old login may reconnect after restart. Revoke it at the broker before restarting. Deleting the local copy does not erase backups.
- Network outages trigger automatic retries. If the broker rejects the login, retries stop until you explicitly retry or replace it.
- Before downgrading, choose **Forget login** and verify **No saved login**. Earlier versions require a manual login.

## 0.3.0

- Add optional Home Assistant MQTT discovery for combined, front and rear motion. The publisher reads the dashboard snapshot feed and requires a local broker login per session.
- Keep separate device identifiers across installations. A stale feed makes its own sensor and combined motion unavailable.
- Existing installations keep their settings. MQTT is off by default. The optional Pi Radar Card installs separately.

## 0.2.0

- Add an optional rear HLK-LD2450 on its own UART. Single radar remains the default. Config persists the Dual Radar setting.
- Add the Meridian dashboard and Full Scope with separate Front and Rear coverage, status, tracks and read-only decoded reports. Rotation affects the display only.
- Preserve the front snapshot at `/api/live` with an additional status field. Add `/api/dual` for both feeds. Existing front fields and theme schema remain compatible.
- The default layout changes from Tracking Desk to Meridian. Fullscreen Scope now opens Meridian Full Scope. Classic Scope remains available in Appearance.
- The standalone gallery simulates both configurations without storing settings or requesting sensor data.

## 0.1.0 (first public release)

- Raspberry Pi 4 GPIO reader and local dashboard for HLK-LD2450 motion targets.
- Tracking Desk, Classic Scope, and four additional dashboard layouts.
- Read-only decoded radar JSON and a standalone gallery using simulated targets.
- Wiring, installation, boot service, troubleshooting, and contributor guides.
