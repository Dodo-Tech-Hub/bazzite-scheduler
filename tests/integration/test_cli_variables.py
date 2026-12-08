from bazzite_scheduler.storage.paths import state_home
from tests.integration.support import install_fixture, run_cli

GREETING = "a1b2c3d4-0001-4000-8000-000000000001"
ESCAPE = "a1b2c3d4-0002-4000-8000-000000000002"
UNKNOWN = "a1b2c3d4-0003-4000-8000-000000000003"


def test_d_overrides_a_declared_variable_for_one_run() -> None:
    install_fixture("vars-greeting.json")
    assert run_cli("run", GREETING).stdout == "Hello World\n"
    result = run_cli("run", GREETING, "-D", "name=Deck")
    assert result.stdout == "Hello Deck\n"
    assert run_cli("run", GREETING).stdout == "Hello World\n"


def test_d_with_an_undeclared_or_builtin_name_is_a_usage_error() -> None:
    install_fixture("vars-greeting.json")
    for argument, message in (
        ("missing=1", '"missing" is not a variable of this workflow.'),
        ("home=/x", '"home" is a built-in variable and cannot be set.'),
    ):
        result = run_cli("run", GREETING, "-D", argument)
        assert result.returncode == 2
        assert result.stdout == ""
        assert result.stderr == f"bazzite-scheduler: {message}\n"
    assert not (state_home() / "runs").exists()


def test_d_without_an_equals_sign_is_a_usage_error() -> None:
    install_fixture("vars-greeting.json")
    assert run_cli("run", GREETING, "-D", "name").returncode == 2


def test_double_dollar_prints_a_literal() -> None:
    install_fixture("vars-escape.json")
    assert run_cli("run", ESCAPE).stdout == "${name}\n"


def test_an_unknown_variable_exits_3_before_any_action() -> None:
    install_fixture("vars-unknown.json")
    result = run_cli("run", UNKNOWN)
    assert result.returncode == 3
    assert result.stdout == ""
    assert "missing" in result.stderr


def test_help_warns_about_the_process_list() -> None:
    result = run_cli("run", "--help")
    assert "process list" in " ".join(result.stdout.split())
