# anonymator/ui/main_window.py
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow, QMessageBox, QStackedWidget
from anonymator.referential import Referential
from anonymator.ui.preferences import Preferences
from anonymator.user_rules import UserRules
from anonymator.ui.theme import build_qss, set_active_theme, active_theme
from anonymator.brand import active_brand
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.home_screen import HomeScreen
from anonymator.ui.text_screen import TextScreen
from anonymator.ui.file_screen import FileScreen
from anonymator.ui.pdf_screen import PdfScreen
from anonymator.ui.image_screen import ImageScreen
from anonymator.ui.settings_screen import SettingsScreen
from anonymator.ui.rules_screen import RulesScreen
from anonymator.ui.about_screen import AboutScreen
from anonymator.core.model_status import is_model_available
from anonymator.ui import registration

_ASSETS = Path(__file__).parent / "assets"

PREFS_PATH = Path.home() / ".anonymator" / "preferences.json"


@lru_cache(maxsize=1)
def _ocr_provider():
    """Construit le moteur OCR à la première analyse, puis le réutilise.

    Appelé DANS le worker, jamais sur le thread UI : charger les modèles prend
    plusieurs secondes. Le cache évite de recommencer à chaque image.

    Seul l'`ImportError` est rattrapé — dépendance OCR absente d'une build :
    on retombe alors sur NullOcr, mode dégradé où le tracé manuel de zones
    reste disponible. Toute autre défaillance (modèle illisible, mémoire…)
    remonte à l'utilisateur via le signal `error` du worker : le projet a déjà
    payé le prix d'une erreur avalée en silence."""
    try:
        from anonymator.files.image.ocr import RapidOcrEngine
    except ImportError:
        from anonymator.files.image.ocr import NullOcr
        return NullOcr()
    return RapidOcrEngine()


class MainWindow(QMainWindow):
    def __init__(self, loader: ModelLoader | None = None,
                 prefs_path: Path = PREFS_PATH):
        super().__init__()
        self.setWindowTitle(active_brand().product_name)
        ico = _ASSETS / "anonymator.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))
        self.prefs_path = prefs_path
        self.prefs = Preferences.load(prefs_path)
        self.rules_path = prefs_path.parent / "user_rules.json"
        self.ref = self._build_ref()
        self.loader = loader or ModelLoader()

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        set_active_theme(self._effective_theme())   # avant de construire la couche peinte/icônes
        self._build_screens()
        self.show_home()
        self._apply_theme()

    def _build_screens(self):
        """(Re)construit tous les écrans avec le thème actif courant."""
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()

        self.home = HomeScreen(self.show_text, self.show_file, self.show_settings,
                               model_available=is_model_available(),
                               on_download=self._request_model,
                               on_pdf=self.show_pdf, on_image=self.show_image,
                               on_rules=self.show_rules, on_about=self.show_about)
        self.text_screen = self._new_text_screen()
        self.file_screen = self._new_file_screen()
        self.pdf_screen = self._new_pdf_screen()
        self.image_screen = self._new_image_screen()
        self.settings_screen = SettingsScreen(self.ref, self.prefs,
                                              self._apply_prefs, self.show_home)
        self.rules_screen = RulesScreen(self.rules_path, self._apply_prefs, self.show_home)
        self.about_screen = AboutScreen(self.show_home)
        for w in (self.home, self.text_screen, self.file_screen,
                  self.pdf_screen, self.image_screen, self.settings_screen,
                  self.rules_screen, self.about_screen):
            self.stack.addWidget(w)

        self.settings_screen.model_ready.connect(self._on_model_ready)

    # ---------- écrans de travail (reconstruits par la remise à zéro) ----------
    def _new_text_screen(self):
        return TextScreen(self.ref, self.loader, self.prefs, self.show_home,
                          on_request_model=self._request_model,
                          on_reset=lambda: self.reset_screen("text_screen"))

    def _new_file_screen(self):
        return FileScreen(self.ref, self.loader, self.prefs, self.show_home,
                          on_text_review=self._review_text,
                          on_request_model=self._request_model,
                          on_reset=lambda: self.reset_screen("file_screen"))

    def _new_pdf_screen(self):
        s = PdfScreen(self.ref, self.loader, self.prefs, self.show_home,
                      on_request_model=self._request_model,
                      on_reset=lambda: self.reset_screen("pdf_screen"))
        s.ocr_provider = _ocr_provider
        return s

    def _new_image_screen(self):
        s = ImageScreen(self.ref, self.loader, self.prefs, self.show_home,
                        on_request_model=self._request_model,
                        on_reset=lambda: self.reset_screen("image_screen"))
        s.ocr_provider = _ocr_provider
        return s

    def reset_screen(self, attr: str, confirm: bool = True) -> bool:
        """Remise à zéro : remplace l'écran par un écran neuf, comme à
        l'ouverture de l'application. Reconstruire plutôt que vider champ par
        champ garantit qu'aucun reste du document précédent (texte, entités,
        chemin, aperçu) ne survit dans l'écran.

        Refusée tant qu'un traitement tourne : le worker écrit dans l'écran à
        sa fin. Renvoie True si l'écran a été remplacé."""
        old = getattr(self, attr)
        if old.is_busy():
            return False
        if confirm and not self._confirm_reset():
            return False
        new = getattr(self, "_new_" + attr)()
        idx = self.stack.indexOf(old)
        self.stack.insertWidget(idx, new)
        setattr(self, attr, new)
        if self.stack.currentWidget() is old:
            self.stack.setCurrentWidget(new)
        self.stack.removeWidget(old)
        old.deleteLater()
        return True

    def _confirm_reset(self) -> bool:
        r = QMessageBox.question(
            self, "Remise à zéro",
            "Vider cet écran ? Le document chargé et les résultats non "
            "enregistrés seront effacés.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def _build_ref(self):
        ref = Referential.load_default(overrides=self.prefs.entity_overrides)
        # migration one-shot : la stoplist (éditée ou par défaut) alimente user_rules.json
        fallback = self.prefs.ner_stoplist
        if fallback is None:
            fallback = ref.stoplist_terms()
        rules = UserRules.load(self.rules_path, fallback_terms=fallback)
        return ref.with_user_rules(rules)

    def _effective_theme(self) -> str:
        """Thème réellement appliqué : celui de la marque si verrouillée,
        sinon la préférence utilisateur (mode dev)."""
        b = active_brand()
        return b.theme if b.locked else self.prefs.theme

    def _apply_theme(self):
        theme = self._effective_theme()
        set_active_theme(theme)
        self.setStyleSheet(build_qss(theme))

    def _apply_prefs(self):
        theme_changed = self._effective_theme() != active_theme()
        self.prefs.save(self.prefs_path)
        self.ref = self._build_ref()
        self.text_screen.ref = self.ref
        self.file_screen.ref = self.ref
        self.pdf_screen.ref = self.ref
        self.image_screen.ref = self.ref
        self._apply_theme()
        if theme_changed:
            # reconstruire hors du callback du combo (évite de détruire le
            # settings_screen dont le signal est en cours d'exécution)
            QTimer.singleShot(0, self._retheme)

    def _retheme(self):
        self._build_screens()
        self.show_home()

    def offer_registration(self):
        """Invitation à s'enregistrer, une fois la fenêtre affichée."""
        QTimer.singleShot(0, self._prompt_registration)

    def _prompt_registration(self):
        registration.maybe_prompt(self, self.prefs,
                                  save=lambda: self.prefs.save(self.prefs_path))

    def _request_model(self):
        self.show_settings()
        self.settings_screen.start_model_download()

    def _on_model_ready(self):
        self.home.set_model_available(True)
        self.text_screen.hide_degraded()
        self.file_screen.hide_degraded()
        self.pdf_screen.hide_degraded()
        self.image_screen.hide_degraded()

    def closeEvent(self, event):
        # SettingsScreen est un enfant du QStackedWidget : son closeEvent ne se
        # déclenche pas ici → on arrête explicitement un éventuel téléchargement.
        self.settings_screen.stop_download()
        super().closeEvent(event)

    def _review_text(self, text: str):
        self.text_screen.input.setPlainText(text)
        self.stack.setCurrentWidget(self.text_screen)
        self.text_screen.analyze()

    def show_home(self):
        self.stack.setCurrentWidget(self.home)

    def show_text(self):
        self.stack.setCurrentWidget(self.text_screen)

    def show_file(self):
        self.stack.setCurrentWidget(self.file_screen)

    def show_pdf(self):
        self.stack.setCurrentWidget(self.pdf_screen)

    def show_image(self):
        self.stack.setCurrentWidget(self.image_screen)

    def show_settings(self):
        self.stack.setCurrentWidget(self.settings_screen)

    def show_rules(self):
        self.stack.setCurrentWidget(self.rules_screen)

    def show_about(self):
        self.stack.setCurrentWidget(self.about_screen)
