#!/bin/zsh
# Copy the mover to ~/.local/tidy and (re)load the weekly launchd job.
set -e
HERE="${0:A:h}"
mkdir -p "$HOME/.local/tidy"
cp "$HERE/move_old_downloads.py" "$HOME/.local/tidy/move_old_downloads.py"
cp "$HERE/VERSION" "$HOME/.local/tidy/VERSION"
# macOS privacy gives folder access to an app, not to a bare script.
# This small app runs the mover. macOS asks once for Downloads and Documents.
# Delete the app to rebuild it, for example after a change of home folder.
if [ ! -d "$HOME/Applications/tidy downloads.app" ]; then
  mkdir -p "$HOME/Applications"
  osacompile -o "$HOME/Applications/tidy downloads.app" -e 'do shell script "/usr/bin/python3 \"$HOME/.local/tidy/move_old_downloads.py\" --days 90 >> \"$HOME/Library/Logs/tidy-downloads.log\" 2>&1; true"'
fi
# The plist in the repo holds __HOME__. Write it out with this user's home folder.
/usr/bin/python3 -B -c '
import sys
from xml.sax.saxutils import escape
src, dst, home = sys.argv[1:4]
with open(src, encoding="utf-8") as f:
    text = f.read()
with open(dst, "w", encoding="utf-8") as f:
    f.write(text.replace("__HOME__", escape(home)))
' "$HERE/local.tidy.downloads.plist" "$HOME/Library/LaunchAgents/local.tidy.downloads.plist" "$HOME"
launchctl bootout "gui/$(id -u)/local.tidy.downloads" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.tidy.downloads.plist"
launchctl print "gui/$(id -u)/local.tidy.downloads" | grep -E "state|program" | head -3
