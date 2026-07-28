"""Mock: nothing (phase-14.md). Packs are built for real fixture repos in tmp_path and for
this repo's own phases — no monkeypatched subprocess, no stubbed file reads.
"""
import json
import subprocess
import time
from pathlib import Path

import pytest

from vibe import cache, cli, context
from vibe.errors import Misconfigured

ROOT = Path(__file__).resolve().parents[2]


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def write(path, text):
    path.write_text(text, encoding="utf-8")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_repo(tmp_path, *, big_lines=200):
    init_repo(tmp_path)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(
        tmp_path / "docs" / "phases" / "phase-77.md",
        "# Phase 77 — sample\n"
        "Read: pkg/reader.py\n"
        "Build: pkg/new_thing.py, pkg/big_existing.py\n"
        "Gate: scripts/gate --phase 77   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )
    write(tmp_path / "docs" / "state.json", json.dumps({
        "schema": 2, "phase": "77", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }))
    write(tmp_path / "docs" / "invariants.md", "# Invariants\n1. Stdlib only.\n")
    contracts = tmp_path / "docs" / "contracts"
    contracts.mkdir()
    write(contracts / "cli.md", "# vibe CLI contract\nsome text\n")

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(
        pkg / "reader.py",
        '"""Reader module."""\nfrom . import helper\n\n\ndef read():\n    return helper.do_thing()\n',
    )
    write(
        pkg / "helper.py",
        '"""Helper module used by reader."""\n'
        "def do_thing():\n    return 1\n\n\n"
        "def unused_thing():\n    return 2\n",
    )
    write(pkg / "big_existing.py", "\n".join(f"x{i} = {i}" for i in range(big_lines)) + "\n")

    write(
        tmp_path / "docs" / "risks.md",
        "# Risks\n\n"
        "| Risk | Mitigation | Phase | Status |\n"
        "|---|---|---|---|\n"
        "| `pkg/helper.py` does something risky | Reviewed carefully | P77 | open |\n"
        "| `unrelated/file.py` is scary | n/a | P01 | open |\n",
    )

    (tmp_path / "tests" / "phase77").mkdir(parents=True)
    write(tmp_path / "tests" / "phase77" / "test_stuff.py", "def test_x():\n    assert True\n")
    (tmp_path / "tests" / "misc").mkdir(parents=True)
    write(tmp_path / "tests" / "misc" / "test_new_thing_extra.py", "def test_y():\n    assert True\n")

    commit_all(tmp_path, "seed")
    return tmp_path


def test_missing_phase_file_is_misconfigured(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(Misconfigured):
        context.build_pack("99")


def test_rule1_read_line_included_verbatim(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    assert result["ok"]
    text = read(result["path"])
    assert '"""Reader module."""' in text
    assert "from . import helper" in text


def test_rule2_new_target_noted_existing_target_sliced(tmp_path, monkeypatch):
    make_repo(tmp_path, big_lines=200)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "pkg/new_thing.py (new — not yet created)" in text
    assert "pkg/big_existing.py (sliced)" in text
    assert "50 more lines omitted — sliced" in text
    assert "x199 = 199" not in text  # past the 150-line slice cap


def test_rule2_existing_target_under_cap_is_not_sliced(tmp_path, monkeypatch):
    make_repo(tmp_path, big_lines=10)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "pkg/big_existing.py (sliced)" not in text
    assert "x9 = 9" in text


def test_rule3_matching_test_files_included(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "tests/phase77/test_stuff.py" in text
    assert "tests/misc/test_new_thing_extra.py" in text


def test_rule4_direct_import_is_sliced_to_the_symbol_used(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "pkg/helper.py (sliced)" in text
    assert "def do_thing" in text
    assert "def unused_thing" not in text  # not referenced by reader.py, so not pulled in
    assert "TODO(P15)" not in text


def test_rule5_cache_not_built_is_still_a_valid_pack(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    assert result["ok"]
    text = read(result["path"])
    assert "no cache entries built" in text


def test_rule5_fresh_cache_is_included_unlabelled(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    result = context.build_pack("77")

    text = read(result["path"])
    assert "### architecture\n" in text
    assert "Stdlib only" in text
    assert result["stale_cache"] == []


def test_rule5_stale_cache_is_labelled_but_still_used(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()
    write(tmp_path / "docs" / "invariants.md", "# Invariants\n1. Stdlib only.\n2. New.\n")
    commit_all(tmp_path, "touch invariants")

    result = context.build_pack("77")

    text = read(result["path"])
    assert "### architecture (stale)" in text
    assert result["stale_cache"] == ["architecture"]


def test_refresh_rebuilds_cache_before_packing(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77", refresh=True)

    assert result["stale_cache"] == []
    text = read(result["path"])
    assert "no cache entries built" not in text


def test_rule6_matching_risk_row_included_nonmatching_excluded(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "does something risky" in text
    assert "is scary" not in text


def test_deleting_cache_changes_content_but_not_validity(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()
    with_cache = context.build_pack("77")
    with_cache_text = read(with_cache["path"])  # read before the next write clobbers it
    cache.clear()
    without_cache = context.build_pack("77")
    without_cache_text = read(without_cache["path"])

    assert with_cache["ok"] and without_cache["ok"]
    assert with_cache_text != without_cache_text


def test_overflow_drops_sections_in_reverse_priority(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77", pack_max_bytes=900)

    assert result["ok"]
    assert result["dropped"]
    assert result["dropped"][0] == "risks"  # priority 6 drops first


def test_phase_that_cannot_fit_even_bare_fails_cleanly(tmp_path, monkeypatch):
    make_repo(tmp_path)
    write(
        tmp_path / "docs" / "phases" / "phase-78.md",
        "# Phase 78 — huge\nRead: pkg/reader.py\nBuild: pkg/new_thing.py\n"
        "Gate: scripts/gate --phase 78   (must exit 0)\nMock: nothing\n"
        "Accept: " + ("padding " * 500) + "\n",
    )
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("78", pack_max_bytes=100)

    assert result["ok"] is False
    assert result["message"] == "phase 78 does not fit in a context pack — split it"
    assert not (tmp_path / "docs" / "phases" / "phase-78.context.md").exists()


def test_no_extraneous_files_are_pulled_in(tmp_path, monkeypatch):
    make_repo(tmp_path)
    write(tmp_path / "pkg" / "unrelated.py", '"""Not named by the phase."""\n')
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    text = read(result["path"])
    assert "unrelated.py" not in text


def test_cli_context_and_cache_dispatch(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["context", "--phase", "77"])
    assert code == 0
    out = capsys.readouterr().out
    assert "phase-77.context.md" in out

    code = cli.main(["cache", "build"])
    assert code == 0
    assert "built:" in capsys.readouterr().out

    code = cli.main(["cache", "status"])
    assert code == 0
    assert "fresh" in capsys.readouterr().out

    code = cli.main(["cache", "clear"])
    assert code == 0
    assert "cleared:" in capsys.readouterr().out


def test_builds_a_pack_for_every_real_phase_of_this_repo(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)

    phases = sorted(p.stem.split("-")[1] for p in (ROOT / "docs" / "phases").glob("phase-[0-9][0-9].md"))
    assert phases

    for phase in phases:
        started = time.monotonic()
        result = context.build_pack(phase, out_dir=tmp_path)
        elapsed = time.monotonic() - started

        assert result["ok"], f"phase {phase}: {result.get('message')}"
        assert elapsed < 1.0, f"phase {phase} took {elapsed:.2f}s"
        assert f"phase {phase}" in read(result["path"])
