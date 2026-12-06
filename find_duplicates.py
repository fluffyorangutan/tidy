#!/usr/bin/python3
"""Find duplicate folders and files in Downloads, Documents, Desktop and iCloud Drive. Read only.

It never deletes, moves or changes a file. It writes one report.

How it decides:
- A file in iCloud that is not on this Mac (a placeholder) is NEVER opened.
  Opening it would download it. Such files match by size plus name only,
  and the report marks them "likely".
- Two files on this Mac match ("sure") only when the whole content is the
  same (sha256).
- Two folders match when they hold the same files: same relative paths and
  same sizes all the way down. A folder that holds something this tool does
  not look into (a package, a hidden folder, a link) is never matched as a
  whole. Its loose files still are.

Works on Python 3.9 (the system python), no extra packages.
"""
import argparse
import datetime as dt
import hashlib
import os
import re
import sys

HOME = os.path.expanduser("~")
DEFAULT_ROOTS = [
    os.path.join(HOME, "Downloads"),
    os.path.join(HOME, "Documents"),
    os.path.join(HOME, "Desktop"),
    os.path.join(HOME, "Library", "Mobile Documents", "com~apple~CloudDocs"),
]
SF_DATALESS = 0x40000000
# Folders that are one object for the user. Do not look inside.
OPAQUE_EXT = (".key", ".pages", ".numbers", ".rtfd", ".band", ".logicx",
              ".app", ".photoslibrary", ".imovielibrary", ".cocatalog",
              ".xcodeproj", ".bundle", ".framework", ".fcpbundle", ".tvlibrary",
              ".musiclibrary", ".download")
SKIP_DIRS = {"node_modules", "__pycache__"}
CLUTTER = {".DS_Store", ".localized", "Icon\r", "desktop.ini", "Thumbs.db"}
CHUNK = 1024 * 1024
sys.setrecursionlimit(5000)


def version():
    """The one line of the VERSION file next to this script, or ''."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "VERSION"), encoding="utf-8") as f:
            return f.readline().strip()
    except OSError:
        return ""


class Node(object):
    __slots__ = ("path", "size", "on_mac", "files", "sig", "dataless", "opaque")

    def __init__(self, path):
        self.path = path
        self.size = 0        # logical bytes
        self.on_mac = 0      # bytes that sit on this Mac now
        self.files = 0
        self.sig = None
        self.dataless = 0    # count of placeholder files inside
        self.opaque = False  # holds something we did not look into


def norm_name(name):
    """'report (1).pdf', 'report copy.pdf', 'report 2.pdf' -> 'report.pdf'."""
    stem, ext = os.path.splitext(name.lower())
    while True:
        new = re.sub(r"( copy( \d+)?| \(\d+\)| \d{1,2})$", "", stem).strip()
        if new == stem or not new:
            break
        stem = new
    return stem + ext


def is_placeholder(path):
    return bool(getattr(os.lstat(path), "st_flags", 0) & SF_DATALESS)


def quick_print(path, size):
    """First and last 1 MB. A cheap first filter only."""
    if is_placeholder(path):
        raise OSError(0, "became a placeholder", path)
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read(CHUNK))
        if size > 2 * CHUNK:
            f.seek(size - CHUNK)
            h.update(f.read(CHUNK))
    return h.hexdigest()


def full_print(path):
    if is_placeholder(path):
        raise OSError(0, "became a placeholder", path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK * 4)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def walk(path, files, dirs, errors):
    """Depth-first. Returns a Node for the folder. Uses lstat only."""
    node = Node(path)
    parts = []
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name)
    except OSError as err:
        errors.append((path, err.strerror))
        node.opaque = True
        node.sig = "unreadable:" + path
        dirs.append(node)
        return node
    for e in entries:
        name = e.name
        if name in CLUTTER:
            continue
        try:
            st = e.stat(follow_symlinks=False)
            link = e.is_symlink()
            is_dir = e.is_dir(follow_symlinks=False)
            is_file = e.is_file(follow_symlinks=False)
        except OSError as err:
            errors.append((e.path, err.strerror))
            node.opaque = True
            continue
        if link:
            node.opaque = True
            continue
        if is_dir:
            if (name.startswith(".") or name in SKIP_DIRS
                    or name.lower().endswith(OPAQUE_EXT)):
                node.opaque = True
                continue
            if getattr(st, "st_flags", 0) & SF_DATALESS:
                # A folder that iCloud has not listed on this Mac yet. Listing it
                # waits on the network and can hang. Leave it alone.
                node.opaque = True
                errors.append((e.path, "cloud-only folder, not listed"))
                continue
            kid = walk(e.path, files, dirs, errors)
            node.size += kid.size
            node.on_mac += kid.on_mac
            node.files += kid.files
            node.dataless += kid.dataless
            node.opaque = node.opaque or kid.opaque
            # An empty subfolder still counts, so that it cannot hide a difference.
            parts.append("D\t%r\t%s" % (name, kid.sig))
        elif is_file:
            dataless = bool(getattr(st, "st_flags", 0) & SF_DATALESS)
            on_mac = 0 if dataless else min(st.st_size, st.st_blocks * 512)
            node.size += st.st_size
            node.on_mac += on_mac
            node.files += 1
            node.dataless += 1 if dataless else 0
            parts.append("F\t%r\t%d" % (name, st.st_size))
            if not name.startswith("."):
                files.append((e.path, name, st.st_size, on_mac, dataless))
        else:
            node.opaque = True
    node.sig = hashlib.sha1("\n".join(parts).encode("utf-8", "replace")).hexdigest()
    dirs.append(node)
    return node


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%.1f %s" % (n, unit)) if unit != "B" else ("%d B" % n)
        n /= 1024.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 epilog=version())
    ap.add_argument("roots", nargs="*", default=DEFAULT_ROOTS)
    ap.add_argument("--min-file-mb", type=float, default=5.0)
    ap.add_argument("--min-folder-mb", type=float, default=20.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--skip-dir", action="append", default=[],
                    help="a folder name to leave out, can repeat")
    args = ap.parse_args()
    SKIP_DIRS.update(args.skip_dir)

    files, dirs, errors, scanned = [], [], [], []
    for root in args.roots:
        root = os.path.abspath(root)
        if not os.path.isdir(root):
            errors.append((root, "not found"))
            continue
        try:
            os.listdir(root)
        except OSError as err:
            errors.append((root, err.strerror))
            continue
        walk(root, files, dirs, errors)
        scanned.append(root)

    # ---- duplicate folders -------------------------------------------------
    min_folder = args.min_folder_mb * 1024 * 1024
    by_sig = {}
    for d in dirs:
        if (d.files >= 2 and d.size >= min_folder and not d.opaque
                and d.path not in scanned):
            by_sig.setdefault(d.sig, []).append(d)
    folder_groups = [g for g in by_sig.values() if len(g) > 1]
    dup_folder_paths = set(d.path for g in folder_groups for d in g)

    def inside_dup_folder(path):
        p = os.path.dirname(path)
        while len(p) > 1:
            if p in dup_folder_paths:
                return True
            p = os.path.dirname(p)
        return False

    # Keep only the top-most duplicate folders.
    folder_groups = [g for g in folder_groups
                     if not all(inside_dup_folder(d.path) for d in g)]
    dup_folder_paths = set(d.path for g in folder_groups for d in g)
    folder_groups.sort(key=lambda g: -g[0].size * (len(g) - 1))

    # ---- duplicate files ---------------------------------------------------
    min_file = args.min_file_mb * 1024 * 1024
    by_size = {}
    for f in files:
        if f[2] >= min_file:
            by_size.setdefault(f[2], []).append(f)
    file_groups = []  # (kind, [files]); a path is in one group at most
    for size, same in by_size.items():
        if len(same) < 2:
            continue
        local = [f for f in same if not f[4]]
        cloud = [f for f in same if f[4]]
        # Step 1: files on this Mac. Quick filter, then the whole content.
        sets = []          # lists of files with the same content
        quick = {}
        for f in local:
            try:
                quick.setdefault(quick_print(f[0], size), []).append(f)
            except OSError as err:
                errors.append((f[0], err.strerror or "not read"))
        for cand in quick.values():
            if len(cand) == 1:
                sets.append(cand)
                continue
            full = {}
            for f in cand:
                try:
                    full.setdefault(full_print(f[0]), []).append(f)
                except OSError as err:
                    errors.append((f[0], err.strerror or "not read"))
            sets.extend(full.values())
        # Step 2: placeholders join by name. One group per name.
        cloud_by_name = {}
        for f in cloud:
            cloud_by_name.setdefault(norm_name(f[1]), []).append(f)
        taken = set()
        for s in sets:
            names = set(norm_name(f[1]) for f in s)
            extra = []
            for nm in names:
                if nm in cloud_by_name and nm not in taken:
                    extra.extend(cloud_by_name[nm])
                    taken.add(nm)
            if extra:
                file_groups.append(("likely · same size and name", s + extra))
            elif len(s) > 1:
                file_groups.append(("sure · same content", s))
        for nm, g in cloud_by_name.items():
            if nm not in taken and len(g) > 1:
                file_groups.append(("likely · same size and name", g))
    # A group that sits fully inside reported duplicate folders is already there.
    file_groups = [(k, g) for k, g in file_groups
                   if not all(inside_dup_folder(x[0]) for x in g)]

    def extra_copies(g):
        outside = sum(1 for x in g if not inside_dup_folder(x[0]))
        return min(outside, len(g) - 1)

    file_groups.sort(key=lambda kg: -kg[1][0][2] * extra_copies(kg[1]))

    # ---- report ------------------------------------------------------------
    today = dt.date.today().strftime("%Y-%m-%d")
    out = args.out or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "reports",
        "duplicates_%s.md" % today)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    def rel(p):
        return "~" + p[len(HOME):] if p.startswith(HOME) else p

    # "extra" = every copy but one, in logical bytes.
    # "on this mac" = the local bytes of every copy but the largest local one.
    folder_extra = sum(g[0].size * (len(g) - 1) for g in folder_groups)
    folder_extra_mac = sum(sum(sorted(d.on_mac for d in g)[:-1]) for g in folder_groups)
    file_extra = sum(g[0][2] * extra_copies(g) for _, g in file_groups)
    file_extra_mac = sum(
        sum(sorted(x[3] for x in g)[:extra_copies(g)]) for _, g in file_groups)

    lines = []
    w = lines.append
    w("# duplicates · %s" % today)
    w("")
    w("| | groups | extra copies | of that on this mac |")
    w("|---|---|---|---|")
    w("| duplicate folders | %d | %s | %s |" % (
        len(folder_groups), human(folder_extra), human(folder_extra_mac)))
    w("| duplicate files | %d | %s | %s |" % (
        len(file_groups), human(file_extra), human(file_extra_mac)))
    w("| files scanned | %d | | |" % len(files))
    w("")
    w("scanned · " + " · ".join("`%s`" % rel(r) for r in scanned))
    w("")
    w("## duplicate folders")
    w("")
    for i, g in enumerate(folder_groups, 1):
        d0 = g[0]
        sure = all(d.dataless == 0 for d in g)
        w("**F%d · %s · %d files · %d copies · %s**" % (
            i, human(d0.size), d0.files, len(g),
            "same names and sizes" if sure else "likely · same names and sizes"))
        w("")
        for d in sorted(g, key=lambda d: d.path):
            where = "cloud only" if d.on_mac == 0 else (
                "on mac" if d.dataless == 0 else "part on mac")
            w("- `%s` · %s" % (rel(d.path), where))
        w("")
    w("## duplicate files")
    w("")
    for i, (kind, g) in enumerate(file_groups, 1):
        w("**D%d · %s · %d copies · %s**" % (i, human(g[0][2]), len(g), kind))
        w("")
        for x in sorted(g):
            w("- `%s` · %s" % (rel(x[0]), "cloud only" if x[4] else "on mac"))
        w("")
    if errors:
        w("## not read")
        w("")
        for p, why in errors[:300]:
            w("- `%s` · %s" % (rel(p), why))
        w("")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("report: %s" % out)
    print("folders: %d groups, extra %s (%s on this mac)" % (
        len(folder_groups), human(folder_extra), human(folder_extra_mac)))
    print("files: %d groups, extra %s (%s on this mac)" % (
        len(file_groups), human(file_extra), human(file_extra_mac)))
    print("scanned %d files in %d roots · not read: %d" % (
        len(files), len(scanned), len(errors)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
