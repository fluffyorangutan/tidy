#!/usr/bin/python3
"""Move old items out of ~/Downloads into ~/Documents/downloads archive.

Rules:
- Only top-level items of ~/Downloads are judged. A folder moves as one piece.
- An item is old when nothing in it shows life for --days (default 90):
  date added, last use, and the last change of every file and folder inside.
- On any doubt the item stays (no date from Spotlight, a folder too big to
  check, an error, a download in progress, a torrent save path, a keep name).
- Nothing is deleted. Nothing is overwritten (the rename is exclusive).
- Every move is written to a log BEFORE it happens: ~/.local/tidy/moves.tsv
- --dry-run prints the plan and moves nothing.
- --undo moves every logged item back, when its old place is free.

Works on Python 3.9 (the system python), no extra packages.
"""
import argparse
import ctypes
import datetime as dt
import errno
import json
import os
import re
import subprocess
import sys

HOME = os.path.expanduser("~")
SRC = os.path.join(HOME, "Downloads")
DEST = os.path.join(HOME, "Documents", "downloads archive")
STATE_DIR = os.path.join(HOME, ".local", "tidy")
LOG_PATH = os.path.join(STATE_DIR, "moves.tsv")
KEEP_PATH = os.path.join(STATE_DIR, "keep.txt")   # one top-level name per line
WALK_CAP = 50000

# Downloads that a browser or app still writes.
PARTIAL_EXT = (".crdownload", ".download", ".part", ".partial", ".opdownload",
               ".tmp", ".aria2", ".!qb")
SKIP_NAMES = {".DS_Store", ".localized", "Icon\r"}
# Names that always stay. Add your own in keep.txt.
KEEP_DEFAULT = set()
# Torrent save folders. qBittorrent seeds from them; a move breaks every torrent.
# Any Downloads folder that a qBittorrent config names stays.
TORRENT_CONFIGS = (
    os.path.join(HOME, "Library", "Application Support", "qBittorrent", "qBittorrent.ini"),
    os.path.join(HOME, "Library", "Preferences", "qBittorrent", "qBittorrent.ini"),
    os.path.join(HOME, ".config", "qBittorrent", "qBittorrent.ini"),
)


def version():
    """The one line of the VERSION file next to this script, or ''."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "VERSION"), encoding="utf-8") as f:
            return f.readline().strip()
    except OSError:
        return ""


def keep_names():
    names = set(KEEP_DEFAULT)
    try:
        with open(KEEP_PATH, encoding="utf-8") as f:
            names.update(line.strip() for line in f if line.strip())
    except OSError:
        pass
    # Any top-level Downloads item that a torrent config names.
    for cfg in TORRENT_CONFIGS:
        try:
            with open(cfg, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for m in re.finditer(r"/Downloads/([^/\r\n\"]+)", text):
            names.add(m.group(1))
    return names


def parse_mdls_date(text):
    text = text.strip()
    if not text or text == "(null)":
        return None
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S %z").timestamp()
    except ValueError:
        return None


def spotlight_dates(path):
    """Return (date added, last used) as timestamps, or None for each.

    mdls -raw prints the values in attribute-name order, split by NUL.
    kMDItemDateAdded sorts before kMDItemLastUsedDate.
    """
    try:
        out = subprocess.run(
            ["/usr/bin/mdls", "-raw", "-name", "kMDItemDateAdded",
             "-name", "kMDItemLastUsedDate", path],
            capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None, None
    parts = out.split("\0")
    added = parse_mdls_date(parts[0]) if len(parts) > 0 else None
    used = parse_mdls_date(parts[1]) if len(parts) > 1 else None
    return added, used


def stat_stamp(st):
    return max(st.st_mtime, st.st_ctime, getattr(st, "st_birthtime", 0))


def tree_is_quiet(path, cutoff):
    """True when no file or folder inside changed after cutoff. lstat only.

    Returns False on the first new entry, on any error, and when the folder
    is too big to check. False means: keep the folder.
    """
    seen = 0

    def fail(err):
        raise err

    try:
        for root, dirs, files in os.walk(path, onerror=fail, followlinks=False):
            for name in dirs + files:
                if name == ".DS_Store":
                    continue  # Finder writes these when a folder is only looked at
                seen += 1
                if seen > WALK_CAP:
                    return False
                if stat_stamp(os.lstat(os.path.join(root, name))) >= cutoff:
                    return False
    except OSError:
        return False
    return True


def is_partial(name, siblings):
    low = name.lower()
    if low.endswith(PARTIAL_EXT):
        return True
    if low.startswith("unconfirmed ") or low.startswith(".com.google.chrome"):
        return True
    # "film.mkv" stays while "film.mkv.aria2" or "film.mkv.part" sits next to it.
    for ext in PARTIAL_EXT:
        if (low + ext) in siblings:
            return True
    return False


def plan(days):
    """Return (moves, kept) where kept maps a reason to a count."""
    cutoff = dt.datetime.now().timestamp() - days * 86400
    keep = keep_names()
    names = sorted(os.listdir(SRC))
    siblings = set(n.lower() for n in names)
    moves, kept = [], {}

    def stay(reason):
        kept[reason] = kept.get(reason, 0) + 1

    for name in names:
        path = os.path.join(SRC, name)
        if name in SKIP_NAMES or name.startswith("."):
            continue
        if name in keep:
            stay("keep list")
            continue
        try:
            st = os.lstat(path)
        except OSError:
            stay("error")
            continue
        if os.path.islink(path):
            stay("link")
            continue
        if is_partial(name, siblings):
            stay("download in progress")
            continue
        if stat_stamp(st) >= cutoff:
            stay("new")
            continue
        added, used = spotlight_dates(path)
        if added is None:
            stay("no date added")
            continue
        if added >= cutoff or (used is not None and used >= cutoff):
            stay("new")
            continue
        if os.path.isdir(path) and not tree_is_quiet(path, cutoff):
            stay("in use inside")
            continue
        month = dt.datetime.fromtimestamp(added).strftime("%Y-%m")
        moves.append((path, os.path.join(DEST, month), name))
    return moves, kept


def free_name(folder, name, n):
    if n == 1:
        return os.path.join(folder, name)
    stem, ext = os.path.splitext(name)
    return os.path.join(folder, "%s (%d)%s" % (stem, n, ext))


_libc = ctypes.CDLL(None, use_errno=True)
RENAME_EXCL = 0x00000004


def rename_excl(src, dst):
    """Rename that fails with EEXIST when dst exists. Never replaces."""
    res = _libc.renamex_np(os.fsencode(src), os.fsencode(dst),
                           ctypes.c_uint(RENAME_EXCL))
    if res != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), src)


def log_row(src, target):
    """One line: time, then two JSON strings. Tabs and newlines in names are safe."""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8", newline="") as log:
        log.write("%s\t%s\t%s\n" % (
            dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            json.dumps(src), json.dumps(target)))
        log.flush()
        os.fsync(log.fileno())


def read_log():
    rows = []
    with open(LOG_PATH, encoding="utf-8", newline="") as log:
        for line in log.read().split("\n"):
            if not line:
                continue
            parts = line.split("\t")
            try:
                rows.append((parts[0], json.loads(parts[1]), json.loads(parts[2])))
            except (IndexError, ValueError):
                rows.append((line, None, None))
    return rows


def do_moves(moves, dry_run):
    done, skipped = 0, 0
    for src, folder, name in moves:
        if dry_run:
            print("would move\t%s\t->\t%s" % (src, os.path.join(folder, name)))
            done += 1
            continue
        try:
            if not os.path.lexists(src):
                raise OSError(errno.ENOENT, "gone", src)
            os.makedirs(folder, exist_ok=True)
            if os.lstat(src).st_dev != os.stat(folder).st_dev:
                # Another disk: a move would be a copy plus a delete. Refuse.
                raise OSError(errno.EXDEV, "other disk", src)
            n = 1
            while True:
                target = free_name(folder, name, n)
                if os.path.lexists(target):
                    n += 1
                    continue
                log_row(src, target)          # log first, then move
                try:
                    rename_excl(src, target)  # one step, no copy, no delete
                    break
                except OSError as err:
                    if err.errno == errno.EEXIST:
                        n += 1
                        continue
                    raise
        except OSError as err:
            print("skip (%s)\t%s" % (err.strerror, src), file=sys.stderr)
            skipped += 1
            continue
        done += 1
    return done, skipped


def undo():
    if not os.path.exists(LOG_PATH):
        print("no log at %s" % LOG_PATH)
        return 1
    back, left = 0, []
    for stamp, src, target in reversed(read_log()):
        if src is None:
            left.append((stamp, src, target))
            continue
        if not os.path.lexists(target):
            continue  # the move never happened, or the item is gone: drop the row
        if os.path.lexists(src):
            left.append((stamp, src, target))
            continue
        try:
            rename_excl(target, src)
            back += 1
        except OSError as err:
            print("skip (%s)\t%s" % (err.strerror, target), file=sys.stderr)
            left.append((stamp, src, target))
    with open(LOG_PATH, "w", encoding="utf-8", newline="") as log:
        for stamp, src, target in reversed(left):
            if src is None:
                log.write(stamp + "\n")
            else:
                log.write("%s\t%s\t%s\n" % (stamp, json.dumps(src), json.dumps(target)))
    print("moved back: %d · still in archive: %d" % (back, len(left)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 epilog=version())
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--undo", action="store_true")
    args = ap.parse_args()
    if args.undo:
        return undo()
    if args.days < 7:
        print("--days under 7 is refused", file=sys.stderr)
        return 2
    try:
        moves, kept = plan(args.days)
        done, skipped = do_moves(moves, args.dry_run)
    except OSError as err:
        print("stopped: %s" % err, file=sys.stderr)
        return 1
    reasons = " · ".join("%s %d" % kv for kv in sorted(kept.items()))
    print("%s · %s: %d · skipped: %d · kept: %s" % (
        dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "would move" if args.dry_run else "moved", done, skipped,
        reasons or "0"))
    candidates = done + skipped + kept.get("no date added", 0)
    if skipped or (candidates and kept.get("no date added", 0) == candidates):
        return 3  # something needs a look
    return 0


if __name__ == "__main__":
    sys.exit(main())
