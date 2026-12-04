# anonymator/files/image/orientation.py
"""Lecture d'une image dans le bon sens, partagée par l'écran Image et l'OCR
des images posées dans un PDF.

Le moteur OCR lit une image couchée ou à l'envers, mais mal : ordre des mots
mélangé, et surtout boîtes de mots placées à côté du texte. Le caviardage
tombait alors à côté de valeurs pourtant détectées. On relit donc l'image
redressée, puis on ramène chaque boîte dans l'image d'origine."""
from PIL import Image

from anonymator.files.image.layout import page_from_boxes
from anonymator.files.image.ocr import OcrBox
from anonymator.files.textlayer import PageText, WordBox

# Part minimale des mots (3 caractères et plus) plus hauts que larges pour
# tenir le texte pour couché.
_VERTICAL_MAJORITY = 0.5
# Sous cette confiance moyenne (pondérée par la longueur des mots), la lecture
# est suspecte : image à l'envers, lue sans classifieur d'orientation. Une
# capture ou un scan droits lisent au-dessus de 0,95 ; à l'envers, vers 0,65.
_MIN_QUALITY = 0.9


def mostly_vertical(boxes: list[OcrBox]) -> bool:
    mots = [b for b in boxes if len(b.text.strip()) >= 3]
    if not mots:
        return False
    debout = sum(1 for b in mots if (b.rect[3] - b.rect[1]) > (b.rect[2] - b.rect[0]))
    return debout / len(mots) > _VERTICAL_MAJORITY


def score(boxes: list[OcrBox]) -> float:
    return sum(b.confidence * len(b.text.strip()) for b in boxes)


def quality(boxes: list[OcrBox]) -> float:
    lettres = sum(len(b.text.strip()) for b in boxes)
    return score(boxes) / lettres if lettres else 1.0


def unrotate(box: OcrBox, angle: int, size: tuple[int, int]) -> OcrBox:
    """Ramène une boîte lue dans l'image tournée de `angle` (sens
    trigonométrique, `Image.rotate(expand=True)`) dans l'image d'origine, de
    taille `size`."""
    w, h = size
    x0, y0, x1, y1 = box.rect
    corners = ((x0, y0), (x1, y1))
    if angle == 90:      # (x, y) d'origine → (y, w - x)
        pts = [(w - y, x) for x, y in corners]
    elif angle == 180:   # (x, y) d'origine → (w - x, h - y)
        pts = [(w - x, h - y) for x, y in corners]
    else:                # 270 : (x, y) d'origine → (h - y, x)
        pts = [(y, h - x) for x, y in corners]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return OcrBox(box.text, (min(xs), min(ys), max(xs), max(ys)),
                  box.confidence, box.line)


def read_upright(ocr, image: Image.Image) -> tuple[list[OcrBox], int]:
    """Lit l'image ; si le texte est couché ou la lecture suspecte, la relit
    tournée d'un, deux et trois quarts de tour et garde la lecture la plus
    nourrie. Rend les boîtes dans le repère de lecture (image tournée) et
    l'angle appliqué (0, 90, 180 ou 270)."""
    boxes = ocr.read(image)
    if not boxes:
        return boxes, 0
    couche = mostly_vertical(boxes)
    if not couche and quality(boxes) >= _MIN_QUALITY:
        return boxes, 0
    best, best_angle = boxes, 0
    best_score = -1.0 if couche else score(boxes)
    for angle in (90, 180, 270):
        lues = ocr.read(image.rotate(angle, expand=True))
        if lues and not mostly_vertical(lues) and score(lues) > best_score:
            best, best_angle, best_score = lues, angle, score(lues)
    return best, best_angle


def page_upright(ocr, image: Image.Image, page_index: int = 0) -> PageText:
    """Couche texte de l'image : texte remis en ordre de lecture dans le
    repère redressé, chaque mot gardant sa boîte dans l'image d'origine."""
    lues, angle = read_upright(ocr, image)
    lues = [b for b in lues if b.text.strip()]
    page = page_from_boxes(lues, page_index)
    if not angle:
        return page
    vers_origine = {(b.text, b.rect): unrotate(b, angle, image.size).rect
                    for b in lues}
    return PageText(page_index, page.text,
                    [WordBox(w.text, vers_origine[(w.text, w.rect)],
                             w.char_start, w.char_end) for w in page.words])
