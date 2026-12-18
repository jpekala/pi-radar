# Contributing to pi-radar

pi-radar is a local-first Raspberry Pi 4 dashboard for the HLK-LD2450. Keep the runtime lean, offline-capable, and usable without a third-party account. Be respectful and keep reviews focused on the work.

## Report an issue

Include the app version, Pi and sensor model, Raspberry Pi OS, browser, expected and actual behavior, and steps to reproduce. Say whether you tested real hardware or synthetic frames. Share only sanitized logs or sample frames. Never post passwords, keys, home IP addresses, household motion, or screenshots with browser chrome or personal details.

For a security issue, contact the maintainer privately through an available private channel; do not publish sensitive details in an issue or pull request.

## Submit a change

1. Discuss new device support, runtime dependencies, backend routes, or layout mechanics before starting a large change.
2. Create a branch and keep the pull request focused. Explain the change, why it helps, and what you tested. Preserve upstream credit and include the license and attribution for any reused material. Only submit work you have the right to contribute under this project's [MIT license](LICENSE).
3. Update user-facing documentation and tests as appropriate. Use synthetic data for screenshots or new fixtures. The app does not record positions; keep it that way unless the maintainer explicitly approves a different design.
4. Run these checks from the root (use Raspberry Pi OS or Linux for the Python tests):

```sh
python3 -B -m unittest -v
node tools/version.cjs --check
node themes/build.cjs --check
node tests/ui-smoke.cjs
node tools/build-gallery.cjs
```

For dashboard changes, test both desktop and phone widths, keyboard navigation, zero targets, signal loss, and recovery. For serial changes, include a synthetic regression test and note which hardware was actually tested. Open the generated gallery and verify that it still runs without sensor requests.

## Add a theme

Copy a folder under `themes/` to a unique lowercase, hyphenated ID. Match that ID in `theme.json`; reserve `desk` and `scope` for the built-in views. Pick a supported layout (`wide`, `side`, `wall`, `instrument`, `worksheet`, `dispatch`, or `billboard`), plot (`grid` or `scope`), and mode (`light` or `dark`). Keep schema `version: 1` and use six-digit hex colors. Do not include HTML, CSS, scripts, external fonts, or URLs.

Run `node themes/build.cjs` and the checks above. Preview, apply, cancel, and reset the theme in the app before submitting. Include the theme JSON, regenerated HTML, and optionally a synthetic screenshot. New layouts or behaviors go through a separate app-code review. Approval is required before a contribution is bundled.

## Releases

Contributors normally leave version bumps and tags to the maintainer. See [the release checklist](docs/releasing.md).
