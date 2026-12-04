"""Contenu légal de l'écran « À propos » (anonymator/ui/about.py)."""
from anonymator.ui import about
from anonymator.ui.about import (COMPONENTS, COPYRIGHT, NO_WARRANTY, REPO_URL,
                                 licence_path, third_party_dir)


def _by_name(fragment):
    return next(c for c in COMPONENTS if fragment in c.name)


def test_repo_url_points_to_public_repo():
    assert REPO_URL == "https://github.com/gudr-perso/Anonymator"


def test_agpl_legal_notices():
    # AGPL §5 d) : droit d'auteur + absence de garantie + licence.
    assert "©" in COPYRIGHT
    assert "SANS AUCUNE GARANTIE" in NO_WARRANTY
    assert "AGPL" in NO_WARRANTY


def test_qt_is_credited_under_lgpl():
    # LGPL §4 d) : l'écran affiche des copyrights, celui de Qt doit y figurer.
    qt = _by_name("Qt")
    assert qt.licence == "LGPL-3.0" and "The Qt Company" in qt.description


def test_pymupdf_credited_under_agpl():
    c = _by_name("PyMuPDF")
    assert c.licence == "AGPL-3.0" and "Artifex" in c.description


def test_ocr_models_are_listed_as_shipped():
    c = _by_name("PP-OCR")
    assert c.shipped and c.licence == "Apache-2.0"


def test_gliner_is_not_presented_as_shipped():
    # Les poids GLiNER sont téléchargés au premier lancement, pas livrés.
    c = _by_name("GLiNER")
    assert not c.shipped
    assert "téléchargé" in c.description


def test_licence_files_exist_in_dev():
    assert licence_path().is_file()
    assert (third_party_dir() / "LGPL-3.0.txt").is_file()
    assert (third_party_dir() / "GPL-3.0.txt").is_file()
    assert (third_party_dir() / "Apache-2.0.txt").is_file()


def test_resource_root_follows_meipass(monkeypatch, tmp_path):
    monkeypatch.setattr(about.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert licence_path() == tmp_path / "LICENSE"
    assert third_party_dir() == tmp_path / "third-party-licenses"


def test_spec_ships_licence_files_at_meipass_root():
    from pathlib import Path
    spec = (Path(__file__).resolve().parents[1] / "anonymator.spec").read_text(encoding="utf-8")
    assert "('LICENSE', '.')" in spec
    assert "('third-party-licenses', 'third-party-licenses')" in spec
