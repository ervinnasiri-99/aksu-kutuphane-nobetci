#!/usr/bin/python3
"""Native GTK3 + WebKit2 4.0 dark desktop window for Ubuntu/Linux (zero browser chrome)."""
import sys
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.0")
from gi.repository import Gdk, Gtk, WebKit2  # noqa: E402


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
    title = sys.argv[2] if len(sys.argv) > 2 else "Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi"

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)

    win = Gtk.Window(title=title)
    win.set_default_size(1380, 860)
    win.set_position(Gtk.WindowPosition.CENTER)

    rgba = Gdk.RGBA()
    rgba.parse("#0a0b0d")
    win.override_background_color(Gtk.StateFlags.NORMAL, rgba)

    wv = WebKit2.WebView()
    wv.set_background_color(rgba)
    wk_settings = wv.get_settings()
    wk_settings.set_enable_developer_extras(False)
    wk_settings.set_enable_smooth_scrolling(True)
    wv.load_uri(url)

    win.add(wv)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
