from pathlib import Path

import pytest

from bazzite_scheduler.triggers import desktop_sync
from bazzite_scheduler.triggers.desktop_sync import install_custom_icon
from tests.unit.builders import make_workflow

PNG = b"\x89PNG\r\n\x1a\n"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"/>'


def test_install_icon_replaces_other_extension_and_keeps_private_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path)
    workflow_id = make_workflow().id
    assert install_custom_icon(workflow_id, PNG, ".png") == "custom.png"
    png = tmp_path / "icons" / f"{workflow_id}.png"
    assert png.read_bytes() == PNG
    assert png.stat().st_mode & 0o777 == 0o600
    assert install_custom_icon(workflow_id, SVG, ".svg") == "custom.svg"
    assert not png.exists()
    assert png.with_suffix(".svg").read_bytes() == SVG


@pytest.mark.parametrize(
    ("data", "suffix"),
    [
        (b"", ".png"),
        (SVG, ".jpg"),
        (PNG + bytes(1024 * 1024), ".png"),
        (b"<not-svg/>", ".svg"),
    ],
)
def test_refuses_unsupported_or_oversized_icons(data: bytes, suffix: str) -> None:
    with pytest.raises(ValueError):
        install_custom_icon(make_workflow().id, data, suffix)


def test_svg_document_types_are_refused() -> None:
    data = b'<!DOCTYPE svg [<!ENTITY name "example">]><svg>&name;</svg>'
    with pytest.raises(ValueError, match="document type"):
        install_custom_icon(make_workflow().id, data, ".svg")
