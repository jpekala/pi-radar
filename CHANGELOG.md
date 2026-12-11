# Changelog

## 0.2.0 (unreleased)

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
