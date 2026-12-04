"""Écran Texte et page Réponse : correctifs de la revue du 2026-12-04
(résultat périmé, avertissement « clé fausse », table d'un autre document,
emojis)."""
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QLabel

from anonymator.model import Entity
from anonymator.ner import FakeNer
from anonymator.ui.main_window import MainWindow
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.qt_text import qt_positions

TEXTE = "Claire Martin voit Hugo Dupont."
ENTS = [Entity("PERSON", "Claire Martin", 0, 13, "ner"),
        Entity("PERSON", "Hugo Dupont", 19, 30, "ner")]


@pytest.fixture
def fenetre(qtbot, tmp_path):
    with patch("anonymator.ui.main_window.is_model_available", return_value=True):
        w = MainWindow(loader=ModelLoader(FakeNer({})), prefs_path=tmp_path / "p.json")
        qtbot.addWidget(w)
    w._confirm_quit = lambda: True
    return w


def _analyser(w, text=TEXTE, ents=ENTS):
    s = w.text_screen
    s.input.setPlainText(text)
    s._on_analyzed(text, list(ents))
    return s


# --- 1. le résultat suit les cases cochées --------------------------------------

@pytest.mark.parametrize("pseudo", [True, False])
def test_cocher_une_entite_met_le_resultat_a_jour(fenetre, pseudo):
    texte = "IBAN FR7630006000011234567890188 de Claire Martin."
    iban = Entity("IBAN", "FR7630006000011234567890188", 5, 32,
                  "deterministic", 1.0, False)          # clé fausse : décochée
    nom = Entity("PERSON", "Claire Martin", 36, 49, "ner")
    s = _analyser(fenetre, texte, [iban, nom])
    s.pseudo_toggle.setChecked(pseudo)
    s.apply()
    assert "FR7630006000011234567890188" in s.output.toPlainText()
    i = [e.type for e in s.session.entities()].index("IBAN")
    if pseudo:
        s._on_entry_toggle((i,), True)
    else:
        s._on_toggle(i, True)
    assert "FR7630006000011234567890188" not in s.output.toPlainText()


def test_nouvelle_analyse_vide_l_ancien_resultat(fenetre):
    s = _analyser(fenetre)
    s.apply()
    _analyser(fenetre, "Autre texte, Zoé Petit.",
              [Entity("PERSON", "Zoé Petit", 13, 22, "ner")])
    assert s.output.toPlainText() == ""


# --- 3. avertissement « clé fausse » avec les pseudonymes -----------------------

def test_cle_fausse_signalee_dans_la_table_des_pseudonymes(fenetre):
    iban = Entity("IBAN", "FR7630006000011234567890188", 0, 27,
                  "deterministic", 1.0, False)
    s = _analyser(fenetre, "FR7630006000011234567890188", [iban])
    assert s.pseudonyms_on()
    textes = [l.text() for l in s._entity_host.findChildren(QLabel)]
    assert any("clé mathématiquement fausse" in t for t in textes)


# --- 6. la table d'un autre document n'est pas écrasée sans accord --------------

def _table_d_un_fichier(w):
    w.clear_pseudonyms()
    w.pseudonyms.bind([Entity("PERSON", "Paul Durand", 0, 11, "ner")])
    w.pseudonyms.source = "note.pdf"
    w.table_changed("pdf_screen")


def test_interrupteur_ne_vide_pas_la_table_d_un_autre_document(fenetre):
    s = _analyser(fenetre)
    s.pseudo_toggle.setChecked(False)
    _table_d_un_fichier(fenetre)
    with patch.object(s, "_confirm_take_table", return_value=False) as ask:
        s.pseudo_toggle.setChecked(True)
    assert ask.called
    assert fenetre.pseudonyms.source == "note.pdf"
    assert fenetre.pseudonyms.restore("[PERSONNE_1]").text == "Paul Durand"


def test_appliquer_ne_mele_pas_le_texte_a_la_table_d_un_fichier(fenetre):
    s = _analyser(fenetre)
    s.apply()
    _table_d_un_fichier(fenetre)
    with patch.object(s, "_confirm_take_table", return_value=False):
        s.apply()
    assert [e.canonical for e in fenetre.pseudonyms.entries()] == ["Paul Durand"]
    with patch.object(s, "_confirm_take_table", return_value=True):
        s.apply()
    assert fenetre.pseudonyms.source == "Texte"
    assert s.output.toPlainText() == "[PERSONNE_1] voit [PERSONNE_2]."
    assert fenetre.pseudonyms.restore("[PERSONNE_1]").text == "Claire Martin"


def test_reprendre_la_table_vide_la_page_reponse(fenetre):
    _table_d_un_fichier(fenetre)
    r = fenetre.reply_screen
    r.input.setPlainText("[PERSONNE_1]"); r.restore()
    assert r.output.toPlainText() == "Paul Durand"
    _analyser(fenetre)                      # « Analyser » : nouveau document
    assert r.output.toPlainText() == ""
    assert fenetre.pseudonyms.source == "Texte"


def test_table_reprise_ailleurs_retire_la_liste_des_pseudonymes(fenetre):
    s = _analyser(fenetre)
    assert s.ent_card.title_label.text() == "Table des pseudonymes"
    _table_d_un_fichier(fenetre)
    assert s.ent_card.title_label.text() == "Entités détectées"


# --- 7. emojis --------------------------------------------------------------------

def test_positions_qt_comptent_les_emojis_double():
    pos = qt_positions("a🙂b")
    assert [pos(i) for i in range(4)] == [0, 1, 3, 4]
    assert qt_positions("abc")(2) == 2


def test_surlignage_de_la_reponse_avec_emojis(fenetre):
    _analyser(fenetre)
    r = fenetre.reply_screen
    r.input.setPlainText("✅ 🙂 [PERSONNE_1] a validé")
    r.restore()
    sels = r.output.extraSelections()
    assert sels[0].cursor.selectedText() == "Claire Martin"


def test_surlignage_de_l_entree_avec_emojis(fenetre):
    texte = "🙂🙂 Claire Martin"
    s = _analyser(fenetre, texte, [Entity("PERSON", "Claire Martin", 3, 16, "ner")])
    sels = s.input.extraSelections()
    assert sels[0].cursor.selectedText() == "Claire Martin"
    s.apply()
    sels = s.output.extraSelections()
    assert sels[0].cursor.selectedText() == "[PERSONNE_1]"


def test_forme_courte_signalee_dans_le_resume(fenetre):
    _analyser(fenetre)
    fenetre.pseudonyms.short_tag(ENTS[0])
    r = fenetre.reply_screen
    r.input.setPlainText("P1 a appelé.")
    r.restore()
    assert r.output.toPlainText() == "Claire Martin a appelé."
    assert "à vérifier : P1" in r.summary.text()
