"""The README's checklist and PRESENT.md say what Team Desk
does. These tests hold them to the repository: every file
and every test they name exists, and the two properties no
other test covers are checked here."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
WHOLE = README.split("## The whole system")[1].split("\n## ")[0]
PRESENT = (ROOT / "PRESENT.md").read_text(encoding="utf-8")
TESTS = "\n".join(p.read_text(encoding="utf-8")
                  for p in (ROOT / "tests").glob("test_*.py"))


def test_every_proof_is_a_real_test():
    named = re.findall(r"`(test_\w+)`", WHOLE)
    assert len(named) == 7
    for name in named:
        assert f"def {name}(" in TESTS, name


def test_every_file_named_is_there():
    for text in (WHOLE, PRESENT):
        for name in re.findall(
                r"`([\w/.-]+\.(?:py|md|yaml|sh))`", text):
            assert (ROOT / name).exists(), name


def test_every_push_runs_the_tests():
    flow = (ROOT / ".github/workflows/tests.yml").read_text()
    assert re.search(r"^on: \[push", flow, re.M)
    assert "uv run pytest" in flow
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert project["tool"]["pytest"]["ini_options"]["testpaths"]


def test_the_copies_share_one_key_and_one_record():
    compose = (ROOT / "compose.yaml").read_text()
    desk = compose.split("\n  teamdesk:")[1].split("\n  keycloak:")[0]
    assert "replicas: 2" in desk
    assert "TEAMDESK_STATE_KEY_FILE: /run/secrets/state_key" in desk
    assert "secrets: [state_key" in desk
    assert "- audit:/var/lib/team-desk" in desk
