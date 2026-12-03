"""OCR réel des images d'un PDF. Désélectionné par défaut :

    .venv/Scripts/python -m pytest -m integration -q
"""
from datetime import datetime

import fitz
import pytest
from PIL import Image, ImageDraw

from anonymator.files.pdf import pdf_io
from anonymator.files.textlayer import rects_for_entity
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from tests.test_image_ocr_integration import _police

pytestmark = pytest.mark.integration


def test_un_email_dans_une_capture_est_caviarde(tmp_path):
    from anonymator.files.image.ocr import RapidOcrEngine
    font = _police(28)
    if font is None:
        pytest.skip("aucune police TrueType disponible sur cette machine")
    img = Image.new("RGB", (700, 120), (255, 255, 255))
    ImageDraw.Draw(img).text((20, 40), "Contact : jean.dupont@exemple.fr", fill=(0, 0, 0), font=font)
    png = tmp_path / "capture.png"
    img.save(png)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 300), "Compte rendu de réunion. " * 10)
    page.insert_image(fitz.Rect(50, 400, 400, 460), filename=str(png))
    src = tmp_path / "cr.pdf"
    doc.save(src)

    ps = pdf_io.scan_pdf(src, FakeNer({}), Referential.load_default(), ocr=RapidOcrEngine())[0]
    ent = next(e for e in ps.entities if "dupont@exemple.fr" in e.value)
    out = pdf_io.anonymize_pdf_redact(src, {0: rects_for_entity(ps, ent)}, tmp_path,
                                      datetime(2026, 12, 3))
    relu = pdf_io.scan_pdf(out, FakeNer({}), Referential.load_default(), ocr=RapidOcrEngine())[0]
    assert "dupont" not in relu.text.lower()
    assert "contact" in relu.text.lower()          # le reste de la capture est conservé
