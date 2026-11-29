"""Exercise the hygiene gate in an isolated Git index."""

import subprocess

from scripts.repository_hygiene import scan


def test_hygiene_fails_for_generated_path_and_redacts_matches(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    (tmp_path / "README.md").write_text("Synthetic project", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], check=True)
    assert scan() == 0
    capsys.readouterr()

    token = "gh" + "p_" + "x" * 32
    (tmp_path / "README.md").write_text(token, encoding="utf-8")
    (tmp_path / "customer.sql").write_text("-- synthetic test", encoding="utf-8")
    subprocess.run(["git", "add", "README.md", "customer.sql"], check=True)
    assert scan() == 1
    output = capsys.readouterr().out
    assert "suspected GitHub token" in output
    assert "SQL path is absent" in output
    assert token not in output
