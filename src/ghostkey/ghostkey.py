#!/usr/bin/env python3
import gi
import sys
import signal
import logging
import time
from pathlib import Path
import appdirs
import os
import shutil
from threading import Thread

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango

# Try to use GtkSourceView for line numbers and better editing experience
GtkSource = None
try:
    gi.require_version('GtkSource', '3.0')
    from gi.repository import GtkSource as GtkSource
except Exception:
    GtkSource = None

from .tray import GhostKeyTray
from .settings import Settings
from .settings_dialog import SettingsDialog, accel_to_pynput, pynput_to_accel, HotkeyEntry
from .help_dialog import HelpDialog
from .assets_util import ensure_assets_from_project_root, find_logo

# Ensure log directory exists before configuring logging
_log_dir = Path(appdirs.user_log_dir('ghostkey'))
_log_dir.mkdir(parents=True, exist_ok=True)

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(_log_dir / 'ghostkey.log')
    ]
)
logger = logging.getLogger('GhostKey')

# Choose pynput backend early based on session type (Wayland vs Xorg)
try:
    if os.environ.get('PYNPUT_BACKEND', '') == '':
        session = os.environ.get('XDG_SESSION_TYPE', '').lower()
        if session == 'wayland' or os.environ.get('WAYLAND_DISPLAY'):
            os.environ['PYNPUT_BACKEND'] = 'uinput'
            logger.info('Wayland detected: using pynput uinput backend')
        else:
            logger.info('Using default pynput backend (likely Xorg)')
except Exception as _e:
    logger.warning(f'Could not determine session type for pynput backend: {_e}')

class GhostKeyApp:
    def __init__(self):
        try:
            self.settings = Settings()
            ensure_assets_from_project_root()

            self.window = Gtk.Window(title="GhostKey")
            self.window.set_default_size(
                self.settings.get("appearance", "window_width"),
                self.settings.get("appearance", "window_height")
            )
            self.window.set_resizable(True)
            self.window.set_size_request(200, 150)
            self.window.connect("destroy", self.on_quit)
            self.window.connect("delete-event", self.on_delete_event)
            self.window.connect("configure-event", self.on_window_configure)

            header = Gtk.HeaderBar()
            header.set_show_close_button(True)
            header.props.title = "GhostKey"
            self.window.set_titlebar(header)

            try:
                Gtk.Window.set_default_icon_name("ghostkey")
            except Exception:
                pass
            logo_path = find_logo(True)
            if logo_path and logo_path.exists():
                try:
                    Gtk.Window.set_default_icon_from_file(str(logo_path))
                    self.window.set_icon_from_file(str(logo_path))
                except Exception:
                    pass

            # Buttons on the left: Save then Run
            save_button = Gtk.Button.new_with_mnemonic("_Save")
            save_button.set_tooltip_text("Save changes")
            save_button.set_always_show_image(True)
            try:
                save_img = Gtk.Image.new_from_icon_name("document-save", Gtk.IconSize.BUTTON)
                save_button.set_image(save_img)
            except Exception:
                pass
            # Ensure a visible space between icon and text
            try:
                save_button.set_label(" Save")
            except Exception:
                pass
            save_button.connect("clicked", self.on_save_clicked)
            header.pack_start(save_button)

            type_button = Gtk.Button.new_with_mnemonic("_Run")
            type_button.set_tooltip_text("Type Now")
            type_button.set_always_show_image(True)
            try:
                run_img = Gtk.Image.new_from_icon_name("media-playback-start", Gtk.IconSize.BUTTON)
                type_button.set_image(run_img)
            except Exception:
                pass
            type_button.connect("clicked", lambda *_: self.type_text_for_current())
            header.pack_start(type_button)

            # Import and Export buttons
            import_btn = Gtk.Button.new_from_icon_name("document-open", Gtk.IconSize.BUTTON)
            import_btn.set_tooltip_text("Import file into current pad")
            import_btn.connect("clicked", self.on_import_clicked)
            header.pack_end(import_btn)

            export_btn = Gtk.Button.new_from_icon_name("document-save-as", Gtk.IconSize.BUTTON)
            export_btn.set_tooltip_text("Export current pad (.ghk)")
            export_btn.connect("clicked", self.on_export_clicked)
            header.pack_end(export_btn)

            settings_button = Gtk.Button.new_from_icon_name("emblem-system", Gtk.IconSize.BUTTON)
            settings_button.set_tooltip_text("Settings")
            settings_button.connect("clicked", self.on_open_settings)
            header.pack_end(settings_button)

            # Help button (top-right)
            help_button = Gtk.Button.new_from_icon_name("help-browser", Gtk.IconSize.BUTTON)
            help_button.set_tooltip_text("Help")
            help_button.connect("clicked", self.on_open_help)
            header.pack_end(help_button)

            gtk_settings = Gtk.Settings.get_default()
            gtk_settings.set_property(
                "gtk-application-prefer-dark-theme",
                self.settings.get("appearance", "dark_theme")
            )

            # Use a Paned to allow resizing the left panel by dragging the divider
            self.main_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
            self.window.add(self.main_paned)

            # Left panel: TreeView with Name and Hotkey columns (resizable/sortable)
            self.profile_store = Gtk.ListStore(str, str, str)  # id, name, hotkey
            self.profile_tree = Gtk.TreeView(model=self.profile_store)
            self.profile_selection = self.profile_tree.get_selection()
            self.profile_selection.set_mode(Gtk.SelectionMode.SINGLE)
            self.profile_selection.connect("changed", self.on_profile_selected)

            # Name column
            renderer_name = Gtk.CellRendererText()
            col_name = Gtk.TreeViewColumn("Name", renderer_name, text=1)
            col_name.set_resizable(True)
            col_name.set_clickable(True)
            col_name.set_sort_column_id(1)
            try:
                col_name.set_expand(True)
            except Exception:
                pass
            self.profile_tree.append_column(col_name)

            # Hotkey column
            renderer_hotkey = Gtk.CellRendererText()
            col_hotkey = Gtk.TreeViewColumn("Hotkey", renderer_hotkey, text=2)
            col_hotkey.set_resizable(True)
            col_hotkey.set_clickable(True)
            col_hotkey.set_sort_column_id(2)
            try:
                col_hotkey.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
                col_hotkey.set_fixed_width(120)
            except Exception:
                pass
            self.profile_tree.append_column(col_hotkey)

            sidebar_scrolled = Gtk.ScrolledWindow()
            sidebar_scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sidebar_scrolled.set_min_content_width(180)
            sidebar_scrolled.add(self.profile_tree)

            sidebar_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            sidebar_vbox.pack_start(sidebar_scrolled, True, True, 0)

            controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            add_btn = Gtk.Button.new_from_icon_name("list-add", Gtk.IconSize.BUTTON)
            add_btn.set_tooltip_text("Add pad")
            add_btn.connect("clicked", self.on_add_profile)
            del_btn = Gtk.Button.new_from_icon_name("list-remove", Gtk.IconSize.BUTTON)
            del_btn.set_tooltip_text("Remove pad")
            del_btn.connect("clicked", self.on_remove_profile)
            controls.pack_start(add_btn, True, True, 0)
            controls.pack_start(del_btn, True, True, 0)
            sidebar_vbox.pack_start(controls, False, False, 0)

            # Right panel: editor
            editor_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

            # Pack into paned
            self.main_paned.add1(sidebar_vbox)
            self.main_paned.add2(editor_vbox)
            # Set initial divider position for a smaller left panel
            self.main_paned.set_position(int(self.settings.get("appearance", "window_width") * 0.25))

            toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            insert_label = Gtk.Label(label="Insert:")
            insert_label.set_xalign(0)
            self.insert_combo = Gtk.ComboBoxText()
            # Allow the popup to size flexibly; GTK will add scrolling when items overflow
            try:
                self.insert_combo.set_property("popup-fixed-width", False)
            except Exception:
                pass
            for text, token in [
                ("Date (YYYY-MM-DD) [[[DATE]]]", "[[[DATE]]]"),
                ("Date (MM/DD/YYYY) [[[DATE_US]]]", "[[[DATE_US]]]"),
                ("Time (HH:MM) [[[TIME]]]", "[[[TIME]]]"),
                ("Time 12h (hh:MM am/pm) [[[TIME_12H]]]", "[[[TIME_12H]]]"),
                ("Time with seconds [[[TIME_SECONDS]]]", "[[[TIME_SECONDS]]]"),
                ("DateTime [[[DATETIME]]]", "[[[DATETIME]]]"),
                ("DateTime (US) [[[DATETIME_US]]]", "[[[DATETIME_US]]]"),
                ("DateTime with seconds [[[DATETIME_SECONDS]]]", "[[[DATETIME_SECONDS]]]"),
                ("ISO 8601 [[[ISO8601]]]", "[[[ISO8601]]]"),
                ("RFC 3339 [[[RFC3339]]]", "[[[RFC3339]]]"),
                ("RFC 2822 [[[RFC2822]]]", "[[[RFC2822]]]"),
                ("Epoch seconds [[[EPOCH]]]", "[[[EPOCH]]]"),
                ("Epoch ms [[[EPOCH_MS]]]", "[[[EPOCH_MS]]]"),
                ("Year [[[YEAR]]]", "[[[YEAR]]]"),
                ("Month number [[[MONTH_NUM]]]", "[[[MONTH_NUM]]]"),
                ("Month name [[[MONTH_NAME]]]", "[[[MONTH_NAME]]]"),
                ("Day [[[DAY]]]", "[[[DAY]]]"),
                ("Weekday [[[WEEKDAY]]]", "[[[WEEKDAY]]]"),
                ("ISO week [[[ISO_WEEK]]]", "[[[ISO_WEEK]]]"),
                ("UUID [[[UUID]]]", "[[[UUID]]]"),
                ("Username [[[USERNAME]]]", "[[[USERNAME]]]"),
                ("Hostname [[[HOSTNAME]]]", "[[[HOSTNAME]]]"),
                ("Public hostname [[[PUBLIC_HOSTNAME]]]", "[[[PUBLIC_HOSTNAME]]]"),
                ("Internal IP [[[INTERNAL_IP]]]", "[[[INTERNAL_IP]]]"),
                ("External IP [[[EXTERNAL_IP]]]", "[[[EXTERNAL_IP]]]"),
                ("MAC address [[[MAC_ADDR]]]", "[[[MAC_ADDR]]]"),
                ("Home dir [[[HOME]]]", "[[[HOME]]]"),
                ("Current dir [[[CWD]]]", "[[[CWD]]]"),
                ("PATH [[[PATH]]]", "[[[PATH]]]"),
                ("Shell [[[SHELL]]]", "[[[SHELL]]]"),
                ("Tab [[[TAB]]]", "[[[TAB]]]"),
                ("Enter [[[ENTER]]]", "[[[ENTER]]]"),
                ("Random int [[[RAND_INT]]]", "[[[RAND_INT]]]"),
                ("Random hex (8) [[[RAND_HEX8]]]", "[[[RAND_HEX8]]]")
            ]:
                self.insert_combo.append(token, text)
            self.insert_combo.set_active_id("[[[DATE]]]")
            insert_btn = Gtk.Button.new_with_mnemonic("_Insert")
            insert_btn.set_always_show_image(True)
            insert_btn.set_relief(Gtk.ReliefStyle.NORMAL)
            try:
                insert_img = Gtk.Image.new_from_icon_name("insert-text", Gtk.IconSize.BUTTON)
                insert_btn.set_image(insert_img)
            except Exception:
                pass
            insert_btn.connect("clicked", self.on_insert_selected)
            toolbar.pack_start(insert_label, False, False, 0)
            toolbar.pack_start(self.insert_combo, False, False, 0)
            toolbar.pack_start(insert_btn, False, False, 0)
            editor_vbox.pack_start(toolbar, False, False, 0)

            meta_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.name_entry = Gtk.Entry()
            self.name_entry.set_placeholder_text("Pad name…")
            self.name_entry.connect("changed", self.on_name_changed)
            # Make Name/Hotkey text brighter for readability
            try:
                ctx = self.name_entry.get_style_context()
                ctx.add_class("pad-meta-entry")
            except Exception:
                pass
            meta_row.pack_start(Gtk.Label(label="Name:", xalign=0), False, False, 0)
            meta_row.pack_start(self.name_entry, True, True, 0)
            meta_row.pack_start(Gtk.Label(label="Hotkey:", xalign=1), False, False, 0)
            self.hk_entry = HotkeyEntry()
            self.hk_entry.connect("key-press-event", self.on_hotkey_changed)
            try:
                self.hk_entry.get_style_context().add_class("pad-meta-entry")
            except Exception:
                pass
            meta_row.pack_start(self.hk_entry, False, False, 0)
            editor_vbox.pack_start(meta_row, False, False, 0)

            # CSS to brighten text in Name and Hotkey entries according to theme
            try:
                css_entries = Gtk.CssProvider()
                is_dark = bool(self.settings.get('appearance', 'dark_theme'))
                fg = "#f0f0f0" if is_dark else "#000000"
                css_entries.load_from_data(f".pad-meta-entry {{ color: {fg}; }}".encode('utf-8'))
                Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css_entries, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            except Exception:
                pass

            self.scrolled = Gtk.ScrolledWindow()
            if GtkSource is not None:
                # Use GtkSourceView with line numbers
                self.textview = GtkSource.View()
                try:
                    self.textview.set_show_line_numbers(True)
                    self.textview.set_highlight_current_line(True)
                    self.textview.set_right_margin_position(100)
                    self.textview.set_show_right_margin(False)
                    # Use a gentler highlight for the current line (light blue), with dark theme variant
                    css = Gtk.CssProvider()
                    is_dark = bool(self.settings.get('appearance', 'dark_theme'))
                    current_bg = "#e6f0ff" if not is_dark else "#1e2a3a"
                    css.load_from_data(f"GtkSourceView .current-line {{ background-color: {current_bg}; }}".encode('utf-8'))
                    self.textview.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                except Exception:
                    pass
                # Monospace font looks better with line numbers
                try:
                    self.textview.override_font(Pango.FontDescription("Monospace 10"))
                except Exception:
                    pass
                # Try to pick a readable style scheme
                try:
                    mgr = GtkSource.StyleSchemeManager.get_default()
                    scheme_id = 'oblivion' if bool(self.settings.get('appearance', 'dark_theme')) else 'classic'
                    scheme = mgr.get_scheme(scheme_id)
                    if scheme:
                        self.textbuffer = GtkSource.Buffer()
                        self.textbuffer.set_style_scheme(scheme)
                        self.textview.set_buffer(self.textbuffer)
                    else:
                        self.textbuffer = self.textview.get_buffer()
                except Exception:
                    self.textbuffer = self.textview.get_buffer()
            else:
                # Fallback to plain TextView (no line numbers available)
                self.textview = Gtk.TextView()
                self.textbuffer = self.textview.get_buffer()
                # Let user know they can install GtkSourceView for line numbers
                self._push_status("Tip: install GtkSourceView to enable line numbers")
            self.textview.set_wrap_mode(Gtk.WrapMode.WORD)
            self.textbuffer.connect("changed", self.on_content_changed)
            self.scrolled.add(self.textview)
            editor_vbox.pack_start(self.scrolled, True, True, 0)

            # Footer with status and stats
            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            self.footer_status = Gtk.Label(xalign=0)
            self.footer_status.set_ellipsize(Pango.EllipsizeMode.END)
            self.footer_status.set_max_width_chars(60)
            self.footer_stats = Gtk.Label(xalign=1)
            self.footer_stats.set_ellipsize(Pango.EllipsizeMode.END)
            footer.pack_start(self.footer_status, True, True, 6)
            footer.pack_end(self.footer_stats, False, False, 6)
            editor_vbox.pack_end(footer, False, False, 0)

            # Global app hotkeys
            self.window.connect("key-press-event", self.on_window_keypress)

            self._load_profiles_into_ui()
            self._bind_all_hotkeys()
            self._apply_editor_settings()

            self.tray = GhostKeyTray(self.window, on_open_settings=self.on_open_settings)

            if not self.settings.get("behavior", "start_minimized"):
                self.window.show_all()
            else:
                self.window.hide()

            self._push_status(f"Ready. Pads: {len(self.settings.get_profiles())}")
            logger.info("GhostKey application started successfully")
            logger.info("Hotkey map: %s", {p.get('name'): p.get('hotkey') for p in self.settings.get_profiles()})

        except Exception as e:
            logger.error(f"Failed to initialize application: {str(e)}")
            raise

    def _push_status(self, message: str):
        logger.info(message)
        GLib.idle_add(self.footer_status.set_text, message)

    def _normalize_combo(self, combo: str) -> str:
        if not combo:
            return ""
        # Some earlier saves used unicode escapes for < and >; fix them
        combo = combo.replace("\\u003c", "<").replace("\\u003e", ">")
        return combo.strip()

    def _bind_all_hotkeys(self):
        try:
            if hasattr(self, 'listener') and self.listener is not None:
                try:
                    self.listener.stop()
                except Exception:
                    pass
            mapping = {}
            # Per-profile hotkeys
            for prof in self.settings.get_profiles():
                combo = self._normalize_combo(prof.get("hotkey"))
                pid = prof.get("id")
                if combo:
                    def make_cb(profile_id):
                        return lambda: self.type_text_for_profile(profile_id)
                    mapping[combo] = make_cb(pid)
            if mapping:
                from pynput import keyboard
                self.listener = keyboard.GlobalHotKeys(mapping)
                self.listener.start()
                logger.info(f"Bound {len(mapping)} per-pad hotkeys: {list(mapping.keys())}")
            else:
                logger.info("No hotkeys bound (no per-pad combos set)")
        except Exception as e:
            logger.error(f"Failed to bind hotkeys: {e}")
            self._push_status("Failed to bind hotkeys")

    def on_open_settings(self, *_):
        try:
            dialog = SettingsDialog(self.window, self.settings)
            response = dialog.run()
            if response == Gtk.ResponseType.OK:
                new_values = dialog.get_values()
                for key in ('minimize_to_tray', 'start_minimized'):
                    self.settings.set('behavior', key, new_values['behavior'][key])
                self.settings.set('behavior', 'typing_delay', float(new_values['behavior']['typing_delay']))

                # Editor settings
                for k in ('line_numbers','highlight_current_line','style_scheme','font'):
                    self.settings.set('editor', k, new_values['editor'][k])
                self._apply_editor_settings()

                # General settings
                for k in ('confirm_delete','auto_save_on_change'):
                    self.settings.set('general', k, new_values['general'][k])
            dialog.destroy()
        except Exception as e:
            logger.error(f"Error opening settings: {e}")

    def on_open_help(self, *_):
        try:
            dialog = HelpDialog(self.window)
            dialog.run()
            dialog.destroy()
        except Exception as e:
            logger.error(f"Error opening help: {e}")

    def type_text_for_current(self):
        pid = self.settings.get_current_profile_id()
        self.type_text_for_profile(pid)

    def on_save_clicked(self, *_):
        try:
            # Ensure current UI edits are captured into the selected profile (TreeView)
            model, itr = self.profile_selection.get_selected()
            if itr:
                pid = model.get_value(itr, 0)
                prof = self._get_profile_by_id(pid) if pid else None
                if prof:
                    # Pull name
                    prof["name"] = self.name_entry.get_text()
                    # Pull hotkey
                    keyval, mods = self.hk_entry.get_accel()
                    prof["hotkey"] = self._normalize_combo(accel_to_pynput(keyval, mods) if keyval else "")
                    # Pull content
                    start, end = self.textbuffer.get_bounds()
                    prof["content"] = self.textbuffer.get_text(start, end, True)
                    # Update tree store view
                    self._update_row_in_store(pid, name=prof["name"], hotkey=self._human_combo(prof["hotkey"]))
            # Persist to disk
            self.settings.set_profiles(self.profiles)
            # Re-bind hotkeys
            self._bind_all_hotkeys()
            # Feedback
            msg = "Saved changes and rebound hotkeys"
            self._push_status(msg)
            logger.info(msg)
        except Exception as e:
            err = f"Save failed: {e}"
            self._push_status(err)
            logger.error(err)

    def _prepare_for_typing(self) -> float:
        """If GhostKey currently has focus, hide or minimize it to avoid typing into itself.
        Returns a small delay (in seconds) to wait before typing, to allow focus to switch.
        """
        try:
            # Using both is_active and has_toplevel_focus for robustness across WMs
            focused = False
            try:
                focused = bool(self.window.is_active()) or bool(self.window.has_toplevel_focus())
            except Exception:
                pass
            if focused:
                # Respect user's tray preference if set; otherwise minimize
                def hide_or_minimize():
                    try:
                        if self.settings.get("behavior", "minimize_to_tray"):
                            self.window.hide()
                        else:
                            # iconify is equivalent to minimize in most WMs
                            self.window.iconify()
                    except Exception:
                        try:
                            self.window.hide()
                        except Exception:
                            pass
                GLib.idle_add(hide_or_minimize)
                return 0.25
        except Exception:
            pass
        return 0.05  # small settle delay even if not focused

    def type_text_for_profile(self, profile_id: str):
        try:
            def simulate_typing():
                # Prepare focus
                initial_delay = self._prepare_for_typing()
                time.sleep(initial_delay)

                prof = self._get_profile_by_id(profile_id)
                if not prof:
                    return
                text = prof.get("content", "")
                text = self._render_text(text)
                if text:
                    from pynput import keyboard
                    keyboard_controller = keyboard.Controller()
                    typing_delay = self.settings.get("behavior", "typing_delay")
                    i = 0
                    while i < len(text):
                        ch = text[i]
                        if ch == "\t":
                            # Use robust key events for Tab
                            try:
                                keyboard_controller.press(keyboard.Key.tab)
                                keyboard_controller.release(keyboard.Key.tab)
                            except Exception:
                                keyboard_controller.type("\t")
                            time.sleep(typing_delay)
                            i += 1
                            continue
                        elif ch == "\n":
                            # Use robust key events for Enter
                            try:
                                keyboard_controller.press(keyboard.Key.enter)
                                keyboard_controller.release(keyboard.Key.enter)
                            except Exception:
                                keyboard_controller.type("\n")
                            time.sleep(typing_delay)
                            i += 1
                            continue
                        else:
                            keyboard_controller.type(ch)
                            time.sleep(typing_delay)
                            i += 1
                    GLib.idle_add(self.footer_status.set_text, "Text inserted successfully!")
                    logger.info("Text inserted successfully")
            Thread(target=simulate_typing, daemon=True).start()
        except Exception as e:
            logger.error(f"Error during text typing: {str(e)}")
            GLib.idle_add(self.footer_status.set_text, f"Error: {str(e)}")

    def on_insert_selected(self, *_):
        token = self.insert_combo.get_active_id() or "[[[DATE]]]"
        self.insert_token(token)

    def on_import_clicked(self, *_):
        try:
            dialog = Gtk.FileChooserDialog(title="Import file into current pad", transient_for=self.window, action=Gtk.FileChooserAction.OPEN)
            dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
            filt = Gtk.FileFilter()
            filt.set_name("Text and code files")
            for pattern in ["*.txt","*.md","*.csv","*.json","*.css","*.html","*.htm","*.py","*.js","*.ts","*.yml","*.yaml","*.ini","*.conf","*.sh","*.go","*.java","*.cpp","*.c","*.rb","*.rs","*.toml","*.xml","*.log","*"]:
                filt.add_pattern(pattern)
            dialog.add_filter(filt)
            if dialog.run() == Gtk.ResponseType.OK:
                path = dialog.get_filename()
                dialog.destroy()
                try:
                    with open(path, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read()
                    # Put into current pad
                    self.textbuffer.handler_block_by_func(self.on_content_changed)
                    self.textbuffer.set_text(content)
                    self.textbuffer.handler_unblock_by_func(self.on_content_changed)
                    # Persist
                    self.on_content_changed()
                    self._push_status(f"Imported: {os.path.basename(path)}")
                except Exception as e:
                    self._push_status(f"Import failed: {e}")
            else:
                dialog.destroy()
        except Exception as e:
            self._push_status(f"Import error: {e}")

    def on_export_clicked(self, *_):
        try:
            # Get current content
            start, end = self.textbuffer.get_bounds()
            text = self.textbuffer.get_text(start, end, True)
            # suggest filename
            pid = self.settings.get_current_profile_id()
            prof = self._get_profile_by_id(pid)
            base = (prof.get('name') or 'pad').strip().replace('/','_').replace('\\','_') if prof else 'pad'
            dialog = Gtk.FileChooserDialog(title="Export current pad", transient_for=self.window, action=Gtk.FileChooserAction.SAVE)
            dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
            dialog.set_current_name(f"{base}.ghk")
            if dialog.run() == Gtk.ResponseType.OK:
                path = dialog.get_filename()
                dialog.destroy()
                try:
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write(text)
                    self._push_status(f"Exported: {os.path.basename(path)}")
                except Exception as e:
                    self._push_status(f"Export failed: {e}")
            else:
                dialog.destroy()
        except Exception as e:
            self._push_status(f"Export error: {e}")

    def insert_token(self, token: str):
        buffer = self.textbuffer
        insert_iter = buffer.get_iter_at_mark(buffer.get_insert())
        buffer.insert(insert_iter, token)
        self.textview.grab_focus()

    def _update_row_in_store(self, pid: str, name: str = None, hotkey: str = None):
        itr = self.profile_store.get_iter_first()
        while itr:
            if self.profile_store.get_value(itr, 0) == pid:
                if name is not None:
                    self.profile_store.set_value(itr, 1, name)
                if hotkey is not None:
                    self.profile_store.set_value(itr, 2, hotkey)
                break
            itr = self.profile_store.iter_next(itr)

    def _get_internal_ip(self) -> str:
        try:
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(('8.8.8.8', 80))
                ip = s.getsockname()[0]
            finally:
                s.close()
            return ip
        except Exception:
            try:
                import socket
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return ''

    _external_ip_cache = None
    def _get_external_ip(self) -> str:
        if self.__class__._external_ip_cache:
            return self.__class__._external_ip_cache
        try:
            import urllib.request
            with urllib.request.urlopen('https://api.ipify.org', timeout=2) as resp:
                ip = resp.read().decode('utf-8').strip()
                # very basic validation
                if 6 <= len(ip) <= 45:
                    self.__class__._external_ip_cache = ip
                    return ip
        except Exception:
            pass
        return ''

    def _get_mac_addr(self) -> str:
        try:
            import uuid
            mac = uuid.getnode()
            return ':'.join(f'{(mac >> ele) & 0xff:02x}' for ele in range(40, -1, -8))
        except Exception:
            return ''

    def _render_text(self, text: str) -> str:
        from datetime import datetime
        import uuid, getpass
        # Build a mapping of token -> replacement
        token_map = {
'DATE': datetime.now().strftime("%Y-%m-%d"),
            'DATE_US': datetime.now().strftime("%m/%d/%Y"),
'TIME': datetime.now().strftime("%H:%M"),
            'TIME_12H': datetime.now().strftime("%I:%M %p"),
            'TIME_SECONDS': datetime.now().strftime("%H:%M:%S"),
            'DATETIME': datetime.now().strftime("%Y-%m-%d %H:%M"),
            'DATETIME_US': datetime.now().strftime("%m/%d/%Y %I:%M %p"),
            'DATETIME_SECONDS': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'ISO8601': datetime.now().isoformat(timespec='seconds'),
            'RFC3339': datetime.now().isoformat(timespec='seconds'),
            'EPOCH': str(int(datetime.now().timestamp())),
            'EPOCH_MS': str(int(datetime.now().timestamp()*1000)),
'YEAR': datetime.now().strftime("%Y"),
            'MONTH_NUM': datetime.now().strftime("%m"),
            'MONTH_NAME': datetime.now().strftime("%B"),
            'DAY': datetime.now().strftime("%d"),
            'WEEKDAY': datetime.now().strftime("%A"),
            'ISO_WEEK': datetime.now().strftime("%G-W%V"),
            'UUID': str(uuid.uuid4()),
            'USERNAME': getpass.getuser(),
            'HOSTNAME': __import__('socket').gethostname(),
            'PUBLIC_HOSTNAME': __import__('socket').getfqdn(),
            'INTERNAL_IP': self._get_internal_ip(),
            'EXTERNAL_IP': self._get_external_ip(),
            'MAC_ADDR': self._get_mac_addr(),
            'HOME': str(Path.home()),
            'CWD': os.getcwd(),
            'PATH': os.environ.get('PATH', ''),
            'SHELL': os.environ.get('SHELL', ''),
            'RAND_INT': __import__('random').randint(0, 10_000_000),
            'RAND_HEX8': f"{__import__('random').getrandbits(32):08x}",
            'TAB': "\t",
            'ENTER': "\n",
        }
        try:
            import email.utils
            token_map['RFC2822'] = email.utils.formatdate(localtime=True)
        except Exception:
            pass
        # Replace triple-bracket tokens only
        for key, val in token_map.items():
            text = text.replace(f"[[[{key}]]]", str(val))
        return text

    def on_window_configure(self, widget, event):
        self.settings.set("appearance", "window_width", event.width)
        self.settings.set("appearance", "window_height", event.height)

    def _load_profiles_into_ui(self):
        # Rebuild internal list and tree model
        self.profile_store.clear()
        self.profiles = self.settings.get_profiles()
        current_id = self.settings.get_current_profile_id()
        select_path = None
        for idx, prof in enumerate(self.profiles):
            it = self.profile_store.append([prof.get("id"), prof.get("name", "Unnamed"), self._human_combo(prof.get("hotkey", ""))])
            if prof.get("id") == current_id:
                select_path = self.profile_store.get_path(it)
        # Select current
        if select_path is not None:
            self.profile_selection.unselect_all()
            self.profile_selection.select_path(select_path)

    def _select_profile_in_list(self, profile_id: str):
        # Find path with matching id in store
        itr = self.profile_store.get_iter_first()
        while itr:
            if self.profile_store.get_value(itr, 0) == profile_id:
                path = self.profile_store.get_path(itr)
                self.profile_selection.unselect_all()
                self.profile_selection.select_path(path)
                self.profile_tree.scroll_to_cell(path)
                break
            itr = self.profile_store.iter_next(itr)

    def _get_profile_by_id(self, pid: str):
        for p in self.profiles:
            if p.get("id") == pid:
                return p
        return None

    def on_profile_selected(self, *args):
        model, itr = self.profile_selection.get_selected()
        if not itr:
            return
        pid = model.get_value(itr, 0)
        if not pid:
            return
        self.settings.set_current_profile_id(pid)
        prof = self._get_profile_by_id(pid)
        self.name_entry.set_text(prof.get("name", ""))
        combo = prof.get("hotkey", "")
        kv, mods = pynput_to_accel(combo) if combo else (0, Gdk.ModifierType(0))
        if kv:
            self.hk_entry.set_accel(kv, mods)
        else:
            self.hk_entry.set_text("")
        self.textbuffer.handler_block_by_func(self.on_content_changed)
        self.textbuffer.set_text(prof.get("content", ""))
        self.textbuffer.handler_unblock_by_func(self.on_content_changed)
        # Update stats for newly selected profile
        self._update_stats()

    def on_add_profile(self, *_):
        import uuid
        new_id = str(uuid.uuid4())
        new_prof = {"id": new_id, "name": "New Pad", "hotkey": "", "content": ""}
        self.profiles.append(new_prof)
        self.settings.set_profiles(self.profiles)
        row = Gtk.ListBoxRow()
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_lbl = Gtk.Label(label=new_prof["name"], xalign=0)
        name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        name_lbl.set_max_width_chars(18)
        hotkey_lbl = Gtk.Label(label=self._human_combo(""), xalign=1)
        hbox.pack_start(name_lbl, True, True, 6)
        hbox.pack_end(hotkey_lbl, False, False, 6)
        row.add(hbox)
        row._profile_id = new_id
        row._name_widget = name_lbl
        row._hotkey_widget = hotkey_lbl
        # Add to model and select
        self.profile_store.append([new_id, new_prof["name"], self._human_combo("")])
        self._select_profile_in_list(new_id)
        self._bind_all_hotkeys()

    def on_remove_profile(self, *_):
        model, itr = self.profile_selection.get_selected()
        if not itr:
            return
        pid = model.get_value(itr, 0)
        if len(self.profiles) <= 1:
            self._push_status("Cannot remove the last pad")
            return
        # Confirm delete if enabled
        try:
            if self.settings.get('general','confirm_delete'):
                md = Gtk.MessageDialog(transient_for=self.window, flags=0, message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.OK_CANCEL, text="Delete this pad?")
                md.format_secondary_text("This action cannot be undone.")
                resp = md.run()
                md.destroy()
                if resp != Gtk.ResponseType.OK:
                    return
        except Exception:
            pass
        # Remove from model and list
        model, itr = self.profile_selection.get_selected()
        if itr:
            model.remove(itr)
        self.profiles = [p for p in self.profiles if p.get("id") != pid]
        self.settings.set_profiles(self.profiles)
        self._select_profile_in_list(self.profiles[0]["id"])
        self._bind_all_hotkeys()

    def on_name_changed(self, entry):
        model, itr = self.profile_selection.get_selected()
        if not itr:
            return
        pid = model.get_value(itr, 0)
        prof = self._get_profile_by_id(pid)
        if not prof:
            return
        prof["name"] = entry.get_text()
        # Update view
        self._update_row_in_store(pid, name=prof["name"])
        self.settings.set_profiles(self.profiles)

    def on_hotkey_changed(self, *_args):
        keyval, mods = self.hk_entry.get_accel()
        combo = accel_to_pynput(keyval, mods) if keyval else ""
        if combo and ('\u003cctrl\u003e' not in combo and '\u003calt\u003e' not in combo and '\u003cshift\u003e' not in combo and '\u003csuper\u003e' not in combo):
            self._push_status("Please include Ctrl/Alt/Shift/Super in the hotkey")
            return
        model, itr = self.profile_selection.get_selected()
        if not itr:
            return
        pid = model.get_value(itr, 0)
        prof = self._get_profile_by_id(pid)
        if not prof:
            return
        # Normalize and save
        norm = self._normalize_combo(combo)
        prof["hotkey"] = norm
        self.settings.set_profiles(self.profiles)
        self._bind_all_hotkeys()
        # Update view
        self._update_row_in_store(pid, hotkey=self._human_combo(norm))
        if norm:
            self._push_status(f"Hotkey set: {norm}")
        else:
            self._push_status("Hotkey cleared")

    def on_content_changed(self, *_):
        model, itr = self.profile_selection.get_selected()
        if not itr:
            return
        pid = model.get_value(itr, 0)
        prof = self._get_profile_by_id(pid)
        if not prof:
            return
        start, end = self.textbuffer.get_bounds()
        prof["content"] = self.textbuffer.get_text(start, end, True)
        self.settings.set_profiles(self.profiles)
        self._update_stats()

    def on_delete_event(self, widget, event):
        if self.settings.get("behavior", "minimize_to_tray"):
            self.window.hide()
            return True
        return False

    def _human_combo(self, combo: str) -> str:
        combo = self._normalize_combo(combo)
        if not combo:
            return ""
        return combo.replace('<ctrl>', 'Ctrl').replace('<alt>', 'Alt').replace('<shift>', 'Shift').replace('<super>', 'Super')

    def _apply_editor_settings(self):
        try:
            if GtkSource is not None:
                # line numbers
                try:
                    self.textview.set_show_line_numbers(bool(self.settings.get('editor','line_numbers')))
                except Exception:
                    pass
                # highlight current line
                try:
                    self.textview.set_highlight_current_line(bool(self.settings.get('editor','highlight_current_line')))
                except Exception:
                    pass
                # font
                try:
                    font = self.settings.get('editor','font') or 'Monospace 10'
                    self.textview.override_font(Pango.FontDescription(font))
                except Exception:
                    pass
                # style scheme
                try:
                    scheme_pref = self.settings.get('editor','style_scheme') or 'auto'
                    mgr = GtkSource.StyleSchemeManager.get_default()
                    if scheme_pref == 'auto':
                        scheme_id = 'oblivion' if bool(self.settings.get('appearance','dark_theme')) else 'classic'
                    elif scheme_pref == 'none':
                        scheme_id = None
                    else:
                        scheme_id = scheme_pref
                    if scheme_id:
                        scheme = mgr.get_scheme(scheme_id)
                        if scheme:
                            if not isinstance(self.textbuffer, GtkSource.Buffer):
                                buf = GtkSource.Buffer()
                                buf.set_text(self.textbuffer.get_text(*self.textbuffer.get_bounds(), True))
                                self.textbuffer = buf
                                self.textview.set_buffer(self.textbuffer)
                            self.textbuffer.set_style_scheme(scheme)
                    else:
                        # none -> use default buffer
                        if isinstance(self.textbuffer, GtkSource.Buffer):
                            # leave as is but without scheme
                            self.textbuffer.set_style_scheme(None)
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"Failed to apply editor settings: {e}")

    def _update_stats(self):
        try:
            buf = self.textbuffer
            start, end = buf.get_bounds()
            text = buf.get_text(start, end, True)
            chars = len(text)
            words = len([w for w in text.split() if w])
            lines = text.count('\n') + (1 if chars > 0 else 0)
            bytes_len = len(text.encode('utf-8'))
            stats = f"Chars: {chars}  Words: {words}  Lines: {lines}  Bytes: {bytes_len}"
            logger.info(f"Stats updated: {stats}")
            GLib.idle_add(self.footer_stats.set_text, stats)
        except Exception as e:
            logger.error(f"Failed to update stats: {e}")

    def on_window_keypress(self, widget, event):
        try:
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            if ctrl:
                if event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
                    self.on_save_clicked()
                    return True
                if event.keyval in (Gdk.KEY_n, Gdk.KEY_N):
                    self.on_add_profile()
                    return True
                if event.keyval == Gdk.KEY_Delete:
                    self.on_remove_profile()
                    return True
                if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                    self.type_text_for_current()
                    return True
        except Exception as e:
            logger.error(f"Hotkey handling error: {e}")
        return False

    def on_quit(self, *args):
        try:
            if hasattr(self, 'listener') and self.listener is not None:
                self.listener.stop()
            Gtk.main_quit()
            logger.info("Application shutdown successfully")
        except Exception as e:
            logger.error(f"Error during shutdown: {str(e)}")


def main():
    try:
        log_dir = Path(appdirs.user_log_dir('ghostkey'))
        log_dir.mkdir(parents=True, exist_ok=True)
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        app = GhostKeyApp()
        Gtk.main()
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()
