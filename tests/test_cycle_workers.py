"""Cycle de vie des workers (WorkerOwnerMixin) : un worker fini est détruit
(deleteLater) et sa référence oubliée, pour ne jamais interroger un objet C++
mort. Cas des Réglages : second téléchargement du modèle après une erreur, et
fermeture de l'application après un téléchargement terminé."""
import shiboken6
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QWidget

from anonymator.referential import Referential
from anonymator.ui import download_worker
from anonymator.ui.preferences import Preferences
from anonymator.ui.settings_screen import SettingsScreen
from anonymator.ui.worker_owner import WorkerOwnerMixin


class _Ecran(QWidget, WorkerOwnerMixin):
    def __init__(self):
        super().__init__()
        self._worker = None


class _Attente(QThread):
    """Worker qui tourne jusqu'à ce qu'on le libère."""
    def __init__(self):
        super().__init__()
        self.libre = False

    def run(self):
        while not self.libre:
            self.msleep(5)


class _Court(QThread):
    fait = Signal()

    def run(self):
        self.fait.emit()


def test_worker_fini_est_oublie_puis_detruit(qtbot):
    e = _Ecran(); qtbot.addWidget(e)
    w = _Court()
    e.start_worker("_worker", w)
    assert e._worker is w
    qtbot.waitUntil(lambda: e._worker is None, timeout=3000)
    qtbot.waitUntil(lambda: not shiboken6.isValid(w), timeout=3000)


def test_un_worker_plus_recent_n_est_pas_oublie(qtbot):
    e = _Ecran(); qtbot.addWidget(e)
    ancien, recent = _Attente(), _Attente()
    e.start_worker("_worker", ancien)
    e.start_worker("_worker", recent)
    ancien.libre = True
    qtbot.waitUntil(lambda: not shiboken6.isValid(ancien), timeout=3000)
    assert e._worker is recent
    recent.libre = True
    qtbot.waitUntil(lambda: e._worker is None, timeout=3000)


def _reglages():
    return SettingsScreen(Referential.load_default(), Preferences(),
                          on_apply=lambda: None, on_back=lambda: None)


def test_reglages_second_telechargement_apres_erreur(qtbot, monkeypatch):
    def boom(on_progress=None, on_status=None, should_cancel=None, **kw):
        raise RuntimeError("pas de réseau")
    monkeypatch.setattr(download_worker, "download_model", boom)
    s = _reglages(); qtbot.addWidget(s)

    s.start_model_download()
    premier = s._dl_worker
    qtbot.waitUntil(lambda: "pas de réseau" in s.model_dl_status.text(), timeout=3000)
    qtbot.waitUntil(lambda: not shiboken6.isValid(premier), timeout=3000)
    assert s._dl_worker is None

    s.model_dl_status.setText("")
    s.start_model_download()  # levait « Internal C++ object already deleted »
    qtbot.waitUntil(lambda: "pas de réseau" in s.model_dl_status.text(), timeout=3000)


def test_reglages_fermeture_apres_telechargement_termine(qtbot, monkeypatch):
    monkeypatch.setattr(download_worker, "download_model",
                        lambda on_progress=None, on_status=None, should_cancel=None: None)
    s = _reglages(); qtbot.addWidget(s)
    s.start_model_download()
    premier = s._dl_worker
    qtbot.waitUntil(lambda: not shiboken6.isValid(premier), timeout=3000)
    s.stop_download()  # appelé par MainWindow.closeEvent : ne doit pas lever
