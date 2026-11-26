"""What the public pages say about the proof matches what the code does."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_does_not_say_the_file_was_written_before_the_deadline():
    readme = (ROOT / "README.md").read_text()
    assert "written to a file before its deadline" not in readme
    assert "written to the database before its deadline" in readme
    assert "After midnight the day's rows are written to one file" in readme


def test_stamp_docstring_does_not_call_the_public_repo_private():
    assert "repo is private" not in (ROOT / "src/nordcast/stamp.py").read_text()


def test_figures_are_described_as_sans_serif():
    docs = (ROOT / "docs/README.md").read_text()
    assert "serif 6 to 9" not in docs
    assert "sans-serif type, 6 to 9 pt" in docs


# --- the identity the jobs commit under ---------------------------------------------

NOREPLY = "user.email=236246648+rikokardamow@users.noreply.github.com"


def _commit_lines():
    import re

    for path in sorted(
        [*(ROOT / "jobs").glob("*.py"), *(ROOT / "src/nordcast").rglob("*.py")]
    ):
        text = path.read_text()
        for n, line in enumerate(text.splitlines(), 1):
            if re.search(r"""["']commit["']""", line):
                yield path, n, line, text


def test_every_job_commit_carries_the_noreply_identity():
    import re

    seen, offending = 0, []
    for path, n, line, text in _commit_lines():
        seen += 1
        if "gitid.IDENTITY" in line:
            continue
        # a call through a `git` helper that adds the identity itself
        helper = re.search(r"def git\(.*?\n(?:.*\n){0,3}", text)
        if re.search(r"\bgit\(", line) and helper and "IDENTITY" in helper.group():
            continue
        offending.append(f"{path.relative_to(ROOT)}:{n}")
    assert (
        seen >= 4
    )  # stamp_daily, scorecard, archive, backup: the check looks at something
    assert not offending, f"git commit without the noreply identity: {offending}"


def test_the_identity_is_the_noreply_address():
    from nordcast import gitid

    assert gitid.IDENTITY == ("-c", "user.name=rikokardamow", "-c", NOREPLY)


def test_backup_git_passes_the_noreply_identity(monkeypatch, tmp_path):
    import subprocess

    from nordcast import backup

    seen = []
    monkeypatch.setattr(
        subprocess, "run", lambda cmd, **kw: seen.append(list(cmd)) or None
    )
    backup.git(tmp_path, "commit", "-q", "-m", "Backup")
    (cmd,) = seen
    assert cmd[:3] == ["git", "-C", str(tmp_path)]
    assert NOREPLY in cmd and "user.name=rikokardamow" in cmd
    assert cmd.index(NOREPLY) < cmd.index("commit")  # a git option, before the verb


def test_the_daily_test_run_includes_the_model_groups():
    lines = (ROOT / "ops/run_jobs.sh").read_text().splitlines()
    assert any("pytest" in line and "--all-groups" in line for line in lines[30:45])


def test_the_local_ignore_patterns_are_anchored():
    ignore = (ROOT / ".gitignore").read_text().splitlines()
    for pattern in ("/runs/", "/status/", "/CLAUDE.md"):
        assert pattern in ignore
    for loose in ("runs/", "status/", "CLAUDE.md"):
        assert loose not in ignore


def test_the_archive_script_keeps_its_own_copy_of_the_identity():
    # jobs/archive.py runs as a standalone script (inline dependencies), so it
    # can't import nordcast; its copy has to stay equal to nordcast.gitid's.
    import ast

    from nordcast import gitid

    tree = ast.parse((ROOT / "jobs/archive.py").read_text())
    (copy,) = [
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and node.targets[0].id == "IDENTITY"
    ]
    assert tuple(copy) == gitid.IDENTITY


# --- the record is paused, and the pages say what is true ------------------------------


def test_readme_says_frozen_not_published_every_quarter_hour():
    readme = (ROOT / "README.md").read_text()
    assert "published every quarter-hour" not in readme
    assert "frozen every quarter-hour" in readme


def test_readme_says_the_record_is_paused_and_the_on_time_share_will_not_rise():
    readme = (ROOT / "README.md").read_text()
    assert "will rise" not in readme
    assert (
        "The record is paused: the last call was frozen at 22:55 UTC on 31 October"
        " 2026, and the last stamped day is 30 October. Every quarter-hour since then"
        " is a missed call under the pre-registration and counts in the on-time share"
        " when the record restarts."
    ) in readme


def test_docs_do_not_say_a_forecast_is_written_to_disk_before_its_deadline():
    docs = (ROOT / "docs/README.md").read_text()
    assert "written to disk before its deadline" not in docs
    assert (
        "So every forecast is written to the database with its hash before its"
        " deadline; the next morning the day's rows go into one file, which is"
        " hashed and timestamped, and later each forecast is scored against the"
        " first number Energinet publishes."
    ) in docs


def test_the_outlier_flag_is_not_said_to_be_on_the_scorecard():
    text = (ROOT / "src/nordcast/quality.py").read_text()
    assert "so the scorecard can show it" not in text
    assert "the scorecard does not show it yet" in text
    assert "score.outlier" in text
