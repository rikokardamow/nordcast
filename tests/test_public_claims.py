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
