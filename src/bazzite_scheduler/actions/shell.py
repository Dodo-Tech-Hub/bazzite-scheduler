"""Run Shell Script (contracts/actions.md row 15, research A11)."""

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    CheckInput,
    Description,
    FieldType,
    Option,
    Problem,
    RunContext,
    SettingField,
    Settings,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from bazzite_scheduler.host import bridge

CATEGORY = "Utilities"
SHELLS = ("bash", "sh", "zsh", "fish", "python3")
MAX_SCRIPT_BYTES = 100_000  # ponytail: one limit for every shell, raise it when a real script needs more
STDERR_LINES = 20

SAMPLES = {
    ("posix", "stdin"): "while IFS= read -r line; do printf '%s\\n' \"$line\"; done",
    ("posix", "arguments"): 'for item in "$@"; do printf \'%s\\n\' "$item"; done',
    ("fish", "stdin"): "while read -l line\n    printf '%s\\n' $line\nend",
    ("fish", "arguments"): "for item in $argv\n    printf '%s\\n' $item\nend",
    (
        "python3",
        "stdin",
    ): "import sys\nfor line in sys.stdin.read().splitlines():\n    print(line)",
    ("python3", "arguments"): "import sys\nfor item in sys.argv[1:]:\n    print(item)",
}


def sample_script(shell: str, pass_input: str) -> str:
    family = shell if shell in ("fish", "python3") else "posix"
    return SAMPLES[(family, pass_input)]


def available_shells(in_app: bool) -> list[str]:
    """The shells that exist where the script would run (one bridge call)."""
    command = bridge.HostCommand(
        "sh",
        (
            "-c",
            'for s do command -v -- "$s" >/dev/null && echo "$s"; done',
            "sh",
            *SHELLS,
        ),
        in_app=in_app,
    )
    result = bridge.run(command)
    return [line for line in result.stdout.splitlines() if line in SHELLS]


def _arguments(shell: str, script: str, items: tuple[str, ...]) -> list[str]:
    if shell in ("bash", "sh", "zsh"):
        return ["-c", script, shell, *items]
    return ["-c", script, *items]


def _shell_script(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    shell = str(settings["shell"])
    values = items.values
    by_stdin = settings["pass_input"] == "stdin"  # noqa: S105
    stdin = "".join(f"{v}\n" for v in values) if by_stdin else None
    result = ctx.run_host(
        shell,
        _arguments(shell, str(settings["script"]), () if by_stdin else values),
        env=ctx.script_env(),
        stdin=stdin,
        in_app=settings["run_on"] == "app",
    )
    errors = result.stderr.splitlines()[-STDERR_LINES:]
    failed = result.exit_status != 0
    for line in errors:
        ctx.log(line, LogLevel.WARNING if failed else LogLevel.INFO)
    if failed:
        raise ActionError(f"The script ended with status {result.exit_status}.")
    lines = [line for line in result.stdout.splitlines() if line]
    return ItemList.of(Kind.TEXT, lines)


def _check(check: CheckInput) -> list[Problem]:
    if len(str(check.settings.get("script", "")).encode()) > MAX_SCRIPT_BYTES:
        return [Problem("The script is longer than 100 000 bytes.")]
    return []


SHELL_SCRIPT = ActionDefinition(
    id="utilities.shell-script",
    version=1,
    name="Run Shell Script",
    category=CATEGORY,
    description=Description(
        summary="Runs your own script with the input as standard input or arguments.",
        input="Optional text, one item per line.",
        result="The lines the script printed, one item each.",
        options="Shell, how the input is passed, and where to run. Variables are in BS_VAR_<name>.",
    ),
    keywords=("bash", "script", "command", "terminal", "python", "fish"),
    accepts=frozenset({Kind.TEXT}),
    input_optional=True,
    provides=Kind.TEXT,
    runs_on_host=True,
    settings=(
        SettingField(
            key="shell",
            label="Shell",
            type=FieldType.CHOICE,
            default="bash",
            options=tuple(Option(s, s) for s in SHELLS),
            touch=Touch(TouchKind.COMMAND),
        ),
        SettingField(
            key="pass_input",
            label="Pass input",
            type=FieldType.CHOICE,
            default="stdin",
            options=(
                Option("stdin", "To standard input"),
                Option("arguments", "As arguments"),
            ),
        ),
        SettingField(
            key="run_on",
            label="Run on",
            type=FieldType.CHOICE,
            default="host",
            options=(Option("host", "This PC"), Option("app", "Inside the app")),
        ),
        SettingField(
            key="script",
            label="Script",
            type=FieldType.SCRIPT,
            default=sample_script("bash", "stdin"),
            required=True,
        ),
    ),
    check=_check,
    run=_shell_script,
)
