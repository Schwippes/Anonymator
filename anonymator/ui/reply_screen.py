"""Page « Réponse de l'IA » : on colle un texte écrit avec les pseudonymes
([PERSONNE_1]…) et l'application y remet les vrais noms, à partir de la table
du dernier document traité. Rien n'est enregistré : la page est vidée avec la
table (remise à zéro, nouveau document, fermeture)."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
                               QPushButton, QTextEdit, QVBoxLayout, QWidget)

from anonymator.ui.colors import color_for
from anonymator.ui.components.cards import Card
from anonymator.ui.components.grid import paint_grid
from anonymator.ui.components.header import HeaderBand
from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.icons import icon
from anonymator.ui.qt_text import qt_positions
from anonymator.ui.theme import color


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n > 1 else ''}"


class ReplyScreen(QWidget):
    def __init__(self, table, on_home, on_back=None):
        super().__init__()
        self.table = table
        self.on_back = on_back
        self.last_result = None

        self.setObjectName("ReplyBg")
        self.setStyleSheet(f"#ReplyBg {{ background: {color('grid_bg')}; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(HeaderBand())
        self.nav = NavBand("Réponse de l'IA", "sparkle", on_home=on_home)
        root.addWidget(self.nav)

        content = QVBoxLayout(); content.setContentsMargins(18, 10, 18, 12)
        content.setSpacing(10)

        src_row = QHBoxLayout()
        self.source_label = QLabel()
        self.source_label.setObjectName("sourceLabel")
        self.source_label.setStyleSheet(
            f"color: {color('hero_text')}; font-weight: 600;")
        src_row.addWidget(self.source_label); src_row.addStretch()
        self.btn_back = QPushButton("Revenir au document")
        self.btn_back.setObjectName("ghost")
        self.btn_back.clicked.connect(self._back)
        src_row.addWidget(self.btn_back)
        content.addLayout(src_row)

        in_card = Card("document", "Réponse de l'IA (collez-la ici)")
        self.input = QTextEdit()
        self.input.setAcceptRichText(False)
        self.input.setPlaceholderText(
            "Collez ici la réponse de l'IA, écrite avec [PERSONNE_1], [ORG_2]…")
        in_card.body.addWidget(self.input)
        content.addWidget(in_card, 1)

        mid = QHBoxLayout()
        self.btn_restore = QPushButton("  Remettre les vrais noms")
        self.btn_restore.setObjectName("primary")
        self.btn_restore.setIcon(icon("sparkle", "white"))
        self.btn_restore.clicked.connect(self.restore)
        mid.addWidget(self.btn_restore)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(f"color: {color('hero_text')};")
        mid.addWidget(self.summary, 1)
        content.addLayout(mid)

        out_card = Card("shield", "Réponse avec les vrais noms")
        self.output = QTextEdit(); self.output.setReadOnly(True)
        out_card.body.addWidget(self.output)
        self.warning = QLabel(
            "Ce texte contient de nouveau des données personnelles. Il reste sur "
            "votre poste ; « Copier » le place dans le presse-papiers.")
        self.warning.setWordWrap(True)
        self.warning.setObjectName("muted")
        out_card.body.addWidget(self.warning)
        content.addWidget(out_card, 1)

        actions = QHBoxLayout(); actions.addStretch()
        self.btn_clear = QPushButton("Vider la réponse"); self.btn_clear.setObjectName("ghost")
        self.btn_clear.clicked.connect(self.clear)
        self.btn_copy = QPushButton("Copier"); self.btn_copy.setObjectName("ghost")
        self.btn_copy.clicked.connect(self._copy)
        self.btn_export = QPushButton("Exporter .txt"); self.btn_export.setObjectName("ghost")
        self.btn_export.clicked.connect(self._export)
        for b in (self.btn_clear, self.btn_copy, self.btn_export):
            actions.addWidget(b)
        content.addLayout(actions)
        root.addLayout(content, 1)
        self.refresh()

    # --- état ---
    def refresh(self) -> None:
        """Rappelle la table utilisée ; désactive la remise sans table."""
        has_table = not self.table.is_empty()
        if has_table:
            n = len(self.table.entries())
            src = self.table.source or "document"
            self.source_label.setText(
                f"Table du dernier document : {src} · {_plural(n, 'pseudonyme')}")
        else:
            self.source_label.setText(
                "Aucune table en cours : analysez d'abord un document avec les "
                "pseudonymes numérotés.")
        self.btn_restore.setEnabled(has_table)

    def clear(self) -> None:
        self.input.clear(); self.output.clear(); self.summary.clear()
        self.last_result = None

    # --- action ---
    def restore(self) -> None:
        if self.table.is_empty():
            return
        r = self.table.restore(self.input.toPlainText())
        self.last_result = r
        self.output.setPlainText(r.text)
        self._highlight()
        s = "s" if r.replaced > 1 else ""
        parts = [f"{r.replaced} balise{s} remplacée{s}"]
        if r.tolerated:
            parts.append(f"{len(r.tolerated)} écrite(s) autrement, reconnue(s) : "
                         + ", ".join(dict.fromkeys(r.tolerated)))
        if r.short:
            parts.append(f"{len(r.short)} forme(s) courte(s) de PDF remplacée(s), "
                         "à vérifier : " + ", ".join(dict.fromkeys(r.short)))
        if r.unknown:
            parts.append(f"{len(r.unknown)} inconnue(s), laissée(s) telle(s) quelle(s) : "
                         + ", ".join(dict.fromkeys(r.unknown)))
        self.summary.setText(" · ".join(parts))

    def _highlight(self) -> None:
        """Surligne les vrais noms remis, couleur de leur type."""
        doc = self.output.document(); extra = []
        pos = qt_positions(self.last_result.text)
        for start, end, etype in self.last_result.spans:
            start, end = pos(start), pos(end)
            base = QColor(color_for(etype)); bg = QColor(base); bg.setAlpha(60)
            fmt = QTextCharFormat(); fmt.setBackground(bg)
            cur = QTextCursor(doc); cur.setPosition(start)
            cur.setPosition(end, QTextCursor.KeepAnchor)
            sel = QTextEdit.ExtraSelection(); sel.cursor = cur; sel.format = fmt
            extra.append(sel)
        self.output.setExtraSelections(extra)

    def _back(self):
        if self.on_back is not None:
            self.on_back()

    def _copy(self):
        QApplication.clipboard().setText(self.output.toPlainText())

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", "reponse.txt", "*.txt")
        if path:
            Path(path).write_text(self.output.toPlainText(), encoding="utf-8")

    def paintEvent(self, _event):
        paint_grid(self)
