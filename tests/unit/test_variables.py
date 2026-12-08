import os
import pwd
import socket
from datetime import datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine import variables
from bazzite_scheduler.engine.contract import FieldType
from bazzite_scheduler.engine.model import ItemList, Kind, Variable
from bazzite_scheduler.engine.variables import RunVariables

MOMENT = datetime.fromisoformat("2026-01-02T03:04:05+01:00")  # a Friday


def test_substitution_rules() -> None:
    values = {"a": "${b}", "b": "X", "name": "Deck"}
    assert variables.substitute("hi ${name}!", values) == "hi Deck!"
    assert variables.substitute("$${name}", values) == "${name}"
    assert variables.substitute("cost $5 and $ {x}", values) == "cost $5 and $ {x}"
    assert variables.substitute("${a}", values) == "${b}"
    assert variables.substitute("${unknown} ${", values) == "${unknown} ${"
    assert variables.substitute("${name}${name}", values) == "DeckDeck"


def test_references_ignore_escapes() -> None:
    text = "${a} $${b} ${c}${a}"
    assert variables.references(text) == ["a", "c", "a"]


@pytest.mark.parametrize(
    ("field_type", "substituted"),
    [
        (FieldType.TEXT, True),
        (FieldType.MULTILINE_TEXT, True),
        (FieldType.TEXT_LIST, True),
        (FieldType.COMMAND, True),
        (FieldType.FILE, True),
        (FieldType.FOLDER, True),
        (FieldType.PATH_LIST, True),
        (FieldType.SCRIPT, False),
        (FieldType.NUMBER, False),
        (FieldType.SWITCH, False),
        (FieldType.CHOICE, False),
        (FieldType.VARIABLE, False),
        (FieldType.APP, False),
        (FieldType.WORKFLOW, False),
        (FieldType.FILE_RULES, False),
    ],
)
def test_substituted_field_types(field_type: FieldType, substituted: bool) -> None:
    assert variables.is_substituted(field_type) is substituted


def test_builtin_values(tmp_path: Path) -> None:
    home = tmp_path / "home"
    values = variables.builtin_values(MOMENT, home, tmp_path / "config")
    assert values["date"] == "2026-01-02"
    assert values["time"] == "03:04:05"
    assert (values["year"], values["month"], values["day"]) == ("2026", "01", "02")
    assert (values["hour"], values["minute"], values["second"]) == ("03", "04", "05")
    assert values["weekday"] == "5"
    assert values["home"] == str(home)
    assert values["user"] == pwd.getpwuid(os.getuid()).pw_name
    assert values["host_name"] == socket.gethostname()
    assert values["event_name"] == ""
    assert set(values) == set(variables.BUILTINS)


def test_user_folders_come_from_user_dirs(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text(
        '# comment\nXDG_DOWNLOAD_DIR="$HOME/Herunterladen"\n'
        'XDG_MUSIC_DIR="/data/music"\nXDG_DESKTOP_DIR="$HOME/"\n',
        encoding="utf-8",
    )
    home = tmp_path / "home"
    values = variables.builtin_values(MOMENT, home, config)
    assert values["downloads_folder"] == f"{home}/Herunterladen"
    assert values["music_folder"] == "/data/music"
    assert values["documents_folder"] == str(home)
    assert values["pictures_folder"] == str(home)


def test_name_pattern_and_builtins() -> None:
    assert variables.NAME_PATTERN.match("a_1")
    assert variables.NAME_PATTERN.match("A" * 64)
    assert not variables.NAME_PATTERN.match("A" * 65)
    assert not variables.NAME_PATTERN.match("1a")
    assert not variables.NAME_PATTERN.match("a-b")
    assert not variables.NAME_PATTERN.match("é")
    assert all(variables.BUILTINS.values())
    assert {"home", "user", "host_name", "weekday", "downloads_folder"} <= set(
        variables.BUILTINS
    )


def test_run_variables_script_env_keeps_case(tmp_path: Path) -> None:
    run = RunVariables(
        [Variable("MyName", "x", False)],
        {},
        MOMENT,
        tmp_path / "home",
        tmp_path / "config",
    )
    env = run.script_env()
    assert env["BS_VAR_MyName"] == "x"
    assert env["BS_VAR_home"] == str(tmp_path / "home")
    assert "BS_VAR_date" in env


def test_run_variables_set_and_get(tmp_path: Path) -> None:
    run = RunVariables([Variable("v", "1", False)], {}, MOMENT, tmp_path, tmp_path)
    assert run.get("v").text == "1"
    run.set("v", "two")
    assert run.get("v").text == "two"
    run.set("v", ItemList.of(Kind.TEXT, ["a", "b"]))
    assert run.get("v").text == "a\nb"
    assert run.get("v").items == ItemList.of(Kind.TEXT, ["a", "b"])
    with pytest.raises(KeyError):
        run.set("undeclared", "x")
    with pytest.raises(KeyError):
        run.set("home", "x")
    assert run.get("home").text == str(tmp_path)


def test_overrides_apply_to_the_run_only(tmp_path: Path) -> None:
    declared = [Variable("v", "1", False)]
    run = RunVariables(declared, {"v": "override"}, MOMENT, tmp_path, tmp_path)
    assert run.get("v").text == "override"
    assert declared[0].value == "1"


def test_prepare_settings_substitutes_per_field_type_and_expands_paths(
    tmp_path: Path,
) -> None:
    from bazzite_scheduler.engine.contract import SettingField
    from bazzite_scheduler.engine.model import SettingValue

    fields = (
        SettingField("t", "T", FieldType.TEXT, ""),
        SettingField("s", "S", FieldType.SCRIPT, ""),
        SettingField("l", "L", FieldType.TEXT_LIST, []),
        SettingField("f", "F", FieldType.FILE, ""),
        SettingField("p", "P", FieldType.PATH_LIST, []),
        SettingField("n", "N", FieldType.NUMBER, 0),
    )
    raw: dict[str, SettingValue] = {
        "t": "a ${x}",
        "s": "echo ${x}",
        "l": ["${x}", "b"],
        "f": "~/docs/${x}.txt",
        "p": ["rel/${x}", "/abs/${x}"],
        "n": 3,
    }
    home, work = tmp_path / "home", tmp_path / "work"
    result = variables.prepare_settings(
        fields, raw, {"x": "X"}, home=home, working_dir=work
    )
    assert result["t"] == "a X"
    assert result["s"] == "echo ${x}"
    assert result["l"] == ["X", "b"]
    assert result["f"] == f"{home}/docs/X.txt"
    assert result["p"] == [f"{work}/rel/X", "/abs/X"]
    assert result["n"] == 3
