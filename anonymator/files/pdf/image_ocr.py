# anonymator/files/pdf/image_ocr.py
"""Lecture par OCR des images posées dans une page de PDF natif.

L'extraction ne lit que la couche texte : une carte d'identité, une capture
d'écran ou une signature collée dans un compte rendu n'y apparaît pas, donc rien
n'y est détecté et le caviardage la rend intacte. On rend chaque zone d'image en
bitmap, on la passe au moteur OCR de l'écran Image (`files/image/ocr.py`), et on
ramène les mots lus en coordonnées de page. Ils rejoignent la couche texte : la
détection, la revue, la propagation et le caviardage les traitent comme les
autres mots.

Une image où l'OCR ne lit rien (photo, logo sans texte) reste dans le PDF :
l'utilisateur la voit à la revue et peut y tracer une zone manuelle."""
import fitz
from PIL import Image

from anonymator.files.image.layout import page_from_boxes
from anonymator.files.image.ocr import OcrBox
from anonymator.files.textlayer import PageText, WordBox

# 1 point PDF = OCR_ZOOM pixels (216 dpi) : assez pour un texte de corps 8.
OCR_ZOOM = 3.0
# En dessous de cette hauteur ou largeur, en points, une image ne porte pas de
# texte lisible (puce, filet, pictogramme) : on ne la lit pas.
MIN_IMAGE_SIDE = 12.0


def image_zones(page: "fitz.Page") -> list[fitz.Rect]:
    """Zones de la page couvertes par une image (images en ligne et XObjects
    compris), rognées à la page, sans doublon ni miette."""
    zones: list[fitz.Rect] = []
    for info in page.get_image_info():
        r = fitz.Rect(info["bbox"]) & page.rect
        if r.is_empty or r.width < MIN_IMAGE_SIDE or r.height < MIN_IMAGE_SIDE:
            continue
        if not any(r == z for z in zones):
            zones.append(r)
    return zones


def _render(page: "fitz.Page", zone: fitz.Rect) -> Image.Image:
    pix = page.get_pixmap(matrix=fitz.Matrix(OCR_ZOOM, OCR_ZOOM), clip=zone,
                          alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _to_page(box: OcrBox, zone: fitz.Rect) -> OcrBox:
    x0, y0, x1, y1 = box.rect
    return OcrBox(box.text, (zone.x0 + x0 / OCR_ZOOM, zone.y0 + y0 / OCR_ZOOM,
                             zone.x0 + x1 / OCR_ZOOM, zone.y0 + y1 / OCR_ZOOM),
                  box.confidence)


def _covers_native_word(box: OcrBox, native: list[WordBox]) -> bool:
    """Vrai si le centre de la boîte OCR tombe dans un mot de la couche texte :
    c'est du texte natif posé sur l'image (fond de page, légende), déjà lu."""
    cx = (box.rect[0] + box.rect[2]) / 2
    cy = (box.rect[1] + box.rect[3]) / 2
    return any(w.rect[0] <= cx <= w.rect[2] and w.rect[1] <= cy <= w.rect[3]
               for w in native)


def read_images(page: "fitz.Page", ocr, native: list[WordBox]) -> list[OcrBox]:
    """Mots lus dans les images de la page, en coordonnées de page."""
    boxes: list[OcrBox] = []
    for zone in image_zones(page):
        for box in ocr.read(_render(page, zone)):
            if not box.text.strip():
                continue
            box = _to_page(box, zone)
            if not _covers_native_word(box, native) and box not in boxes:
                boxes.append(box)
    return boxes


def with_image_text(pt: PageText, boxes: list[OcrBox]) -> PageText:
    """Ajoute à la couche texte de la page les mots lus dans ses images, après
    le texte natif et séparés de lui par une ligne vide."""
    if not boxes:
        return pt
    lu = page_from_boxes(boxes, pt.page_index)
    sep = "\n\n" if pt.text else ""
    offset = len(pt.text) + len(sep)
    words = pt.words + [WordBox(w.text, w.rect, w.char_start + offset,
                                w.char_end + offset) for w in lu.words]
    return PageText(pt.page_index, pt.text + sep + lu.text, words)
