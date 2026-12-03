"""Pseudonymes numérotés dans l'écran Texte, page « Réponse de l'IA » et cycle
de vie de la table (remise à zéro, nouveau document, fermeture)."""
from unittest.mock import patch

import pytest

from anonymator.model import Entity
from anonymator.ner import FakeNer
from anonymator.ui.main_window import MainWindow
from anonymator.ui.model_loader import ModelLoader

TEXTE = "Claire Martin voit Hugo Dupont. Claire rappelle Hugo Dupont."


def _ents(text):
    out = []
    for value in ("Claire Martin", "Hugo Dupont", "Claire", "Hugo Dupont"):
        start = text.index(value, out[-1].end if out else 0)
        out.append(Entity("PERSON", value, start, start + len(value), "ner", 1.0))
    return out


@pytest.fixture
def fenetre(qtbot, tmp_path):
    with patch("anonymator.ui.main_window.is_model_available", return_value=True):
        w = MainWindow(loader=ModelLoader(FakeNer({})), prefs_path=tmp_path / "p.json")
        qtbot.addWidget(w)
    # pytest-qt ferme la fenêtre au démontage : pas de boîte modale bloquante
    w._confirm_quit = lambda: True
    return w


def _analyser(w, text=TEXTE, ents=None):
    s = w.text_screen
    s.input.setPlainText(text)
    s._on_analyzed(text, ents if ents is not None else _ents(text))
    return s


def test_texte_ecrit_des_pseudonymes_numerotes(fenetre):
    s = _analyser(fenetre)
    s.apply()
    assert s.output.toPlainText() == ("[PERSONNE_1] voit [PERSONNE_2]. "
                                      "[PERSONNE_1] rappelle [PERSONNE_2].")
    assert fenetre.pseudonyms.source == "Texte"
    assert s.nav.reply_btn.isVisibleTo(s)
    assert "2 pseudonymes" in s.nav.table_label.text()
    assert s.stat_categories.label_widget.text() == "Pseudonymes"


def test_interrupteur_coupe_revient_a_l_etiquette_unique(fenetre):
    s = _analyser(fenetre)
    s.pseudo_toggle.setChecked(False)
    s.apply()
    assert s.output.toPlainText() == "[PERSONNE] voit [PERSONNE]. [PERSONNE] rappelle [PERSONNE]."
    assert fenetre.prefs.pseudonyms is False


def test_relancer_analyser_garde_les_numeros(fenetre):
    _analyser(fenetre)
    texte = "Zoé Petit rejoint Hugo Dupont."
    ents = [Entity("PERSON", "Zoé Petit", 0, 9, "ner"),
            Entity("PERSON", "Hugo Dupont", 18, 29, "ner")]
    s = _analyser(fenetre, texte, ents)
    s.apply()
    assert s.output.toPlainText() == "[PERSONNE_3] rejoint [PERSONNE_2]."


def test_texte_envoye_depuis_fichier_est_un_nouveau_document(fenetre):
    _analyser(fenetre)
    fenetre.pseudonyms.source = None       # ce que fait _review_text
    texte = "Hugo Dupont seul."
    s = _analyser(fenetre, texte, [Entity("PERSON", "Hugo Dupont", 0, 11, "ner")])
    s.apply()
    assert s.output.toPlainText() == "[PERSONNE_1] seul."


def test_entree_ambigue_et_fusion(fenetre):
    texte = "Claire Martin et Julie Martin. Mme Martin signe."
    ents = [Entity("PERSON", "Claire Martin", 0, 13, "ner"),
            Entity("PERSON", "Julie Martin", 17, 29, "ner"),
            Entity("PERSON", "Martin", 35, 41, "ner")]
    s = _analyser(fenetre, texte, ents)
    s.apply()
    assert s.output.toPlainText().endswith("Mme [PERSONNE_3] signe.")
    martin = fenetre.pseudonyms.entry_for(ents[2])
    claire = fenetre.pseudonyms.entry_for(ents[0])
    s._on_merge(martin, claire)
    assert s.output.toPlainText().endswith("Mme [PERSONNE_1] signe.")


def test_reponse_de_l_ia_remet_les_vrais_noms(fenetre):
    _analyser(fenetre)
    fenetre.show_reply()
    r = fenetre.reply_screen
    assert r.btn_restore.isEnabled()
    assert "Texte" in r.source_label.text()
    r.input.setPlainText("[PERSONNE_2] répond à [Personne_1]. Et [PERSONNE_7] ?")
    r.btn_restore.click()
    assert r.output.toPlainText() == "Hugo Dupont répond à Claire Martin. Et [PERSONNE_7] ?"
    assert "2 balises remplacées" in r.summary.text()
    assert "[Personne_1]" in r.summary.text() and "[PERSONNE_7]" in r.summary.text()
    r.btn_back.click()
    assert fenetre.stack.currentWidget() is fenetre.text_screen


def test_page_reponse_sans_table(fenetre):
    fenetre.show_reply()
    assert not fenetre.reply_screen.btn_restore.isEnabled()
    assert "Aucune table" in fenetre.reply_screen.source_label.text()


def test_remise_a_zero_efface_la_table_et_la_reponse(fenetre):
    _analyser(fenetre)
    fenetre.reply_screen.input.setPlainText("[PERSONNE_1]")
    fenetre.reply_screen.restore()
    with patch.object(fenetre, "_confirm_reset", return_value=True):
        assert fenetre.reset_screen("image_screen")      # quel que soit l'écran
    assert fenetre.pseudonyms.is_empty()
    assert fenetre.reply_screen.output.toPlainText() == ""
    assert not fenetre.text_screen.nav.reply_btn.isVisibleTo(fenetre.text_screen)


def test_fermeture_demande_confirmation_si_table(fenetre):
    from PySide6.QtGui import QCloseEvent
    _analyser(fenetre)
    ev = QCloseEvent()
    with patch.object(fenetre, "_confirm_quit", return_value=False) as ask:
        fenetre.closeEvent(ev)
    assert ask.called and not ev.isAccepted()
    assert not fenetre.pseudonyms.is_empty()
    ev = QCloseEvent()
    with patch.object(fenetre, "_confirm_quit", return_value=True):
        fenetre.closeEvent(ev)
    assert fenetre.pseudonyms.is_empty()


def test_fermeture_sans_table_ne_demande_rien(fenetre):
    from PySide6.QtGui import QCloseEvent
    with patch.object(fenetre, "_confirm_quit") as ask:
        fenetre.closeEvent(QCloseEvent())
    assert not ask.called
