#!/usr/bin/env python3
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

class HelpDialog(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(title="GhostKey Help", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(640, 560)
        self.add_buttons(Gtk.STOCK_CLOSE, Gtk.ResponseType.CLOSE)

        content = self.get_content_area()
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.add(outer)

        # Header banner
        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=16)
        title = Gtk.Label()
        title.set_markup("<span size='xx-large'><b>GhostKey</b></span>")
        title.set_xalign(0)
        subtitle = Gtk.Label()
        subtitle.set_markup("<span foreground='#7a7a7a'>Clipboard-free typing, per-pad hotkeys, and smart inserts</span>")
        subtitle.set_xalign(0)
        header.pack_start(title, False, False, 0)
        header.pack_start(subtitle, False, False, 0)
        outer.pack_start(header, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.pack_start(sep, False, False, 0)

        # Scrolled body
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=18)
        scrolled.add(body)
        outer.pack_start(scrolled, True, True, 0)

        def section(header_text: str, content_widget: Gtk.Widget):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            h = Gtk.Label()
            h.set_markup(f"<span size='large'><b>{header_text}</b></span>")
            h.set_xalign(0)
            box.pack_start(h, False, False, 0)
            box.pack_start(content_widget, False, False, 0)
            return box

        def make_label(markup: str) -> Gtk.Label:
            lbl = Gtk.Label()
            lbl.set_use_markup(True)
            lbl.set_xalign(0)
            lbl.set_line_wrap(True)
            lbl.set_max_width_chars(92)
            lbl.set_selectable(True)
            lbl.set_markup(markup)
            return lbl

        # Quick Start
        quick = make_label(
            "1) Create or select a pad from the left pane.\n"
            "2) Enter a Name, optional Hotkey, and content.\n"
            "3) Place your cursor in the target app and either:\n"
            "   • Press the pad's hotkey, or\n"
            "   • Click <b>Run</b> to type the pad now.\n\n"
            "Tip: The app hides/minimizes briefly before typing so it doesn't type into itself."
        )
        body.pack_start(section("Quick Start", quick), False, False, 0)

        # Pads & Hotkeys
        pads = make_label(
            "• <b>Pads (profiles)</b> live in the left pane. Add (+) or remove (–). You cannot remove the last pad.\n"
            "• <b>Per-pad hotkeys</b> must include a modifier (Ctrl/Alt/Shift/Super).\n"
            "• Only per-pad hotkeys are bound. There is no global 'type current pad' hotkey.\n"
            "• Columns (Name, Hotkey) are sortable, and the pane is resizable."
        )
        body.pack_start(section("Pads & Hotkeys", pads), False, False, 0)

        # Insert tokens
        tokens = make_label(
            "Use the <b>Insert</b> dropdown to add tokens that expand at type-time.\n\n"
            "<b>Date/Time</b>: [[[DATE]]], [[[DATE_US]]], [[[TIME]]], [[[TIME_12H]]], [[[TIME_SECONDS]]],\n"
            "[[[DATETIME]]], [[[DATETIME_US]]], [[[DATETIME_SECONDS]]], [[[ISO8601]]], [[[RFC3339]]], [[[RFC2822]]]\n"
            "<b>Epoch</b>: [[[EPOCH]]], [[[EPOCH_MS]]]\n"
            "<b>Identity/System</b>: [[[UUID]]], [[[USERNAME]]], [[[HOSTNAME]]], [[[PUBLIC_HOSTNAME]]]\n"
            "<b>Network</b>: [[[INTERNAL_IP]]], [[[EXTERNAL_IP]]], [[[MAC_ADDR]]]\n"
            "<b>Env/Paths</b>: [[[HOME]]], [[[CWD]]], [[[PATH]]], [[[SHELL]]]\n"
            "<b>Random</b>: [[[RAND_INT]]], [[[RAND_HEX8]]]\n"
            "<b>Control</b>: [[[TAB]]], [[[ENTER]]]\n\n"
            "Example: 'Today is [[[DATE]]] at [[[TIME]]]' → 'Today is 2025-08-10 at 02:12'"
        )
        body.pack_start(section("Insert Tokens", tokens), False, False, 0)

        # Import / Export
        io = make_label(
            "<b>Import</b>: Load a text/code file into the current pad (UTF‑8; errors replaced).\n"
            "<b>Export</b>: Save the current pad content to a file (.ghk by default).\n"
            "Supported patterns include .txt, .md, .csv, .json, .html/.htm, .py, .js/.ts, .yml/.yaml, .ini/.conf,\n"
            ".sh, .go, .java, .cpp/.c, .rb, .rs, .toml, .xml, .log, and others."
        )
        body.pack_start(section("Import / Export", io), False, False, 0)

        # Editor appearance
        editor = make_label(
            "If GtkSourceView is installed, the editor supports line numbers, current-line highlight, font, and\n"
            "style scheme (Auto, Classic, Oblivion, None). Configure these under Settings → Editor."
        )
        body.pack_start(section("Editor Appearance", editor), False, False, 0)

        # Shortcuts
        shortcuts = make_label(
            "<b>In-app shortcuts</b>:\n"
            "• Ctrl+S — Save\n"
            "• Ctrl+N — New pad\n"
            "• Ctrl+Delete — Remove selected pad\n"
            "• Ctrl+Enter — Type Now (current pad)"
        )
        body.pack_start(section("Shortcuts", shortcuts), False, False, 0)

        # Troubleshooting
        tshoot = make_label(
            "• If hotkeys conflict with system shortcuts, pick a different combo.\n"
            "• Some apps restrict simulated input; adjust <b>Typing delay</b> under Settings → Behavior.\n"
            "• Ensure GTK is available: run `python3 -c 'import gi; from gi.repository import Gtk; print(\"GTK OK\")'`.\n"
            "• If using pipx, install with <tt>--system-site-packages</tt> so gi/GTK are visible."
        )
        body.pack_start(section("Troubleshooting", tshoot), False, False, 0)

        # Links
        links = make_label(
            "<b>Links</b>:\n"
            "• Website: <a href='https://ghostkey.cloudwerx.dev'>https://ghostkey.cloudwerx.dev</a>\n"
            "• Repo: <a href='https://github.com/CLOUDWERX-DEV/ghostkey'>https://github.com/CLOUDWERX-DEV/ghostkey</a>\n"
            "• GitHub Org: <a href='https://github.com/CLOUDWERX-DEV'>https://github.com/CLOUDWERX-DEV</a>\n"
            "• Support: <a href='mailto:ghostkey@cloudwerx.dev'>ghostkey@cloudwerx.dev</a>"
        )
        body.pack_start(section("Resources", links), False, False, 0)

        self.show_all()

