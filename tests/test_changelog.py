"""Page « Nouveautés » de l'écran À propos (anonymator/nouveautes.md)."""
import re
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QLabel

from anonymator import __version__, changelog
from anonymator.release import release_problems

ROOT = Path(__file__).resolve().parents[1]

SAMPLE = """# Nouveautés
<!-- commentaire ignoré
## v9.9.9 — 2030-01-01
- jamais lu
-->
## À venir

- pas encore diffusé

## v0.2.0 — 2026-12-01

- Première puce
  qui continue.
- Seconde puce

## v0.1.0 — 2026-09-17
- Une seule puce
"""


def test_parse_ignores_upcoming_and_comments():
    rels = changelog.parse(SAMPLE)
    assert [r.version for r in rels] == ["0.2.0", "0.1.0"]
    assert rels[0].items == ("Première puce qui continue.", "Seconde puce")
    assert rels[0].date == date(2026, 12, 1)
    assert rels[0].date_label == "1er décembre 2026"
    assert rels[1].date_label == "17 septembre 2026"


def test_recent_stops_at_running_version_and_keeps_five():
    rels = [changelog.Release(f"0.{n}.0", date(2026, 1, 1), ("x",)) for n in range(1, 10)]
    shown = changelog.recent(rels, "0.7.0")
    assert [r.version for r in shown] == ["0.7.0", "0.6.0", "0.5.0", "0.4.0", "0.3.0"]
    # tri numérique, pas alphabétique : 0.10.0 passe avant 0.9.0
    rels.append(changelog.Release("0.10.0", date(2026, 1, 1), ("x",)))
    assert changelog.recent(rels, "0.10.0")[0].version == "0.10.0"


def test_missing_file_gives_no_entries(tmp_path):
    assert changelog.load(tmp_path / "absent.md") == []


def test_current_version_has_an_entry():
    """À la release, « À venir » doit être renommé en « vX.Y.Z — date »."""
    assert changelog.has_entry(__version__)


def test_real_file_is_user_facing():
    text = changelog.CHANGELOG_PATH.read_text(encoding="utf-8")
    shown = changelog.recent(changelog.load(), __version__)
    assert len(shown) == changelog.SHOWN
    for rel in changelog.load():
        assert 1 <= len(rel.items) <= 7, rel.version
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    # doc commune aux deux éditions, et pas de jargon de développeur
    for word in ("CAP'nonyme", "Cum'Anonyme", "PR #", "PR ", "commit", "`",
                 "regex", "GLiNER", "PyMuPDF", "RapidOCR", ".py"):
        assert word not in body, word


def test_changelog_shipped_in_exe():
    spec = (ROOT / "anonymator.spec").read_text(encoding="utf-8")
    assert "('anonymator/nouveautes.md', 'anonymator')" in spec


def test_release_refused_without_entry():
    problems = release_problems("0.12.0", ["v0.12.0"], [], has_changelog=False)
    assert len(problems) == 1 and "nouveautes.md" in problems[0]
    assert release_problems("0.12.0", ["v0.12.0"], [], has_changelog=True) == []


def test_about_screen_shows_changelog(qtbot):
    from anonymator.ui.about_screen import AboutScreen
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    scr.show()
    rels = scr.changelog_entries
    assert rels[0].version == __version__
    toggles = scr.changelog_toggles
    assert [t.text().split()[0] for t in toggles] == [f"v{r.version}" for r in rels]
    # version en cours dépliée, les autres repliées
    assert [t.isChecked() for t in toggles] == [True] + [False] * (len(toggles) - 1)
    visible = [l.text() for l in scr.findChildren(QLabel) if l.isVisible()]
    assert any(rels[0].items[0] in t for t in visible)
    assert not any(rels[1].items[0] in t for t in visible)
    toggles[1].click()
    visible = [l.text() for l in scr.findChildren(QLabel) if l.isVisible()]
    assert any(rels[1].items[0] in t for t in visible)


def test_about_screen_without_changelog(qtbot, monkeypatch):
    from anonymator.ui.about_screen import AboutScreen
    monkeypatch.setattr(changelog, "load", lambda *a: [])
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    assert scr.changelog_toggles == []


def test_each_version_links_to_its_tag(qtbot, monkeypatch):
    from anonymator.ui.about_screen import AboutScreen
    opened = []
    monkeypatch.setattr("anonymator.ui.about_screen.QDesktopServices.openUrl",
                        lambda url: opened.append(url.toString()))
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    expected = [f"https://github.com/gudr-perso/Anonymator/tree/v{r.version}"
                for r in scr.changelog_entries]
    for link, url in zip(scr.changelog_links, expected):
        assert url in link.text()
        link.linkActivated.emit(url)
    assert opened == expected


def test_displayed_versions_are_tagged():
    """Le lien ne doit pas mener à une page 404 : chaque version affichée a son tag.
    (La version de l'exe est garantie taguée par `anonymator.release check`.)"""
    import subprocess
    import pytest
    try:
        tags = subprocess.run(["git", "-C", str(ROOT), "tag", "-l", "v*"],
                              capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git indisponible")
    shallow = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True).stdout.strip() == "true"
    missing = [r.version for r in changelog.recent(changelog.load(), __version__)
               if r.version != __version__ and f"v{r.version}" not in tags]
    if missing and shallow:
        # La CI extrait un seul commit et ne voit que son propre tag.
        pytest.skip(f"clone partiel, tags absents : {missing}")
    assert not missing, missing
