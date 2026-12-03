"""Bouton « Remise à zéro » des écrans Texte, Fichier, PDF et Image : l'écran
est remplacé par un écran neuf, comme à l'ouverture de l'application, pour
qu'aucun reste du document précédent n'y survive."""
from unittest.mock import patch

import pytest
import shiboken6

from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.main_window import MainWindow

ECRANS = ["text_screen", "file_screen", "pdf_screen", "image_screen"]


@pytest.fixture
def fenetre(qtbot, tmp_path):
    with patch("anonymator.ui.main_window.is_model_available", return_value=True):
        w = MainWindow(prefs_path=tmp_path / "p.json")
        qtbot.addWidget(w)
    return w


def test_bandeau_sans_remise_a_zero_par_defaut(qtbot):
    band = NavBand("Règles", "layers", on_home=lambda: None)
    qtbot.addWidget(band)
    assert band.reset_btn is None


def test_bandeau_bouton_remise_a_zero(qtbot):
    appels = []
    band = NavBand("Texte", "document", on_home=lambda: None,
                   on_reset=lambda: appels.append(True))
    qtbot.addWidget(band)
    band.reset_btn.click()
    assert appels == [True]


@pytest.mark.parametrize("attr", ECRANS)
def test_chaque_ecran_de_travail_a_le_bouton(fenetre, attr):
    assert getattr(fenetre, attr).nav.reset_btn is not None


@pytest.mark.parametrize("attr", ECRANS)
def test_remise_a_zero_remplace_l_ecran_et_reste_dessus(fenetre, qtbot, attr):
    ancien = getattr(fenetre, attr)
    fenetre.stack.setCurrentWidget(ancien)
    index = fenetre.stack.indexOf(ancien)
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        ancien.nav.reset_btn.click()
    neuf = getattr(fenetre, attr)
    assert neuf is not ancien
    assert fenetre.stack.indexOf(neuf) == index
    assert fenetre.stack.currentWidget() is neuf
    assert fenetre.stack.indexOf(ancien) == -1
    qtbot.waitUntil(lambda: not shiboken6.isValid(ancien), timeout=3000)
    # le nouvel écran a lui aussi son bouton, branché sur la même remise à zéro
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        neuf.nav.reset_btn.click()
    assert getattr(fenetre, attr) is not neuf


def test_ecran_texte_vide_apres_remise_a_zero(fenetre):
    fenetre.text_screen.input.setPlainText("Contact Claire Martin ici")
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        assert fenetre.reset_screen("text_screen")
    assert fenetre.text_screen.input.toPlainText() == ""
    assert fenetre.text_screen.session is None


def test_ecrans_pdf_et_image_gardent_l_ocr(fenetre):
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        fenetre.reset_screen("pdf_screen")
        fenetre.reset_screen("image_screen")
    assert fenetre.pdf_screen.ocr_provider is not None
    assert fenetre.image_screen.ocr_provider is not None


def test_relecture_depuis_fichier_vise_le_nouvel_ecran_texte(fenetre):
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        fenetre.reset_screen("text_screen")
    with patch.object(fenetre.text_screen, "analyze"):
        fenetre._review_text("Bonjour")
    assert fenetre.text_screen.input.toPlainText() == "Bonjour"
    assert fenetre.stack.currentWidget() is fenetre.text_screen


def test_annulation_garde_l_ecran(fenetre):
    ancien = fenetre.text_screen
    ancien.input.setPlainText("à garder")
    with patch.object(fenetre, "_confirm_reset", return_value=False):
        assert not fenetre.reset_screen("text_screen")
    assert fenetre.text_screen is ancien
    assert ancien.input.toPlainText() == "à garder"


@pytest.mark.parametrize("attr", ECRANS)
def test_refusee_pendant_un_traitement(fenetre, attr):
    ecran = getattr(fenetre, attr)
    ecran._set_busy(True)
    assert not ecran.nav.reset_btn.isEnabled()
    with patch.object(fenetre, "_confirm_reset", return_value=True) as conf:
        assert not fenetre.reset_screen(attr)
    conf.assert_not_called()
    assert getattr(fenetre, attr) is ecran
    ecran._set_busy(False)
    assert ecran.nav.reset_btn.isEnabled()
