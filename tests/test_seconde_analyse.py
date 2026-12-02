"""Dans les écrans Texte, PDF et Image, une seconde analyse levait « Internal
C++ object (...Worker) already deleted » ; l'écran Fichier avait déjà ce
traitement (_forget_worker). Chaque test lance deux analyses de suite dans le même écran,
en laissant le premier worker être détruit (deleteLater) entre les deux."""
import shiboken6
from PIL import Image

from anonymator.files.image.ocr import FakeOcr
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from anonymator.ui.image_screen import ImageScreen
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.pdf_screen import PdfScreen
from anonymator.ui.preferences import Preferences
from anonymator.ui.text_screen import TextScreen
from tests.pdf_fixtures import make_native_pdf


def _deux_analyses(qtbot, screen, relancer):
    """Analyse, attend la destruction réelle du worker (deleteLater), puis
    réanalyse : c'est la séquence de l'utilisateur qui clique deux fois."""
    relancer()
    premier = screen._worker
    qtbot.waitUntil(lambda: screen.session is not None, timeout=10000)
    qtbot.waitUntil(lambda: not shiboken6.isValid(premier), timeout=10000)
    screen.session = None
    relancer()  # levait RuntimeError avant le correctif
    qtbot.waitUntil(lambda: screen.session is not None, timeout=10000)


def test_ecran_texte_accepte_une_seconde_analyse(qtbot):
    s = TextScreen(Referential.load_default(), ModelLoader(FakeNer({"Claire Martin": "PERSON"})),
                   Preferences(), on_back=lambda: None)
    qtbot.addWidget(s)
    s.input.setPlainText("Contact Claire Martin ici")
    _deux_analyses(qtbot, s, s.analyze)
    assert any(e.type == "PERSON" for e in s.session.entities())


def test_ecran_pdf_accepte_une_seconde_analyse(qtbot, tmp_path):
    src = make_native_pdf(tmp_path / "n.pdf", "Contact Claire Martin ici")
    s = PdfScreen(Referential.load_default(), ModelLoader(FakeNer({"Claire Martin": "PERSON"})),
                  Preferences(), on_back=lambda: None)
    qtbot.addWidget(s)
    s.load_path(str(src))
    _deux_analyses(qtbot, s, s.analyze)
    assert s.session.count_retained("PERSON") == 1


def test_ecran_image_accepte_une_seconde_analyse(qtbot, tmp_path):
    img = tmp_path / "capture.png"
    Image.new("RGB", (200, 100), (255, 255, 255)).save(img)
    s = ImageScreen(Referential.load_default(), ModelLoader(FakeNer({})),
                    Preferences(), on_back=lambda: None)
    s.ocr_provider = lambda: FakeOcr([])
    qtbot.addWidget(s)
    s.load_path(str(img))
    _deux_analyses(qtbot, s, s.analyze)
