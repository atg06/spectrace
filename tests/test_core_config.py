# OZ-006: configuration loading and validation tests
import json

import pytest

from spectrace.config import ConfigError, build_config, load_config
from spectrace.model import DEFAULT_FAIL_ON, DEFAULT_SPECS, DEFAULT_TESTS


def test_defaults_without_file(project):
    root = project({"a.txt": "x"})
    cfg, warnings, src = load_config(root)
    assert src is None and warnings == []
    assert cfg.specs == DEFAULT_SPECS and cfg.tests == DEFAULT_TESTS
    assert cfg.require == ["code", "test"] and cfg.fail_on == DEFAULT_FAIL_ON
    assert cfg.min_tested == 0 and cfg.min_implemented == 0
    assert cfg.exclude == [] and cfg.prefixes == []


def test_toml_file(project):
    root = project(
        {
            "spectrace.toml": 'specs = ["rfc/*.md"]\nprefixes = ["TASK"]\nrequire = ["code"]\n'
            'fail_on = ["orphan"]\nmin_tested = 80\nmin_implemented = 50.5\n'
        }
    )
    cfg, _, src = load_config(root)
    assert src.endswith("spectrace.toml")
    assert cfg.specs == ["rfc/*.md"] and cfg.prefixes == ["TASK"] and cfg.require == ["code"]
    assert cfg.fail_on == ["orphan"] and cfg.min_tested == 80 and cfg.min_implemented == 50.5


def test_json_file(project):
    root = project({".spectrace.json": json.dumps({"exclude": ["gen/"], "min_tested": 10})})
    cfg, _, src = load_config(root)
    assert src.endswith(".spectrace.json") and cfg.exclude == ["gen/"] and cfg.min_tested == 10


def test_pyproject_section(project):
    root = project({"pyproject.toml": '[project]\nname="x"\n[tool.spectrace]\ntests = ["t/**"]\n'})
    cfg, _, src = load_config(root)
    assert src.endswith("pyproject.toml") and cfg.tests == ["t/**"]


def test_pyproject_without_section_ignored(project):
    root = project({"pyproject.toml": '[project]\nname="x"\n'})
    assert load_config(root)[2] is None


def test_precedence_toml_over_json_over_pyproject(project):
    root = project(
        {
            "spectrace.toml": "min_tested = 1\n",
            ".spectrace.json": '{"min_tested": 2}',
            "pyproject.toml": "[tool.spectrace]\nmin_tested = 3\n",
        }
    )
    assert load_config(root)[0].min_tested == 1
    root2 = project({"spectrace.toml": None}) if False else root
    import os

    os.remove(root + "/spectrace.toml")
    assert load_config(root)[0].min_tested == 2
    os.remove(root + "/.spectrace.json")
    assert load_config(root)[0].min_tested == 3


def test_explicit_config_wins(project):
    root = project({"spectrace.toml": "min_tested = 1\n", "other.json": '{"min_tested": 9}'})
    cfg, _, src = load_config(root, root + "/other.json")
    assert cfg.min_tested == 9 and src.endswith("other.json")


def test_explicit_missing_file(project):
    root = project({"a": "x"})
    with pytest.raises(ConfigError):
        load_config(root, root + "/nope.toml")


def test_unknown_key_warns(project):
    root = project({"spectrace.toml": 'bogus = 1\nspecs = ["a.md"]\n'})
    cfg, warnings, _ = load_config(root)
    assert cfg.specs == ["a.md"]
    assert len(warnings) == 1 and "bogus" in warnings[0]


@pytest.mark.parametrize(
    "table",
    [
        {"specs": "docs/*.md"},
        {"specs": [1]},
        {"tests": {"a": 1}},
        {"exclude": None},
        {"prefixes": "REQ"},
        {"prefixes": ["lower"]},
        {"require": ["code", "nope"]},
        {"require": "code"},
        {"fail_on": ["bad_kind"]},
        {"min_tested": "80"},
        {"min_tested": True},
        {"min_tested": 101},
        {"min_implemented": -1},
    ],
)
def test_wrong_types_raise(table):
    with pytest.raises(ConfigError):
        build_config(table, "test", [])


def test_invalid_toml_and_json(project):
    root = project({"spectrace.toml": "this is = = bad"})
    with pytest.raises(ConfigError):
        load_config(root)
    root2 = project({"spectrace.toml": None}) if False else root
    import os

    os.remove(root + "/spectrace.toml")
    project({".spectrace.json": "{not json"})
    with pytest.raises(ConfigError):
        load_config(root)


def test_json_must_be_object(project):
    root = project({".spectrace.json": "[1,2]"})
    with pytest.raises(ConfigError):
        load_config(root)


def test_toml_without_parser_gives_clear_error(project, monkeypatch):
    import spectrace.config as c

    monkeypatch.setattr(c, "_toml_loader", lambda: None)
    root = project({"spectrace.toml": "min_tested = 1\n"})
    with pytest.raises(ConfigError, match="spectrace.json"):
        load_config(root)
