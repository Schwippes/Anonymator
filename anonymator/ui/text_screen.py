from pathlib import Path
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QTextEdit, QLabel, QFileDialog, QApplication,
                               QScrollArea, QMessageBox, QFrame, QComboBox)
from PySide6.QtGui import QTextCharFormat, QColor, QTextCursor
from PySide6.QtCore import Qt
from anonymator.core.review_session import ReviewSession
from anonymator.core.risk import risk_level
from anonymator.ui.colors import color_for
from anonymator.ui.icons import icon
from anonymator.ui.text_analyze_worker import TextAnalyzeWorker
from anonymator.ui.components.header import HeaderBand
from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.components.cards import Card, StatCard
from anonymator.ui.components.badge import CategoryBadge
from anonymator.ui.components.toggle import ToggleSwitch
from anonymator.core.model_status import is_model_available
from anonymator.ner import NullNer
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.components.banner import ModelBanner
from anonymator.ui.components.grid import paint_grid
from anonymator.ui.theme import color
from anonymator.ui.worker_owner import WorkerOwnerMixin
from anonymator.pseudonyms import PseudonymTagger
from anonymator.ui.components.pseudo_switch import PseudoSwitch
from anonymator.ui.qt_text import qt_positions

TEXT_SOURCE = "Texte"


class TextScreen(QWidget, WorkerOwnerMixin):
    def __init__(self, ref, loader, prefs, on_back, on_request_model=None,
                 on_reset=None, table=None, on_reply=None,
                 on_table_changed=None, on_prefs_changed=None,
                 on_new_document=None):
        super().__init__()
        self.ref, self.loader, self.prefs = ref, loader, prefs
        self.on_request_model = on_request_model
        # Table des pseudonymes partagée (fournie par la fenêtre) ; sans elle,
        # l'écran garde l'étiquette unique [PERSONNE].
        self.table = table
        self.on_table_changed = on_table_changed
        self.on_prefs_changed = on_prefs_changed
        # Vide la table par la fenêtre (la page Réponse est vidée avec elle).
        self.on_new_document = on_new_document
        self.session: ReviewSession | None = None
        self._worker: TextAnalyzeWorker | None = None
        self._degraded = False
        self._busy = False

        self.setObjectName("TextBg")
        self.setStyleSheet(f"#TextBg {{ background: {color('grid_bg')}; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(HeaderBand())
        self.nav = NavBand("Texte", "document", on_home=on_back, on_reset=on_reset,
                           on_reply=on_reply if table is not None else None)
        root.addWidget(self.nav)
        self.banner = ModelBanner(on_install=self._request_model)
        root.addWidget(self.banner)

        # Contenu avec padding (le root est à 0 pour aligner le bandeau et le
        # fond quadrillé pleine largeur, comme l'écran Fichier).
        content = QVBoxLayout(); content.setContentsMargins(18, 10, 18, 12); content.setSpacing(10)

        stats = QHBoxLayout()
        self.stat_detected = StatCard("shield", "Entités détectées")
        self.stat_categories = StatCard("layers", "Catégories")
        self.stat_mask = StatCard("eye-off", "À masquer")
        self.stat_keep = StatCard("document", "Conservées", color("accent"))
        self.stat_risk = StatCard("alert", "Niveau de risque", "#9a031e")
        for c in (self.stat_detected, self.stat_categories, self.stat_mask,
                  self.stat_keep, self.stat_risk):
            stats.addWidget(c)
        content.addLayout(stats)

        body = QHBoxLayout()
        left = QVBoxLayout()
        in_card = Card("document", "Texte à anonymiser")
        self.input = QTextEdit()
        in_card.body.addWidget(self.input)
        out_card = Card("shield", "Résultat anonymisé")
        self.tag_warning = QLabel()
        self.tag_warning.setWordWrap(True)
        self.tag_warning.setStyleSheet("color:#9a031e; font-size:12px;")
        self.tag_warning.hide()
        out_card.body.addWidget(self.tag_warning)
        self.output = QTextEdit(); self.output.setReadOnly(True)
        out_card.body.addWidget(self.output)
        left.addWidget(in_card); left.addWidget(out_card)

        self.ent_card = ent_card = Card("shield", "Entités détectées")
        self.entity_area = QScrollArea(); self.entity_area.setWidgetResizable(True)
        self.entity_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._entity_host = QWidget(); self._entity_layout = QVBoxLayout(self._entity_host)
        self._entity_layout.addStretch()
        self.entity_area.setWidget(self._entity_host)
        ent_card.body.addWidget(self.entity_area)

        body.addLayout(left, 3); body.addWidget(ent_card, 2)
        content.addLayout(body, 1)

        actions = QHBoxLayout()
        self.btn_analyze = QPushButton("  Analyser"); self.btn_analyze.setObjectName("primary")
        self.btn_analyze.setIcon(icon("scan", "white"))
        self.btn_analyze.clicked.connect(self.analyze)
        self.btn_apply = QPushButton("  Appliquer le masquage"); self.btn_apply.setObjectName("info")
        self.btn_apply.setIcon(icon("sparkle", "white"))
        self.btn_apply.clicked.connect(self.apply)
        self.btn_copy = QPushButton("Copier"); self.btn_copy.setObjectName("ghost"); self.btn_copy.clicked.connect(self._copy)
        self.btn_export = QPushButton("Exporter .txt"); self.btn_export.setObjectName("ghost"); self.btn_export.clicked.connect(self._export)
        actions.addWidget(self.btn_analyze); actions.addWidget(self.btn_apply)
        self.pseudo_switch = None
        self.pseudo_toggle = None
        if table is not None:
            actions.addSpacing(12)
            self.pseudo_switch = PseudoSwitch(bool(getattr(prefs, "pseudonyms", True)),
                                              self._on_pseudo_toggled, on_dark=True)
            self.pseudo_toggle = self.pseudo_switch.toggle
            actions.addWidget(self.pseudo_switch)
        actions.addStretch()
        actions.addWidget(self.btn_copy); actions.addWidget(self.btn_export)
        content.addLayout(actions)
        root.addLayout(content, 1)

        # Voile "travail en cours" superposé (masqué par défaut)
        self._overlay = QLabel("⏳  Analyse en cours…", self)
        self._overlay.setObjectName("busyOverlay")
        self._overlay.setAlignment(Qt.AlignCenter)
        self._overlay.hide()

    def analyze(self):
        if self._worker is not None and self._worker.isRunning():
            return
        text = self.input.toPlainText()
        self._degraded = not (self.loader.has_detector() or is_model_available())
        loader = ModelLoader(NullNer()) if self._degraded else self.loader
        self._set_busy(True)
        self._worker = TextAnalyzeWorker(text, loader, self.ref)
        self._worker.done.connect(self._on_analyzed)
        self._worker.error.connect(self._on_analyze_error)
        self.start_worker("_worker", self._worker)

    def _on_analyzed(self, text, ents):
        self.session = ReviewSession(text, ents)
        self.banner.setVisible(self._degraded)
        # le résultat précédent appartient à l'ancien texte : on ne le laisse
        # pas sous « Copier »
        self.output.clear(); self.output.setExtraSelections([])
        # « Analyser » ouvre un nouveau document : la table d'un autre écran
        # est remplacée, comme quand on charge un fichier
        self._bind_table(take=True)
        self._refresh_entities(); self._highlight(); self._refresh_stats()
        self._set_busy(False)

    def _on_analyze_error(self, msg):
        self._set_busy(False)
        QMessageBox.warning(self, "Erreur d'analyse", msg)

    def _set_busy(self, busy: bool, message: str = "⏳  Analyse en cours…"):
        self._busy = busy
        if self.nav.reset_btn is not None:
            self.nav.reset_btn.setEnabled(not busy)
        if busy:
            self._overlay.setText(message)
            self._overlay.setGeometry(self.rect())
            self._overlay.raise_(); self._overlay.show()
            self.setCursor(Qt.BusyCursor)
        else:
            self._overlay.hide()
            self.unsetCursor()
        self.btn_analyze.setEnabled(not busy)
        self.btn_apply.setEnabled(not busy)

    def is_busy(self) -> bool:
        """Vrai tant qu'un traitement tourne : la remise à zéro attend."""
        return self._busy

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._overlay.isVisible():
            self._overlay.setGeometry(self.rect())

    def paintEvent(self, _event):
        paint_grid(self)

    # ---------- pseudonymes ----------
    def pseudonyms_on(self) -> bool:
        return (self.table is not None and self.pseudo_toggle is not None
                and self.pseudo_toggle.isChecked())

    def _owns_table(self) -> bool:
        """La table partagée contient bien les entités de ce texte."""
        return self.table is not None and self.table.source == TEXT_SOURCE

    def _table_ready(self) -> bool:
        return self.pseudonyms_on() and self.session is not None and self._owns_table()

    def _confirm_take_table(self) -> bool:
        n = len(self.table.entries())
        r = QMessageBox.question(
            self, "Pseudonymes numérotés",
            f"La table des {n} pseudonymes du document « {self.table.source or 'précédent'} » "
            "sera remplacée par celle de ce texte : une réponse de l'IA portant sur "
            "ce document ne pourra plus être retraduite.\n\nContinuer ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def _bind_table(self, take: bool = False) -> bool:
        """Range les entités de l'analyse dans la table. Relancer « Analyser »
        sur l'écran Texte garde la table (les numéros restent) ; venir d'un
        autre document la vide d'abord : sans demander après « Analyser »
        (`take`), avec confirmation sinon. Faux si la table n'est pas prise."""
        self.tag_warning.hide()
        if not self.pseudonyms_on() or self.session is None:
            return False
        if not self._owns_table():
            if not (take or self.table.is_empty() or self._confirm_take_table()):
                return False
            if self.on_new_document is not None:
                self.on_new_document()
            else:
                self.table.clear()
        self.table.bind(sorted(self.session.entities(), key=lambda e: e.start))
        self.table.source = TEXT_SOURCE
        found = self.table.find_tags(self.session.text)
        if found:
            self.tag_warning.setText(
                "⚠ Le texte contient déjà des balises numérotées ("
                + ", ".join(dict.fromkeys(found[:5]))
                + ") : la remise des vrais noms pourrait les confondre.")
            self.tag_warning.show()
        self._notify_table()
        return True

    def table_moved(self):
        """La table a été vidée ou reprise par un autre écran : la liste des
        pseudonymes affichée ici n'est plus valable."""
        if self.session is not None and not self._owns_table():
            self.tag_warning.hide()
            self._refresh_entities(); self._refresh_stats()

    def _notify_table(self):
        if self.on_table_changed is not None:
            self.on_table_changed()

    def _on_pseudo_toggled(self, on: bool):
        self.prefs.pseudonyms = on
        if self.on_prefs_changed is not None:
            self.on_prefs_changed()
        if on:
            if not self._owns_table() and not self.table.is_empty():
                # table d'un autre document : on ne l'écrase pas sans accord
                if not self._bind_table():
                    self.output.clear(); self.output.setExtraSelections([])
            else:
                self._bind_table()
        else:
            self.tag_warning.hide()
        self._refresh_entities(); self._refresh_stats()
        if self.output.toPlainText():
            self.apply()

    def _tagger(self):
        return PseudonymTagger(self.table) if self._table_ready() else None

    def _entry_rows(self):
        """[(entrée, indices des entités de la session)] dans l'ordre des numéros."""
        groups = {}
        for i, e in enumerate(self.session.entities()):
            entry = self.table.entry_for(e)
            if entry is not None:
                groups.setdefault(id(entry), (entry, []))[1].append(i)
        order = {id(e): i for i, e in enumerate(self.table.entries())}
        return sorted(groups.values(), key=lambda g: order.get(id(g[0]), len(order)))

    def _refresh_table_rows(self):
        ents = self.session.entities()
        for entry, idxs in self._entry_rows():
            row = QFrame()
            if entry.ambiguous:
                row.setStyleSheet("QFrame { border: 1px dashed #c24d00; "
                                  "border-radius: 8px; background: #fff7f1; }"
                                  "QLabel { border: none; background: transparent; }")
            box = QVBoxLayout(row); box.setContentsMargins(4, 3, 4, 3); box.setSpacing(2)
            h = QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0)
            tag = QLabel(self.table.tag_of(entry))
            tag.setStyleSheet(f"font-family: Consolas, monospace; font-weight: 700; "
                              f"color: {color_for(entry.type)};")
            h.addWidget(tag)
            col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(1)
            name = QLabel(entry.canonical); name.setStyleSheet("font-size: 13px; font-weight: 600;")
            col.addWidget(name)
            others = sorted({ents[i].value for i in idxs} - {entry.canonical})
            n = len(idxs)
            detail = (("aussi « " + " », « ".join(others) + " » · ") if others else "") \
                + f"{n} occurrence{'s' if n > 1 else ''}"
            sub = QLabel(detail); sub.setObjectName("muted"); sub.setStyleSheet("font-size: 11px;")
            col.addWidget(sub)
            h.addLayout(col); h.addStretch()
            tog = ToggleSwitch()
            tog.setChecked(all(self.session.is_entity_enabled(i) for i in idxs))
            tog.toggled.connect(lambda on, ii=tuple(idxs): self._on_entry_toggle(ii, on))
            h.addWidget(tog)
            box.addLayout(h)
            if any(not ents[i].confirmed and not self.session.is_entity_enabled(i)
                   for i in idxs):
                note = QLabel("⚠ format valide mais clé mathématiquement fausse : "
                              "non masqué tant que vous ne cochez pas")
                note.setWordWrap(True)
                note.setStyleSheet("color:#9a031e; font-style:italic; font-size:11px;")
                box.addWidget(note)
            if entry.ambiguous:
                names = " ou ".join(c.canonical for c in entry.candidates)
                warn = QLabel(f"À vérifier : {names} ?")
                warn.setStyleSheet("color:#a33f00; font-size:11px;")
                box.addWidget(warn)
                act = QHBoxLayout(); act.setContentsMargins(0, 0, 0, 0)
                combo = QComboBox()
                combo.addItem("Même personne que…", None)
                for c in entry.candidates:
                    combo.addItem(f"{self.table.tag_of(c)} {c.canonical}", c)
                combo.activated.connect(
                    lambda pos, cb=combo, src=entry: self._on_merge(src, cb.itemData(pos)))
                act.addWidget(combo)
                apart = QPushButton("Garder à part"); apart.setObjectName("ghost")
                apart.clicked.connect(lambda _=False, en=entry: self._on_keep_apart(en))
                act.addWidget(apart); act.addStretch()
                box.addLayout(act)
            self._entity_layout.insertWidget(self._entity_layout.count() - 1, row)

    def _on_entry_toggle(self, idxs, on):
        for i in idxs:
            self.session.set_entity_enabled(i, on)
        self._after_review_change()

    def _after_review_change(self):
        """Une case a changé : surlignage, compteurs et résultat suivent, pour
        que « Copier » ne reprenne jamais un masquage périmé."""
        self._highlight(); self._refresh_stats()
        if self.output.toPlainText():
            self.apply()

    def _on_merge(self, src, dst):
        if dst is None or not self._table_ready():
            return
        self.table.merge(src, dst)
        self._after_table_edit()

    def _on_keep_apart(self, entry):
        if not self._table_ready():
            return
        self.table.keep_apart(entry)
        self._after_table_edit()

    def _after_table_edit(self):
        self._notify_table()
        self._refresh_entities(); self._refresh_stats()
        if self.output.toPlainText():
            self.apply()

    def _clear_entities(self):
        while self._entity_layout.count() > 1:
            item = self._entity_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _refresh_entities(self):
        self._clear_entities()
        if self.session is None:
            return
        if self._table_ready():
            self._refresh_table_rows()
            return
        for i, e in enumerate(self.session.entities()):
            row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(2, 2, 2, 2)
            h.addWidget(CategoryBadge(e.type))
            col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(1)
            val = QLabel(e.value); val.setStyleSheet("font-size: 13px;")
            col.addWidget(val)
            if not e.confirmed:
                note = QLabel("⚠ format valide mais clé mathématiquement fausse")
                note.setStyleSheet("color:#9a031e; font-style:italic; font-size:11px;")
                note.setToolTip("La structure est correcte mais la clé de contrôle "
                                "(mod 97 pour l'IBAN, clé de contrôle pour le N° de "
                                "sécu) ne tombe pas juste — probablement une valeur "
                                "factice ou une coquille. Surligné en pointillé, non "
                                "masqué par défaut ; cochez pour le masquer.")
                col.addWidget(note)
            h.addLayout(col); h.addStretch()
            tog = ToggleSwitch(); tog.setChecked(e.confirmed)
            tog.toggled.connect(lambda on, idx=i: self._on_toggle(idx, on))
            h.addWidget(tog)
            self._entity_layout.insertWidget(self._entity_layout.count() - 1, row)

    def _on_toggle(self, idx, on):
        if self.session is not None:
            self.session.set_entity_enabled(idx, on)
            self._after_review_change()

    def _highlight(self):
        if self.session is None:
            return
        doc = self.input.document(); extra = []
        pos = qt_positions(self.session.text)
        for e in self.session.retained():
            extra.append(self._selection(doc, e, False, pos))
        # entités « non confirmées » (clé de contrôle invalide) : surlignage
        # distinct, pointillé et atténué — détectées mais non masquées.
        for e in self.session.unconfirmed():
            extra.append(self._selection(doc, e, True, pos))
        self.input.setExtraSelections(extra)

    def _selection(self, doc, e, tentative, pos=lambda i: i):
        base = QColor(color_for(e.type))
        bg = QColor(base); bg.setAlpha(30 if tentative else 70)
        fmt = QTextCharFormat(); fmt.setBackground(bg)
        fmt.setUnderlineColor(base)
        fmt.setUnderlineStyle(QTextCharFormat.DotLine if tentative
                              else QTextCharFormat.SingleUnderline)
        end = min(pos(e.end), doc.characterCount() - 1)
        cur = QTextCursor(doc); cur.setPosition(min(pos(e.start), end))
        cur.setPosition(end, QTextCursor.KeepAnchor)
        sel = QTextEdit.ExtraSelection(); sel.cursor = cur; sel.format = fmt
        return sel

    def _refresh_stats(self):
        if self.session is None:
            return
        ents = self.session.entities(); retained = self.session.retained()
        self.stat_detected.set_value(len(ents))
        self.ent_card.title_label.setText(
            "Table des pseudonymes" if self._table_ready() else "Entités détectées")
        if self._table_ready():
            self.stat_categories.label_widget.setText("Pseudonymes")
            self.stat_categories.set_value(len(self._entry_rows()))
        else:
            self.stat_categories.label_widget.setText("Catégories")
            self.stat_categories.set_value(len({e.type for e in ents}))
        self.stat_mask.set_value(len(retained))
        self.stat_keep.set_value(len(ents) - len(retained))
        self.stat_risk.set_value(risk_level(retained, self.ref))

    def apply(self):
        if self.session is None:
            return
        if self.pseudonyms_on() and not self._owns_table():
            # table vidée ou reprise par un autre document : on la reprend
            # (avec accord si elle n'est pas vide) plutôt que d'y mêler ce texte
            if not self._bind_table():
                return
            self._refresh_entities(); self._refresh_stats()
        self.output.setPlainText(self.session.masked_text(self.ref, self._tagger()))
        self._highlight_tags()

    def _highlight_tags(self):
        """Colore les balises numérotées du résultat, couleur de leur type."""
        if not self._table_ready():
            self.output.setExtraSelections([])
            return
        doc = self.output.document(); extra = []
        text = self.output.toPlainText(); pos = qt_positions(text)
        for start, end, code in self.table.tag_spans(text):
            start, end = pos(start), pos(end)
            base = QColor(color_for(code or "")); bg = QColor(base); bg.setAlpha(45)
            fmt = QTextCharFormat(); fmt.setBackground(bg); fmt.setForeground(base)
            cur = QTextCursor(doc); cur.setPosition(start)
            cur.setPosition(end, QTextCursor.KeepAnchor)
            sel = QTextEdit.ExtraSelection(); sel.cursor = cur; sel.format = fmt
            extra.append(sel)
        self.output.setExtraSelections(extra)

    def _copy(self):
        QApplication.clipboard().setText(self.output.toPlainText())

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", "anonymise.txt", "*.txt")
        if path:
            Path(path).write_text(self.output.toPlainText(), encoding="utf-8")

    def _request_model(self):
        if self.on_request_model is not None:
            self.on_request_model()

    def hide_degraded(self):
        self._degraded = False
        self.banner.setVisible(False)
