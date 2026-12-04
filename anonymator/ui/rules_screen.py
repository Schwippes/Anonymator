import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QLabel, QComboBox, QLineEdit, QMessageBox,
                               QTableWidget, QHeaderView, QAbstractItemView)
from anonymator.ui.components.header import HeaderBand
from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.components.cards import Card
from anonymator.ui.theme import color
from anonymator.user_rules import (UserRules, Rule, compile_pattern,
                                   is_too_costly, broad_keep_examples)


class RulesScreen(QWidget):
    def __init__(self, rules_path: Path | None, on_apply, on_back):
        super().__init__()
        self.rules_path = rules_path
        self.on_apply = on_apply
        self.user_rules = UserRules.load(rules_path) if rules_path else UserRules([])

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(HeaderBand())
        root.addWidget(NavBand("Gestion des règles", "layers", on_home=on_back))
        body = QVBoxLayout(); body.setContentsMargins(40, 24, 40, 16); body.setSpacing(16)
        wrap = QWidget(); wrap.setLayout(body); root.addWidget(wrap)

        title = QLabel("Règles métier"); title.setObjectName("title")
        help_rules = QLabel(
            "Définissez vos propres règles. « Ne jamais masquer » protège une "
            "codification interne (ex. A####### = A + 7 chiffres, FACT.* = "
            "convention de nommage). « Toujours masquer » remplace par "
            "[REGLE-INTERNE]. Mode simple : # = un chiffre, ? = un caractère, "
            "* = n'importe quelle suite sans espace. Mode expert : expression "
            "régulière. Majuscules, accents et espaces insécables sont "
            "ignorés : « Hélène Martin » vaut aussi pour « HELENE MARTIN ».")
        help_rules.setWordWrap(True); help_rules.setObjectName("muted")
        body.addWidget(title); body.addWidget(help_rules)

        # --- Carte barre d'ajout ---
        add_card = Card("sparkle", "Nouvelle règle")
        add_row = QHBoxLayout()
        self.rule_pattern = QLineEdit(); self.rule_pattern.setPlaceholderText("Motif, ex. A#######")
        self.rule_mode = QComboBox(); self.rule_mode.addItems(["simple", "expert"])
        self.rule_action = QComboBox(); self.rule_action.addItems(["Ne jamais masquer", "Toujours masquer"])
        self.rule_note = QLineEdit(); self.rule_note.setPlaceholderText("Note (optionnel)")
        btn_add_rule = QPushButton("+ Ajouter"); btn_add_rule.setObjectName("primary")
        btn_add_rule.clicked.connect(self._on_add_rule_clicked)
        for w in (self.rule_pattern, self.rule_mode, self.rule_action, self.rule_note, btn_add_rule):
            add_row.addWidget(w)
        add_card.body.addLayout(add_row)
        self.rule_error = QLabel(""); self.rule_error.setObjectName("muted")
        add_card.body.addWidget(self.rule_error)
        body.addWidget(add_card)

        # --- Carte table ---
        table_card = Card("layers", "Règles définies")
        self.count_badge = QLabel(""); self.count_badge.setObjectName("occBadge")
        table_card.head.addWidget(self.count_badge)
        self.problems_label = QLabel(""); self.problems_label.setObjectName("muted")
        self.problems_label.setWordWrap(True); self.problems_label.hide()
        table_card.body.addWidget(self.problems_label)
        # Colonnes : ACTIVE, MOTIF, MODE, ACTION, NOTE, supprimer.
        self.rules_table = QTableWidget(0, 6)
        self.rules_table.setHorizontalHeaderLabels(["ACTIVE", "MOTIF", "MODE", "ACTION", "NOTE", ""])
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rules_table.setSelectionMode(QAbstractItemView.NoSelection)
        hh = self.rules_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        # Colonne ACTION : largeur fixe calculée depuis le badge le plus long
        # (« Ne jamais masquer »). ResizeToContents ignore les widgets de
        # cellule selon l'environnement, ce qui rognait la pastille.
        from anonymator.ui.components.rule_action_badge import RuleActionBadge
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.rules_table.setColumnWidth(3, RuleActionBadge("keep").sizeHint().width() + 24)
        table_card.body.addWidget(self.rules_table)
        body.addWidget(table_card)

        # --- Pied ---
        path_row = QHBoxLayout()
        self.rules_path_label = QLabel(
            f"Fichier des règles : {self.rules_path}" if self.rules_path
            else "Fichier des règles : (non défini)")
        self.rules_path_label.setObjectName("muted"); self.rules_path_label.setWordWrap(True)
        btn_open = QPushButton("Ouvrir le dossier"); btn_open.setObjectName("ghost")
        btn_open.clicked.connect(self._open_rules_folder)
        path_row.addWidget(self.rules_path_label); path_row.addStretch(); path_row.addWidget(btn_open)
        body.addLayout(path_row)
        self._reload_rules()

    # ---------- lecture / affichage ----------
    def _refresh_from_disk(self):
        """Relit le fichier avant toute modification et à chaque affichage :
        l'écran gardait la copie lue au démarrage et écrasait, au premier ajout,
        un fichier retouché à la main ou remplacé par celui d'un collègue."""
        if self.rules_path:
            self.user_rules = UserRules.load(self.rules_path)

    def showEvent(self, event):
        self._refresh_from_disk()
        self._reload_rules()
        super().showEvent(event)

    def _reload_rules(self):
        from PySide6.QtWidgets import QTableWidgetItem, QPushButton, QWidget, QHBoxLayout
        from PySide6.QtCore import Qt
        from anonymator.ui.components.rule_action_badge import RuleActionBadge
        from anonymator.ui.components.toggle import ToggleSwitch
        from anonymator.ui.icons import icon
        self.rules_table.setRowCount(0)
        problems = []
        for r in self.user_rules.rules:
            row = self.rules_table.rowCount()
            self.rules_table.insertRow(row)
            problem = self.user_rules.problem(r)
            toggle_cell = QWidget(); tl = QHBoxLayout(toggle_cell)
            tl.setContentsMargins(8, 4, 8, 4)
            tog = ToggleSwitch(); tog.setChecked(bool(r.enabled))
            tog.setToolTip("Désactiver sans supprimer")
            tog.toggled.connect(lambda on, rule=r: self.set_enabled(rule, on))
            tl.addWidget(tog, 0, Qt.AlignCenter)
            self.rules_table.setCellWidget(row, 0, toggle_cell)
            shown = r.pattern if isinstance(r.pattern, str) else repr(r.pattern)
            item = QTableWidgetItem(f"⚠ {shown}" if problem else shown)
            if problem:
                item.setToolTip(f"Règle sans effet : {problem}")
                problems.append(f"« {shown} » ({problem})")
            self.rules_table.setItem(row, 1, item)
            mode_lbl = "SIMPLE" if r.mode == "simple" else (
                "EXPERT" if r.mode == "regex" else str(r.mode).upper())
            self.rules_table.setItem(row, 2, QTableWidgetItem(mode_lbl))
            badge_cell = QWidget(); bl = QHBoxLayout(badge_cell)
            bl.setContentsMargins(8, 4, 8, 4); bl.setSpacing(0)
            if r.action in ("keep", "mask"):
                bl.addWidget(RuleActionBadge(r.action), 0, Qt.AlignLeft | Qt.AlignVCenter)
            else:
                bl.addWidget(QLabel(f"? {r.action}"), 0, Qt.AlignLeft | Qt.AlignVCenter)
            bl.addStretch()
            self.rules_table.setCellWidget(row, 3, badge_cell)
            self.rules_table.setItem(row, 4, QTableWidgetItem(str(r.note or "")))
            btn = QPushButton(); btn.setObjectName("ghost"); btn.setFixedWidth(34)
            btn.setIcon(icon("trash", color("text_muted"), 16))
            btn.setToolTip("Supprimer la règle")
            btn.clicked.connect(lambda _=False, rule=r: self.remove_rule(rule, confirm=True))
            self.rules_table.setCellWidget(row, 5, btn)
        n = len(self.user_rules.rules)
        self.count_badge.setText(f"{n} règles" + (f" · {len(problems)} sans effet" if problems else ""))
        if problems:
            self.problems_label.setText(
                "⚠ Ces règles sont sans effet tant qu'elles ne sont pas "
                "corrigées dans le fichier ou recréées ici : " + " ; ".join(problems))
            self.problems_label.show()
        else:
            self.problems_label.hide()
        self.rules_table.resizeRowsToContents()

    # ---------- modifications ----------
    def _on_add_rule_clicked(self):
        mode = "simple" if self.rule_mode.currentText() == "simple" else "regex"
        action = "keep" if self.rule_action.currentIndex() == 0 else "mask"
        self.add_rule(mode=mode, pattern=self.rule_pattern.text().strip(),
                      action=action, note=self.rule_note.text().strip(),
                      confirm=True)

    def _confirm_broad_keep(self, examples: list[str]) -> bool:
        r = QMessageBox.warning(
            self, "Règle très large",
            "Cette règle « Ne jamais masquer » laisserait aussi en clair des "
            "données personnelles, par exemple :\n\n  " + "\n  ".join(examples)
            + "\n\nLes valeurs couvertes ne seront plus jamais masquées, quel "
            "que soit le document. L'ajouter quand même ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def _save_and_apply(self):
        self.user_rules = UserRules(self.user_rules.rules)   # recompile
        if self.rules_path:
            self.user_rules.save(self.rules_path)
        self._reload_rules(); self.on_apply()

    def add_rule(self, mode: str, pattern: str, action: str, note: str = "",
                 confirm: bool = False):
        """`confirm` : demander confirmation d'une règle « Ne jamais masquer »
        qui couvrirait des données personnelles (clic sur « Ajouter »).
        Sans confirmation possible (appel direct), une telle règle est refusée."""
        if not pattern:
            self.rule_error.setText("Le motif est vide.")
            return
        pat = compile_pattern(mode, pattern)
        if pat is None:
            self.rule_error.setText("Expression régulière invalide.")
            return
        if is_too_costly(pat):
            self.rule_error.setText(
                "Motif trop coûteux : il bloquerait l'analyse des longs "
                "documents. Simplifiez-le (moins de jokers ou de répétitions "
                "imbriquées).")
            return
        if action == "keep":
            examples = broad_keep_examples(mode, pattern)
            if examples and not (confirm and self._confirm_broad_keep(examples)):
                self.rule_error.setText(
                    "Règle non ajoutée : elle laisserait en clair des données "
                    "personnelles (ex. " + ", ".join(examples[:3]) + ").")
                return
        self.rule_error.setText("")
        self._refresh_from_disk()
        self.user_rules.rules.append(Rule(mode, pattern, action, True, note))
        self.rule_pattern.clear(); self.rule_note.clear()
        self._save_and_apply()

    def remove_rule(self, rule: Rule, confirm: bool = False):
        if confirm:
            r = QMessageBox.question(
                self, "Supprimer la règle",
                f"Supprimer la règle « {rule.pattern} » ? Cette action est "
                "définitive. Pour la suspendre, utilisez plutôt l'interrupteur.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
        self._refresh_from_disk()
        if rule in self.user_rules.rules:
            self.user_rules.rules.remove(rule)
            self._save_and_apply()
        else:
            self._reload_rules()

    def set_enabled(self, rule: Rule, enabled: bool):
        """Interrupteur : suspend une règle sans la perdre."""
        self._refresh_from_disk()
        for r in self.user_rules.rules:
            if r == rule:
                r.enabled = enabled
                break
        else:
            self._reload_rules()
            return
        self._save_and_apply()

    def _open_rules_folder(self):
        if not self.rules_path:
            return
        folder = str(Path(self.rules_path).parent)
        if sys.platform.startswith("win"):
            os.startfile(folder)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
