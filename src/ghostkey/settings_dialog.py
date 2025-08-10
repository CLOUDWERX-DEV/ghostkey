#!/usr/bin/env python3
import gi
from typing import Tuple

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk

MOD_MAP = [
    (Gdk.ModifierType.CONTROL_MASK, 'ctrl'),
    (Gdk.ModifierType.MOD1_MASK, 'alt'),
    (Gdk.ModifierType.SHIFT_MASK, 'shift'),
    (Gdk.ModifierType.SUPER_MASK, 'super'),
]

SPECIAL_KEYS = {
    Gdk.KEY_Return: 'enter',
    Gdk.KEY_space: 'space',
    Gdk.KEY_Tab: 'tab',
    Gdk.KEY_Escape: 'esc',
    Gdk.KEY_BackSpace: 'backspace',
    Gdk.KEY_Delete: 'delete',
    Gdk.KEY_Insert: 'insert',
    Gdk.KEY_Home: 'home',
    Gdk.KEY_End: 'end',
    Gdk.KEY_Page_Up: 'page_up',
    Gdk.KEY_Page_Down: 'page_down',
    Gdk.KEY_Left: 'left',
    Gdk.KEY_Right: 'right',
    Gdk.KEY_Up: 'up',
    Gdk.KEY_Down: 'down',
}

for i in range(1, 13):
    SPECIAL_KEYS[getattr(Gdk, f'KEY_F{i}')] = f'f{i}'

def accel_to_pynput(keyval: int, mods: Gdk.ModifierType) -> str:
    parts = []
    for mask, name in MOD_MAP:
        if mods & mask:
            parts.append(f"<{name}>")
    # Determine key name
    if keyval in SPECIAL_KEYS:
        keyname = SPECIAL_KEYS[keyval]
    else:
        keyname = Gdk.keyval_name(keyval) or ''
        keyname = keyname.lower()
    if keyname:
        parts.append(keyname)
    return '+'.join(parts)

def pynput_to_accel(combo: str) -> Tuple[int, Gdk.ModifierType]:
    combo = combo.strip()
    if not combo:
        return 0, Gdk.ModifierType(0)
    parts = combo.split('+')
    mods = Gdk.ModifierType(0)
    keyname = None
    for p in parts:
        p = p.strip().lower()
        if p.startswith('<') and p.endswith('>'):
            name = p[1:-1]
            for mask, modname in MOD_MAP:
                if name == modname:
                    mods |= mask
                    break
        else:
            keyname = p
    # map keyname back to keyval
    if keyname is None:
        return 0, mods
    # reverse SPECIAL_KEYS
    for kv, name in SPECIAL_KEYS.items():
        if name == keyname:
            return kv, mods
    # letters/numbers
    kv = Gdk.keyval_from_name(keyname)
    if kv == 0 and len(keyname) == 1:
        kv = ord(keyname)
    return kv, mods

class HotkeyEntry(Gtk.Entry):
    """Custom entry that captures a key combo and stores it as accel (keyval, mods)."""
    def __init__(self):
        super().__init__()
        self._keyval = 0
        self._mods = Gdk.ModifierType(0)
        self.set_placeholder_text("Press keys…")
        self.set_editable(False)
        self.connect("key-press-event", self._on_key_press)

    def _on_key_press(self, widget, event):
        mods = Gdk.ModifierType(0)
        state = Gdk.ModifierType(event.state)
        for mask, _name in MOD_MAP:
            if state & mask:
                mods |= mask
        self._mods = mods
        self._keyval = event.keyval
        # Update the text to show human-friendly combo
        combo = accel_to_pynput(self._keyval, self._mods)
        # Display as Ctrl+Alt+V (nicer) for the user
        display = combo.replace('<ctrl>', 'Ctrl').replace('<alt>', 'Alt').replace('<shift>', 'Shift').replace('<super>', 'Super')
        self.set_text(display)
        return True  # prevent default text input

    def set_accel(self, keyval: int, mods: Gdk.ModifierType):
        self._keyval = keyval
        self._mods = mods
        combo = accel_to_pynput(self._keyval, self._mods)
        display = combo.replace('<ctrl>', 'Ctrl').replace('<alt>', 'Alt').replace('<shift>', 'Shift').replace('<super>', 'Super')
        self.set_text(display)

    def get_accel(self):
        return self._keyval, self._mods

class SettingsDialog(Gtk.Dialog):
    def __init__(self, parent, settings):
        super().__init__(title="Settings", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(420, 300)
        self.settings = settings

        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OK, Gtk.ResponseType.OK
        )

        content = self.get_content_area()
        notebook = Gtk.Notebook()
        content.add(notebook)

        # General page
        gen_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.confirm_delete_switch = Gtk.Switch()
        self.confirm_delete_switch.set_active(self.settings.get('general', 'confirm_delete') if 'general' in self.settings.settings else True)
        rowg1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowg1.pack_start(Gtk.Label(label="Confirm before deleting pad", xalign=0), True, True, 0)
        rowg1.pack_end(self.confirm_delete_switch, False, False, 0)
        gen_box.pack_start(rowg1, False, False, 0)

        self.auto_save_switch = Gtk.Switch()
        self.auto_save_switch.set_active(self.settings.get('general', 'auto_save_on_change') if 'general' in self.settings.settings else True)
        rowg2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowg2.pack_start(Gtk.Label(label="Auto-save changes", xalign=0), True, True, 0)
        rowg2.pack_end(self.auto_save_switch, False, False, 0)
        gen_box.pack_start(rowg2, False, False, 0)
        notebook.append_page(gen_box, Gtk.Label(label="General"))

        # Editor page
        ed_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.line_nums_switch = Gtk.Switch()
        try:
            self.line_nums_switch.set_active(self.settings.get('editor', 'line_numbers'))
        except Exception:
            self.line_nums_switch.set_active(True)
        rowe1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowe1.pack_start(Gtk.Label(label="Show line numbers", xalign=0), True, True, 0)
        rowe1.pack_end(self.line_nums_switch, False, False, 0)
        ed_box.pack_start(rowe1, False, False, 0)

        self.hl_line_switch = Gtk.Switch()
        try:
            self.hl_line_switch.set_active(self.settings.get('editor', 'highlight_current_line'))
        except Exception:
            self.hl_line_switch.set_active(True)
        rowe2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowe2.pack_start(Gtk.Label(label="Highlight current line", xalign=0), True, True, 0)
        rowe2.pack_end(self.hl_line_switch, False, False, 0)
        ed_box.pack_start(rowe2, False, False, 0)

        # Style scheme selection
        self.scheme_combo = Gtk.ComboBoxText()
        for key, label in [("auto","Auto"),("classic","Classic (light)"),("oblivion","Oblivion (dark)"),("none","None")]:
            self.scheme_combo.append(key, label)
        try:
            current_scheme = self.settings.get('editor','style_scheme') or 'auto'
        except Exception:
            current_scheme = 'auto'
        self.scheme_combo.set_active_id(current_scheme)
        rowe3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowe3.pack_start(Gtk.Label(label="Style scheme", xalign=0), True, True, 0)
        rowe3.pack_end(self.scheme_combo, False, False, 0)
        ed_box.pack_start(rowe3, False, False, 0)

        # Font entry
        self.font_entry = Gtk.Entry()
        try:
            self.font_entry.set_text(self.settings.get('editor','font'))
        except Exception:
            self.font_entry.set_text("Monospace 10")
        rowe4 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rowe4.pack_start(Gtk.Label(label="Editor font (Pango desc)", xalign=0), True, True, 0)
        rowe4.pack_end(self.font_entry, False, False, 0)
        ed_box.pack_start(rowe4, False, False, 0)

        notebook.append_page(ed_box, Gtk.Label(label="Editor"))



        # Behavior page
        beh_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.minimize_switch = Gtk.Switch()
        self.minimize_switch.set_active(self.settings.get('behavior', 'minimize_to_tray'))
        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row1.pack_start(Gtk.Label(label="Minimize to tray on close", xalign=0), True, True, 0)
        row1.pack_end(self.minimize_switch, False, False, 0)
        beh_box.pack_start(row1, False, False, 0)

        self.start_min_switch = Gtk.Switch()
        self.start_min_switch.set_active(self.settings.get('behavior', 'start_minimized'))
        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row2.pack_start(Gtk.Label(label="Start minimized to tray", xalign=0), True, True, 0)
        row2.pack_end(self.start_min_switch, False, False, 0)
        beh_box.pack_start(row2, False, False, 0)

        adj = Gtk.Adjustment(
            value=float(self.settings.get('behavior', 'typing_delay')),
            lower=0.0, upper=0.5, step_increment=0.005, page_increment=0.05
        )
        self.delay_spin = Gtk.SpinButton(adjustment=adj, digits=3)
        row3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row3.pack_start(Gtk.Label(label="Typing delay (seconds)", xalign=0), True, True, 0)
        row3.pack_end(self.delay_spin, False, False, 0)
        beh_box.pack_start(row3, False, False, 0)

        notebook.append_page(beh_box, Gtk.Label(label="Behavior"))

        # About page
        about_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)

        # App logo (large)
        try:
            from .assets_util import find_logo, find_company_logo
            from gi.repository import GdkPixbuf
            logo_path = find_logo(True)
            if logo_path:
                # Scale to max 192x192 maintaining aspect (slightly smaller for balance)
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(logo_path), 192, 192, True)
                img = Gtk.Image.new_from_pixbuf(pix)
                img.set_halign(Gtk.Align.CENTER)
                about_box.pack_start(img, False, False, 0)
        except Exception:
            pass

        # Title and subtitle
        title = Gtk.Label()
        title.set_markup("<span size='large'><b>GhostKey</b></span>")
        title.set_xalign(0.5)
        subtitle = Gtk.Label()
        subtitle.set_markup("<span foreground='#7a7a7a'>A clipboard-free text insertion tool for Linux</span>")
        subtitle.set_xalign(0.5)
        about_box.pack_start(title, False, False, 0)
        about_box.pack_start(subtitle, False, False, 0)

        # Company row with small logo and link
        company_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        company_row.set_halign(Gtk.Align.CENTER)
        try:
            from gi.repository import GdkPixbuf
            cw_path = find_company_logo(True)
            if cw_path:
                cw_pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(cw_path), 24, 24, True)
                cw_img = Gtk.Image.new_from_pixbuf(cw_pix)
                company_row.pack_start(cw_img, False, False, 0)
        except Exception:
            pass
        company_label = Gtk.Label()
        company_label.set_markup("<a href='https://cloudwerx.dev'>CLOUDWERX LAB</a>")
        company_row.pack_start(company_label, False, False, 0)
        about_box.pack_start(company_row, False, False, 4)

        # Links section
        links_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        link_items = [
            ("Website", "https://ghostkey.cloudwerx.dev"),
            ("Repository", "https://github.com/CLOUDWERX-DEV/ghostkey"),
            ("GitHub Org", "https://github.com/CLOUDWERX-DEV"),
            ("Support", "mailto:ghostkey@cloudwerx.dev"),
        ]
        for label_text, url in link_items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = Gtk.Label(label=f"{label_text}:")
            label.set_xalign(1.0)
            link = Gtk.Label()
            link.set_markup(f"<a href='{url}'>{url}</a>")
            link.set_xalign(0.0)
            row.pack_start(label, False, False, 0)
            row.pack_start(link, False, False, 0)
            links_box.pack_start(row, False, False, 0)
        about_box.pack_start(links_box, False, False, 6)

        notebook.append_page(about_box, Gtk.Label(label="About"))

        self.show_all()

    def get_values(self):
        # Gather values from widgets
        return {
            'behavior': {
                'minimize_to_tray': self.minimize_switch.get_active(),
                'start_minimized': self.start_min_switch.get_active(),
                'typing_delay': self.delay_spin.get_value()
            },
            'editor': {
                'line_numbers': self.line_nums_switch.get_active(),
                'highlight_current_line': self.hl_line_switch.get_active(),
                'style_scheme': self.scheme_combo.get_active_id() or 'auto',
                'font': self.font_entry.get_text() or 'Monospace 10'
            },
            'general': {
                'confirm_delete': self.confirm_delete_switch.get_active(),
                'auto_save_on_change': self.auto_save_switch.get_active()
            }
        }
