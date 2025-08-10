#!/usr/bin/env python3
import gi
from pathlib import Path
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

# Prefer AppIndicator; fallback to Gtk.StatusIcon. XApp is disabled to avoid API differences across Mint versions.
HAS_XAPP = False
try:
    gi.require_version('AppIndicator3', '0.1')
    from gi.repository import AppIndicator3
    HAS_APPIND = True
except Exception:
    HAS_APPIND = False

class GhostKeyTray:
    def __init__(self, main_window, on_open_settings=None):
        self.main_window = main_window
        self.on_open_settings = on_open_settings
        self.menu = self._build_menu()

        # Determine icon path and name
        icon_name = "ghostkey"
        icon_path = None
        try:
            from .assets_util import find_logo
            p = find_logo(True)
            icon_path = str(p) if p else None
        except Exception:
            pass

        if HAS_APPIND:
            # AppIndicator backend
            self.indicator = AppIndicator3.Indicator.new(
                "ghostkey",
                icon_name,
                AppIndicator3.IndicatorCategory.APPLICATION_STATUS
            )
            # Try theme path where icons are installed
            try:
                hicolor = Path.home() / ".local/share/icons/hicolor"
                if hicolor.exists():
                    self.indicator.set_icon_theme_path(str(hicolor))
            except Exception:
                pass
            # Explicitly set icon name
            try:
                self.indicator.set_icon(icon_name)
            except Exception:
                pass
            self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            self.indicator.set_menu(self.menu)
        else:
            # Fallback: Gtk.StatusIcon (deprecated but widely supported)
            self.status_icon = Gtk.StatusIcon()
            if icon_path:
                try:
                    self.status_icon.set_from_file(icon_path)
                except Exception:
                    self.status_icon.set_from_icon_name(icon_name)
            else:
                self.status_icon.set_from_icon_name(icon_name)
            self.status_icon.set_tooltip_text("GhostKey")
            self.status_icon.connect("activate", self._on_activate)
            self.status_icon.connect("popup-menu", self._on_popup_menu)

    def _build_menu(self):
        menu = Gtk.Menu()
        # Show/Hide window
        toggle_item = Gtk.MenuItem(label="Show/Hide")
        toggle_item.connect("activate", self.toggle_window)
        menu.append(toggle_item)
        # Settings
        settings_item = Gtk.MenuItem(label="Settings…")
        if self.on_open_settings:
            settings_item.connect("activate", lambda *_: self.on_open_settings())
        menu.append(settings_item)
        # Separator
        menu.append(Gtk.SeparatorMenuItem())
        # Quit
        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.quit)
        menu.append(quit_item)
        menu.show_all()
        return menu

    def _on_activate(self, *_):
        self.toggle_window(None)

    def _on_secondary_activate(self, *_):
        # Show menu on secondary-activate for XApp
        self.menu.popup_at_pointer(None)

    def _on_popup_menu(self, _icon, button, activate_time):
        # Right-click menu for Gtk.StatusIcon
        self.menu.popup(None, None, None, None, button, activate_time)

    def toggle_window(self, widget):
        # If hidden, show it
        if not self.main_window.get_visible():
            self.main_window.show_all()
            self.main_window.present()
            return
        # If minimized (iconified), deiconify and present
        gdk_window = self.main_window.get_window()
        if gdk_window is not None:
            state = gdk_window.get_state()
            ICONIFIED = 1 << 1  # GDK_WINDOW_STATE_ICONIFIED bit
            if state & ICONIFIED:
                self.main_window.deiconify()
                self.main_window.present()
                return
        # Otherwise, minimize to taskbar
        self.main_window.iconify()
    
    def quit(self, widget):
        self.main_window.emit("destroy")
