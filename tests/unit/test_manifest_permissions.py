"""Keep the Flatpak sandbox permissions within the approved set."""

from pathlib import Path


def test_finish_args_match_approved_permissions() -> None:
    manifest = (
        Path(__file__).resolve().parents[2]
        / "io.github.dodotechhub.bazzitescheduler.yml"
    )
    section = (
        manifest.read_text().split("finish-args:\n", 1)[1].split("\nmodules:", 1)[0]
    )
    lines = [line.strip() for line in section.splitlines() if line.strip()]
    entries = [line.removeprefix("- ") for line in lines if not line.startswith("#")]

    assert set(entries) == {
        "--talk-name=org.freedesktop.Flatpak",
        "--filesystem=home",
        "--filesystem=/run/media",
        "--filesystem=/var/mnt",
        "--share=network",
        "--socket=wayland",
        "--socket=fallback-x11",
        "--share=ipc",
        "--device=dri",
        "--filesystem=xdg-config/systemd/user:create",
        "--filesystem=xdg-data/kio/servicemenus:create",
        "--filesystem=xdg-data/nautilus/scripts:create",
        "--filesystem=xdg-data/applications:create",
    }
