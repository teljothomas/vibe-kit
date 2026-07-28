"""Mock: tmp_path files only; no subagent is spawned — the CLI surface is the unit (phase-23.md)."""
import importlib.util
import io
from importlib.machinery import SourceFileLoader
from pathlib import Path

from vibe import cache, cli

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gate"
EXPLORER_PATH = Path(__file__).resolve().parents[2] / "plugins" / "vibe-kit" / "agents" / "explorer.md"

QUESTION = "What does the login helper return?"
ANSWER = "finding: it returns a Session\nwhere:   auth/login.py:42\n"


def load_gate():
    loader = SourceFileLoader("gate_under_test_p23", str(GATE_PATH))
    spec = importlib.util.spec_from_loader("gate_under_test_p23", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def make_source(tmp_path, text="def login():\n    return Session()\n"):
    target = tmp_path / "login.py"
    target.write_text(text, encoding="utf-8")
    return target


def store(monkeypatch, target, question, answer):
    monkeypatch.setattr("sys.stdin", io.StringIO(answer))
    return cli.main(["cache", "answer", str(target), question, "--store"])


def test_store_then_same_query_hits(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)

    assert store(monkeypatch, target, QUESTION, ANSWER) == 0
    capsys.readouterr()

    assert cli.main(["cache", "answer", str(target), QUESTION]) == 0
    assert "it returns a Session" in capsys.readouterr().out


def test_miss_prints_nothing_and_exits_1(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)

    assert cli.main(["cache", "answer", str(target), QUESTION]) == 1
    assert capsys.readouterr().out == ""


def test_one_byte_file_change_misses(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)
    store(monkeypatch, target, QUESTION, ANSWER)
    capsys.readouterr()

    target.write_text("def login():\n    return Session()\n ", encoding="utf-8")

    assert cli.main(["cache", "answer", str(target), QUESTION]) == 1
    assert capsys.readouterr().out == ""


def test_question_wording_is_normalized_but_a_different_question_misses(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)
    store(monkeypatch, target, QUESTION, ANSWER)
    capsys.readouterr()

    assert cli.main(["cache", "answer", str(target), "  what does THE login   helper return? "]) == 0
    capsys.readouterr()
    assert cli.main(["cache", "answer", str(target), "who calls the login helper?"]) == 1
    assert capsys.readouterr().out == ""


def test_eleven_line_store_is_refused_in_one_line_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)
    too_long = "".join(f"line {n}\n" for n in range(11))

    assert store(monkeypatch, target, QUESTION, too_long) == 1
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1
    assert not (tmp_path / "docs" / "cache" / "answers").exists()
    assert cli.main(["cache", "answer", str(target), QUESTION]) == 1


def test_ten_line_store_is_accepted(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)
    exactly_ten = "".join(f"line {n}\n" for n in range(10))

    assert store(monkeypatch, target, QUESTION, exactly_ten) == 0
    capsys.readouterr()
    assert cli.main(["cache", "answer", str(target), QUESTION]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "line 9"


def test_key_folds_in_both_file_and_question(tmp_path):
    target = make_source(tmp_path)
    key_a = cache.answer_key(target, QUESTION)
    key_b = cache.answer_key(target, "a different question entirely")
    assert cache.answer_path(key_a) != cache.answer_path(key_b)


def test_answers_live_under_docs_cache_answers(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    target = make_source(tmp_path)
    store(monkeypatch, target, QUESTION, ANSWER)
    capsys.readouterr()

    written = list((tmp_path / "docs" / "cache" / "answers").glob("*.txt"))
    assert len(written) == 1
    assert len(written[0].stem) == 16


def test_explorer_checks_and_stores_the_cache():
    text = EXPLORER_PATH.read_text(encoding="utf-8")
    assert "vibe cache answer" in text
    assert "--store" in text


def test_phase_23_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["23"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase23", "-q"]
    ]
