from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt
from anonymator.ui.icons import icon
from anonymator.ui.theme import color


class NavBand(QFrame):
    """Bandeau d'onglets : « Accueil » + onglet de l'écran actif (souligné).

    home_btn : retour accueil. active_btn : onglet non cliquable de l'écran courant.
    Sur l'écran Accueil, passer title="Accueil"/icon="home" et on_home=None.
    on_reset : si fourni, ajoute à droite un bouton « Remise à zéro »
    (reset_btn) qui vide l'écran comme à l'ouverture de l'application.
    on_reply : si fourni, ajoute le rappel de la table des pseudonymes en cours
    (table_label) et le bouton « Réponse de l'IA » (reply_btn), cachés tant
    qu'aucune table n'existe (voir set_table_info)."""
    def __init__(self, title: str, icon_name: str, on_home=None, on_reset=None,
                 on_reply=None, parent=None):
        super().__init__(parent)
        self.setObjectName("NavBand")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(4)

        self.home_btn = QPushButton("  Accueil")
        self.home_btn.setObjectName("tab")
        self.home_btn.setIcon(icon("home", color("text_muted"), 18))
        self.home_btn.setCursor(Qt.PointingHandCursor)
        if on_home is not None:
            self.home_btn.clicked.connect(on_home)
        else:
            self.home_btn.setObjectName("tabActive")

        self.active_btn = QPushButton("  " + title)
        self.active_btn.setObjectName("tabActive")
        self.active_btn.setIcon(icon(icon_name, color("action"), 18))
        self.active_btn.setEnabled(False)

        row.addWidget(self.home_btn)
        if on_home is not None:
            row.addWidget(self.active_btn)
        row.addStretch()

        self.table_label = None
        self.reply_btn = None
        if on_reply is not None:
            self.table_label = QLabel()
            self.table_label.setObjectName("muted")
            self.reply_btn = QPushButton("  Réponse de l'IA")
            self.reply_btn.setObjectName("accent")
            self.reply_btn.setIcon(icon("sparkle", "white", 16))
            self.reply_btn.setCursor(Qt.PointingHandCursor)
            self.reply_btn.setToolTip("Coller la réponse d'une IA et y remettre les vrais noms")
            self.reply_btn.clicked.connect(on_reply)
            row.addWidget(self.table_label)
            row.addSpacing(8)
            row.addWidget(self.reply_btn)
            row.addSpacing(8)
            self.set_table_info(None)

        self.reset_btn = None
        if on_reset is not None:
            self.reset_btn = QPushButton("  Remise à zéro")
            self.reset_btn.setObjectName("tab")
            self.reset_btn.setIcon(icon("reset", color("text_muted"), 18))
            self.reset_btn.setCursor(Qt.PointingHandCursor)
            self.reset_btn.setToolTip("Vider l'écran, comme à l'ouverture de l'application")
            self.reset_btn.clicked.connect(on_reset)
            row.addWidget(self.reset_btn)

    def set_table_info(self, text: str | None) -> None:
        """Montre « Table en cours : … » et le bouton de réponse, ou les cache."""
        if self.reply_btn is None:
            return
        self.table_label.setText(f"Table en cours : {text}" if text else "")
        self.table_label.setVisible(bool(text))
        self.reply_btn.setVisible(bool(text))
