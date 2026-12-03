"""Images posées dans une page de PDF natif.

L'extraction ne lit que la couche texte : une carte d'identité ou une capture
collée dans un compte rendu sortait intacte du caviardage. Le texte des images
est maintenant lu par l'OCR de l'écran Image et rejoint la couche texte de la
page ; seule la zone caviardée de l'image est effacée. Sans moteur OCR, les
images sont retirées du PDF caviardé."""
from datetime import datetime

import fitz
from PIL import Image

from anonymator.files.image.ocr import FakeOcr, OcrBox
from anonymator.files.pdf import image_ocr, pdf_io
from anonymator.files.textlayer import rects_for_entity
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from anonymator.report.audit import AuditReport

TEXTE = ("Compte rendu de la réunion du conseil, rédigé par le secrétariat. " * 4).strip()
WHEN = datetime(2026, 12, 3, 17, 0, 0)
ZONE = fitz.Rect(100, 400, 500, 600)          # l'image collée dans la page
ROUGE = (200, 10, 10)


def _pdf(tmp_path, avec_logo=False):
    img = tmp_path / "capture.png"
    Image.new("RGB", (400, 200), ROUGE).save(img)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 350), TEXTE)
    page.insert_image(ZONE, filename=str(img), keep_proportion=False)
    if avec_logo:
        # Image rangée dans un XObject de formulaire (page incrustée).
        src = fitz.open()
        src.new_page().insert_image(fitz.Rect(0, 0, 100, 50), filename=str(img))
        page.show_pdf_page(fitz.Rect(400, 780, 500, 830), src, 0)
    path = tmp_path / "doc.pdf"
    doc.save(path)
    return path


def _ocr():
    # Coordonnées en pixels de la zone rendue (OCR_ZOOM = 3) : (0, 0, 600, 60)
    # correspond à (100, 400, 300, 420) en points de page.
    return FakeOcr([OcrBox("jean.dupont@exemple.fr", (0.0, 0.0, 600.0, 60.0), 0.95)])


def _scan(src):
    return pdf_io.scan_pdf(src, FakeNer({}), Referential.load_default(), ocr=_ocr())


def test_le_texte_d_une_image_est_lu_et_detecte(tmp_path):
    ps = _scan(_pdf(tmp_path))[0]
    assert "jean.dupont@exemple.fr" in ps.text
    ent = next(e for e in ps.entities if e.value == "jean.dupont@exemple.fr")
    [rect] = rects_for_entity(ps, ent)
    assert rect == (100.0, 400.0, 300.0, 420.0)    # ramené en coordonnées de page


def test_seule_la_zone_caviardee_de_l_image_est_effacee(tmp_path):
    src = _pdf(tmp_path)
    ps = _scan(src)[0]
    ent = next(e for e in ps.entities if e.value == "jean.dupont@exemple.fr")
    out = pdf_io.anonymize_pdf_redact(src, {0: rects_for_entity(ps, ent)}, tmp_path, WHEN)
    doc = fitz.open(str(out))
    [xref] = [x for x in range(1, doc.xref_length())
              if doc.xref_get_key(x, "Subtype")[1] == "/Image"]
    pix = fitz.Pixmap(doc, xref)                   # le bitmap stocké, pas l'affichage
    # Zone caviardée (coin haut gauche de l'image) : pixels effacés dans le fichier.
    assert pix.pixel(10, 5) != ROUGE
    # Hors zone : l'image est conservée.
    assert pix.pixel(390, 190) == ROUGE
    assert "secrétariat" in doc[0].get_text()


def test_texte_natif_pose_sur_une_image_pas_lu_deux_fois(tmp_path):
    src = _pdf(tmp_path)
    doc = fitz.open(str(src))
    natif = [w for w in pdf_io.extract.extract_page(doc[0], 0).words]
    mot = natif[0]
    # L'OCR relit un mot natif qui chevaucherait l'image : il est écarté.
    x0, y0, x1, y1 = mot.rect
    relu = OcrBox(mot.text, ((x0 - ZONE.x0) * 3, (y0 - ZONE.y0) * 3,
                             (x1 - ZONE.x0) * 3, (y1 - ZONE.y0) * 3), 0.9)
    assert image_ocr.read_images(doc[0], FakeOcr([relu]), natif) == []


def test_petites_images_pas_lues(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    img = tmp_path / "puce.png"
    Image.new("RGB", (10, 10), ROUGE).save(img)
    page.insert_image(fitz.Rect(50, 50, 58, 58), filename=str(img))
    assert image_ocr.image_zones(page) == []


def test_sans_ocr_les_images_sont_retirees(tmp_path):
    src = _pdf(tmp_path, avec_logo=True)
    assert len(fitz.open(str(src))[0].get_image_info()) == 2   # l'hypothèse est vraie
    report = AuditReport()
    out = pdf_io.anonymize_pdf_redact(src, {}, tmp_path, WHEN, report=report,
                                      remove_images=True)
    doc = fitz.open(str(out))
    assert doc[0].get_image_info() == []
    assert [x for x in range(1, doc.xref_length())
            if doc.xref_get_key(x, "Subtype")[1] == "/Image"] == []
    assert "secrétariat" in doc[0].get_text()      # le texte reste
    [row] = [r for r in report.to_rows() if r["type"] == "IMAGE"]
    assert row["occurrences"] == 2


def test_avec_ocr_les_images_sont_conservees(tmp_path):
    src = _pdf(tmp_path, avec_logo=True)
    out = pdf_io.anonymize_pdf_redact(src, {}, tmp_path, WHEN)
    assert len(fitz.open(str(out))[0].get_image_info()) == 2
