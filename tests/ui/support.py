"""Skip a widget test module unless GTK 4 and libadwaita 1 are importable (they exist only in the Flatpak runtime)."""

import pytest


def require_gtk() -> None:
    """Call at module level, before any `gi` or `bazzite_scheduler.ui` import."""
    pytest.importorskip("gi")
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
    except (ValueError, ImportError):
        pytest.skip("GTK 4 and libadwaita 1 are not available", allow_module_level=True)
