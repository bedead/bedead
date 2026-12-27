"""Tests for README quote-marker validation (issue #14)."""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from check_readme_markers import END_MARKER, START_MARKER, check_readme, main, validate_markers


def readme_with(body="##### 🌟 *2000-01-01*\n\n###### Old quote sentinel"):
    return f"# Title\n\n{START_MARKER}\n{body}\n{END_MARKER}\n\nFooter\n"


def run_python(script: Path, cwd: Path, args=(), extra_env=None):
    env = os.environ.copy()
    for key in ("GEMINI_API_KEY", "GROQ_API_KEY", "QUOTE_LENGTH"):
        env.pop(key, None)
    if extra_env:
        env.update(extra_env)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def test_repository_readme_has_valid_markers():
    assert validate_markers((REPO_ROOT / "README.md").read_text(encoding="utf-8")) == []
    assert check_readme(REPO_ROOT / "README.md") == []


@pytest.mark.parametrize(
    "content",
    [
        readme_with(),
        f"{START_MARKER}{END_MARKER}",
        f"Before\n{START_MARKER}\nline one\nline two\n{END_MARKER}\nAfter",
        readme_with("quote with <!-- not a marker --> inside"),
    ],
)
def test_validate_markers_accepts_valid_content(content):
    assert validate_markers(content) == []


@pytest.mark.parametrize(
    "content, expected_errors",
    [
        ("# No markers here\n", ["Missing <!-- QUOTE:START --> marker.", "Missing <!-- QUOTE:END --> marker."]),
        (f"{START_MARKER}\nquote\n", ["Missing <!-- QUOTE:END --> marker."]),
        (f"quote\n{END_MARKER}\n", ["Missing <!-- QUOTE:START --> marker."]),
        (f"{START_MARKER}\na\n{START_MARKER}\nb\n{END_MARKER}\n", ["Found 2 <!-- QUOTE:START --> markers; expected exactly one."]),
        (f"{START_MARKER}\na\n{END_MARKER}\nb\n{END_MARKER}\n", ["Found 2 <!-- QUOTE:END --> markers; expected exactly one."]),
        (f"{END_MARKER}\nquote\n{START_MARKER}\n", ["<!-- QUOTE:START --> must appear before <!-- QUOTE:END -->."]),
    ],
)
def test_validate_markers_reports_invalid_content(content, expected_errors):
    assert validate_markers(content) == expected_errors


def test_check_readme_missing_file_raises_oserror(tmp_path):
    with pytest.raises(OSError):
        check_readme(tmp_path / "missing.md")


def test_cli_returns_zero_for_valid_readme(tmp_path, capsys):
    readme = tmp_path / "README.md"
    readme.write_text(readme_with(), encoding="utf-8")

    assert main([str(readme)]) == 0

    captured = capsys.readouterr()
    assert captured.out.strip() == f"[OK] Quote markers are valid in {readme}."
    assert captured.err == ""


def test_cli_returns_one_for_invalid_readme(tmp_path, capsys):
    readme = tmp_path / "README.md"
    readme.write_text("# Broken README\n", encoding="utf-8")

    assert main([str(readme)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "[ERROR] Missing <!-- QUOTE:START --> marker." in captured.err
    assert "[ERROR] Missing <!-- QUOTE:END --> marker." in captured.err


def test_cli_defaults_to_readme_in_working_directory(tmp_path, monkeypatch, capsys):
    (tmp_path / "README.md").write_text(readme_with(), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert main([]) == 0
    assert "[OK] Quote markers are valid in README.md." in capsys.readouterr().out


def test_cli_reports_unreadable_file(tmp_path, capsys):
    missing = tmp_path / "missing.md"
    assert main([str(missing)]) == 1
    assert f"Could not read {missing}" in capsys.readouterr().err


def test_cli_reports_non_utf8_file(tmp_path, capsys):
    binary = tmp_path / "README.md"
    binary.write_bytes(b"\xff\xfe\x00\x01")

    assert main([str(binary)]) == 1
    assert f"Could not read {binary}" in capsys.readouterr().err


def test_checker_script_exit_codes(tmp_path):
    valid = tmp_path / "valid.md"
    valid.write_text(readme_with(), encoding="utf-8")
    result = run_python(REPO_ROOT / "check_readme_markers.py", tmp_path, [str(valid)])
    assert result.returncode == 0
    assert "[OK] Quote markers are valid" in result.stdout
    assert result.stderr == ""

    invalid = tmp_path / "invalid.md"
    invalid.write_text("# Broken README\n", encoding="utf-8")
    result = run_python(REPO_ROOT / "check_readme_markers.py", tmp_path, [str(invalid)])
    assert result.returncode == 1
    assert "Missing <!-- QUOTE:START --> marker." in result.stderr
    assert "Missing <!-- QUOTE:END --> marker." in result.stderr


def test_main_aborts_before_generation_when_markers_missing(tmp_path):
    original = "# Profile\n\nA contributor accidentally removed the quote markers.\n"
    readme = tmp_path / "README.md"
    readme.write_text(original, encoding="utf-8")

    # A dummy key proves generation is never attempted: the run aborts first.
    result = run_python(REPO_ROOT / "main.py", tmp_path, extra_env={"GEMINI_API_KEY": "dummy-key"})

    assert result.returncode == 1
    assert "[ERROR] Missing <!-- QUOTE:START --> marker." in result.stderr
    assert "[ERROR] Missing <!-- QUOTE:END --> marker." in result.stderr
    assert "aborting without updating" in result.stderr
    assert result.stdout == ""
    assert readme.read_text(encoding="utf-8") == original


def test_main_aborts_when_markers_are_out_of_order(tmp_path):
    original = f"# Profile\n\n{END_MARKER}\nquote between\n{START_MARKER}\n"
    readme = tmp_path / "README.md"
    readme.write_text(original, encoding="utf-8")

    result = run_python(REPO_ROOT / "main.py", tmp_path, extra_env={"GROQ_API_KEY": "dummy-key"})

    assert result.returncode == 1
    assert "<!-- QUOTE:START --> must appear before <!-- QUOTE:END -->." in result.stderr
    assert "aborting without updating" in result.stderr
    assert result.stdout == ""
    assert readme.read_text(encoding="utf-8") == original


def test_main_still_updates_readme_when_markers_are_valid(tmp_path):
    original = readme_with()
    readme = tmp_path / "README.md"
    readme.write_text(original, encoding="utf-8")

    result = run_python(REPO_ROOT / "main.py", tmp_path)

    assert result.returncode == 0, result.stderr
    assert "[INFO] Skipping model generation: no API key found." in result.stdout
    updated = readme.read_text(encoding="utf-8")
    today = datetime.date.today().strftime("%Y-%m-%d")
    match = re.fullmatch(
        r"# Title\n\n<!-- QUOTE:START -->\n##### 🌟 \*" + re.escape(today) + r"\*\n\n###### (.+)\n<!-- QUOTE:END -->\n\nFooter\n",
        updated,
    )
    assert match is not None, updated
    assert match.group(1).strip() != ""
    assert "Old quote sentinel" not in updated
