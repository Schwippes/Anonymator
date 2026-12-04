# -*- coding: utf-8 -*-
"""Table des pseudonymes : numérotation, variantes, remise des vrais noms."""
from anonymator.model import Entity
from anonymator.referential import Referential
from anonymator.anonymize import apply_masking, TypeTagger
from anonymator.pseudonyms import PseudonymTable, PseudonymTagger


def _ents(text, spans):
    """spans : [(type, valeur)] dans l'ordre ; offsets calculés sur `text`."""
    out, pos = [], 0
    for etype, value in spans:
        start = text.index(value, pos)
        out.append(Entity(etype, value, start, start + len(value), "ner", 1.0))
        pos = start + len(value)
    return out


DEMO = ("Claire Martin (CAP Consulting) a rencontré M. Dupont, gérant de "
        "Agri Services Sud. Mme Martin a rappelé le contrat avec Agri Services Sud. "
        "Hugo Dupont associe Julie Martin, joignable au 06 12 34 56 78. "
        "Claire voit Agri Services en janvier.")
DEMO_SPANS = [("PERSON", "Claire Martin"), ("ORG", "CAP Consulting"),
              ("PERSON", "Dupont"), ("ORG", "Agri Services Sud"),
              ("PERSON", "Martin"), ("ORG", "Agri Services Sud"),
              ("PERSON", "Hugo Dupont"), ("PERSON", "Julie Martin"),
              ("PHONE", "06 12 34 56 78"), ("PERSON", "Claire"),
              ("ORG", "Agri Services")]


def _table(text=DEMO, spans=DEMO_SPANS):
    t = PseudonymTable(Referential.load_default())
    ents = _ents(text, spans)
    t.bind(ents)
    return t, ents


def _tags(t, ents):
    return [t.tag(e) for e in ents]


# --- numérotation et variantes ------------------------------------------------

def test_numbers_follow_first_appearance_and_variants_share_a_number():
    t, ents = _table()
    assert _tags(t, ents) == [
        "[PERSONNE_1]", "[ORG_1]", "[PERSONNE_2]", "[ORG_2]",
        "[PERSONNE_3]", "[ORG_2]", "[PERSONNE_2]", "[PERSONNE_4]",
        "[TEL_1]", "[PERSONNE_1]", "[ORG_2]"]


def test_canonical_form_is_the_longest_variant():
    t, ents = _table()
    by_tag = {t.tag(e): t.entry_for(e) for e in ents}
    assert by_tag["[PERSONNE_2]"].canonical == "Hugo Dupont"
    assert by_tag["[PERSONNE_2]"].variants == {"Dupont", "Hugo Dupont"}
    assert by_tag["[ORG_2]"].canonical == "Agri Services Sud"


def test_homonym_surname_is_ambiguous_with_candidates():
    t, ents = _table()
    martin = t.entry_for(ents[4])
    assert martin.ambiguous
    assert {c.canonical for c in martin.candidates} == {"Claire Martin", "Julie Martin"}
    assert not t.entry_for(ents[0]).ambiguous


def test_case_accents_and_spaces_are_ignored():
    text = "Hélène Durand puis HELENE  DURAND puis hélène durand."
    t, ents = _table(text, [("PERSON", "Hélène Durand"), ("PERSON", "HELENE  DURAND"),
                            ("PERSON", "hélène durand")])
    assert set(_tags(t, ents)) == {"[PERSONNE_1]"}


def test_initial_and_surname_attach_to_the_single_match():
    text = "Claire Martin, puis C. Martin."
    t, ents = _table(text, [("PERSON", "Claire Martin"), ("PERSON", "C. Martin")])
    assert _tags(t, ents) == ["[PERSONNE_1]", "[PERSONNE_1]"]


def test_org_legal_form_is_ignored():
    text = "Agri Services SAS et Agri Services."
    t, ents = _table(text, [("ORG", "Agri Services SAS"), ("ORG", "Agri Services")])
    assert _tags(t, ents) == ["[ORG_1]", "[ORG_1]"]


def test_phone_compares_digits_only():
    text = "06 12 34 56 78 ou 06.12.34.56.78"
    t, ents = _table(text, [("PHONE", "06 12 34 56 78"), ("PHONE", "06.12.34.56.78")])
    assert _tags(t, ents) == ["[TEL_1]", "[TEL_1]"]


def test_second_bind_keeps_existing_numbers_and_appends():
    t, _ = _table()
    text = "Zoé Petit rejoint Hugo Dupont."
    ents = _ents(text, [("PERSON", "Zoé Petit"), ("PERSON", "Hugo Dupont")])
    t.bind(ents)
    assert _tags(t, ents) == ["[PERSONNE_5]", "[PERSONNE_2]"]


def test_merge_and_keep_apart():
    t, ents = _table()
    martin, claire = t.entry_for(ents[4]), t.entry_for(ents[0])
    t.merge(martin, claire)
    assert t.tag(ents[4]) == "[PERSONNE_1]"
    assert martin not in t.entries()
    # les autres numéros ne bougent pas (trou accepté)
    assert t.tag(ents[7]) == "[PERSONNE_4]"

    t2, ents2 = _table()
    m2 = t2.entry_for(ents2[4])
    t2.keep_apart(m2)
    assert not m2.ambiguous and m2.candidates == []


def test_tag_of_unbound_entity_binds_it():
    t = PseudonymTable(Referential.load_default())
    e = Entity("EMAIL", "a@b.fr", 0, 6, "deterministic")
    assert t.tag(e) == "[EMAIL_1]"
    assert not t.is_empty()


def test_clear_empties_everything():
    t, _ = _table()
    t.source = "Texte"
    t.clear()
    assert t.is_empty() and t.entries() == [] and t.source is None


# --- masquage -----------------------------------------------------------------

def test_apply_masking_without_tagger_is_unchanged():
    ref = Referential.load_default()
    ents = _ents("Claire Martin et Hugo Dupont", [("PERSON", "Claire Martin"),
                                                 ("PERSON", "Hugo Dupont")])
    text = "Claire Martin et Hugo Dupont"
    assert apply_masking(text, ents, ref) == "[PERSONNE] et [PERSONNE]"
    assert apply_masking(text, ents, ref, TypeTagger(ref)) == "[PERSONNE] et [PERSONNE]"


def test_apply_masking_with_pseudonym_tagger():
    t, ents = _table()
    out = apply_masking(DEMO, ents, t.ref, PseudonymTagger(t))
    assert out.startswith("[PERSONNE_1] ([ORG_1]) a rencontré M. [PERSONNE_2], gérant de [ORG_2].")
    assert "Claire" not in out and "Dupont" not in out and "06 12" not in out


# --- remise des vrais noms ----------------------------------------------------

def test_restore_exact_tolerated_and_unknown():
    t, _ = _table()
    reply = ("[PERSONNE_1] et [Personne_2] voient [ORG_2] ; appeler [PERSONNE_4] "
             "au [TEL_1]. [PERSONNE 1] confirme. Rôle de [PERSONNE_9] ? Et [PERSONNE] ?")
    r = t.restore(reply)
    assert r.text == ("Claire Martin et Hugo Dupont voient Agri Services Sud ; appeler "
                      "Julie Martin au 06 12 34 56 78. Claire Martin confirme. "
                      "Rôle de [PERSONNE_9] ? Et [PERSONNE] ?")
    assert r.replaced == 6
    assert r.tolerated == ["[Personne_2]", "[PERSONNE 1]"]
    # « [PERSONNE] » sans numéro est une étiquette générique, pas un
    # pseudonyme perdu : ni remplacée, ni signalée comme inconnue
    assert r.unknown == ["[PERSONNE_9]"]


def test_restore_accepts_unbracketed_form():
    t, _ = _table()
    r = t.restore("Voir PERSONNE_2 et ORG_1.")
    assert r.text == "Voir Hugo Dupont et CAP Consulting."
    assert r.tolerated == ["PERSONNE_2", "ORG_1"]


def test_restore_leaves_plain_words_alone():
    t, _ = _table()
    r = t.restore("Une personne de l'organisation P1.")
    assert r.text == "Une personne de l'organisation P1."
    assert r.replaced == 0 and r.unknown == []


def test_short_forms_restored_only_once_emitted():
    t, ents = _table()
    assert t.short_tag(ents[0]) == "P1"
    assert t.short_tag(ents[1]) == "O1"
    r = t.restore("P1 rencontre O1, réf. P2.")
    # P2 n'a jamais été émise en forme courte : intacte
    assert r.text == "Claire Martin rencontre CAP Consulting, réf. P2."


def test_short_prefixes_are_unique_per_type():
    t = PseudonymTable(Referential.load_default())
    prefixes = t.short_prefixes()
    assert len(set(prefixes.values())) == len(prefixes)
    assert prefixes["PERSON"] == "P" and prefixes["ORG"] == "O"


def test_restore_uses_merged_entry():
    t, ents = _table()
    t.merge(t.entry_for(ents[4]), t.entry_for(ents[0]))
    r = t.restore("[PERSONNE_3] et [PERSONNE_1]")
    # l'ancien numéro reste traduisible : la réponse a pu être écrite avant
    # la fusion
    assert r.text == "Claire Martin et Claire Martin"
    assert r.unknown == []


def test_restore_alias_follows_successive_merges():
    t, ents = _table()
    martin = t.entry_for(ents[4])           # [PERSONNE_3]
    julie = t.entry_for(ents[7])            # [PERSONNE_4]
    t.merge(martin, julie)
    t.merge(julie, t.entry_for(ents[0]))    # puis tout dans Claire Martin
    r = t.restore("[PERSONNE_3] / [PERSONNE_4]")
    assert r.text == "Claire Martin / Claire Martin"


def test_restore_ignores_ordinary_words_and_urls():
    t, _ = _table()
    for reply in ("la personne 1 sur 3", "Personne_1 a écrit", "voir www.org2.fr",
                  "voir www.PERSONNE_2.fr", "mail personne_1@x.fr", "réf ORG-1"):
        r = t.restore(reply)
        assert r.text == reply, reply
        assert r.replaced == 0


def test_short_form_is_case_sensitive_and_flagged():
    t, ents = _table()
    phone = ents[8]
    assert t.short_tag(phone) == "T1"
    r = t.restore("Un appartement t1, rappeler T1.")
    assert r.text == "Un appartement t1, rappeler 06 12 34 56 78."
    assert r.short == ["T1"] and r.unknown == []


def test_find_existing_tags_in_source_text():
    t = PseudonymTable(Referential.load_default())
    assert t.find_tags("Déjà [PERSONNE_1] et ORG_2 ici") == ["[PERSONNE_1]", "ORG_2"]
    assert t.find_tags("Aucune balise") == []


def test_review_session_masks_and_reports_with_tagger():
    from anonymator.core.review_session import ReviewSession
    t, ents = _table()
    s = ReviewSession(DEMO, ents)
    tagger = PseudonymTagger(t)
    assert s.masked_text(t.ref, tagger).startswith("[PERSONNE_1] ([ORG_1])")
    assert s.masked_text(t.ref).startswith("[PERSONNE] ([ORG])")
    rep = s.report(t.ref, tagger)
    assert rep._entries[("PERSON", "Claire Martin")]["tag"] == "[PERSONNE_1]"


def test_restore_reports_spans_of_real_names():
    t, _ = _table()
    r = t.restore("Voir [PERSONNE_3] puis [PERSONNE_1].")
    assert [r.text[a:b] for a, b, _ in r.spans] == ["Martin", "Claire Martin"]
    assert [k for _, _, k in r.spans] == ["PERSON", "PERSON"]


def test_entries_follow_referential_order():
    t, _ = _table()
    assert [e.type for e in t.entries()][:4] == ["PERSON"] * 4
