"""The start script must protect the operator key and existing settings."""

import re

from dotenv import dotenv_values

from scripts.start import REPO, create_env_file


def test_new_env_file_gets_its_own_random_key(tmp_path, capsys):
    assert create_env_file(tmp_path / "one") is True
    assert create_env_file(tmp_path / "two") is True
    first = dotenv_values(tmp_path / "one" / ".env")
    second = dotenv_values(tmp_path / "two" / ".env")
    assert len(first["ATN_OPERATOR_KEY"]) >= 40
    assert first["ATN_OPERATOR_KEY"] != second["ATN_OPERATOR_KEY"]
    assert first["ATN_LLM"] == "mock"
    assert first["ATN_OPERATOR_KEY"] not in capsys.readouterr().out


def test_existing_env_file_is_never_replaced(tmp_path):
    (tmp_path / ".env").write_text("ATN_OPERATOR_KEY=mine\n", "utf-8")
    assert create_env_file(tmp_path) is False
    assert (tmp_path / ".env").read_text("utf-8") == "ATN_OPERATOR_KEY=mine\n"


def test_example_file_holds_no_keys():
    example = (REPO / ".env.example").read_text("utf-8")
    assert re.findall(r"KEY=(.*)", example) == ["", "", ""]
