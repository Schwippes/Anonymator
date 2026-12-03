"""Un PDF mixte, dont une page est scannée, est refusé : son contenu sortirait
sans masquage. Une page scannée porte une image sans texte, ou une image
couvrant une large part de la page avec un texte faible (tampon, numérotation
ajoutée). Une page blanche, ou
une page de texte avec un logo ou une signature, reste acceptée."""
import fitz
import pytest
from PIL import Image

from anonymator.files.pdf.extract import ScannedPdfNotSupported, ensure_native, open_document

TEXTE_LONG = ("Contact Claire Martin, 12 avenue des Champs. " * 8).strip()


def _pdf(tmp_path, pages):
    doc = fitz.open()
    img = tmp_path / "img.png"
    Image.new("RGB", (200, 100), (240, 240, 240)).save(img)
    for kind in pages:
        page = doc.new_page()
        if kind == "texte":
            page.insert_textbox(fitz.Rect(50, 50, 550, 400), TEXTE_LONG)
        elif kind == "scan":
            page.insert_image(page.rect, filename=str(img))
        elif kind == "scan_tampon":
            page.insert_image(page.rect, filename=str(img))
            page.insert_text((50, 820), "Document 12 - page 3/5")
        elif kind == "scan_peu_de_texte":
            page.insert_image(page.rect, filename=str(img))
            page.insert_text((50, 820), "p. 3")
        elif kind == "signature_seule":
            page.insert_image(fitz.Rect(350, 700, 500, 760), filename=str(img))
        elif kind == "texte_et_grande_image":
            page.insert_textbox(fitz.Rect(50, 50, 550, 400), TEXTE_LONG)
            # keep_proportion=False : l'image remplit toute la zone (> 30 % de la page).
            page.insert_image(fitz.Rect(50, 420, 550, 800), filename=str(img), keep_proportion=False)
        elif kind == "texte_et_logo":
            page.insert_textbox(fitz.Rect(50, 150, 550, 500), TEXTE_LONG)
            page.insert_image(fitz.Rect(50, 40, 150, 90), filename=str(img))
    path = tmp_path / "doc.pdf"
    doc.save(path)
    return path


def test_pdf_mixte_refuse_avec_numero_de_page(tmp_path):
    doc = open_document(_pdf(tmp_path, ["texte", "scan", "texte"]))
    with pytest.raises(ScannedPdfNotSupported, match=r"page\(s\) 2 scannée"):
        ensure_native(doc)


def test_page_scannee_avec_tampon_refusee(tmp_path):
    doc = open_document(_pdf(tmp_path, ["texte", "scan_tampon"]))
    with pytest.raises(ScannedPdfNotSupported, match=r"page\(s\) 2 scannée"):
        ensure_native(doc)


def test_page_scannee_avec_tres_peu_de_texte_refusee(tmp_path):
    doc = open_document(_pdf(tmp_path, ["texte", "scan_peu_de_texte"]))
    with pytest.raises(ScannedPdfNotSupported, match=r"page\(s\) 2 scannée"):
        ensure_native(doc)


def test_page_blanche_acceptee(tmp_path):
    ensure_native(open_document(_pdf(tmp_path, ["texte", "blanche"])))


def test_page_de_texte_avec_logo_acceptee(tmp_path):
    ensure_native(open_document(_pdf(tmp_path, ["texte_et_logo", "texte"])))


def test_pdf_entierement_scanne_garde_le_message_d_origine(tmp_path):
    doc = open_document(_pdf(tmp_path, ["scan", "scan_tampon"]))
    with pytest.raises(ScannedPdfNotSupported, match="PDF scanné"):
        ensure_native(doc)


# Cas limites, fixés ici pour qu'un changement de comportement se voie.

def test_page_avec_une_signature_seule_refusee(tmp_path):
    # Faux refus assumé : une image sans texte peut être un document scanné.
    doc = open_document(_pdf(tmp_path, ["texte", "signature_seule"]))
    with pytest.raises(ScannedPdfNotSupported, match=r"page\(s\) 2 scannée"):
        ensure_native(doc)


def test_grande_image_dans_une_page_de_texte_acceptee_limite_connue(tmp_path):
    # Limite connue : une image insérée dans une page riche en texte (au moins
    # 200 caractères) n'est ni refusée ni analysée, même au-dessus du seuil de
    # 30 % de surface (pas d'OCR des pages natives).
    from anonymator.files.pdf.extract import SCAN_MIN_IMAGE_COVERAGE, _image_coverage
    doc = open_document(_pdf(tmp_path, ["texte_et_grande_image"]))
    assert _image_coverage(doc[0]) >= SCAN_MIN_IMAGE_COVERAGE   # l'hypothèse du test est vraie
    ensure_native(doc)
