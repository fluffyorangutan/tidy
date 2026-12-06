# decisions · append only

- **D-1 · 3 dec 2026.** Downloads has no iCloud switch. Old items move into `~/Documents/downloads archive`, which iCloud already syncs. (Nevil: "everything in the downloads folder gets moved which is older than three months".)
- **D-2 · 3 dec 2026.** Old means 90 days with no sign of life: date added, last use and last change are all older. An item with no date added from Spotlight stays.
- **D-3 · 3 dec 2026.** The duplicate finder only reports. Placeholders match by size and name, never by content.
- **D-4 · 3 dec 2026.** The mover runs from `~/.local/tidy/` under launchd, weekly. Nothing recurring runs in Claude.
- **D-5 · 7 dec 2026.** Public copy. No fixed keep names or skip folders in code: keep names go in `keep.txt`, skip folders in `--skip-dir`. The plist holds `__HOME__`; `install.sh` writes the real path. MIT for the whole repo. Version `v1.1` proposed, Nevil to confirm.
