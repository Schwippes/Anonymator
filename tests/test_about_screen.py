from PySide6.QtWidgets import QLabel, QPushButton
from anonymator.ui.about_screen import AboutScreen
from anonymator.ui.about import COMPONENTS, COPYRIGHT, REPO_URL
from anonymator.brand import lock_brand, reset_brand
from anonymator import __version__


def test_shows_version(qtbot):
    scr = AboutScreen(on_back=lambda: None)
    qtbot.addWidget(scr)
    assert __version__ in scr.version_badge.text()


def _texts(scr):
    return [l.text() for l in scr.findChildren(QLabel)]


def test_every_component_is_shown(qtbot):
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    texts = _texts(scr)
    for c in COMPONENTS:
        assert c.name in texts
        assert c.licence in texts


def test_legal_notices_shown(qtbot):
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    assert scr.copyright_label.text() == COPYRIGHT
    assert "SANS AUCUNE GARANTIE" in scr.warranty_label.text()


def test_source_button_has_no_tag_and_opens_repo(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr("anonymator.ui.about_screen.QDesktopServices.openUrl",
                        lambda url: opened.append(url.toString()))
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    assert "tag" not in scr.source_btn.text()
    for b in scr.findChildren(QPushButton):
        assert "tag v" not in b.text()
    scr.source_btn.click()
    assert opened == [REPO_URL]


def test_licence_buttons_open_local_files(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr("anonymator.ui.about_screen.QDesktopServices.openUrl",
                        lambda url: opened.append(url))
    scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
    scr.licence_btn.click(); scr.third_party_btn.click()
    assert [u.isLocalFile() for u in opened] == [True, True]
    assert opened[0].toLocalFile().endswith("LICENSE")
    assert opened[1].toLocalFile().endswith("third-party-licenses")


def test_both_editions_show_same_licences(qtbot):
    seen = []
    for key in ("cap", "cuma"):
        lock_brand(key)
        scr = AboutScreen(on_back=lambda: None); qtbot.addWidget(scr)
        seen.append(sorted(t for t in _texts(scr) if t in {c.licence for c in COMPONENTS}))
        reset_brand()
    assert seen[0] == seen[1] and seen[0]


def teardown_function():
    reset_brand()


def test_contact_button(qtbot):
    scr = AboutScreen(on_back=lambda: None)
    qtbot.addWidget(scr)
    assert scr.contact_btn is not None


def test_pas_de_contact_sans_formulaire(qtbot, monkeypatch):
    import anonymator.brand as brand
    from dataclasses import replace
    monkeypatch.setitem(brand.BRANDS, "cuma", replace(brand.BRANDS["cuma"], form_url=None))
    lock_brand("cuma")
    scr = AboutScreen(on_back=lambda: None)
    qtbot.addWidget(scr)
    assert scr.contact_btn is None


def test_back_navband(qtbot):
    from anonymator.ui.components.nav_band import NavBand
    called = []
    scr = AboutScreen(on_back=lambda: called.append(True))
    qtbot.addWidget(scr)
    nb = scr.findChild(NavBand)
    assert nb is not None
    nb.home_btn.click()
    assert called == [True]
