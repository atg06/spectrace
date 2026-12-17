# OZ-016: structure checks for action.yml, .pre-commit-hooks.yaml and the CI workflow (stdlib text/regex only)
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load(*parts):
    path = os.path.join(ROOT, *parts)
    if not os.path.exists(path):
        pytest.skip("%s not present (installed from sdist?)" % "/".join(parts))
    with open(path, encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def action():
    return load("action.yml")


@pytest.fixture(scope="module")
def hooks():
    return load(".pre-commit-hooks.yaml")


@pytest.fixture(scope="module")
def ci():
    return load(".github", "workflows", "ci.yml")


@pytest.mark.parametrize("parts", [("action.yml",), (".pre-commit-hooks.yaml",), (".github", "workflows", "ci.yml")])
def test_files_carry_requirement_id(parts):  # OZ-016
    assert "# OZ-016" in load(*parts)


def test_action_top_level_keys(action):  # OZ-016
    for key in ("name", "description", "inputs", "runs"):
        assert re.search(r"^%s:" % key, action, re.M), key
    assert re.search(r"^runs:\n\s+using: composite$", action, re.M)


def test_action_inputs_declared(action):  # OZ-016
    for name in ("path", "args", "python-version", "format"):
        assert re.search(r"^  %s:\n(?:    .*\n)*?    description:" % re.escape(name), action, re.M), name


def test_action_steps(action):  # OZ-016
    assert "uses: actions/setup-python@" in action
    assert re.search(r"python-version: \$\{\{ inputs\.python-version \}\}", action)
    assert "python -m pip install" in action and "github.action_path" in action
    assert re.search(r"^\s+run: \|\n(?:\s+.*\n)*?\s+spectrace check ", action, re.M)
    assert "$GITHUB_STEP_SUMMARY" in action and "--format markdown" in action
    assert re.search(r"if: always\(\)", action)
    # every composite run step needs an explicit shell
    assert action.count("run:") == len(re.findall(r"shell: bash", action))


def test_action_inputs_pass_through_env_not_interpolation(action):  # OZ-016
    """Script injection guard: ${{ inputs.* }} / github.* must never appear inside a run: block."""
    blocks = re.findall(r"run: \|\n((?:[ ]{8,}.*\n?)+)", action)
    assert blocks
    for block in blocks:
        assert "${{" not in block, block
    for var, expr in (
        ("ACTION_PATH", "github.action_path"),
        ("INPUT_PATH", "inputs.path"),
        ("INPUT_ARGS", "inputs.args"),
        ("INPUT_FORMAT", "inputs.format"),
    ):
        assert re.search(r"%s: \$\{\{ %s \}\}" % (var, re.escape(expr)), action), var
    assert 'spectrace check "$INPUT_PATH"' in action


def test_precommit_hook(hooks):  # OZ-016
    assert re.search(r"^- id: spectrace$", hooks, re.M)
    assert re.search(r"^\s+entry: spectrace check$", hooks, re.M)
    assert re.search(r"^\s+language: python$", hooks, re.M)
    assert re.search(r"^\s+pass_filenames: false$", hooks, re.M)
    assert re.search(r"^\s+always_run: true$", hooks, re.M)
    assert re.search(r"^\s+name: ", hooks, re.M) and re.search(r"^\s+description: ", hooks, re.M)


def test_ci_matrix_and_gates(ci):  # OZ-016
    assert re.search(r'python-version: \[(?:"3\.\d+",\s*){4}"3\.\d+"\]', ci)
    versions = re.search(r"python-version: \[(.*?)\]", ci).group(1)
    assert re.findall(r"3\.\d+", versions) == ["3.9", "3.10", "3.11", "3.12", "3.13"]
    for osname in ("ubuntu-latest", "windows-latest", "macos-latest"):
        assert osname in ci
    assert "--cov-fail-under=90" in ci
    assert "--cov=spectrace" in ci
    assert re.search(r"^\s+run: spectrace check \.$", ci, re.M)
    assert "fail-fast: false" in ci
    assert re.search(r"^permissions:\n\s+contents: read$", ci, re.M)
    assert re.search(r"^on:\n\s+push:\n\s+pull_request:", ci, re.M)


def test_ci_has_no_tabs_and_uses_pinned_actions(ci, action):  # OZ-016
    for text in (ci, action):
        assert "\t" not in text
        for uses in re.findall(r"uses: (\S+)", text):
            assert "@" in uses, uses
