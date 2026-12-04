from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton


class ModelBanner(QWidget):
    """Bandeau « mode dégradé » : noms/adresses/orgs non détectés faute de modèle."""
    def __init__(self, on_install=None, parent=None):
        super().__init__(parent)
        self.setObjectName("modelBanner")
        h = QHBoxLayout(self); h.setContentsMargins(12, 8, 12, 8); h.setSpacing(10)
        lbl = QLabel("⚠  Noms / adresses / organisations non détectés "
                     "(modèle non installé).")
        lbl.setWordWrap(True)
        self.btn = QPushButton("Installer maintenant"); self.btn.setObjectName("secondary")
        if on_install is not None:
            self.btn.clicked.connect(on_install)
        h.addWidget(lbl); h.addStretch(); h.addWidget(self.btn)
        self.setStyleSheet(
            "#modelBanner { background: rgba(232, 98, 26, 0.10); "
            "border: 1px solid rgba(232, 98, 26, 0.55); border-radius: 8px; }")
        self.hide()


class DisabledTypesBanner(QWidget):
    """Bandeau « types coupés » : rappelle, sur chaque écran de travail, les
    types d'entités actifs par défaut que l'utilisateur a désactivés dans
    Réglages. Ce choix est enregistré et vaut pour tous les documents
    suivants : sans ce rappel, des noms (par exemple) restaient en clair des
    semaines après un essai, sans que rien ne le dise."""
    def __init__(self, on_settings=None, parent=None):
        super().__init__(parent)
        self.setObjectName("typesBanner")
        self.setAttribute(Qt.WA_StyledBackground, True)   # sinon fond et bord ignorés
        h = QHBoxLayout(self); h.setContentsMargins(12, 8, 12, 8); h.setSpacing(10)
        self.label = QLabel(""); self.label.setWordWrap(True)
        self.btn = QPushButton("Ouvrir les Réglages"); self.btn.setObjectName("secondary")
        if on_settings is not None:
            self.btn.clicked.connect(on_settings)
        h.addWidget(self.label, 1); h.addWidget(self.btn)
        self.setStyleSheet(
            "#typesBanner { background: rgba(232, 98, 26, 0.10); "
            "border: 1px solid rgba(232, 98, 26, 0.55); border-radius: 8px; }")
        self.hide()

    def set_disabled(self, labels: list[str]) -> None:
        if labels:
            self.label.setText("⚠  Non masqués, car désactivés dans Réglages : "
                               + ", ".join(labels) + ".")
        self.setVisible(bool(labels))
