# state · 7 dec 2026

## now
- **Mover in use since 3 dec 2026.** Items sit in `~/Documents/downloads archive/` by month added. Log: `~/.local/tidy/moves.tsv`.
- **Weekly job.** `local.tidy.downloads`, Sunday 11:00, log at `~/Library/Logs/tidy-downloads.log`.
- **Review done.** Three review passes, each finding verified. All confirmed defects are fixed (deep folder check, torrent keep list, log before move, exclusive rename, full-content match, opaque folders, cloud-only folders skipped).
- **Public copy.** Home paths left the plist and `install.sh`. Version, licence, readme and credits added.

## next
- Check the launchd log after a Sunday run.

## blocked on nevil
- The weekly job read Downloads with success on 3 dec 2026. It moved 0 items, so write access to Documents is not proven yet. A second macOS prompt can come at the first real move.

## handoff notes
- The scan hangs on a cloud-only folder if it lists one. The tool skips them now and names them under "not read".
- A folder with `.DS_Store` changes only still counts as old.
- iCloud Drive (`~/Library/Mobile Documents`) can be closed to a sandboxed session. The finder then names it under "not read".
