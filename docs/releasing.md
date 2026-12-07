# Releasing pi-radar

`VERSION` is the source of truth. While the public interfaces are still evolving in 0.x, use PATCH for bug fixes and MINOR for new features or compatibility changes; document any breaks in the changelog. Starting at 1.0.0, use semantic versioning: bump PATCH for backward-compatible fixes, MINOR for backward-compatible features, and MAJOR for breaking changes. Public interfaces include the command-line options, live JSON fields, and theme contract. Keep theme schema numbering independent of the app version.

1. Edit `VERSION` and add the release notes to `CHANGELOG.md`.
2. Run `node tools/version.cjs` to sync the UI badge, then run the checks in [CONTRIBUTING.md](../CONTRIBUTING.md).
3. Confirm `python3 radar.py --version` matches the version on the dashboard and the standalone gallery. Review the to-be-published tree, including screenshots and notices. For hardware-affecting changes, verify real motion and startup after reboot.
4. Tag the reviewed release commit as `vX.Y.Z` and publish matching release notes after maintainer approval. If publishing the gallery, deploy only the generated static output; never publish a live Pi URL or captured radar data. Do not move an already-published version tag. If it needs a fix, release a new version.

## Automatic theme gallery

The public gallery builds from main. Each pull request is checked without deployment permissions. After a maintainer merges a reviewed theme, GitHub Actions rebuilds the static demo from the same theme bundle and publishes it. The build does not expose a device or collect motion data. If the build fails, fix the check before retrying; the last successful site remains published.

For the first setup, select GitHub Actions as the source in Settings → Pages. The separate gh-pages branch is a static snapshot and is not the source for automatic deployment.
