#!/usr/bin/env bash
# Installs Paint for the current user: command, icon, app menu entry and .paint file type.
#   ./install.sh              install (the command is a symlink to this folder)
#   ./install.sh --uninstall  remove
set -euo pipefail

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
bin=$HOME/.local/bin/paint
icon=$data/icons/hicolor/scalable/apps/paint.svg
desktop=$data/applications/paint.desktop
mime=$data/mime/packages/paint-project.xml
thumb=$data/thumbnailers/paint.thumbnailer

refresh() {
    update-mime-database "$data/mime" 2>/dev/null || true
    update-desktop-database "$data/applications" 2>/dev/null || true
    gtk-update-icon-cache -qtf "$data/icons/hicolor" 2>/dev/null || true
}

if [[ ${1:-} == --uninstall ]]; then
    rm -f "$bin" "$icon" "$desktop" "$mime" "$thumb"
    refresh
    echo "Paint removed"
    exit 0
fi

python3 - <<'PY' || { echo "Missing dependencies, see README.md" >&2; exit 1; }
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo
import cairo, numpy, PIL
PY

mkdir -p "$(dirname "$bin")" "$(dirname "$icon")" "$(dirname "$desktop")" "$(dirname "$mime")" "$(dirname "$thumb")"
chmod +x "$src/paint.py"
ln -sfn "$src/paint.py" "$bin"
install -m644 "$src/data/paint.svg" "$icon"
sed "s|@BIN@|$bin|g" "$src/data/paint.desktop.in" > "$desktop"
install -m644 "$src/data/paint-project.xml" "$mime"
sed "s|@BIN@|$bin|g" "$src/data/paint.thumbnailer.in" > "$thumb"
refresh
echo "Installed: $bin"
