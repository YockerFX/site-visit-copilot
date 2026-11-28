from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def test_worktree_scripts_do_not_symlink_data():
    for name in ("agy-issue.sh", "worktree.sh"):
        text = (SCRIPTS / name).read_text(encoding="utf-8")
        assert 'ln -sfn "$REPO/data"' not in text


def test_security_review_script_does_not_run_pytest():
    text = (SCRIPTS / "agy-security-review.sh").read_text(encoding="utf-8")
    assert "uv run pytest" not in text
    assert "untrusted data" in text.lower()
