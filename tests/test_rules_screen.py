from anonymator.ui.rules_screen import RulesScreen
from anonymator.user_rules import UserRules


def test_add_and_remove_rule(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    applied = []
    s = RulesScreen(rules_path=rules_path,
                    on_apply=lambda: applied.append(True),
                    on_back=lambda: None)
    qtbot.addWidget(s)
    s.add_rule(mode="simple", pattern="FACT#######", action="keep", note="factures")
    assert s.user_rules.keep_matches("FACT1234567")
    assert applied  # on_apply déclenché → MainWindow reconstruit le référentiel
    rule = s.user_rules.rules[0]
    s.remove_rule(rule)
    assert not s.user_rules.keep_matches("FACT1234567")


def test_invalid_regex_shows_error(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    s = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(s)
    s.add_rule(mode="regex", pattern="[unclosed", action="mask", note="")
    assert "invalide" in s.rule_error.text().lower()
    assert not s.user_rules.rules


def test_rule_persisted_to_disk(qtbot, tmp_path):
    # reprend la couverture de test_ui_smoke::test_settings_screen_adds_and_persists_rule
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    s = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(s)
    s.add_rule(mode="simple", pattern="A#######", action="keep", note="codes internes")
    reloaded = UserRules.load(rules_path)
    assert reloaded.keep_matches("A0000015")
    assert s.rules_path_label.text().find("user_rules.json") != -1


def test_add_rule_populates_table(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    scr = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(scr)
    n0 = scr.rules_table.rowCount()
    scr.add_rule(mode="simple", pattern="A#######", action="keep", note="test")
    assert scr.rules_table.rowCount() == n0 + 1
    assert scr.count_badge.text().startswith(str(n0 + 1))


def test_remove_rule_shrinks_table(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    scr = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(scr)
    scr.add_rule(mode="simple", pattern="A#######", action="keep", note="test")
    n1 = scr.rules_table.rowCount()
    rule = scr.user_rules.rules[0]
    scr.remove_rule(rule)
    assert scr.rules_table.rowCount() == n1 - 1
    assert scr.count_badge.text().startswith(str(n1 - 1))


def test_invalid_pattern_does_not_add_row(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    scr = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(scr)
    n0 = scr.rules_table.rowCount()
    scr.add_rule(mode="regex", pattern="[unclosed", action="mask", note="")
    assert scr.rules_table.rowCount() == n0
    assert "invalide" in scr.rule_error.text().lower()


def test_empty_pattern_does_not_add_row(qtbot, tmp_path):
    rules_path = tmp_path / "user_rules.json"
    UserRules([]).save(rules_path)
    scr = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(scr)
    n0 = scr.rules_table.rowCount()
    scr.add_rule(mode="simple", pattern="", action="keep", note="")
    assert scr.rules_table.rowCount() == n0
    assert "vide" in scr.rule_error.text().lower()


# --- revue « gestion des règles » du 2026-12-04 --------------------------
from anonymator.user_rules import Rule


def _screen(qtbot, rules_path):
    s = RulesScreen(rules_path=rules_path, on_apply=lambda: None, on_back=lambda: None)
    qtbot.addWidget(s)
    return s


def test_hand_edits_are_not_overwritten(qtbot, tmp_path):
    p = tmp_path / "user_rules.json"
    UserRules([]).save(p)
    s = _screen(qtbot, p)
    # le fichier est remplacé pendant que l'écran est ouvert
    UserRules([Rule("simple", "PRJ-####", "mask")]).save(p)
    s.add_rule(mode="simple", pattern="A#######", action="keep")
    assert [r.pattern for r in UserRules.load(p).rules] == ["PRJ-####", "A#######"]


def test_costly_pattern_refused(qtbot, tmp_path):
    p = tmp_path / "user_rules.json"
    UserRules([]).save(p)
    s = _screen(qtbot, p)
    s.add_rule(mode="regex", pattern="(a|aa)+$", action="mask")
    assert "coûteux" in s.rule_error.text()
    assert UserRules.load(p).rules == []


def test_broad_keep_needs_confirmation(qtbot, tmp_path, monkeypatch):
    p = tmp_path / "user_rules.json"
    UserRules([]).save(p)
    s = _screen(qtbot, p)
    s.add_rule(mode="simple", pattern="A*", action="keep")          # sans confirmation
    assert "données personnelles" in s.rule_error.text()
    assert UserRules.load(p).rules == []
    monkeypatch.setattr(s, "_confirm_broad_keep", lambda ex: True)
    s.add_rule(mode="simple", pattern="A*", action="keep", confirm=True)
    assert [r.pattern for r in UserRules.load(p).rules] == ["A*"]


def test_toggle_disables_without_deleting(qtbot, tmp_path):
    p = tmp_path / "user_rules.json"
    UserRules([Rule("simple", "PRJ-####", "mask")]).save(p)
    s = _screen(qtbot, p)
    s.set_enabled(s.user_rules.rules[0], False)
    reloaded = UserRules.load(p)
    assert len(reloaded.rules) == 1 and reloaded.rules[0].enabled is False
    assert reloaded.mask_rules() == []


def test_remove_asks_confirmation(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    p = tmp_path / "user_rules.json"
    UserRules([Rule("simple", "PRJ-####", "mask")]).save(p)
    s = _screen(qtbot, p)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    s.remove_rule(s.user_rules.rules[0], confirm=True)
    assert len(UserRules.load(p).rules) == 1


def test_invalid_rules_are_shown(qtbot, tmp_path):
    import json
    p = tmp_path / "user_rules.json"
    p.write_text(json.dumps({"rules": [
        {"pattern": "Durand", "action": "masquer"},
        {"pattern": "PRJ-####", "action": "mask"}]}), encoding="utf-8")
    s = _screen(qtbot, p)
    assert "1 sans effet" in s.count_badge.text()
    assert "action inconnue" in s.problems_label.text()
    assert s.rules_table.item(0, 1).text().startswith("⚠")
