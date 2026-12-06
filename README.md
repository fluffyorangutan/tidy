# tidy

Two small Python tools for a Mac. They keep the disk from filling up. Nothing here deletes a file.

| tool | what it does |
|---|---|
| `move_old_downloads.py` | moves top-level items of `~/Downloads` older than 90 days into `~/Documents/downloads archive/<year-month>/` · Documents in iCloud lets macOS free the local copy |
| `find_duplicates.py` | read only · writes a report of duplicate folders and files in Downloads, Documents, Desktop and iCloud Drive to `reports/duplicates_<date>.md` |
| `local.tidy.downloads.plist` | launchd job · runs the mover each Sunday at 11:00 |
| `install.sh` | copies the mover to `~/.local/tidy/`, builds a small app for folder access, loads the job |

## needs
- macOS with Spotlight on (the mover reads date added and last used from `mdls`)
- `/usr/bin/python3` (3.9 or later) · no packages
- zsh for `install.sh`

## run
```
git clone https://github.com/fluffyorangutan/tidy
cd tidy
/usr/bin/python3 move_old_downloads.py --dry-run     # show the plan, move nothing
/usr/bin/python3 move_old_downloads.py               # move
/usr/bin/python3 move_old_downloads.py --undo        # move logged items back
/usr/bin/python3 find_duplicates.py                  # write the duplicate report
./install.sh                                         # weekly job
```

## mover rules
- An item stays on any doubt: no date added, a download in progress, a change inside a folder, a link, an error.
- Names to keep go in `~/.local/tidy/keep.txt`, one per line. Folders a qBittorrent config names stay too.
- Every move is logged in `~/.local/tidy/moves.tsv` before it happens. The rename never replaces a file.
- `--days` sets the age. Under 7 is refused.

## duplicate rules
- A file in iCloud that is not on the Mac is never opened. It matches by size and name only, marked `likely`.
- Files on the Mac match only on the same full content (sha256), marked `sure`.
- `--skip-dir NAME` leaves a folder name out. `--min-file-mb` and `--min-folder-mb` set the size floor.
- The report holds your own file names. `reports/` is in `.gitignore`.

## first run
macOS asks once for Downloads and Documents access for the app `tidy downloads.app`. Allow it.

## version
The version is in `VERSION`. Both tools print it at the end of `--help`.

## licence
MIT for all files, code and docs · see `LICENSE` and `LICENSES/MIT.txt`. Credits in `CREDITS.md`.
