"""Après un téléchargement du modèle dans la session, fermer l'application
(MainWindow.closeEvent -> stop_download) et relancer un téléchargement
levaient « Internal C++ object (DownloadWorker) already deleted ».
Téléchargement simulé : aucun réseau."""
import shiboken6

from anonymator.referential import Referential
from anonymator.ui import download_worker
from anonymator.ui.preferences import Preferences
from anonymator.ui.settings_screen import SettingsScreen


def _ecran(qtbot, monkeypatch, appels):
    monkeypatch.setattr(download_worker, "download_model", lambda **_: appels.append(1))
    s = SettingsScreen(Referential.load_default(), Preferences(),
                       on_apply=lambda *_: None, on_back=lambda: None)
    qtbot.addWidget(s)
    return s


def _telecharger_et_attendre_destruction(qtbot, s):
    s.start_model_download()
    premier = s._dl_worker
    qtbot.waitUntil(lambda: not shiboken6.isValid(premier), timeout=10000)


def test_fermeture_apres_telechargement(qtbot, monkeypatch):
    appels = []
    s = _ecran(qtbot, monkeypatch, appels)
    _telecharger_et_attendre_destruction(qtbot, s)
    s.stop_download()  # appelé par MainWindow.closeEvent ; levait RuntimeError
    assert appels == [1]


def test_second_telechargement(qtbot, monkeypatch):
    appels = []
    s = _ecran(qtbot, monkeypatch, appels)
    _telecharger_et_attendre_destruction(qtbot, s)
    _telecharger_et_attendre_destruction(qtbot, s)  # levait RuntimeError
    assert appels == [1, 1]
