from anonymator.model import Entity
from anonymator.merge import merge_entities

def test_no_overlap_keeps_all():
    a = Entity("EMAIL", "a@b.fr", 0, 6, "deterministic", 1.0)
    b = Entity("PERSON", "Zoé", 10, 13, "ner", 0.9)
    assert sorted(merge_entities([a, b])) == sorted([a, b])

def test_deterministic_wins_over_ner_on_overlap():
    det = Entity("IBAN", "FR76...", 5, 30, "deterministic", 1.0)
    ner = Entity("ORG", "FR76 3000", 5, 14, "ner", 0.95)
    assert merge_entities([ner, det]) == [det]

def test_longer_ner_span_wins_over_shorter_when_same_source():
    short = Entity("PERSON", "Martin", 0, 6, "ner", 0.8)
    long = Entity("PERSON", "Martin Dupont", 0, 13, "ner", 0.8)
    assert merge_entities([short, long]) == [long]

def test_longer_deterministic_iban_beats_contained_phone():
    # cas réel : la regex téléphone matche un sous-bloc à l'intérieur d'un IBAN avec espaces.
    # Les deux sont déterministes ; l'IBAN (plus long) doit gagner, le téléphone contenu disparaît.
    iban = Entity("IBAN", "FR76 3000 6000 0112 3456 7890 189", 5, 38, "deterministic", 1.0)
    phone = Entity("PHONE", "0112 3456 78", 20, 32, "deterministic", 1.0)
    assert merge_entities([phone, iban]) == [iban]

def test_forced_rule_wins_over_ner_overlap():
    # une entité forcée (source="rule") doit survivre face à un NER chevauchant
    forced = Entity("REGLE_INTERNE", "PRJ-2024", 0, 8, "rule", 1.0)
    ner = Entity("ORG", "PRJ-2024", 0, 8, "ner", 0.95)
    kept = merge_entities([ner, forced])
    assert len(kept) == 1
    assert kept[0].source == "rule"

def test_confirmed_beats_unconfirmed_on_same_span():
    # « FR47404833048 » : la regex IBAN le lit comme un IBAN invalide (non
    # confirmé), la regex TVA comme une TVA validée. La validée doit gagner.
    iban = Entity("IBAN", "FR47404833048", 0, 13, "deterministic", 1.0, False)
    vat = Entity("VAT", "FR47404833048", 0, 13, "deterministic", 1.0, True)
    assert merge_entities([iban, vat]) == [vat]

def test_partial_overlap_keeps_the_uncovered_part_masked():
    # « Jean Dupont-Durand » (NER) contre une règle sur « Dupont-Durand 06 » :
    # la règle gagne, mais « Jean » ne doit pas rester en clair.
    text = "Contact : Jean Dupont-Durand 0612345678"
    ner = Entity("PERSON", "Jean Dupont-Durand", 10, 28, "ner", 0.9)
    rule = Entity("REGLE_INTERNE", "Dupont-Durand 06", 15, 31, "rule", 1.0)
    kept = merge_entities([ner, rule])
    assert rule in kept
    assert Entity("PERSON", "Jean", 10, 14, "ner", 0.9) in kept
    assert text[10:14] == "Jean"
    assert len(kept) == 2


def test_partial_overlap_on_both_sides_keeps_two_pieces():
    ner = Entity("ORG", "Banque X FR76 Y Sud", 0, 19, "ner", 0.9)
    det = Entity("IBAN", "FR76", 9, 13, "deterministic", 1.0)
    kept = merge_entities([ner, det])
    assert [(e.value, e.start, e.end) for e in kept] == [
        ("Banque X", 0, 8), ("FR76", 9, 13), ("Y Sud", 14, 19)]


def test_partial_overlap_drops_punctuation_only_remainder():
    a = Entity("EMAIL", "a@b.fr", 0, 6, "deterministic", 1.0)
    b = Entity("PERSON", "a@b.fr,", 0, 7, "ner", 0.5)
    assert merge_entities([a, b]) == [a]


def test_merge_is_idempotent_with_pieces():
    ner = Entity("PERSON", "Jean Dupont-Durand", 10, 28, "ner", 0.9)
    rule = Entity("REGLE_INTERNE", "Dupont-Durand 06", 15, 31, "rule", 1.0)
    once = merge_entities([ner, rule])
    assert merge_entities(once) == once
