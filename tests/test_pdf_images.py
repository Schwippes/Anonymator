"""Les images d'une page de texte sont retirées du PDF caviardé : l'extraction
ne lit que la couche texte, donc une photo, une carte d'identité ou une
signature collée dans la page sortait intacte. Le texte de la page, lui, reste."""
from datetime import datetime

import fitz
from PIL import Image

from anonymator.files.pdf import pdf_io
from anonymator.report.audit import AuditReport

TEXTE = ("Contact Claire Martin, 12 avenue des Champs. " * 8).strip()
WHEN = datetime(2026, 12, 3, 17, 0, 0)


def _pdf(tmp_path):
    img = tmp_path / "carte.png"
    Image.new("RGB", (200, 100), (200, 10, 10)).save(img)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 400), TEXTE)
    page.insert_image(fitz.Rect(50, 420, 550, 800), filename=str(img))   # grande image
    page.insert_image(fitz.Rect(50, 10, 120, 40), filename=str(img))     # logo
    # Image rangée dans un XObject de formulaire (page incrustée).
    src = fitz.open()
    src.new_page().insert_image(fitz.Rect(0, 0, 100, 50), filename=str(img))
    page.show_pdf_page(fitz.Rect(400, 800, 500, 830), src, 0)
    path = tmp_path / "doc.pdf"
    doc.save(path)
    return path


def _images_du_fichier(doc):
    return [x for x in range(1, doc.xref_length())
            if doc.xref_get_key(x, "Subtype")[1] == "/Image"]


def test_images_retirees_texte_conserve(tmp_path):
    src = _pdf(tmp_path)
    avant = fitz.open(str(src))
    assert len(avant[0].get_image_info()) == 3   # l'hypothèse du test est vraie
    report = AuditReport()
    out = pdf_io.anonymize_pdf_redact(src, {}, tmp_path, WHEN, report=report)
    doc = fitz.open(str(out))
    assert doc[0].get_image_info() == []
    assert _images_du_fichier(doc) == []          # plus aucun bitmap dans le fichier
    assert "Claire Martin" in doc[0].get_text()   # rien n'a été caviardé : le texte reste
    rows = [r for r in report.to_rows() if r["type"] == "IMAGE"]
    assert rows and rows[0]["occurrences"] == 3 and rows[0]["locations"] == "page 1; page 1; page 1"


def test_pdf_sans_image_inchange(tmp_path):
    doc = fitz.open()
    doc.new_page().insert_textbox(fitz.Rect(50, 50, 550, 400), TEXTE)
    src = tmp_path / "texte.pdf"
    doc.save(src)
    report = AuditReport()
    out = pdf_io.anonymize_pdf_redact(src, {}, tmp_path, WHEN, report=report)
    assert [r for r in report.to_rows() if r["type"] == "IMAGE"] == []
    assert "Claire Martin" in fitz.open(str(out))[0].get_text()
