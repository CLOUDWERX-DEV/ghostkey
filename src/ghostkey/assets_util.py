#!/usr/bin/env python3
from pathlib import Path
import shutil
import appdirs

ASSET_FILENAMES = [
    "logo.png", "logo.svg", "icon.png", "icon.svg",
    # Support company logo assets used in About panel
    "cw.png", "cw.svg",
]


def _project_root_from_package() -> Path:
    # src/ghostkey/assets_util.py -> src/ghostkey -> src -> project root
    return Path(__file__).resolve().parents[2]


def get_user_assets_dir() -> Path:
    return Path(appdirs.user_config_dir('ghostkey')) / 'assets'


def ensure_assets_from_project_root() -> None:
    """If logo assets exist at project root, copy them into user assets dir.
    This allows usage even after installing via pipx.
    """
    proj = _project_root_from_package()
    user_assets = get_user_assets_dir()
    user_assets.mkdir(parents=True, exist_ok=True)
    for name in ASSET_FILENAMES:
        src = proj / name
        dst = user_assets / name
        try:
            if src.exists() and (not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime):
                shutil.copy2(src, dst)
        except Exception:
            # Best-effort; ignore copy errors
            pass


def find_logo(prefer_png: bool = True) -> Path | None:
    """Return a path to the app logo image (prefer PNG). Search order:
    1) User assets dir (~/.config/ghostkey/assets)
    2) Project root (when running from source)
    Filenames supported: icon.png, logo.png, icon.svg, logo.svg
    """
    if prefer_png:
        names = ["icon.png", "logo.png", "icon.svg", "logo.svg"]
    else:
        names = ["icon.svg", "logo.svg", "icon.png", "logo.png"]
    # 1) user assets
    user_assets = get_user_assets_dir()
    for n in names:
        p = user_assets / n
        if p.exists():
            return p
    # 2) project root
    proj = _project_root_from_package()
    for n in names:
        p = proj / n
        if p.exists():
            return p
    return None


def find_company_logo(prefer_png: bool = True) -> Path | None:
    """Find the CLOUDWERX LAB logo (cw.png/svg) if present.
    Search user assets first, then project root.
    """
    if prefer_png:
        names = ["cw.png", "cw.svg"]
    else:
        names = ["cw.svg", "cw.png"]
    user_assets = get_user_assets_dir()
    for n in names:
        p = user_assets / n
        if p.exists():
            return p
    proj = _project_root_from_package()
    for n in names:
        p = proj / n
        if p.exists():
            return p
    return None
