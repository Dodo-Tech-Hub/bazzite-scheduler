"""Confirmation notifications accept one response while a prompt is active."""

from pathlib import Path

import pytest

from bazzite_scheduler.engine.notifications import Notification
from bazzite_scheduler.storage.event_state import EventStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import automatic

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")
TOKEN = "41" * 16


@pytest.mark.parametrize(
    ("answer", "expected"), [("run", "run"), ("skip", "skip"), (None, "no_answer")]
)
def test_confirmation_waits_cleans_up_and_ignores_late_presses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None, expected: str
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    store = EventStateStore(tmp_path)
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.automatic.secrets.token_hex", lambda _: TOKEN
    )
    sent: list[Notification] = []
    time = [0.0]

    def send(notice: Notification) -> bool:
        sent.append(notice)
        return True

    def sleep(seconds: float) -> None:
        assert seconds == 1
        time[0] += seconds
        if answer is not None and time[0] == 1:
            assert store.submit_answer(f"{TOKEN}/{answer}")
            assert not store.submit_answer(f"{TOKEN}/skip")
            assert (tmp_path / "asks" / TOKEN).stat().st_mode & 0o777 == 0o600

    result = automatic.ask_by_notification(
        workflow,
        "Event: Battery falls below 20%",
        state=store,
        send=send,
        monotonic=lambda: time[0],
        sleep=sleep,
    )

    assert result == expected
    assert time[0] == (1 if answer else 120)
    [notice] = sent
    assert notice.id == f"ask-{workflow.id}"
    assert notice.title == f"{workflow.name}: run now?"
    assert notice.body.startswith("Event:")
    assert [(button.action, button.target) for button in notice.buttons] == [
        ("app.answer-run", f"{TOKEN}/run"),
        ("app.answer-run", f"{TOKEN}/skip"),
    ]
    assert store.read_answer(TOKEN) is None
    assert not store.submit_answer(f"{TOKEN}/run")
    assert not (tmp_path / "asks" / f"{workflow.id}.waiting").exists()


def test_second_confirmation_cannot_replace_a_waiting_prompt(tmp_path: Path) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    store = EventStateStore(tmp_path)

    def send(_: Notification) -> bool:
        assert (
            automatic.ask_by_notification(workflow, "Schedule", state=store)
            == automatic.AskResult.WAITING
        )
        return False

    assert (
        automatic.ask_by_notification(workflow, "Schedule", state=store, send=send)
        == automatic.AskResult.NO_ANSWER
    )
