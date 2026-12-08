"""Actions that need a person, and Show when run (FR-017, FR-039, FR-074, research R14)."""

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.questions import Answer, Question
from bazzite_scheduler.engine.runner import (
    RunControl,
    Runner,
    RunState,
    RunSummary,
    ShowAnswer,
    desktop_available,
)
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import make_definition, make_registry

TEXT = SettingField("text", "Text", FieldType.TEXT, "saved")
SECRET = SettingField("token", "Token", FieldType.TEXT, "", secret=True)


class FakeAnswerer:
    def __init__(self, value: str = "yes") -> None:
        self.value = value
        self.calls: list[tuple[Question, float | None]] = []

    def ask(
        self, question: Question, *, stop: threading.Event, deadline: float | None
    ) -> Answer:
        self.calls.append((question, deadline))
        return Answer(True, self.value)


@pytest.fixture(autouse=True)
def desktop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)


def person_action(seen: list[tuple[bool, str]]) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        seen.append((ctx.can_ask, str(settings["text"])))
        return items

    return make_definition(
        "test.person",
        name="Person",
        needs_person=True,
        settings=(TEXT,),
        run=run,
        provides=Kind.ANY,
    )


def go(
    workflow: Workflow,
    *definitions: ActionDefinition,
    trigger: Trigger = Trigger.COMMAND_LINE,
    **options: Any,
) -> RunSummary:
    return Runner(make_registry(*definitions)).run(
        workflow,
        run_id=new_id(),
        trigger=trigger,
        working_dir=Path.home(),
        sink=EventSink([]),
        **options,
    )


def test_desktop_available_from_wayland_socket_or_display(tmp_path: Path) -> None:
    assert not desktop_available({})
    assert desktop_available({"DISPLAY": ":0"})
    assert not desktop_available(
        {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": str(tmp_path)}
    )
    (tmp_path / "wayland-0").touch()
    assert desktop_available(
        {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": str(tmp_path)}
    )


@pytest.mark.parametrize(
    ("options", "display", "expected"),
    [
        ({"answerer": FakeAnswerer()}, True, True),
        ({"answerer": FakeAnswerer(), "no_interaction": True}, True, False),
        ({}, True, False),
        ({"answerer": FakeAnswerer()}, False, False),
    ],
)
def test_can_ask_needs_an_answerer_a_desktop_and_interaction(
    monkeypatch: pytest.MonkeyPatch,
    options: dict[str, Any],
    display: bool,
    expected: bool,
) -> None:
    if not display:
        monkeypatch.delenv("DISPLAY")
    seen: list[tuple[bool, str]] = []
    definition = person_action(seen)
    workflow = make_workflow(
        [make_action("test.person", {"if_nobody_can_answer": "use_default"})]
    )
    summary = go(workflow, definition, **options)
    assert summary.result is RunResult.SUCCEEDED
    assert seen == [(expected, "saved")]


def test_fail_with_nobody_to_answer_fails_without_calling_run() -> None:
    seen: list[tuple[bool, str]] = []
    workflow = make_workflow(
        [make_action("test.person", title="Pick one"), make_action("test.person")]
    )
    summary = go(workflow, person_action(seen))
    assert (summary.result, summary.reason) == (
        RunResult.FAILED,
        Reason.NOBODY_CAN_ANSWER,
    )
    assert (
        summary.message
        == 'Action 1 "Pick one" needs someone to answer, but nobody can.'
    )
    assert seen == []
    assert [a.outcome for a in summary.actions] == [
        ActionOutcome.FAILED,
        ActionOutcome.NOT_RUN,
    ]


def test_needs_person_when_follows_a_setting() -> None:
    seen: list[tuple[bool, str]] = []

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        seen.append((ctx.can_ask, str(settings["mode"])))
        return items

    mode = SettingField("mode", "Mode", FieldType.TEXT, "auto")
    definition = make_definition(
        "test.maybe",
        name="Maybe",
        settings=(mode,),
        needs_person_when=("mode", "ask"),
        run=run,
    )
    ok = go(make_workflow([make_action("test.maybe")]), definition)
    assert ok.result is RunResult.SUCCEEDED and seen == [(False, "auto")]
    bad = go(make_workflow([make_action("test.maybe", {"mode": "ask"})]), definition)
    assert bad.reason is Reason.NOBODY_CAN_ANSWER


def test_ask_goes_through_the_answerer_and_waiting_does_not_count() -> None:
    answerer = FakeAnswerer("blue")
    answers: list[str] = []
    states: list[RunState] = []
    control = RunControl()

    class Slow(FakeAnswerer):
        def ask(
            self, question: Question, *, stop: threading.Event, deadline: float | None
        ) -> Answer:
            states.append(control.state)
            time.sleep(1.3)
            return super().ask(question, stop=stop, deadline=deadline)

    answerer = Slow("blue")

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        answers.append(ctx.ask(Question("Colour", "Pick")).text)
        time.sleep(0.3)
        return items

    definition = make_definition("test.ask", name="Ask", needs_person=True, run=run)
    workflow = make_workflow([make_action("test.ask")], timeout_seconds=2)
    summary = go(workflow, definition, answerer=answerer, control=control)
    assert summary.result is RunResult.SUCCEEDED
    assert answers == ["blue"] and answerer.calls[0][0] == Question("Colour", "Pick")
    assert states == [RunState.WAITING_FOR_ANSWER]


def test_ask_without_an_answer_possible_is_an_action_error() -> None:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.ask(Question())
        return items

    definition = make_definition("test.ask", name="Ask", run=run)
    summary = go(make_workflow([make_action("test.ask")]), definition)
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "Nobody can answer" in summary.message


def test_the_desktop_flag_is_the_session_check_alone() -> None:
    seen: list[bool] = []

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        seen.append(ctx.desktop_available)
        return items

    definition = make_definition("test.d", name="D", run=run)
    go(make_workflow([make_action("test.d")]), definition)
    assert seen == [True]


# Show when run


class ShowSession:
    def __init__(self, workflow: Workflow, definition: ActionDefinition) -> None:
        self.control = RunControl()
        self.shown: list[events.ShowWhenRun] = []
        self.summary: RunSummary | None = None
        self.seen = threading.Event()

        def observe(event: events.Event) -> None:
            if isinstance(event, events.ShowWhenRun):
                self.shown.append(event)
                self.seen.set()

        def work() -> None:
            self.summary = Runner(make_registry(definition)).run(
                workflow,
                run_id=new_id(),
                trigger=Trigger.EDITOR,
                working_dir=Path.home(),
                sink=EventSink([observe]),
                control=self.control,
                answerer=FakeAnswerer(),
            )

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def result(self) -> RunSummary:
        self.thread.join(10)
        assert self.summary is not None
        return self.summary


def shown_definition(seen: list[tuple[bool, str]]) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        seen.append((ctx.can_ask, f"{settings['text']}/{settings['token']}"))
        return items

    return make_definition("test.shown", name="Shown", settings=(TEXT, SECRET), run=run)


def test_show_when_run_pauses_and_applies_values_to_this_run_only() -> None:
    seen: list[tuple[bool, str]] = []
    action = make_action("test.shown", {"token": "s3cret"}, show_when_run=True)
    session = ShowSession(make_workflow([action]), shown_definition(seen))
    assert session.seen.wait(5)
    assert session.control.state is RunState.WAITING_FOR_ANSWER
    (event,) = session.shown
    assert event.index == 0
    assert event.settings["text"] == "saved" and event.settings["token"] == "[hidden]"
    assert [f.key for f in event.fields][:2] == ["text", "token"]
    assert seen == []
    session.control.answer_show_when_run(ShowAnswer.continue_with({"text": "changed"}))
    summary = session.result()
    assert summary.result is RunResult.SUCCEEDED
    assert seen == [(True, "changed/s3cret")]
    assert action.settings["token"] == "s3cret" and "text" not in action.settings


def test_an_answer_given_inside_the_event_callback_is_used() -> None:
    seen: list[tuple[bool, str]] = []
    control = RunControl()

    def observe(event: events.Event) -> None:
        if isinstance(event, events.ShowWhenRun):
            control.answer_show_when_run(ShowAnswer.continue_with({"text": "quick"}))

    action = make_action("test.shown", show_when_run=True)
    summary = Runner(make_registry(shown_definition(seen))).run(
        make_workflow([action]),
        run_id=new_id(),
        trigger=Trigger.EDITOR,
        working_dir=Path.home(),
        sink=EventSink([observe]),
        control=control,
        answerer=FakeAnswerer(),
    )
    assert summary.result is RunResult.SUCCEEDED and seen == [(True, "quick/")]


def test_cancel_ends_the_run_stopped() -> None:
    seen: list[tuple[bool, str]] = []
    action = make_action("test.shown", show_when_run=True)
    session = ShowSession(
        make_workflow([make_action("test.shown"), action]), shown_definition(seen)
    )
    assert session.seen.wait(5)
    session.control.answer_show_when_run(ShowAnswer.cancel())
    summary = session.result()
    assert (summary.result, summary.reason) == (RunResult.STOPPED, None)
    assert [a.outcome for a in summary.actions] == [
        ActionOutcome.SUCCEEDED,
        ActionOutcome.NOT_RUN,
    ]


def test_stop_works_while_waiting_for_the_answer() -> None:
    seen: list[tuple[bool, str]] = []
    action = make_action("test.shown", show_when_run=True)
    session = ShowSession(make_workflow([action]), shown_definition(seen))
    assert session.seen.wait(5)
    session.control.stop()
    assert session.result().result is RunResult.STOPPED
    assert seen == []


def test_waiting_for_the_answer_does_not_count_toward_the_timeout() -> None:
    seen: list[tuple[bool, str]] = []
    action = make_action("test.shown", show_when_run=True)
    session = ShowSession(
        make_workflow([action], timeout_seconds=1), shown_definition(seen)
    )
    assert session.seen.wait(5)
    time.sleep(1.5)
    session.control.answer_show_when_run(ShowAnswer.continue_with({}))
    assert session.result().result is RunResult.SUCCEEDED


@pytest.mark.parametrize("trigger", [Trigger.COMMAND_LINE, Trigger.SCHEDULE])
def test_show_when_run_without_the_editor_follows_if_nobody_can_answer(
    trigger: Trigger,
) -> None:
    seen: list[tuple[bool, str]] = []
    definition = shown_definition(seen)
    failing = go(
        make_workflow([make_action("test.shown", show_when_run=True)]),
        definition,
        trigger=trigger,
        answerer=FakeAnswerer(),
    )
    assert (failing.result, failing.reason) == (
        RunResult.FAILED,
        Reason.NOBODY_CAN_ANSWER,
    )
    assert seen == []
    action = make_action(
        "test.shown", {"if_nobody_can_answer": "use_default"}, show_when_run=True
    )
    ok = go(
        make_workflow([action]), definition, trigger=trigger, answerer=FakeAnswerer()
    )
    assert ok.result is RunResult.SUCCEEDED and seen == [(True, "saved/")]


def test_an_action_that_cannot_be_shown_is_not_asked() -> None:
    seen: list[tuple[bool, str]] = []
    definition = make_definition(
        "test.shown",
        name="Shown",
        can_show_when_run=False,
        run=lambda items, settings, ctx: items,
    )
    action = make_action("test.shown", show_when_run=True)
    summary = go(make_workflow([action]), definition, trigger=Trigger.EDITOR)
    assert summary.result is RunResult.SUCCEEDED and seen == []
