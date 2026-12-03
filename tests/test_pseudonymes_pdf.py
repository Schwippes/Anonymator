"""PDF caviardé avec pseudonymes : la balise est écrite dans la zone, le texte
d'origine est toujours détruit."""
import fitz

from anonymator.files.pdf import redact


def _page_with(tmp_path, text="Claire Martin rencontre Hugo Dupont.", size=11):
    doc = fitz.open()
    page = doc.new_page(width=400, height=200)
    page.insert_text((40, 60), text, fontsize=size, fontname="helv")
    return doc, page


def _rect(page, word):
    r = page.search_for(word)[0]
    return (r.x0, r.y0, r.x1, r.y1)


def test_balise_ecrite_dans_la_zone(tmp_path):
    doc, page = _page_with(tmp_path)
    rects = [_rect(page, "Claire Martin"), _rect(page, "Hugo Dupont")]
    redact.redact_page(page, rects, labels=[("[PERSONNE_1]", lambda: "P1"),
                                            ("[PERSONNE_2]", lambda: "P2")])
    text = page.get_text()
    assert "Claire" not in text and "Dupont" not in text
    assert "[PERSONNE_1]" in text and "[PERSONNE_2]" in text


def test_zone_etroite_police_reduite_puis_forme_courte(tmp_path):
    doc, page = _page_with(tmp_path, "Léa et Bob.")
    rects = [_rect(page, "Léa")]
    shorts = []
    redact.redact_page(page, rects, labels=[("[PERSONNE_12]",
                                             lambda: shorts.append(1) or "P12")])
    text = page.get_text()
    assert "Léa" not in text
    assert "P12" in text and shorts == [1]


def test_zone_minuscule_sans_texte(tmp_path):
    doc, page = _page_with(tmp_path, "A", size=4)
    rects = [_rect(page, "A")]
    dropped = redact.redact_page(page, rects, labels=[("[PERSONNE_1]", lambda: "P1")])
    assert dropped == 1
    assert page.get_text().strip() == ""


def test_sans_libelle_zone_noire_comme_avant(tmp_path):
    doc, page = _page_with(tmp_path)
    redact.redact_page(page, [_rect(page, "Claire Martin")])
    assert "Claire" not in page.get_text()
    assert "[PERSONNE" not in page.get_text()


def test_libelle_none_pour_une_zone(tmp_path):
    doc, page = _page_with(tmp_path)
    rects = [_rect(page, "Claire Martin"), _rect(page, "Hugo Dupont")]
    redact.redact_page(page, rects, labels=[("[PERSONNE_1]", lambda: "P1"), None])
    text = page.get_text()
    assert "[PERSONNE_1]" in text and "Hugo" not in text and "[PERSONNE_2]" not in text


# --- écran PDF -------------------------------------------------------------------
from datetime import datetime
from unittest.mock import patch

from anonymator.ner import FakeNer
from anonymator.ui.main_window import MainWindow
from anonymator.ui.model_loader import ModelLoader
from tests.pdf_fixtures import make_native_pdf

NOMS = {"Claire Martin": "PERSON", "Hugo Dupont": "PERSON"}
WHEN = datetime(2026, 12, 3, 22, 0, 0)


def _fenetre(qtbot, tmp_path):
    with patch("anonymator.ui.main_window.is_model_available", return_value=True):
        w = MainWindow(loader=ModelLoader(FakeNer(NOMS)), prefs_path=tmp_path / "p.json")
        qtbot.addWidget(w)
    w._confirm_quit = lambda: True
    w.prefs.output_dir = str(tmp_path)
    return w


def _analyser_pdf(qtbot, w, tmp_path):
    src = make_native_pdf(tmp_path / "cr.pdf",
                          "Claire Martin voit Hugo Dupont puis Claire Martin")
    ps = w.pdf_screen
    ps.load_path(str(src)); ps.analyze()
    qtbot.waitUntil(lambda: ps.session is not None, timeout=5000)
    return ps, src


def test_ecran_pdf_caviarde_avec_pseudonymes(qtbot, tmp_path):
    w = _fenetre(qtbot, tmp_path)
    ps, src = _analyser_pdf(qtbot, w, tmp_path)
    res = ps.run_redact(when=WHEN)
    doc = fitz.open(str(res.output_path))
    text = doc[0].get_text()
    doc.close()
    assert "Claire" not in text and "Dupont" not in text
    assert text.count("[PERSONNE_1]") == 2 and "[PERSONNE_2]" in text
    assert w.pseudonyms.source == "cr.pdf"
    assert ps.nav.reply_btn.isVisibleTo(ps)
    assert res.report._entries[("PERSON", "Hugo Dupont")]["tag"] == "[PERSONNE_2]"
    assert ps.session.ref.tagger is None
    raw = res.output_path.read_bytes()
    assert b"Claire" not in raw and b"Dupont" not in raw


def test_ecran_pdf_extraction_texte_avec_pseudonymes(qtbot, tmp_path):
    w = _fenetre(qtbot, tmp_path)
    ps, _ = _analyser_pdf(qtbot, w, tmp_path)
    res = ps.run_text(when=WHEN)
    assert "[PERSONNE_1] voit [PERSONNE_2] puis [PERSONNE_1]" in \
        res.output_path.read_text(encoding="utf-8")


def test_ecran_pdf_interrupteur_coupe_zones_noires(qtbot, tmp_path):
    w = _fenetre(qtbot, tmp_path)
    ps, _ = _analyser_pdf(qtbot, w, tmp_path)
    ps.pseudo_switch.toggle.setChecked(False)
    res = ps.run_redact(when=WHEN)
    doc = fitz.open(str(res.output_path))
    assert "[PERSONNE" not in doc[0].get_text()
    doc.close()
    assert w.pseudonyms.is_empty()


def test_charger_un_pdf_efface_la_table(qtbot, tmp_path):
    w = _fenetre(qtbot, tmp_path)
    w.pseudonyms.bind([])
    from anonymator.model import Entity
    w.pseudonyms.tag(Entity("PERSON", "Zoé", 0, 3, "ner"))
    assert not w.pseudonyms.is_empty()
    _analyser_pdf(qtbot, w, tmp_path)
    assert w.pseudonyms.is_empty()
