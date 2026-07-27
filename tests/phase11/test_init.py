import subprocess
import sys
from pathlib import Path

def test_vibe_init_scaffolds_project(tmp_path):
    root = Path(__file__).resolve().parent.parent.parent
    templates = root / "plugins" / "vibe-kit" / "templates"
    
    # Run vibe init in tmp_path
    import os
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root)
    cmd = [sys.executable, "-m", "vibe", "init", "--template-dir", str(templates)]
    res = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"vibe init failed: {res.stderr}"
    
    # Verify scaffolded files
    assert (tmp_path / "docs" / "contracts").is_dir()
    assert (tmp_path / "docs" / "phases").is_dir()
    assert (tmp_path / "docs" / "cache").is_dir()
    assert (tmp_path / "docs" / "evidence").is_dir()
    assert (tmp_path / "scripts" / "gate").is_file()
    assert (tmp_path / "docs" / "state.json").is_file()
    assert (tmp_path / "docs" / "governance.json").is_file()
    assert (tmp_path / "docs" / "policy.yaml").is_file()
    assert (tmp_path / ".gitignore").is_file()
    assert "docs/evidence/*.log" in (tmp_path / ".gitignore").read_text()
    
    # Verify vibe doctor passes in the fresh project
    cmd_doc = [sys.executable, "-m", "vibe", "doctor"]
    res_doc = subprocess.run(cmd_doc, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert res_doc.returncode == 0, f"vibe doctor failed in fresh project: {res_doc.stdout} {res_doc.stderr}"

def test_skill_md_caps():
    root = Path(__file__).resolve().parent.parent.parent
    skills_dir = root / "plugins" / "vibe-kit" / "skills"
    
    for skill in ("vibe-init", "next", "approve"):
        skill_path = skills_dir / skill / "SKILL.md"
        assert skill_path.exists(), f"{skill}/SKILL.md not found"
        lines = skill_path.read_text().splitlines()
        assert len(lines) <= 60, f"{skill}/SKILL.md exceeds 60 lines (has {len(lines)})"
