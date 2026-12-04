"""Revue de l'écran Réglages (2026-12-04) : un test par point corrigé."""
import json
import sys
import types
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QMessageBox

from anonymator.core import hub_mode
from anonymator.core.jsonstore import read_json_dict, write_json_atomic
from anonymator.ner import FakeNer
from anonymator.output_naming import OutputDirMissing, resolve_output_dir
from anonymator.referential import Referential
from anonymator.ui.main_window import MainWindow
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.preferences import Preferences
from anonymator.ui.settings_screen import SettingsScreen, _TYPES
from anonymator.user_rules import UserRules

WHEN = datetime(2026, 12, 4, 10, 0, 0)


# ---------- 1. GLiNER chargé hors ligne ----------
def _hub(tmp_path, monkeypatch, backbone=True):
    monkeypatch.setenv("HUGGINGFACE_HUB_CACHE", str(tmp_path))
    for repo, files in (("urchade/gliner_multi-v2.1", ("gliner_config.json", "model.safetensors")),
                        ("microsoft/mdeberta-v3-base", ("config.json", "spm.model") if backbone else ())):
        cache = tmp_path / f"models--{repo.replace('/', '--')}"
        snap = cache / "snapshots" / "rev1"; snap.mkdir(parents=True)
        (cache / "refs").mkdir(); (cache / "refs" / "main").write_text("rev1")
        for f in files:
            (snap / f).write_bytes(b"x")
    return tmp_path


def _fake_gliner(monkeypatch, seen):
    class GLiNER:
        @classmethod
        def from_pretrained(cls, model_id, **kw):
            seen.append((model_id, kw, hub_mode.is_offline()))
            return cls()
    monkeypatch.setitem(sys.modules, "gliner", types.SimpleNamespace(GLiNER=GLiNER))


def test_gliner_se_charge_hors_ligne_depuis_le_cache(tmp_path, monkeypatch):
    from anonymator.ner import GlinerDetector
    hub = _hub(tmp_path, monkeypatch)
    seen = []
    _fake_gliner(monkeypatch, seen)
    hub_mode.set_offline(False)
    GlinerDetector()
    (model_id, kw, offline), = seen
    # Chemin local de l'instantané installé, pas l'identifiant du dépôt : pas
    # de requête ni de mise à jour silencieuse vers la dernière version publiée.
    assert Path(model_id) == hub / "models--urchade--gliner_multi-v2.1/snapshots/rev1"
    assert kw["local_files_only"] is True
    assert offline is True
    assert hub_mode.is_offline() is False        # état rétabli après chargement


def test_gliner_incomplet_refuse_sans_aller_en_ligne(tmp_path, monkeypatch):
    from anonymator.ner import GlinerDetector, ModelNotInstalled
    _hub(tmp_path, monkeypatch, backbone=False)
    seen = []
    _fake_gliner(monkeypatch, seen)
    with pytest.raises(ModelNotInstalled, match="Réglages"):
        GlinerDetector()
    assert seen == []


# ---------- 2. Types coupés : visibles et réversibles ----------
def _win(qtbot, tmp_path, **kw):
    with patch("anonymator.ui.main_window.is_model_available", return_value=True):
        w = MainWindow(loader=ModelLoader(FakeNer({})), prefs_path=tmp_path / "p.json", **kw)
        qtbot.addWidget(w)
    w._confirm_quit = lambda: True
    return w


def test_type_coupe_signale_sur_chaque_ecran_de_travail(qtbot, tmp_path):
    w = _win(qtbot, tmp_path)
    for attr in MainWindow._WORK_SCREENS:
        assert not getattr(w, attr).types_banner.isVisibleTo(getattr(w, attr))
    w.settings_screen.set_type_active("PERSON", False)
    for attr in MainWindow._WORK_SCREENS:
        screen = getattr(w, attr)
        assert screen.types_banner.isVisibleTo(screen)
        assert w.ref.label_for("PERSON") in screen.types_banner.label.text()


def test_type_coupe_reste_signale_apres_relance_et_remise_a_zero(qtbot, tmp_path):
    w = _win(qtbot, tmp_path)
    w.settings_screen.set_type_active("PERSON", False)
    w2 = _win(qtbot, tmp_path)
    assert w2.text_screen.types_banner.isVisibleTo(w2.text_screen)
    w2.reset_screen("text_screen", confirm=False)
    assert w2.text_screen.types_banner.isVisibleTo(w2.text_screen)


def test_type_inactif_par_defaut_non_signale(qtbot, tmp_path):
    """BIC est inactif par défaut : ce n'est pas un choix de l'utilisateur."""
    w = _win(qtbot, tmp_path)
    assert w.disabled_default_types() == []


def test_retablir_les_types_par_defaut(qtbot, tmp_path):
    w = _win(qtbot, tmp_path)
    s = w.settings_screen
    s.set_type_active("PERSON", False); s.set_type_active("BIC", True)
    s.restore_default_types()
    assert w.prefs.entity_overrides == {}
    assert w.ref.is_active("PERSON") and not w.ref.is_active("BIC")
    assert s._type_toggles["PERSON"].isChecked()
    assert not w.text_screen.types_banner.isVisibleTo(w.text_screen)
    assert json.loads((tmp_path / "p.json").read_text())["entity_overrides"] == {}


# ---------- 3. Réglages illisibles ----------
def test_ecriture_atomique_ne_laisse_pas_de_fichier_tronque(tmp_path, monkeypatch):
    p = tmp_path / "preferences.json"
    write_json_atomic(p, {"theme": "cap"})

    def coupure(*a, **k):
        raise OSError("coupure")
    monkeypatch.setattr("anonymator.core.jsonstore.os.replace", coupure)
    with pytest.raises(OSError):
        write_json_atomic(p, {"theme": "cuma", "gros": "x" * 10_000})
    assert json.loads(p.read_text()) == {"theme": "cap"}
    assert list(tmp_path.iterdir()) == [p]           # pas de .tmp laissé


@pytest.mark.parametrize("contenu", ['{"theme": "cap", "entity_ov', "[1, 2]", "\xff\xfe"])
def test_lecture_tolerante_met_de_cote(tmp_path, contenu):
    p = tmp_path / "preferences.json"
    p.write_bytes(contenu.encode("latin-1"))
    res = read_json_dict(p)
    assert res.data is None and res.set_aside.exists() and not p.exists()
    assert "illisible" in res.set_aside.name


def test_preferences_tronquees_l_appli_demarre_et_previent(qtbot, tmp_path, monkeypatch):
    (tmp_path / "p.json").write_text('{"theme": "cap", "entity_overrides": {"PERS')
    (tmp_path / "user_rules.json").write_text('{"rules": [')
    w = _win(qtbot, tmp_path)
    assert len(w.unreadable_settings()) == 2
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: shown.append(a[2]))
    w.report_unreadable_settings()
    qtbot.waitUntil(lambda: bool(shown))
    assert "mis de côté" in shown[0]


def test_preferences_champs_de_mauvais_type_ignores(tmp_path):
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"entity_overrides": ["PERSON"], "pseudonyms": "non",
                             "launch_count": "3", "output_dir": 5}))
    prefs = Preferences.load(p)
    assert prefs.entity_overrides == {} and prefs.pseudonyms is True
    assert prefs.launch_count == 0 and prefs.output_dir is None
    p.write_text(json.dumps({"entity_overrides": {"PERSON": False, "ORG": "non"}}))
    assert Preferences.load(p).entity_overrides == {"PERSON": False}


def test_regles_illisibles_repart_de_l_installation(tmp_path):
    p = tmp_path / "user_rules.json"
    p.write_text('{"rules": [{"mode": "simple", "pattern": "Proj')
    rules = UserRules.load(p, fallback_terms=["CUMA"])
    assert rules.set_aside is not None and rules.set_aside.exists()
    assert [r.pattern for r in rules.rules] == ["CUMA"]
    assert json.loads(p.read_text())["rules"][0]["pattern"] == "CUMA"


# ---------- 4. Dossier de sortie ----------
def _settings(prefs, applied):
    return SettingsScreen(Referential.load_default(), prefs,
                          on_apply=lambda: applied.append(True), on_back=lambda: None)


def test_dossier_tape_a_la_main_est_enregistre(qtbot, tmp_path):
    prefs, applied = Preferences(), []
    s = _settings(prefs, applied); qtbot.addWidget(s)
    s.dir_edit.setText(str(tmp_path)); s.dir_edit.editingFinished.emit()
    assert prefs.output_dir == str(tmp_path) and applied
    s.dir_edit.setText(""); s.dir_edit.editingFinished.emit()
    assert prefs.output_dir is None


def test_dossier_tape_inexistant_refuse(qtbot, tmp_path, monkeypatch):
    prefs, applied = Preferences(output_dir=str(tmp_path)), []
    s = _settings(prefs, applied); qtbot.addWidget(s)
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warned.append(a))
    s.dir_edit.setText(str(tmp_path / "nulle_part")); s.dir_edit.editingFinished.emit()
    assert warned and prefs.output_dir == str(tmp_path)
    assert s.dir_edit.text() == str(tmp_path)


def test_dossier_de_sortie_disparu_message_clair(tmp_path):
    src = tmp_path / "a.csv"
    assert resolve_output_dir(None, src) == tmp_path
    with pytest.raises(OutputDirMissing, match="introuvable"):
        resolve_output_dir(str(tmp_path / "cle_usb"), src)


def test_ecran_fichier_dossier_disparu_sans_erreur_inattendue(qtbot, tmp_path, monkeypatch):
    w = _win(qtbot, tmp_path)
    src = tmp_path / "clients.csv"
    src.write_text("nom;mail\nJean;jean@exemple.fr\n", encoding="utf-8")
    fs = w.file_screen
    fs.path = src
    w.prefs.output_dir = str(tmp_path / "cle_usb")
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warned.append(a[2]))
    fs.session = None
    fs._run_clicked()
    assert warned and "introuvable" in warned[0]


# ---------- 5. TVA, Réparer ----------
def test_tous_les_types_du_referentiel_sont_reglables():
    codes = set(Referential.load_default().codes()) - {"MASK", "REGLE_INTERNE"}
    assert set(_TYPES) == codes and "VAT" in _TYPES


def test_reparer_force_le_retelechargement(qtbot, monkeypatch):
    from anonymator.ui import settings_screen as ss
    created = []

    class W:
        def __init__(self, force=False): created.append(force)
        def __getattr__(self, n): return types.SimpleNamespace(connect=lambda *a: None)
        def isRunning(self): return False
    monkeypatch.setattr(ss, "DownloadWorker", W)
    s = _settings(Preferences(), [])
    qtbot.addWidget(s)
    monkeypatch.setattr(s, "start_worker", lambda *a: None)
    monkeypatch.setattr(ss, "is_model_available", lambda: True)
    s.start_model_download()
    monkeypatch.setattr(ss, "is_model_available", lambda: False)
    s._dl_worker = None
    s.start_model_download()
    assert created == [True, False]
