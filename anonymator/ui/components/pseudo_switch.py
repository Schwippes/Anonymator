from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from anonymator.ui.components.toggle import ToggleSwitch
from anonymator.ui.theme import color


class PseudoSwitch(QWidget):
    """Interrupteur « Pseudonymes numérotés » des écrans Texte, Fichier, PDF.

    on_dark : libellé clair, pour une barre posée sur le fond quadrillé sombre."""

    TOOLTIP = ("Activé : [PERSONNE_1], [PERSONNE_2]… et réponse d'IA retraduisible.\n"
               "Désactivé : [PERSONNE] pour tous, comme avant.")

    def __init__(self, checked: bool, on_toggled, on_dark: bool = False, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        self.toggle = ToggleSwitch()
        self.toggle.setChecked(checked)
        self.toggle.setToolTip(self.TOOLTIP)
        self.toggle.toggled.connect(on_toggled)
        label = QLabel("Pseudonymes numérotés")
        label.setToolTip(self.TOOLTIP)
        label.setStyleSheet(
            f"color: {color('hero_text') if on_dark else color('text')}; font-weight: 600;")
        row.addWidget(self.toggle); row.addWidget(label)

    def set_checked_silently(self, on: bool) -> None:
        """Reflet d'un changement fait sur un autre écran : pas de signal."""
        self.toggle.blockSignals(True)
        self.toggle.setChecked(on)
        self.toggle.blockSignals(False)
