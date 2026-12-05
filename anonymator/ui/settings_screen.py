from PySide6.QtCore import Signal
from pathlib import Path
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QPushButton, QLabel, QComboBox, QLineEdit,
                               QFileDialog, QScrollArea, QProgressBar, QMessageBox)
from anonymator.ui.components.header import HeaderBand
from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.components.cards import Card
from anonymator.ui.components.entity_card import EntityCard
from anonymator.ui.components.toggle import ToggleSwitch
from anonymator.ui.theme import THEME_LABELS, label_for_theme, theme_for_label
from anonymator.brand import is_locked
from anonymator.referential import Referential
from anonymator.core.model_status import (is_model_available, installed_size,
                                          MODEL_DOWNLOAD_SIZE)
from anonymator.ui.download_worker import DownloadWorker
from anonymator.ui.worker_owner import WorkerOwnerMixin

# Types réglables : tous ceux du référentiel, sauf les deux qui ne relèvent
# pas de la détection automatique (règles internes, masquage manuel). La liste
# figée qui tenait lieu de référence avait oublié le n° de TVA.
_NOT_SETTABLE = {"REGLE_INTERNE", "MASK"}
_TYPES = [c for c in Referential.load_default().codes() if c not in _NOT_SETTABLE]

# Fermeture pendant un téléchargement : délai laissé à l'annulation coopérative,
# puis au thread tué de force. Bornés, pour que la fenêtre se ferme dans tous les cas.
_CANCEL_TIMEOUT_MS = 3000
_TERMINATE_TIMEOUT_MS = 1000


class SettingsScreen(QWidget, WorkerOwnerMixin):
    model_ready = Signal()

    def __init__(self, ref, prefs, on_apply, on_back):
        super().__init__()
        self.ref, self.prefs, self.on_apply = ref, prefs, on_apply

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(HeaderBand())
        root.addWidget(NavBand("Détection & masquage", "settings", on_home=on_back))

        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.NoFrame)
        host = QWidget(); body = QVBoxLayout(host)
        body.setContentsMargins(40, 24, 40, 40); body.setSpacing(18)
        scroll.setWidget(host); root.addWidget(scroll)

        title = QLabel("Détection & masquage"); title.setObjectName("title")
        subtitle = QLabel("Réglez le thème, la sortie et ce que l'application repère automatiquement.")
        subtitle.setObjectName("muted")
        body.addWidget(title); body.addWidget(subtitle)

        # --- Carte GÉNÉRAL ---
        general = Card("palette", "Général")
        if not is_locked():
            general.body.addWidget(QLabel("Thème de l'application"))
            self.theme_box = QComboBox()
            self.theme_box.addItems([THEME_LABELS[k] for k in ("cuma", "cap")])
            self.theme_box.setCurrentText(label_for_theme(prefs.theme))
            self.theme_box.currentTextChanged.connect(
                lambda lbl: self.select_theme(theme_for_label(lbl)))
            general.body.addWidget(self.theme_box)
        general.body.addWidget(QLabel("Dossier de sortie"))
        row = QHBoxLayout()
        self.dir_edit = QLineEdit(prefs.output_dir or "")
        self.dir_edit.setPlaceholderText("À côté du fichier d'origine")
        # Saisie à la main : enregistrée à la validation. Avant, seul le bouton
        # « Choisir… » enregistrait ; un chemin tapé restait affiché mais les
        # fichiers partaient à côté de l'original.
        self.dir_edit.editingFinished.connect(self._dir_typed)
        btn_dir = QPushButton("Choisir…"); btn_dir.setObjectName("secondary")
        btn_dir.clicked.connect(self._choose_dir)
        row.addWidget(self.dir_edit); row.addWidget(btn_dir)
        general.body.addLayout(row)
        name_row = QHBoxLayout()
        self.name_toggle = ToggleSwitch()
        self.name_toggle.setChecked(bool(getattr(prefs, "anonymize_filename", True)))
        self.name_toggle.toggled.connect(self.set_anonymize_filename)
        name_label = QLabel("Masquer aussi dans le nom du fichier produit")
        name_label.setToolTip(
            "Activé : ce qui est masqué dans le document l'est aussi dans le nom\n"
            "du fichier anonymisé (même étiquette, même pseudonyme), ainsi que\n"
            "les IBAN, SIREN, e-mails… et vos règles « Toujours masquer ».\n"
            "Désactivé : le nom d'origine est repris tel quel.")
        name_row.addWidget(self.name_toggle); name_row.addWidget(name_label)
        name_row.addStretch()
        general.body.addLayout(name_row)
        body.addWidget(general)

        # --- Carte TYPES D'ENTITÉS ---
        types_card = Card("shield", "Types d'entités à détecter")
        self.count_badge = QLabel(""); self.count_badge.setObjectName("occBadge")
        types_card.head.addWidget(self.count_badge)
        grid = QGridLayout(); grid.setSpacing(10)
        self._type_toggles = {}
        for i, code in enumerate(_TYPES):
            card = EntityCard(code, active=self.ref.is_active(code))
            card.toggled.connect(self.set_type_active)
            grid.addWidget(card, i // 2, i % 2)
            self._type_toggles[code] = card.toggle
        types_card.body.addLayout(grid)
        self.btn_defaults = QPushButton("Rétablir les types par défaut")
        self.btn_defaults.setObjectName("secondary")
        self.btn_defaults.clicked.connect(self.restore_default_types)
        types_card.body.addWidget(self.btn_defaults)
        body.addWidget(types_card)
        self._refresh_type_count()

        # --- Carte MODÈLE ---
        self._dl_worker = None
        model_card = Card("cpu", "Modèle de détection intelligente")
        explain = QLabel(
            f"La détection intelligente des noms, adresses et organisations utilise "
            f"le modèle GLiNER ({MODEL_DOWNLOAD_SIZE}), téléchargé une seule fois puis "
            f"utilisé hors ligne. Sans lui, les détections par règles (IBAN, e-mail, "
            f"téléphone, mots de passe…) fonctionnent quand même.")
        explain.setWordWrap(True); explain.setObjectName("muted")
        model_card.body.addWidget(explain)
        self.model_status_label = QLabel(""); model_card.body.addWidget(self.model_status_label)
        self.model_location_label = QLabel(""); self.model_location_label.setObjectName("muted")
        self.model_location_label.setWordWrap(True); model_card.body.addWidget(self.model_location_label)
        self.btn_model = QPushButton(""); self.btn_model.setObjectName("primary")
        self.btn_model.clicked.connect(self.start_model_download); model_card.body.addWidget(self.btn_model)
        self.model_progress = QProgressBar(); self.model_progress.setVisible(False)
        model_card.body.addWidget(self.model_progress)
        self.model_dl_status = QLabel(""); self.model_dl_status.setObjectName("muted")
        model_card.body.addWidget(self.model_dl_status)
        body.addWidget(model_card)
        body.addStretch()
        self._refresh_model_section()

    @staticmethod
    def _human_mb(n: int) -> str:
        return f"{n / (1024 * 1024):.0f} Mo"

    def _refresh_model_section(self):
        from anonymator.core.model_status import model_cache_dir
        if is_model_available():
            size = installed_size() or 0
            self.model_status_label.setText(f"✅ Installé ({self._human_mb(size)})")
            self.btn_model.setText("Réparer (re-télécharger)")
        elif model_cache_dir().exists():
            self.model_status_label.setText("⚠ Incomplet (téléchargement interrompu ?)")
            self.btn_model.setText("Terminer le téléchargement")
        else:
            self.model_status_label.setText("⬜ Non installé")
            self.btn_model.setText("Télécharger")
        self.model_location_label.setText(f"Emplacement : {model_cache_dir()}")

    def start_model_download(self):
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        self.btn_model.setEnabled(False)
        self.model_progress.setVisible(True)
        self.model_progress.setRange(0, 0)
        self.model_dl_status.setText("Démarrage…")
        # Modèle déjà complet : « Réparer » retélécharge vraiment les fichiers.
        self._dl_worker = DownloadWorker(force=is_model_available())
        self._dl_worker.progress.connect(self._on_model_progress)
        self._dl_worker.status.connect(self.model_dl_status.setText)
        self._dl_worker.download_finished.connect(self._on_model_finished)
        self._dl_worker.error.connect(self._on_model_error)
        self.start_worker("_dl_worker", self._dl_worker)

    def _on_model_progress(self, received: int, total: int):
        if total > 0:
            # Barre pilotée en pourcentage : QProgressBar prend des int C++
            # 32 bits, et le modèle pèse plus de 2 Gio (→ OverflowError).
            pct = min(100, max(0, received * 100 // total))
            self.model_progress.setRange(0, 100)
            self.model_progress.setValue(pct)
            self.model_dl_status.setText(
                f"{self._human_mb(received)} / {self._human_mb(total)} — {pct} %")
        else:
            self.model_progress.setRange(0, 0)

    def _on_model_finished(self):
        self.model_progress.setVisible(False)
        self.btn_model.setEnabled(True)
        self._refresh_model_section()
        self.model_dl_status.setText("Modèle prêt.")
        self.model_ready.emit()

    def _on_model_error(self, msg: str):
        self.model_progress.setVisible(False)
        self.btn_model.setEnabled(True)
        self.model_dl_status.setText(f"Erreur : {msg}")

    def stop_download(self):
        """Arrête le worker de téléchargement s'il tourne encore.
        Appelable depuis MainWindow (ce widget est un enfant du QStackedWidget,
        donc son closeEvent ne se déclenche pas à la fermeture de la fenêtre).

        `quit()` ne fait que demander la sortie d'une boucle d'événements : le
        worker est bloqué dans `snapshot_download` et ne la voit jamais passer,
        si bien que le `wait()` qui suivait gelait la fenêtre jusqu'à la fin des
        ~1,1 Go. On demande donc une annulation coopérative, levée au prochain
        incrément d'octets, avec `terminate()` en dernier recours si la requête
        réseau reste bloquée sans rien recevoir."""
        worker = self._dl_worker
        if worker is None or not worker.isRunning():
            return
        worker.cancel()
        if not worker.wait(_CANCEL_TIMEOUT_MS):
            worker.terminate()
            worker.wait(_TERMINATE_TIMEOUT_MS)

    def closeEvent(self, event):
        self.stop_download()
        super().closeEvent(event)

    def select_theme(self, theme: str):
        self.prefs.theme = theme
        self.on_apply()

    def restore_default_types(self):
        """Efface les choix faits ici : chaque type reprend son état par défaut."""
        self.prefs.entity_overrides.clear()
        default = Referential.load_default()
        for code, toggle in self._type_toggles.items():
            toggle.blockSignals(True)
            toggle.setChecked(default.is_active(code))
            toggle.blockSignals(False)
        self._refresh_type_count()
        self.on_apply()

    def _refresh_type_count(self):
        n = sum(1 for t in self._type_toggles.values() if t.isChecked())
        self.count_badge.setText(f"{n} / {len(_TYPES)} actifs")

    def set_type_active(self, code: str, active: bool):
        self.prefs.entity_overrides[code] = active
        self._refresh_type_count()
        self.on_apply()

    def set_anonymize_filename(self, on: bool):
        self.prefs.anonymize_filename = on
        self.on_apply()

    def _dir_typed(self):
        text = self.dir_edit.text().strip()
        if not text:
            if self.prefs.output_dir is not None:
                self.prefs.output_dir = None; self.on_apply()
            return
        if text == (self.prefs.output_dir or ""):
            return
        if not Path(text).is_dir():
            QMessageBox.warning(
                self, "Dossier introuvable",
                f"Le dossier « {text} » n'existe pas. Le dossier de sortie reste :\n"
                f"{self.prefs.output_dir or 'à côté du fichier d’origine'}")
            self.dir_edit.setText(self.prefs.output_dir or "")
            return
        self.prefs.output_dir = text; self.on_apply()

    def _choose_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Dossier de sortie")
        if path:
            self.dir_edit.setText(path); self.prefs.output_dir = path; self.on_apply()
