"""Fuites relevées par la revue de l'écran PDF (2026-12-04).

Chaque test fabrique un vrai PDF qui porte une donnée hors du chemin commun
(extraction, revue, caviardage), le passe dans la chaîne Analyser puis
Caviarder, et cherche la donnée dans le fichier produit : texte des pages, mais
aussi chaque objet et chaque flux décompressé."""
import io
from datetime import datetime

import fitz
import pytest
from PIL import Image

from anonymator.core.pdf_review_session import PdfReviewSession
from anonymator.files.image.ocr import FakeOcr, OcrBox
from anonymator.files.pdf import extract, image_ocr, pdf_io
from anonymator.files.pdf.extract import ScannedPdfNotSupported
from anonymator.files.textlayer import WordBox
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from anonymator.report.audit import AuditReport

WHEN = datetime(2026, 12, 4, 9, 0, 0)
NOM = "Claire Martin"
MAIL = "claire.martin@exemple.fr"
CORPS = ("Compte rendu de la réunion du conseil. Présente : Claire Martin, "
         "trésorière. ") * 2


def _ref():
    return Referential.load_default()


def _page(doc=None):
    doc = doc or fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 200), CORPS, fontsize=11)
    return doc, page


def _save(doc, tmp_path, nom="src.pdf"):
    path = tmp_path / nom
    doc.save(str(path))
    doc.close()
    return path


def _caviarder(src, tmp_path, ocr=None):
    ner = FakeNer({NOM: "PERSON"})
    pages = pdf_io.scan_pdf(src, ner, _ref(), ocr=ocr)
    session = PdfReviewSession(pages, _ref())
    report = session.report()
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    out = pdf_io.anonymize_pdf_redact(src, session.retained_rects_by_page(), out_dir,
                                      WHEN, ner=ner, ref=_ref(), report=report,
                                      remove_images=ocr is None)
    return out, report


def _tout(path) -> str:
    """Tout ce que le fichier contient de lisible : objets, flux, texte."""
    doc = fitz.open(str(path))
    parts = []
    for x in range(1, doc.xref_length()):
        parts.append(doc.xref_object(x))
        if doc.xref_is_stream(x):
            parts.append((doc.xref_stream(x) or b"").decode("latin-1"))
    parts += [p.get_text() for p in doc]
    doc.close()
    return "\n".join(parts)


def _png(w, h, couleur=(200, 30, 30)):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), couleur).save(buf, "PNG")
    return buf.getvalue()


# --- 1. scan « interrogeable » : couche OCR invisible sur une image ---------

def test_scan_a_couche_ocr_invisible_refuse(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=_png(300, 400, (250, 250, 250)))
    for i in range(12):
        page.insert_text((40, 60 + 20 * i), "joignable au O6 I2 34 S6 78, ligne de texte",
                         render_mode=3)
    src = _save(doc, tmp_path)
    with pytest.raises(ScannedPdfNotSupported, match="interrogeable"):
        extract.ensure_native(extract.open_document(src))


def test_texte_invisible_minoritaire_accepte(tmp_path):
    """Un mot invisible isolé (repère, champ caché) ne fait pas d'une page de
    texte un scan."""
    doc, page = _page()
    page.insert_text((50, 400), "repère", render_mode=3)
    extract.ensure_native(extract.open_document(_save(doc, tmp_path)))


def test_ocr_garde_la_lecture_qui_contredit_la_couche_texte():
    """Sous un mot natif qui ne dit pas la même chose, la lecture de l'image
    n'est plus jetée : c'est elle qui voit la donnée réelle."""
    natif = [WordBox("O6", (10, 10, 30, 20), 0, 2)]
    pareil = OcrBox("o6", (12, 11, 28, 19), 0.9)
    autre = OcrBox("06", (12, 11, 28, 19), 0.9)
    assert image_ocr._covers_native_word(pareil, natif)
    assert not image_ocr._covers_native_word(autre, natif)


# --- 2. texte vectorisé avec un vrai pied de page ----------------------------

def _vectoriser(texte: str) -> "fitz.Document":
    src = fitz.open()
    src.new_page().insert_textbox(fitz.Rect(50, 50, 550, 300), texte, fontsize=12)
    svg = src[0].get_svg_image(text_as_path=True)
    return fitz.open("pdf", fitz.open("svg", svg.encode()).convert_to_pdf())


def test_texte_vectorise_avec_pied_de_page_refuse(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.show_pdf_page(page.rect, _vectoriser(
        "Attestation de Claire Martin, joignable au 06 12 34 56 78, "
        "IBAN FR76 3000 6000 0112 3456 7890 189."), 0)
    page.insert_text((50, 800), "Page 1 sur 1 - Document confidentiel", fontsize=9)
    src = _save(doc, tmp_path)
    with pytest.raises(ScannedPdfNotSupported, match="vectorisé"):
        extract.ensure_native(extract.open_document(src))


def test_texte_et_tableau_et_logo_acceptes(tmp_path):
    doc, page = _page()
    for i in range(15):
        page.draw_rect(fitz.Rect(50, 300 + 20 * i, 550, 320 + 20 * i))
    page.draw_circle((520, 780), 30, fill=(0.2, 0.3, 0.6))
    extract.ensure_native(extract.open_document(_save(doc, tmp_path)))


# --- 3. texte hors de la zone visible -----------------------------------------

def test_texte_hors_cropbox_et_hors_page_detruit(tmp_path):
    doc, page = _page()
    page.insert_text((50, -30), f"Note cachée {NOM}")
    page.insert_text((50, 780), f"Bas de page rogné {MAIL}")
    page.set_cropbox(fitz.Rect(0, 0, 595, 700))
    out, report = _caviarder(_save(doc, tmp_path), tmp_path)
    tout = _tout(out)
    assert NOM not in tout and MAIL not in tout
    assert "trésorière" in fitz.open(str(out))[0].get_text()    # le visible reste
    assert any(r["type"] == "HORS_CHAMP" for r in report.to_rows())


def test_page_sans_hors_champ_intacte(tmp_path):
    doc, page = _page()
    page.draw_rect(page.rect, color=(0, 0, 0), width=2)          # cadre au bord
    out, report = _caviarder(_save(doc, tmp_path), tmp_path)
    assert not any(r["type"] == "HORS_CHAMP" for r in report.to_rows())
    assert fitz.open(str(out))[0].get_drawings()


# --- 4. calques masqués ---------------------------------------------------------

def test_calque_masque_analyse_et_caviarde(tmp_path):
    doc, page = _page()
    oc = doc.add_ocg("Brouillon", on=False)
    page.insert_text((50, 400), f"Commentaire interne {NOM} {MAIL}", oc=oc)
    src = _save(doc, tmp_path)
    pages = pdf_io.scan_pdf(src, FakeNer({NOM: "PERSON"}), _ref())
    assert "Commentaire interne" in pages[0].text           # vu à la revue
    out, _ = _caviarder(src, tmp_path)
    tout = _tout(out)
    assert NOM not in tout and MAIL not in tout
    sortie = fitz.open(str(out))
    assert all(info["on"] for info in sortie.get_ocgs().values())


# --- 5. partie d'image hors page -----------------------------------------------

def test_partie_d_image_hors_page_effacee(tmp_path):
    doc, page = _page()
    # 100 px de haut : la moitié basse de l'image tombe sous la page.
    page.insert_image(fitz.Rect(50, 792, 150, 892), stream=_png(100, 100),
                      keep_proportion=False)
    out, _ = _caviarder(_save(doc, tmp_path), tmp_path, ocr=FakeOcr([]))
    sortie = fitz.open(str(out))
    pix = fitz.Pixmap(sortie, sortie[0].get_images()[0][0])
    assert pix.pixel(50, 20) == (200, 30, 30)      # partie visible conservée
    assert pix.pixel(50, 90) != (200, 30, 30)      # partie hors page effacée


# --- 6. image tournée -----------------------------------------------------------

class _OcrCouche:
    """Lit « Claire Martin » en mots debout tant que l'image est en portrait
    (texte couché), en ligne une fois l'image redressée en paysage."""
    def __init__(self):
        self.angles = []

    def read(self, image):
        w, h = image.size
        self.angles.append((w, h))
        if h > w:
            return [OcrBox("Claire", (10, 10, 30, 80), 0.9),
                    OcrBox("Martin", (10, 90, 30, 160), 0.9)]
        return [OcrBox("Claire", (10, 10, 80, 30), 0.95),
                OcrBox("Martin", (90, 10, 160, 30), 0.95)]


def test_image_tournee_relue_redressee():
    image = Image.new("RGB", (40, 200), (255, 255, 255))
    boxes, angle = image_ocr._read_zone(_OcrCouche(), image)
    assert angle in (90, 270)
    assert [b.text for b in boxes] == ["Claire", "Martin"]


def test_image_tournee_ordre_de_lecture_et_boites_sur_page(tmp_path):
    doc, page = _page()
    zone = fitz.Rect(400, 300, 440, 500)
    page.insert_image(zone, stream=_png(40, 200, (255, 255, 255)),
                      keep_proportion=False)
    src = _save(doc, tmp_path)
    pages = pdf_io.scan_pdf(src, FakeNer({NOM: "PERSON"}), _ref(), ocr=_OcrCouche())
    assert pages[0].text.endswith("Claire Martin")
    lus = [w for w in pages[0].words if w.char_start >= len(CORPS)]
    for w in lus:                                  # boîtes ramenées dans l'image
        assert fitz.Rect(w.rect) in zone + (-1, -1, 1, 1)


def test_unrotate_ramene_dans_l_image_d_origine():
    w, h = 40, 200
    # 90° : (x, y) d'origine → (y, w - x) ; 270° : (x, y) → (h - y, x).
    retour = image_ocr._unrotate(OcrBox("x", (20, 10, 40, 30), 1.0), 90, (w, h))
    assert retour.rect == (10, 20, 30, 40)
    retour = image_ocr._unrotate(OcrBox("x", (20, 10, 40, 30), 1.0), 270, (w, h))
    assert retour.rect == (10, 160, 30, 180)


# --- 7. images dans les annotations ----------------------------------------------

def test_tampon_image_retire(tmp_path):
    doc, page = _page()
    page.add_stamp_annot(fitz.Rect(300, 500, 550, 560), stamp=_png(250, 60))
    out, report = _caviarder(_save(doc, tmp_path), tmp_path, ocr=FakeOcr([]))
    sortie = fitz.open(str(out))
    assert list(sortie[0].annots()) == []
    assert any(r["type"] == "IMAGE" for r in report.to_rows())


def test_annotation_sans_image_conservee(tmp_path):
    doc, page = _page()
    page.add_text_annot((300, 300), "Relire le paragraphe 2")
    out, _ = _caviarder(_save(doc, tmp_path), tmp_path, ocr=FakeOcr([]))
    assert len(list(fitz.open(str(out))[0].annots())) == 1


# --- 8. pièce jointe déposée en annotation ----------------------------------------

def test_piece_jointe_en_annotation_retiree(tmp_path):
    doc, page = _page()
    page.add_file_annot(fitz.Point(50, 400), f"Nom;Mail\n{NOM};{MAIL}".encode(),
                        "source.csv")
    out, report = _caviarder(_save(doc, tmp_path), tmp_path)
    assert NOM not in _tout(out)
    assert any("Pièce jointe d'annotation" in r["locations"]
               for r in report.to_rows())


# --- 9. liens -----------------------------------------------------------------------

def test_lien_mailto_retire_renvoi_interne_garde(tmp_path):
    doc, _ = _page()
    doc.new_page()
    page = doc[0]
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(50, 400, 200, 420),
                      "uri": f"mailto:{MAIL}"})
    page.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(50, 430, 200, 450),
                      "page": 1, "to": fitz.Point(0, 0)})
    out, _ = _caviarder(_save(doc, tmp_path), tmp_path)
    assert MAIL not in _tout(out)
    liens = fitz.open(str(out))[0].get_links()
    assert [lk["kind"] for lk in liens] == [fitz.LINK_GOTO]


# --- 10, 11, 12. structure, vignettes, JavaScript -------------------------------

def test_structure_vignette_et_javascript_retires(tmp_path):
    doc, page = _page()
    st = doc.get_new_xref()
    doc.update_object(st, f"<</Type/StructElem/S/Figure/Alt(Photo de {NOM})>>")
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "StructTreeRoot", f"<</Type/StructTreeRoot/K {st} 0 R>>")
    doc.xref_set_key(cat, "Names", "<</JavaScript <</Names [(x) <</S/JavaScript"
                                   f"/JS(app.alert('{MAIL}'))>>]>>>>")
    page.insert_image(fitz.Rect(0, 0, 1, 1), pixmap=page.get_pixmap())
    vignette = page.get_images()[0][0]
    doc.xref_set_key(page.xref, "Thumb", f"{vignette} 0 R")
    out, _ = _caviarder(_save(doc, tmp_path), tmp_path, ocr=FakeOcr([]))
    tout = _tout(out)
    assert NOM not in tout and MAIL not in tout
    sortie = fitz.open(str(out))
    assert sortie.xref_get_key(sortie[0].xref, "Thumb")[0] == "null"
    assert sortie.xref_get_key(sortie.pdf_catalog(), "StructTreeRoot")[0] == "null"


# --- 13. objet des annotations --------------------------------------------------

def test_objet_d_annotation_masque(tmp_path):
    doc, page = _page()
    annot = page.add_text_annot((300, 300), "Rappeler")
    annot.set_info(subject=f"Appel {NOM}")
    annot.update()
    out, _ = _caviarder(_save(doc, tmp_path), tmp_path)
    info = next(fitz.open(str(out))[0].annots()).info
    assert NOM not in info["subject"]


# --- 14. image d'une ligne de texte ------------------------------------------------

def test_image_d_une_ligne_lue(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(fitz.Rect(50, 50, 300, 60), stream=_png(750, 30),
                      keep_proportion=False)
    assert image_ocr.image_zones(page) == [fitz.Rect(50, 50, 300, 60)]


def test_rapport_complet_sans_ner():
    """Les nettoyages qui ne dépendent pas de la détection tournent même sans
    NER (appel historique d'anonymize_pdf_redact)."""
    doc, page = _page()
    page.add_file_annot(fitz.Point(50, 400), b"x", "a.txt")
    report = AuditReport()
    from anonymator.files.pdf import redact
    redact.drop_annotation_payloads(doc, report)
    assert list(doc[0].annots()) == []
