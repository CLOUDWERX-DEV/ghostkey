#!/usr/bin/env python3
from __future__ import annotations
import os
from pathlib import Path
import shutil
import sys
from typing import Optional
import shutil as _shutil

from .assets_util import ensure_assets_from_project_root, find_logo

def _build_desktop_file(exec_path: str | None) -> str:
    # If TryExec points to a missing binary, desktop files are hidden by menu systems.
    # So prefer an absolute path when known; otherwise, omit TryExec to avoid being hidden.
    lines = [
        "[Desktop Entry]",
        "Name=GhostKey",
        "GenericName=Text Typer",
        "Comment=Clipboard-free text insertion tool",
        f"Exec={exec_path if exec_path else 'ghostkey'}",
        "Terminal=false",
        "Type=Application",
        "Categories=Utility;GTK;X-Cinnamon;",
        "StartupNotify=true",
        "Icon=ghostkey",
        "NoDisplay=false",
        "StartupWMClass=GhostKey",
        "Keywords=text;typing;paste;keyboard;clipboard;hotkey;",
    ]
    if exec_path:
        lines.insert(5, f"TryExec={exec_path}")
    return "\n".join(lines)


def _copy_icon_file(src: Path, dest_dir: Path, dest_name: str) -> Optional[Path]:
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / dest_name
        if src.exists():
            shutil.copy2(src, dest)
            return dest
    except Exception:
        pass
    return None


def install_desktop_files() -> int:
    # Ensure assets present from project root (helps when running from source)
    ensure_assets_from_project_root()

    local_apps = Path.home() / ".local/share/applications"
    icons_base = Path.home() / ".local/share/icons/hicolor"

    # Install icons (prefer PNG for fixed sizes, SVG for scalable)
    # PNG target: 256x256/apps/ghostkey.png
    # SVG target: scalable/apps/ghostkey.svg
    png = find_logo(prefer_png=True)
    svg = find_logo(prefer_png=False)

    installed_any_icon = False

    if png and png.suffix.lower() == ".png":
        if _copy_icon_file(png, icons_base / "256x256/apps", "ghostkey.png"):
            installed_any_icon = True
    if svg and svg.suffix.lower() == ".svg":
        if _copy_icon_file(svg, icons_base / "scalable/apps", "ghostkey.svg"):
            installed_any_icon = True

    # Write desktop file with absolute Exec/TryExec if available
    try:
        local_apps.mkdir(parents=True, exist_ok=True)
        desktop_path = local_apps / "ghostkey.desktop"
        # Resolve absolute Exec path if possible
        exec_path = _shutil.which("ghostkey")
        # Also consider common pipx location if which() fails (PATH not loaded in DE yet)
        if not exec_path:
            try:
                user_bin = Path.home() / ".local/bin/ghostkey"
                if user_bin.exists() and os.access(user_bin, os.X_OK):
                    exec_path = str(user_bin)
            except Exception:
                pass
        desktop_path.write_text(_build_desktop_file(exec_path), encoding="utf-8")
        # Make sure it is readable
        try:
            os.chmod(desktop_path, 0o644)
        except Exception:
            pass
    except Exception as e:
        print(f"Failed to write desktop file: {e}", file=sys.stderr)
        return 1

    print(f"Installed desktop entry at {desktop_path}")

    # Attempt to refresh icon cache for hicolor
    if installed_any_icon:
        print(f"Installed icons under {icons_base}")
        gtk_uic = _shutil.which("gtk-update-icon-cache")
        if gtk_uic:
            try:
                import subprocess
                subprocess.run([gtk_uic, "-f", "-t", str(icons_base)], check=False)
            except Exception:
                pass

    # Hint desktop/menu systems to refresh
    try:
        import subprocess
        xdg_menu = _shutil.which("xdg-desktop-menu")
        if xdg_menu:
            subprocess.run([xdg_menu, "forceupdate"], check=False)
        # Mint/Cinnamon also reacts to update-desktop-database for user dir
        udd = _shutil.which("update-desktop-database")
        if udd:
            subprocess.run([udd, str(local_apps)], check=False)
    except Exception:
        pass

    if not installed_any_icon:
        print("Warning: No logo.png or logo.svg found; desktop entry will use a theme icon until icons are added.")

    return 0


def main():
    sys.exit(install_desktop_files())

if __name__ == "__main__":
    main()
