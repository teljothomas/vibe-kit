"""Mock: nothing (phase-15.md). Module-cache signature wiring built for real against a
fixture repo in tmp_path — no monkeypatched slice.py.
"""
import subprocess

from vibe import cache


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def test_module_summary_lists_function_and_method_signatures(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "invariants.md").write_text("# Invariants\n1. Stdlib only.\n")
    (tmp_path / "docs" / "policy.yaml").write_text('module_roots:\n  - "app/"\n')
    app = tmp_path / "app"
    app.mkdir()
    (app / "svc.py").write_text(
        '"""svc does the thing."""\n\n\ndef run(x):\n    return x\n\n\nclass Handler:\n'
        "    def handle(self, event):\n        return event\n",
    )
    commit_all(tmp_path, "add app")
    monkeypatch.chdir(tmp_path)

    cache.build()

    summary = (tmp_path / "docs" / "cache" / "module-app.md").read_text()
    assert "def run(x):" in summary
    assert "class Handler:" in summary
    assert "def handle(self, event):" in summary


def test_module_summary_docstring_only_file_has_no_signature_bullets(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "invariants.md").write_text("# Invariants\n1. Stdlib only.\n")
    (tmp_path / "docs" / "policy.yaml").write_text('module_roots:\n  - "app/"\n')
    app = tmp_path / "app"
    app.mkdir()
    (app / "foo.py").write_text('"""foo does the thing."""\n')
    commit_all(tmp_path, "add app")
    monkeypatch.chdir(tmp_path)

    cache.build()

    summary = (tmp_path / "docs" / "cache" / "module-app.md").read_text()
    assert "foo.py" in summary and "foo does the thing" in summary
