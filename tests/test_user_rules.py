from anonymator.model import Entity
from anonymator.user_rules import (compile_pattern, Rule, UserRules,
                                   detect_forced, apply_allow)


def test_simple_hash_is_digit():
    pat = compile_pattern("simple", "A#######")
    assert pat.fullmatch("A0000015")
    assert not pat.fullmatch("A000001")     # 6 chiffres
    assert not pat.fullmatch("XA0000015")   # ancré (fullmatch)


def test_simple_star_is_anything():
    pat = compile_pattern("simple", "FACT.*")
    assert pat.fullmatch("FACT.01/01/2023")
    assert pat.fullmatch("FACT.")
    assert not pat.fullmatch("XFACT.2023")


def test_simple_question_is_one_char():
    pat = compile_pattern("simple", "REF-?")
    assert pat.fullmatch("REF-9")
    assert not pat.fullmatch("REF-99")


def test_simple_escapes_special_chars():
    # le '.' d'un motif simple est littéral, pas un joker regex
    pat = compile_pattern("simple", "A.N. au")
    assert pat.fullmatch("A.N. au")
    assert not pat.fullmatch("AXNX au")


def test_simple_is_case_insensitive():
    pat = compile_pattern("simple", "fact.*")
    assert pat.fullmatch("FACT.2023")


def test_regex_mode_passthrough():
    pat = compile_pattern("regex", r"A\d{7}")
    assert pat.fullmatch("A0000015")
    assert not pat.fullmatch("A00000")


def test_invalid_regex_returns_none():
    assert compile_pattern("regex", "A(\\d{7}") is None


def test_keep_matches_uses_enabled_rules():
    rules = UserRules([Rule("simple", "A#######", "keep", True, "codes internes")])
    assert rules.keep_matches("A0000015")
    assert not rules.keep_matches("bonjour")


def test_disabled_rule_is_inert():
    rules = UserRules([Rule("simple", "A#######", "keep", False, "")])
    assert not rules.keep_matches("A0000015")


def test_mask_rules_exposes_enabled_mask_only():
    rules = UserRules([
        Rule("simple", "PRJ-*", "mask", True, "projets"),
        Rule("simple", "A#######", "keep", True, ""),
        Rule("simple", "OLD-*", "mask", False, ""),
    ])
    got = [r.pattern for r, _ in rules.mask_rules()]
    assert got == ["PRJ-*"]


def test_invalid_regex_rule_is_collected_not_crashing():
    rules = UserRules([Rule("regex", "A(\\d{7}", "keep", True, "")])
    assert rules.keep_matches("A0000015") is False
    assert len(rules.invalid) == 1


def test_load_absent_file_migrates_fallback_terms(tmp_path):
    path = tmp_path / "user_rules.json"
    rules = UserRules.load(path, fallback_terms=["service client", "banque"])
    assert path.exists()                       # migration écrite
    assert rules.keep_matches("service client")
    assert rules.keep_matches("banque")
    assert all(r.action == "keep" and r.mode == "simple" for r in rules.rules)


def test_load_existing_file_ignores_fallback(tmp_path):
    path = tmp_path / "user_rules.json"
    UserRules([Rule("simple", "PRJ-*", "mask", True, "")]).save(path)
    rules = UserRules.load(path, fallback_terms=["service client"])
    assert not rules.keep_matches("service client")
    assert [r.pattern for r, _ in rules.mask_rules()] == ["PRJ-*"]


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "user_rules.json"
    original = UserRules([Rule("regex", r"A\d{7}", "keep", True, "note")])
    original.save(path)
    reloaded = UserRules.load(path)
    assert reloaded.keep_matches("A0000015")


def test_detect_forced_emits_regle_interne_with_offsets():
    rules = UserRules([Rule("simple", "PRJ-####", "mask", True, "projet")])
    text = "dossier PRJ-2024 clos"
    ents = detect_forced(text, rules)
    assert len(ents) == 1
    e = ents[0]
    assert e.type == "REGLE_INTERNE"
    assert e.source == "rule"
    assert text[e.start:e.end] == "PRJ-2024"


def test_detect_forced_multiple_occurrences():
    rules = UserRules([Rule("simple", "PRJ-####", "mask", True, "")])
    ents = detect_forced("PRJ-2024 et PRJ-2025", rules)
    assert [e.value for e in ents] == ["PRJ-2024", "PRJ-2025"]


def test_detect_forced_ignores_keep_rules():
    rules = UserRules([Rule("simple", "A#######", "keep", True, "")])
    assert detect_forced("A0000015", rules) == []


def test_apply_allow_drops_matching_entities():
    rules = UserRules([Rule("simple", "A#######", "keep", True, "")])
    ents = [Entity("ADDRESS", "A0000015", 0, 8, "ner", 0.9),
            Entity("PERSON", "Claire Martin", 20, 33, "ner", 0.9)]
    kept = apply_allow(ents, rules)
    assert [e.type for e in kept] == ["PERSON"]


def test_keep_wins_over_mask_precedence():
    # une valeur qui matche à la fois mask et keep est conservée en clair
    rules = UserRules([
        Rule("simple", "PRJ-*", "mask", True, ""),
        Rule("simple", "PRJ-2024", "keep", True, ""),
    ])
    forced = detect_forced("PRJ-2024", rules)
    assert len(forced) == 1                       # le forçage a bien matché
    kept = apply_allow(forced, rules)
    assert kept == []                             # mais keep a le dernier mot


# --- revue « gestion des règles » du 2026-12-04 --------------------------
import pytest
from anonymator.user_rules import (RuleTimeout, broad_keep_examples, fold,
                                   is_too_costly, keep_term_rule)


def _masked(text, rules):
    return [text[e.start:e.end] for e in detect_forced(text, rules)]


@pytest.mark.parametrize("text, expected", [
    ("Contact : Helene Martin.", "Helene Martin"),            # sans accents
    ("Contact : HÉLÈNE MARTIN.", "HÉLÈNE MARTIN"),
    ("Contact : Hélène Martin.", "Hélène Martin"),  # insécable
    ("Contact : Hélène  Martin.", "Hélène  Martin"),          # deux espaces
    ("Contact : Hélène\nMartin.", "Hélène\nMartin"),          # retour à la ligne
])
def test_mask_rule_survives_accents_and_spaces(text, expected):
    rules = UserRules([Rule("simple", "Hélène Martin", "mask")])
    assert _masked(text, rules) == [expected]


def test_mask_rule_with_digits_and_narrow_nbsp():
    rules = UserRules([Rule("simple", "DOS-#### ####", "mask")])
    assert _masked("Dossier DOS-2024 0012 ouvert", rules) == ["DOS-2024 0012"]
    # trait d'union insécable de Word
    assert _masked("Dossier DOS‑2024 0012", rules) == ["DOS‑2024 0012"]


def test_mask_rule_extends_to_whole_word():
    rules = UserRules([Rule("simple", "A#######", "mask")])
    assert _masked("Adhérent A12345678 inscrit", rules) == ["A12345678"]
    assert _masked("réf XA1234567", rules) == ["XA1234567"]


def test_star_stops_at_spaces():
    rules = UserRules([Rule("simple", "FACT.*", "mask")])
    assert _masked("Pièce FACT.01/01/2023 réglée par Jean Dupont", rules) == ["FACT.01/01/2023"]
    assert not UserRules([Rule("simple", "CUMA*", "keep")]).keep_matches(
        "CUMA de la Vallée chez Jean Dupont")


def test_keep_rule_ignores_accents_and_nbsp():
    rules = UserRules([Rule("simple", "Société Générale", "keep")])
    assert rules.keep_matches("SOCIETE GENERALE")


def test_fold_maps_back_to_original_offsets():
    folded, idx = fold("é  x")
    assert folded == "e x"
    assert idx == [0, 1, 3]


def test_catastrophic_regex_raises_instead_of_freezing():
    import anonymator.user_rules as ur
    rules = UserRules([Rule("regex", "(a|aa)+$", "mask")])
    old = ur.DETECT_TIMEOUT
    ur.DETECT_TIMEOUT = 0.2
    try:
        with pytest.raises(RuleTimeout, match="trop de temps"):
            detect_forced("a" * 60 + "!", rules)
    finally:
        ur.DETECT_TIMEOUT = old


def test_cost_probe():
    assert is_too_costly(compile_pattern("regex", "(a|aa)+$"))
    assert is_too_costly(compile_pattern("simple", "*a*a*a*a*b"))
    assert not is_too_costly(compile_pattern("simple", "A#######"))
    assert not is_too_costly(compile_pattern("regex", r"PRJ-\d{4}"))


def test_broad_keep_examples():
    assert "jean.dupont@exemple.fr" in broad_keep_examples("simple", "*")
    assert "Alain" in broad_keep_examples("simple", "A*")
    assert broad_keep_examples("simple", "A#######") == []
    assert broad_keep_examples("simple", "Dupont") == []    # valeur exacte voulue


@pytest.mark.parametrize("d, problem", [
    ({"pattern": None}, "motif"),
    ({"pattern": ""}, "motif"),
    ({"pattern": "Durand", "action": "masquer"}, "action"),
    ({"pattern": "Durand", "mode": "joker"}, "mode"),
    ({"pattern": "A(", "mode": "regex"}, "invalide"),
])
def test_bad_rules_are_flagged_not_crashing(d, problem):
    rules = UserRules.from_dicts([d])
    assert len(rules.invalid) == 1
    assert problem in rules.problem(rules.rules[0])
    assert detect_forced("Durand A(", rules) == []
    assert rules.to_dicts()[0]["pattern"] == d["pattern"]    # gardée telle quelle


def test_lenient_fields():
    rules = UserRules.from_dicts([
        {"pattern": "Martin", "action": "mask", "enabled": "false"},
        {"pattern": r"P\d+", "action": "mask", "mode": "expert"},
    ])
    assert rules.rules[0].enabled is False
    assert rules.rules[1].mode == "regex"
    assert _masked("Martin P12", rules) == ["P12"]


def test_stoplist_term_with_wildcard_chars_stays_literal():
    r = keep_term_rule("Lot #3")
    rules = UserRules([r])
    assert rules.keep_matches("Lot #3")
    assert not rules.keep_matches("Lot 53")
