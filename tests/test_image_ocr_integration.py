"""Tests du moteur OCR réel. Désélectionnés par défaut :

    .venv/Scripts/python -m pytest -m integration -q
"""
import socket
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

pytestmark = pytest.mark.integration

# Polices TrueType courantes selon la plateforme. La police bitmap par défaut
# de Pillow ne rend pas les accents : sans TTF, le test des accents n'aurait
# aucun sens et vaut mieux être sauté qu'être faux.
_POLICES = [
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _police(taille: int = 30):
    for chemin in _POLICES:
        if Path(chemin).exists():
            return ImageFont.truetype(chemin, taille)
    return None


def _image_avec_texte(texte: str) -> Image.Image:
    font = _police()
    if font is None:
        pytest.skip("aucune police TrueType disponible sur cette machine")
    img = Image.new("RGB", (760, 90), (255, 255, 255))
    ImageDraw.Draw(img).text((20, 28), texte, fill=(0, 0, 0), font=font)
    return img


def test_aucun_acces_reseau_pendant_un_ocr(monkeypatch):
    """Le socle promet « aucun appel réseau en usage normal ». On coupe la
    socket : si RapidOCR tente de résoudre un modèle en ligne, le test tombe.

    C'est le test qui protège la promesse produit — pas une formalité."""
    def _interdit(*a, **k):
        raise AssertionError("acces reseau pendant l'OCR")

    monkeypatch.setattr(socket, "socket", _interdit)
    monkeypatch.setattr(socket, "create_connection", _interdit)

    from anonymator.files.image.ocr import RapidOcrEngine
    boxes = RapidOcrEngine().read(_image_avec_texte("Dupont"))
    assert any("upont" in b.text for b in boxes)


def test_les_accents_francais_sont_restitues():
    """Critère d'acceptation n°1 du banc de mesure (tâche 1), figé en test.

    Si ce test tombe un jour, c'est que le modèle de reconnaissance a changé :
    tout le choix du moteur repose sur ce résultat."""
    from anonymator.files.image.ocr import RapidOcrEngine
    boxes = RapidOcrEngine().read(
        _image_avec_texte("\u00c9l\u00e9onore Ch\u00e2teauneuf \u00e0 N\u00eemes"))
    lu = " ".join(b.text for b in boxes)
    assert "\u00c9l\u00e9onore" in lu
    assert "Ch\u00e2teauneuf" in lu
    assert "N\u00eemes" in lu


def test_une_photo_large_est_caviardee_aux_bonnes_coordonnees(tmp_path):
    """Bout en bout sur une image plus large que MAX_SIDE : si la remise à
    l'échelle était fausse, le caviardage tomberait à côté du texte."""
    from anonymator.files.image import image_io
    from anonymator.files.image.ocr import RapidOcrEngine
    from anonymator.files.textlayer import PageText, rects_for_entity
    from anonymator.ner import NullNer
    from anonymator.referential import Referential
    from datetime import datetime

    grande = _image_avec_texte("Contact : jean.dupre@exemple.fr").resize(
        (3040, 360))
    src = tmp_path / "large.png"
    grande.save(src)

    pages = image_io.scan_image(src, RapidOcrEngine(), NullNer(),
                                Referential.load_default())
    page = pages[0]
    emails = [e for e in page.entities if e.type == "EMAIL"]
    assert emails, f"aucun e-mail detecte dans {page.text!r}"

    pt = PageText(0, page.text, page.words)
    rects = rects_for_entity(pt, emails[0])
    out = image_io.anonymize_image_redact(src, rects, tmp_path,
                                          datetime(2026, 9, 28))
    relu = Image.open(out)
    for x0, y0, x1, y1 in rects:
        zone = relu.crop((int(x0), int(y0), int(x1), int(y1)))
        assert zone.getextrema() == ((0, 0), (0, 0), (0, 0))


def _fiche(lignes):
    font = _police(28)
    if font is None:
        pytest.skip("aucune police TrueType disponible sur cette machine")
    img = Image.new("RGB", (1000, 80 + 60 * len(lignes)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lignes):
        d.text((40, 40 + 60 * i), t, fill=(0, 0, 0), font=font)
    return img


_LIGNES = ["Client : Claire Martin, gérante",
           "Téléphone : 06 12 34 56 78",
           "IBAN : FR76 3000 6000 0112 3456 7890 189"]


def _caviarder(img, tmp_path, nom):
    from datetime import datetime
    from anonymator.core.spatial_review_session import SpatialReviewSession
    from anonymator.files.image import image_io
    from anonymator.files.image.ocr import RapidOcrEngine
    from anonymator.ner import FakeNer
    from anonymator.referential import Referential
    src = tmp_path / nom
    img.save(src)
    ref = Referential.load_default()
    pages = image_io.scan_image(src, RapidOcrEngine(),
                                FakeNer({"Claire Martin": "PERSON"}), ref)
    session = SpatialReviewSession(pages, ref)
    out = image_io.anonymize_image_redact(
        src, session.retained_rects_by_page()[0], tmp_path / "out",
        datetime(2026, 12, 4))
    return pages[0], Image.open(out).convert("L")


def _mots_sensibles():
    """(ligne, mot) dont toute l'encre doit être noircie."""
    yield 0, "Claire"
    yield 0, "Martin"
    for groupe in "06 12 34 56 78".split():
        yield 1, groupe
    for groupe in "FR76 3000 6000 0112 3456 7890 189".split():
        yield 2, groupe


def test_aucune_lettre_ne_reste_au_bord_des_zones(tmp_path):
    """Les boîtes de mots du moteur rognent le début du mot : l'initiale de
    Claire et le premier chiffre de chaque groupe restaient lisibles. On
    vérifie pixel à pixel que toute l'encre de chaque mot sensible est noire."""
    import numpy as np
    img = _fiche(_LIGNES)
    page, sortie = _caviarder(img, tmp_path, "fiche.png")
    assert {e.type for e in page.entities} >= {"PERSON", "PHONE", "IBAN"}
    font = _police(28)
    encre = np.asarray(img.convert("L")) < 160
    out = np.asarray(sortie)
    for ligne, mot in _mots_sensibles():
        texte = _LIGNES[ligne]
        debut = texte.index(mot)
        x0 = 40 + font.getlength(texte[:debut])
        x1 = 40 + font.getlength(texte[:debut + len(mot)])
        y0 = 40 + 60 * ligne
        zone = (slice(y0 - 5, y0 + 40), slice(int(x0), int(x1) + 1))
        visibles = int((encre[zone] & (out[zone] > 100)).sum())
        assert visibles == 0, f"{mot} : {visibles} pixels d'encre visibles"


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_une_image_tournee_est_caviardee_au_bon_endroit(tmp_path, angle):
    from anonymator.files.image.ocr import RapidOcrEngine
    img = _fiche(_LIGNES).rotate(angle, expand=True)
    page, sortie = _caviarder(img, tmp_path, f"tournee{angle}.png")
    assert {e.type for e in page.entities} >= {"PERSON", "PHONE", "IBAN"}
    redressee = sortie.rotate(-angle, expand=True).convert("RGB")
    relu = " ".join(b.text for b in RapidOcrEngine().read(redressee))
    for fragment in ("Claire", "Martin", "34 56", "3456", "7890"):
        assert fragment not in relu, relu


@pytest.mark.parametrize("pente", [3, 8])
def test_une_photo_penchee_est_lue_ligne_par_ligne(tmp_path, pente):
    img = _fiche(_LIGNES).rotate(pente, expand=True, fillcolor=(255, 255, 255))
    page, _sortie = _caviarder(img, tmp_path, f"penchee{pente}.png")
    valeurs = {e.type: e.value for e in page.entities}
    assert valeurs.get("PHONE") == "06 12 34 56 78"
    assert valeurs.get("IBAN") == "FR76 3000 6000 0112 3456 7890 189"


def test_la_photo_d_exemple_a_l_envers_est_relue_dans_le_bon_sens():
    """exemples/photo_ecran_demo.jpg : capture penchée de 5° et rangée à
    l'envers. Relue d'un quart de tour, ses lignes debout passaient pour
    couchées et donnaient des zones couvrant la moitié de l'image."""
    from anonymator.files.image import image_io, orientation
    from anonymator.files.image.ocr import RapidOcrEngine
    racine = Path(__file__).resolve().parent.parent
    img = image_io.load_image(racine / "exemples" / "photo_ecran_demo.jpg")
    boxes, angle = orientation.read_upright(RapidOcrEngine(), img)
    assert angle == 180
    texte = " ".join(b.text for b in boxes)
    assert "FR76" in texte and "Lacroix" in texte
    assert max(b.rect[3] - b.rect[1] for b in boxes) < 80
