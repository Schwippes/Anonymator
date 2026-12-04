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
from anonymator.ui.components.banner import DisabledTypesBanner
from anonymator.ui.about_screen import AboutScreen
from anonymator.ui.reply_screen import ReplyScreen
from anonymator.pseudonyms import PseudonymTable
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
        # Table des pseudonymes : une seule pour l'application, celle du dernier
        # document traité. En mémoire seulement, jamais enregistrée.
        self.pseudonyms = PseudonymTable(self.ref)
        self._table_owner: str | None = None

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
        self.reply_screen = ReplyScreen(self.pseudonyms, self.show_home,
                                        on_back=self._back_to_document)
        for w in (self.home, self.text_screen, self.file_screen,
                  self.pdf_screen, self.image_screen, self.settings_screen,
                  self.rules_screen, self.about_screen, self.reply_screen):
            self.stack.addWidget(w)
        self.table_changed()
        self._refresh_types_banners()

        self.settings_screen.model_ready.connect(self._on_model_ready)

    # ---------- types désactivés dans Réglages ----------
    _WORK_SCREENS = ("text_screen", "file_screen", "pdf_screen", "image_screen")

    def disabled_default_types(self) -> list[str]:
        """Libellés des types actifs par défaut mais coupés par l'utilisateur."""
        default = Referential.load_default()
        return [self.ref.label_for(c) for c in self.ref.codes()
                if default.is_active(c) and not self.ref.is_active(c)]

    def _types_banner(self, screen) -> DisabledTypesBanner:
        banner = getattr(screen, "types_banner", None)
        if banner is None:
            banner = DisabledTypesBanner(on_settings=self.show_settings)
            layout = screen.banner.parentWidget().layout()
            layout.insertWidget(layout.indexOf(screen.banner) + 1, banner)
            screen.types_banner = banner
        return banner

    def _refresh_types_banners(self):
        labels = self.disabled_default_types()
        for attr in self._WORK_SCREENS:
            screen = getattr(self, attr, None)
            if screen is not None:
                self._types_banner(screen).set_disabled(labels)

    # ---------- écrans de travail (reconstruits par la remise à zéro) ----------
    def _new_text_screen(self):
        return TextScreen(self.ref, self.loader, self.prefs, self.show_home,
                          on_request_model=self._request_model,
                          on_reset=lambda: self.reset_screen("text_screen"),
                          table=self.pseudonyms, on_reply=self.show_reply,
                          on_table_changed=lambda: self.table_changed("text_screen"),
                          on_new_document=self.clear_pseudonyms,
                          on_prefs_changed=self._save_prefs)

    def _new_file_screen(self):
        return FileScreen(self.ref, self.loader, self.prefs, self.show_home,
                          on_text_review=self._review_text,
                          on_request_model=self._request_model,
                          on_reset=lambda: self.reset_screen("file_screen"),
                          table=self.pseudonyms, on_reply=self.show_reply,
                          on_table_changed=lambda: self.table_changed("file_screen"),
                          on_prefs_changed=self._save_prefs,
                          on_new_document=self.clear_pseudonyms)

    def _new_pdf_screen(self):
        s = PdfScreen(self.ref, self.loader, self.prefs, self.show_home,
                      on_request_model=self._request_model,
                      on_reset=lambda: self.reset_screen("pdf_screen"),
                      table=self.pseudonyms, on_reply=self.show_reply,
                      on_table_changed=lambda: self.table_changed("pdf_screen"),
                      on_prefs_changed=self._save_prefs,
                      on_new_document=self.clear_pseudonyms)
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
        self.clear_pseudonyms()
        new = getattr(self, "_new_" + attr)()
        idx = self.stack.indexOf(old)
        self.stack.insertWidget(idx, new)
        setattr(self, attr, new)
        self._types_banner(new).set_disabled(self.disabled_default_types())
        if self.stack.currentWidget() is old:
            self.stack.setCurrentWidget(new)
        self.stack.removeWidget(old)
        old.deleteLater()
        return True

    def _confirm_reset(self) -> bool:
        msg = ("Vider cet écran ? Le document chargé et les résultats non "
               "enregistrés seront effacés.")
        n = len(self.pseudonyms.entries())
        if n:
            msg += (f"\n\nLa table des {n} pseudonymes sera aussi effacée : une "
                    "réponse d'IA reçue ensuite ne pourra plus être retraduite.")
        r = QMessageBox.question(self, "Remise à zéro", msg,
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    # ---------- table des pseudonymes ----------
    def table_changed(self, owner: str | None = None) -> None:
        """Un écran a (re)construit la table : bandeaux et page Réponse à jour."""
        if owner is not None:
            self._table_owner = owner
        info = None
        if not self.pseudonyms.is_empty():
            n = len(self.pseudonyms.entries())
            info = (f"{n} pseudonyme{'s' if n > 1 else ''} · "
                    f"{self.pseudonyms.source or 'document'}")
        for attr in ("text_screen", "file_screen", "pdf_screen"):
            nav = getattr(getattr(self, attr, None), "nav", None)
            if nav is not None:
                nav.set_table_info(info)
        if hasattr(self, "reply_screen"):
            self.reply_screen.refresh()
        if owner != "text_screen" and hasattr(self, "text_screen"):
            self.text_screen.table_moved()

    def clear_pseudonyms(self) -> None:
        self.pseudonyms.clear()
        self._table_owner = None
        if hasattr(self, "reply_screen"):
            self.reply_screen.clear()
        self.table_changed()

    def show_reply(self):
        self.reply_screen.refresh()
        self.stack.setCurrentWidget(self.reply_screen)

    def _back_to_document(self):
        target = getattr(self, self._table_owner, None) if self._table_owner else None
        self.stack.setCurrentWidget(target or self.home)

    def _save_prefs(self):
        """Interrupteur « Pseudonymes numérotés » basculé sur un écran : on
        l'enregistre et les autres écrans suivent."""
        self.prefs.save(self.prefs_path)
        for attr in ("text_screen", "file_screen", "pdf_screen"):
            sw = getattr(getattr(self, attr, None), "pseudo_switch", None)
            if sw is not None:
                sw.set_checked_silently(self.prefs.pseudonyms)

    def _confirm_quit(self) -> bool:
        n = len(self.pseudonyms.entries())
        r = QMessageBox.question(
            self, "Quitter",
            f"Une table de pseudonymes est en cours ({n} entrées). Elle n'est "
            "jamais enregistrée : en quittant, vous ne pourrez plus remettre les "
            "vrais noms dans une réponse de l'IA.\n\nQuitter et l'effacer ?",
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
        self._refresh_types_banners()
        self._apply_theme()
        if theme_changed:
            # reconstruire hors du callback du combo (évite de détruire le
            # settings_screen dont le signal est en cours d'exécution)
            QTimer.singleShot(0, self._retheme)

    def _retheme(self):
        self._build_screens()
        self.show_home()

    def unreadable_settings(self) -> list[Path]:
        """Fichiers de réglages trouvés illisibles au démarrage et mis de côté."""
        found = [self.prefs.set_aside, getattr(self.ref.user_rules, "set_aside", None)]
        return [p for p in found if p is not None]

    def report_unreadable_settings(self):
        """Prévient, une fois la fenêtre affichée, qu'un fichier de réglages
        illisible a été remplacé par les valeurs par défaut. Pour les règles,
        c'est important : des règles « masquer » perdues = des termes en clair."""
        files = self.unreadable_settings()
        if files:
            QTimer.singleShot(0, lambda: QMessageBox.warning(
                self, "Réglages illisibles",
                "Un fichier de réglages était abîmé (coupure pendant un "
                "enregistrement ?). L'application repart des valeurs par défaut "
                "pour ce fichier : vérifiez les Réglages et les Règles.\n\n"
                "L'ancien fichier a été mis de côté :\n"
                + "\n".join(str(p) for p in files)))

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
        if not self.pseudonyms.is_empty() and not self._confirm_quit():
            event.ignore()
            return
        self.clear_pseudonyms()
        # SettingsScreen est un enfant du QStackedWidget : son closeEvent ne se
        # déclenche pas ici → on arrête explicitement un éventuel téléchargement.
        self.settings_screen.stop_download()
        super().closeEvent(event)

    def _review_text(self, text: str):
        self.pseudonyms.source = None     # nouveau document pour l'écran Texte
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
