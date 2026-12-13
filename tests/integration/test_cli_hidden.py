"""Hidden commands and trigger wiring (research R19, R20, R22, R26)."""

import io
import json
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.cli import main as cli
from bazzite_scheduler.engine.events import Event
from bazzite_scheduler.engine.hooks import Quiet, RunWith, StartDecision
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import ItemList, Kind, Trigger, Workflow
from bazzite_scheduler.storage.paths import data_home, state_home
from bazzite_scheduler.triggers import SyncReport
from tests.integration.support import FIXTURES, install_fixture, run_cli

WORKFLOW = "6f1c2a8e-3b4d-4c5e-9f00-112233445566"
TOKEN = "0123456789abcdef0123456789abcdef"


class Hooks:
    def __init__(self, decision: StartDecision, rounds: int = 1) -> None:
        self.decision = decision
        self.rounds = rounds
        self.starts = 0

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        self.starts += 1
        return self.decision

    def on_event(self, event: Event) -> None:
        pass

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        return self.starts < self.rounds


def records(workflow_id: str = WORKFLOW) -> list[dict[str, object]]:
    folder = state_home() / "runs" / workflow_id
    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]


def test_hidden_commands_are_not_in_help() -> None:
    lines = run_cli("--help").stdout.splitlines()
    listed = [line.split()[0] for line in lines if line.startswith("    ")]
    assert listed == ["run", "stop", "list", "schedules"]


@pytest.mark.parametrize("command", ["ask", "notify"])
def test_bad_json_exits_2(command: str) -> None:
    result = run_cli(command, stdin="{not json")
    assert result.returncode == 2
    assert result.stderr.startswith("bazzite-scheduler: ")


def test_a_notification_without_a_title_exits_2() -> None:
    result = run_cli("notify", stdin=json.dumps({"id": "a", "body": "b"}))
    assert result.returncode == 2


@pytest.mark.parametrize(
    ("command", "payload"),
    [
        ("ask", {"title": "Colour"}),
        ("notify", {"id": "n1", "title": "Done", "body": "It ran."}),
    ],
)
def test_a_build_without_ui_exits_3_with_one_line(
    command: str, payload: dict[str, str]
) -> None:
    result = run_cli(command, stdin=json.dumps(payload))
    assert result.returncode == 3
    assert (
        result.stderr
        == f"bazzite-scheduler: {command} is not available in this build.\n"
    )


def test_trigger_names_are_validated_and_recorded() -> None:
    workflow_id = install_fixture("scheduled_daily.json")
    bad = run_cli("run", workflow_id, "--trigger", "Cron")
    assert bad.returncode == 2
    good = run_cli("run", workflow_id, "--trigger", "Schedule")
    assert good.returncode == 0
    assert records(workflow_id)[-1]["trigger"] == "Schedule"


def test_event_needs_a_token_and_only_event_takes_one() -> None:
    install_fixture("emit-a-b.json")
    assert run_cli("run", WORKFLOW, "--trigger", "Event").returncode == 2
    assert (
        run_cli("run", WORKFLOW, "--trigger", "Event", "--event", "nope").returncode
        == 2
    )
    assert run_cli("run", WORKFLOW, "--event", TOKEN).returncode == 2


def test_desktop_triggers_exit_3_without_ui(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fixture("emit-a-b.json")
    monkeypatch.setitem(sys.modules, "bazzite_scheduler.ui.desktop_run", None)
    code = cli.main(["run", WORKFLOW, "--trigger", "Quick Action (Dolphin)"])
    assert code == 3
    assert "not available in this build" in capsys.readouterr().err
    assert records() == []


@pytest.mark.parametrize(
    "trigger",
    [
        Trigger.QUICK_ACTION_DOLPHIN,
        Trigger.QUICK_ACTION_FILES,
        Trigger.APPLICATION,
    ],
)
def test_desktop_trigger_hands_selection_and_exit_code_to_adapter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, trigger: Trigger
) -> None:
    module = ModuleType("bazzite_scheduler.ui.desktop_run")
    first = str(tmp_path / "a b.txt")
    second = str(tmp_path / "- second")

    def run_from_desktop(ref: str, **options: object) -> RunOutcome:
        assert ref == WORKFLOW
        assert options["trigger"] == trigger
        assert options["items"] == ItemList.of(Kind.FILE, [first, second])
        assert options["registry"] is not None
        assert options["types"] is triggers.TYPE_RULES
        return RunOutcome(None, None, 7)

    module.__dict__["run_from_desktop"] = run_from_desktop
    monkeypatch.setitem(sys.modules, module.__name__, module)
    assert cli.main(["run", WORKFLOW, "--trigger", trigger, "--", first, second]) == 7
    if trigger == Trigger.QUICK_ACTION_FILES:
        first = str(tmp_path / "%F")
        second = str(tmp_path / "two\nlines%20")
        uris = [Path(first).as_uri(), Path(second).as_uri()]
        assert cli.main(["run", WORKFLOW, "--trigger", trigger, "--", *uris]) == 7


@pytest.mark.parametrize(
    "bad",
    [
        "file://host/x",
        "file:///x%2Fy",
        "file:///x%00",
        "file:///bad%xx",
        "file:///../other",
        "file:///x%ff",
    ],
)
def test_invalid_recovery_uris_reach_the_input_check_undecoded(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    module = ModuleType("bazzite_scheduler.ui.desktop_run")
    uris = ["file:///tmp/%25F", bad]

    def run_from_desktop(_ref: str, **options: object) -> RunOutcome:
        assert options["items"] == ItemList.of(Kind.TEXT, uris)
        return RunOutcome(None, None, 1)

    module.__dict__["run_from_desktop"] = run_from_desktop
    monkeypatch.setitem(sys.modules, module.__name__, module)
    trigger = Trigger.QUICK_ACTION_FILES
    assert cli.main(["run", WORKFLOW, "--trigger", trigger, "--", *uris]) == 1


def test_a_quiet_hook_prints_to_stderr_with_no_record(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fixture("emit-a-b.json")
    hooks = Hooks(Quiet("Not now."))
    monkeypatch.setitem(triggers.TRIGGER_HOOKS, Trigger.SCHEDULE, lambda: hooks)
    code = cli.main(["run", WORKFLOW, "--trigger", "Schedule"])
    captured = capsys.readouterr()
    assert code == 0
    assert captured.err == "bazzite-scheduler: Not now.\n" and captured.out == ""
    assert records() == [] if (state_home() / "runs" / WORKFLOW).exists() else True


def test_again_repeats_start_run_with_the_same_hooks_and_keeps_the_last_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fixture("emit-a-b.json")
    hooks = Hooks(RunWith(ItemList.of(Kind.TEXT, ["x"])), rounds=3)
    made: list[Hooks] = []

    def factory() -> Hooks:
        made.append(hooks)
        return hooks

    monkeypatch.setitem(triggers.TRIGGER_HOOKS, Trigger.FOLDER_CHANGE, factory)
    code = cli.main(["run", WORKFLOW, "--trigger", "Folder change"])
    assert code == 0 and made == [hooks] and hooks.starts == 3
    assert len(records()) == 3


def test_the_event_factory_gets_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fixture("emit-a-b.json")
    tokens: list[str] = []

    def factory(token: str) -> Hooks:
        tokens.append(token)
        return Hooks(Quiet("seen"))

    monkeypatch.setitem(triggers.TRIGGER_HOOKS, Trigger.EVENT, factory)
    assert cli.main(["run", WORKFLOW, "--trigger", "Event", "--event", TOKEN]) == 0
    assert tokens == [TOKEN]


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_a_trust_confirmation_syncs_that_workflow(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    data = json.loads((FIXTURES / "v1" / "emit-a-b.json").read_text())
    data["trust"] = "untrusted"
    path = data_home() / "workflows" / f"{data['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    calls: list[tuple[int, str | None]] = []

    def sync(workflows: object, only: str | None) -> SyncReport:
        calls.append((len(list(workflows)), only))  # type: ignore[call-overload]
        return SyncReport()

    monkeypatch.setattr(triggers, "SYNCS", [sync])
    monkeypatch.setattr(cli, "_confirm_review", lambda summary: True)
    monkeypatch.setattr(sys, "stdin", Terminal())
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True, raising=False)
    assert cli.main(["run", WORKFLOW]) == 0
    assert calls == [(1, WORKFLOW)]
    assert json.loads(Path(path).read_text())["trust"] == "trusted"
