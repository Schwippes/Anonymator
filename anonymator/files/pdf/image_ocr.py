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
from anonymator.textnorm import normalize

# 1 point PDF = OCR_ZOOM pixels (216 dpi) : assez pour un texte de corps 8.
OCR_ZOOM = 3.0
# Une image dont le grand côté reste sous ce seuil, en points, ne porte pas de
# texte lisible (puce, pictogramme) : on ne la lit pas. Le petit côté a son
# propre seuil, plus bas : une ligne de texte collée en image (une adresse
# e-mail en corps 9) fait une dizaine de points de haut et doit être lue.
MIN_IMAGE_SIDE = 12.0
MIN_IMAGE_THICKNESS = 5.0


def image_zones(page: "fitz.Page") -> list[fitz.Rect]:
    """Zones de la page couvertes par une image (images en ligne et XObjects
    compris), rognées à la page, sans doublon ni miette."""
    zones: list[fitz.Rect] = []
    for info in page.get_image_info():
        r = fitz.Rect(info["bbox"]) & page.rect
        if (r.is_empty or max(r.width, r.height) < MIN_IMAGE_SIDE
                or min(r.width, r.height) < MIN_IMAGE_THICKNESS):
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
    """Vrai si la boîte OCR relit un mot de la couche texte : son centre tombe
    dans un mot natif de même texte (fond de page, légende), déjà lu.

    Le texte doit concorder : sous une couche de texte qui ne dit pas la même
    chose que l'image (couche OCR d'un copieur qui a lu « O6 I2 » pour
    « 06 12 »), la lecture de l'image est la seule qui voie la donnée réelle."""
    cx = (box.rect[0] + box.rect[2]) / 2
    cy = (box.rect[1] + box.rect[3]) / 2
    lu = normalize(box.text)
    for w in native:
        if w.rect[0] <= cx <= w.rect[2] and w.rect[1] <= cy <= w.rect[3]:
            natif = normalize(w.text)
            if natif and (natif in lu or lu in natif):
                return True
    return False


# Part minimale des mots (3 caractères et plus) plus hauts que larges pour
# tenir le texte de l'image pour couché : l'OCR lit alors les mots un à un,
# mais l'ordre de lecture rebâti ligne par ligne les mélange (« Claire 12 34 /
# Martin 56 78 ») et plus rien n'est détecté.
_VERTICAL_MAJORITY = 0.5


def _mostly_vertical(boxes: list[OcrBox]) -> bool:
    mots = [b for b in boxes if len(b.text.strip()) >= 3]
    if not mots:
        return False
    debout = sum(1 for b in mots if (b.rect[3] - b.rect[1]) > (b.rect[2] - b.rect[0]))
    return debout / len(mots) > _VERTICAL_MAJORITY


def _unrotate(box: OcrBox, angle: int, size: tuple[int, int]) -> OcrBox:
    """Ramène une boîte lue dans l'image tournée de `angle` (sens
    trigonométrique, `Image.rotate(expand=True)`) dans l'image d'origine."""
    w, h = size
    x0, y0, x1, y1 = box.rect
    if angle == 90:      # (x, y) d'origine → (y, w - x)
        pts = [(w - y, x) for x, y in ((x0, y0), (x1, y1))]
    else:                # 270 : (x, y) d'origine → (h - y, x)
        pts = [(y, h - x) for x, y in ((x0, y0), (x1, y1))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return OcrBox(box.text, (min(xs), min(ys), max(xs), max(ys)), box.confidence)


def _score(boxes: list[OcrBox]) -> float:
    return sum(b.confidence * len(b.text.strip()) for b in boxes)


def _read_zone(ocr, image: Image.Image) -> tuple[list[OcrBox], int]:
    """Lit l'image ; si son texte est couché (image tournée dans la page, ou
    scan paysage rangé de travers), la relit redressée dans les deux sens et
    garde la lecture la plus nourrie. Renvoie les boîtes dans le repère de
    lecture (image redressée) et l'angle appliqué (0, 90 ou 270)."""
    boxes = ocr.read(image)
    if not _mostly_vertical(boxes):
        return boxes, 0
    best, best_angle, best_score = boxes, 0, _score(boxes)
    for angle in (90, 270):
        lues = ocr.read(image.rotate(angle, expand=True))
        if lues and not _mostly_vertical(lues) and _score(lues) > best_score:
            best, best_angle, best_score = lues, angle, _score(lues)
    return best, best_angle


def _zone_reads(page: "fitz.Page", ocr,
                native: list[WordBox]) -> list[list[tuple[OcrBox, OcrBox]]]:
    """Par zone d'image : couples (boîte dans le repère de lecture, boîte en
    coordonnées de page), sans les mots déjà lus dans la couche texte."""
    zones: list[list[tuple[OcrBox, OcrBox]]] = []
    vus: list[OcrBox] = []
    for zone in image_zones(page):
        image = _render(page, zone)
        lues, angle = _read_zone(ocr, image)
        couples = []
        for box in lues:
            if not box.text.strip():
                continue
            dans_image = _unrotate(box, angle, image.size) if angle else box
            sur_page = _to_page(dans_image, zone)
            if _covers_native_word(sur_page, native) or sur_page in vus:
                continue
            vus.append(sur_page)
            couples.append((box, sur_page))
        if couples:
            zones.append(couples)
    return zones


def read_images(page: "fitz.Page", ocr, native: list[WordBox]) -> list[OcrBox]:
    """Mots lus dans les images de la page, en coordonnées de page."""
    return [sur_page for couples in _zone_reads(page, ocr, native)
            for _lu, sur_page in couples]


def image_text(page: "fitz.Page", ocr, native: list[WordBox],
               page_index: int) -> PageText | None:
    """Couche texte des images de la page : chaque image est remise en ordre
    de lecture dans son propre repère (redressé si son texte est couché), puis
    chaque mot reprend sa boîte en coordonnées de page."""
    parts: list[str] = []
    words: list[WordBox] = []
    for couples in _zone_reads(page, ocr, native):
        vers_page = {(lu.text, lu.rect): sp.rect for lu, sp in couples}
        lu_page = page_from_boxes([lu for lu, _sp in couples], page_index)
        offset = sum(len(t) for t in parts) + (2 if parts else 0)
        if parts:
            parts.append("\n\n")
        parts.append(lu_page.text)
        words += [WordBox(w.text, vers_page[(w.text, w.rect)],
                          w.char_start + offset, w.char_end + offset)
                  for w in lu_page.words]
    if not words:
        return None
    return PageText(page_index, "".join(parts), words)


def with_page_text(pt: PageText, extra: PageText | None) -> PageText:
    """Ajoute à la couche texte de la page le texte lu dans ses images, après
    le texte natif et séparé de lui par une ligne vide."""
    if extra is None:
        return pt
    sep = "\n\n" if pt.text else ""
    offset = len(pt.text) + len(sep)
    words = pt.words + [WordBox(w.text, w.rect, w.char_start + offset,
                                w.char_end + offset) for w in extra.words]
    return PageText(pt.page_index, pt.text + sep + extra.text, words)
