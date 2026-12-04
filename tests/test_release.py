"""Garde-fou de build : version affichée = code compilé (anonymator/release.py)."""
from pathlib import Path

from anonymator import release
from anonymator.release import release_problems, version_tuple

ROOT = Path(__file__).resolve().parents[1]


def test_version_tuple():
    assert version_tuple("0.11.0") == (0, 11, 0, 0)
    assert version_tuple("1.2") == (1, 2, 0, 0)
    assert version_tuple("0.12.0-dev") == (0, 12, 0, 0)


def test_ok_on_clean_tagged_commit():
    assert release_problems("0.11.0", ["v0.11.0"], []) == []


def test_refused_when_commit_is_not_the_tag():
    # Cas réel : main a des commits après v0.11.0 mais __version__ vaut encore 0.11.0.
    problems = release_problems("0.11.0", [], [])
    assert len(problems) == 1 and "v0.11.0" in problems[0]


def test_refused_when_tag_is_another_version():
    # Cas de l'exe 0.9.1 : le commit porte un autre tag que la version annoncée.
    assert release_problems("0.11.0", ["v0.9.1"], [])


def test_refused_when_files_modified():
    problems = release_problems("0.11.0", ["v0.11.0"], ["anonymator/ui/about.py"])
    assert len(problems) == 1 and "about.py" in problems[0]


def test_ci_tag_from_environment(monkeypatch):
    monkeypatch.setattr(release, "_git", lambda root, *a: [])
    monkeypatch.setenv("GITHUB_REF_TYPE", "tag")
    monkeypatch.setenv("GITHUB_REF_NAME", "v0.11.0")
    assert release._tags_at_head(ROOT) == ["v0.11.0"]


def test_main_exit_codes(monkeypatch, capsys):
    monkeypatch.setattr(release, "_tags_at_head", lambda root: [])
    monkeypatch.setattr(release, "_dirty", lambda root: [])
    assert release.main(["check"]) == 1
    assert "refusé" in capsys.readouterr().err
    monkeypatch.setattr(release, "_tags_at_head", lambda root: [f"v{release.__version__}"])
    assert release.main(["check"]) == 0
    assert release.main(["nimporte"]) == 2


def test_build_scripts_run_the_guard():
    for script in ("scripts/build.ps1", "scripts/build.sh"):
        text = (ROOT / script).read_text(encoding="utf-8")
        assert "anonymator.release check" in text, script
        assert "hors-release" in text, script


def test_spec_sets_windows_version_resource():
    spec = (ROOT / "anonymator.spec").read_text(encoding="utf-8")
    assert "version=_WIN_VERSION" in spec
    assert "version_tuple(__version__)" in spec


def test_macos_workflow_marks_manual_builds():
    wf = (ROOT / ".github/workflows/build-macos.yml").read_text(encoding="utf-8")
    assert "--hors-release" in wf
