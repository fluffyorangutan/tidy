# tidy · anchor

**What it is.** Two small tools that keep a Mac disk from filling up. Started 3 dec 2026.

## the tools
- **`move_old_downloads.py`** · moves top-level items of `~/Downloads` that are older than 90 days into `~/Documents/downloads archive/<year-month>/`. Documents is in iCloud, so macOS can free the local copy. Never deletes. Never overwrites. Keeps torrent folders that a qBittorrent config names, downloads in progress, and folders with a change inside. Logs every move in `~/.local/tidy/moves.tsv` before it happens. More names to keep go in `~/.local/tidy/keep.txt`, one per line. `--dry-run` shows the plan. `--undo` moves items back.
- **`find_duplicates.py`** · read only. Writes `reports/duplicates_<date>.md`. Never opens an iCloud placeholder (that would download it). `--skip-dir` leaves a folder name out.
- **`local.tidy.downloads.plist`** · the launchd job, with `__HOME__` in place of the home folder. `install.sh` fills it in. Runs the mover each Sunday at 11:00.

## rules
- **Nothing here deletes a file.** A delete is the owner's own action, from the report.
- **The live copy** of the mover is `~/.local/tidy/move_old_downloads.py`. launchd cannot run a script from `~/Documents`. After an edit, run `./install.sh`.
- **System python only** (`/usr/bin/python3`, 3.9). No packages.
- **Reports hold private file names.** `reports/` is not in git.
- **One version source.** `VERSION` at the root. Both tools print it at the end of `--help`.

Read `STATE.md` next.
