# anonymator/files/pdf/extract.py
from pathlib import Path
import fitz

from anonymator.files.textlayer import WordBox, PageText  # noqa: F401

MIN_CHARS_PER_PAGE = 10   # < ce seuil de caractères extractibles / page → scanné


class ScannedPdfNotSupported(Exception):
    pass


class EncryptedPdfError(Exception):
    pass


class CorruptPdfError(Exception):
    pass


def open_document(path: Path) -> "fitz.Document":
    """Ouvre le PDF, calques masqués rendus visibles (cf. `show_all_layers`).

    Toute la chaîne passe par ici (aperçu, analyse, caviardage) : ce que
    l'utilisateur voit à la revue est exactement ce qui est analysé puis écrit."""
    try:
        doc = fitz.open(str(path))
    except Exception as exc:   # noqa: BLE001 — traduit en erreur métier claire
        raise CorruptPdfError("Fichier PDF illisible ou endommagé") from exc
    if doc.needs_pass:
        doc.close()
        raise EncryptedPdfError("PDF protégé par mot de passe : non supporté")
    show_all_layers(doc)
    return doc


def show_all_layers(doc: "fitz.Document") -> int:
    """Rend visibles les calques (contenu optionnel) masqués et renvoie leur
    nombre.

    Le texte d'un calque masqué n'est ni extrait ni affiché : il échappait donc à
    la détection comme à la revue, puis sortait intact du fichier caviardé, où
    n'importe quel lecteur le réaffiche d'un clic. Tout montrer fait passer ce
    contenu par le chemin commun ; le document produit garde les calques
    visibles, comme à l'aperçu."""
    try:
        configs = doc.layer_ui_configs() or []
    except Exception:   # noqa: BLE001 — pas de contenu optionnel lisible
        return 0
    masques = [c for c in configs if c.get("type") != "label" and not c.get("on")]
    for c in masques:
        doc.set_layer_ui_config(c["number"], action=0)   # 0 : allumer
    if masques:
        # L'état en mémoire ne s'écrit pas à l'enregistrement : la configuration
        # par défaut du fichier est corrigée à la main, sans quoi le document
        # produit rouvrirait ces calques masqués.
        cat = doc.pdf_catalog()
        if doc.xref_get_key(cat, "OCProperties/D/OFF")[0] != "null":
            doc.xref_set_key(cat, "OCProperties/D/OFF", "[]")
    return len(masques)


SCAN_MIN_IMAGE_COVERAGE = 0.30   # part de la page couverte par des images
SCAN_MAX_TEXT_CHARS = 200        # texte « faible » : tampon, numérotation ajoutée
# Courbes de Bézier au-delà desquelles une page sans texte est tenue pour du
# texte vectorisé (glyphes convertis en tracés) : « Jean Dupont » en compte
# environ 70, un tableau ou un cadre aucun (traits et rectangles seulement).
SCAN_MIN_VECTOR_CURVES = 40
# Sur une page qui a aussi du vrai texte (un simple pied de page suffit), on
# compte les tracés de la taille d'un caractère : un glyphe vectorisé est un
# petit tracé plein, courbé. Au-delà de ce nombre (une à deux lignes de texte),
# la page est tenue pour vectorisée. Un logo ou un tableau n'en approche pas.
SCAN_MIN_VECTOR_GLYPHS = 40
VECTOR_GLYPH_MAX_SIDE = 40.0
# Part de texte invisible (mode de rendu 3) au-delà de laquelle la page est la
# couche OCR d'un scan « interrogeable » (copieur, scanner) : le texte qu'on y
# lit n'est pas celui qu'on voit, une erreur de lecture du copieur laisse le
# vrai nom visible sur l'image.
SCAN_MIN_INVISIBLE_RATIO = 0.5


def _image_coverage(page: "fitz.Page") -> float:
    """Part de la surface de la page couverte par des images affichées
    (images en ligne comprises), plafonnée à 1."""
    aire = page.rect.width * page.rect.height
    if aire <= 0:
        return 0.0
    total = 0.0
    for info in page.get_image_info():
        r = fitz.Rect(info["bbox"]) & page.rect
        if not r.is_empty:
            total += r.width * r.height
    return min(total / aire, 1.0)


def _vector_curves(page: "fitz.Page") -> int:
    """Nombre de courbes de Bézier dessinées sur la page."""
    return sum(1 for path in page.get_drawings()
               for item in path["items"] if item[0] == "c")


def _vector_glyphs(page: "fitz.Page") -> int:
    """Nombre de tracés pleins et courbés de la taille d'un caractère."""
    n = 0
    for path in page.get_cdrawings():
        if path.get("fill") is None:
            continue
        x0, y0, x1, y1 = path["rect"]
        if x1 - x0 > VECTOR_GLYPH_MAX_SIDE or y1 - y0 > VECTOR_GLYPH_MAX_SIDE:
            continue
        if any(item[0] == "c" for item in path["items"]):
            n += 1
    return n


def _invisible_ratio(page: "fitz.Page") -> float:
    """Part des caractères de la page écrits en texte invisible."""
    total = invisibles = 0
    for span in page.get_texttrace():
        n = len(span["chars"])
        total += n
        if span["type"] == 3:
            invisibles += n
    return invisibles / total if total else 0.0


def _is_scanned_page(page: "fitz.Page") -> bool:
    """Page sans texte exploitable : une image sans texte, une image couvrant
    une large part de la page avec un texte faible (tampon ou numérotation
    ajoutés), du texte vectorisé (glyphes dessinés, sans couche texte :
    l'extraction n'y voit rien, le caviardage n'y touche pas), ou un scan dont
    le texte n'est qu'une couche OCR invisible."""
    n_texte = len(page.get_text().strip())
    couverture = _image_coverage(page)
    if n_texte < MIN_CHARS_PER_PAGE:
        return couverture > 0 or _vector_curves(page) >= SCAN_MIN_VECTOR_CURVES
    if _invisible_ratio(page) >= SCAN_MIN_INVISIBLE_RATIO:
        return True
    if couverture >= SCAN_MIN_IMAGE_COVERAGE and n_texte < SCAN_MAX_TEXT_CHARS:
        return True
    # Le corps vectorisé passait dès qu'un vrai pied de page dépassait le seuil
    # de texte : « Page 1 sur 1 » suffisait à laisser sortir tout le reste.
    return _vector_glyphs(page) >= SCAN_MIN_VECTOR_GLYPHS


def ensure_native(doc: "fitz.Document") -> None:
    """Lève ScannedPdfNotSupported si aucune page n'a de couche texte, ou si
    une page est scannée (PDF mixte : son contenu sortirait sans masquage)."""
    natives, scannees = 0, []
    for i, page in enumerate(doc):
        if _is_scanned_page(page):
            scannees.append(i + 1)
        elif len(page.get_text().strip()) >= MIN_CHARS_PER_PAGE:
            natives += 1
    if natives == 0:
        raise ScannedPdfNotSupported(
            "PDF scanné ou en texte vectorisé, sans texte exploitable (un scan "
            "« interrogeable », à couche de texte invisible, en fait partie). La reconnaissance "
            "de texte (OCR) des pages scannées n'est pas supportée pour l'instant. "
            "Enregistrez les pages en image et traitez-les avec l'écran Image.")
    if scannees:
        pages = ", ".join(str(p) for p in scannees)
        raise ScannedPdfNotSupported(
            f"PDF mixte : page(s) {pages} scannée(s) ou en texte vectorisé, sans texte "
            "exploitable (un scan « interrogeable », dont le texte n'est qu'une "
            "couche OCR invisible, en fait partie). Leur contenu ne serait pas "
            "masqué. "
            "Enregistrez ces pages en image et traitez-les avec l'écran Image, ou "
            "fournissez un PDF entièrement texte.")


def _block_is_vertical(block_words) -> bool:
    """Vrai si les mots (≥2 car.) du bloc sont majoritairement plus hauts
    que larges — signe d'un texte de marge pivoté."""
    votes = total = 0
    for x0, y0, x1, y1, text, *_ in block_words:
        if len(text) < 2:
            continue
        total += 1
        if (y1 - y0) > (x1 - x0):
            votes += 1
    return total > 0 and votes * 2 > total


def _ordered_words(words):
    """Regroupe par bloc, ordonne les blocs horizontaux haut→bas/gauche→droite,
    relègue les blocs verticaux en fin, conserve (ligne, mot) dans chaque bloc."""
    blocks: dict[int, list] = {}
    for w in words:
        blocks.setdefault(w[5], []).append(w)
    horizontal, vertical = [], []
    for bw in blocks.values():
        y0 = min(w[1] for w in bw)
        x0 = min(w[0] for w in bw)
        (vertical if _block_is_vertical(bw) else horizontal).append((y0, x0, bw))
    horizontal.sort(key=lambda e: (round(e[0] / 10) * 10, e[1]))
    vertical.sort(key=lambda e: (e[1], e[0]))
    ordered: list = []
    for _y, _x, bw in horizontal + vertical:
        ordered.extend(sorted(bw, key=lambda w: (w[6], w[7])))
    return ordered


def extract_page(page: "fitz.Page", page_index: int) -> PageText:
    """Reconstruit le texte plat en ordre de lecture + une WordBox par mot."""
    ordered = _ordered_words(page.get_text("words"))  # (x0,y0,x1,y1,mot,bloc,ligne,n°)
    parts: list[str] = []
    boxes: list[WordBox] = []
    cursor = 0
    prev_line: tuple[int, int] | None = None
    for x0, y0, x1, y1, text, block, line, _wno in ordered:
        line_key = (block, line)
        if prev_line is not None and line_key != prev_line:
            parts.append("\n"); cursor += 1
        elif parts:
            parts.append(" "); cursor += 1
        start = cursor
        parts.append(text); cursor += len(text)
        boxes.append(WordBox(text, (x0, y0, x1, y1), start, cursor))
        prev_line = line_key
    return PageText(page_index, "".join(parts), boxes)


def extract_pages(doc: "fitz.Document") -> list[PageText]:
    return [extract_page(page, i) for i, page in enumerate(doc)]
