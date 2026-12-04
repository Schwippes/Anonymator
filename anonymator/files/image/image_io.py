# anonymator/files/image/image_io.py
"""Entrées/sorties image : décodage, orientation, purge des métadonnées, plus
l'orchestration analyse/caviardage — miroir de `files/pdf/pdf_io.py`.

Les primitives de bas niveau (`load_image`, `strip_metadata`, `save_image`) ne
connaissent ni le NER ni le référentiel : uniquement les pixels."""
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from anonymator.core.chunking import detect_long
from anonymator.files.image.orientation import page_upright
from anonymator.files.image.redact import redact_image
from anonymator.files.textlayer import PageScan, propagate_across_pages
from anonymator.ner import NerDetector
from anonymator.output_naming import anonymized_path
from anonymator.referential import Referential

Rect = tuple[float, float, float, float]

SUPPORTED_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"})


class UnsupportedImageFormat(Exception):
    pass


class CorruptImageError(Exception):
    pass


def load_image(path: Path) -> Image.Image:
    """Décode l'image, applique l'orientation EXIF et normalise en RGB.

    L'orientation est APPLIQUÉE ici, avant toute purge : purger d'abord ferait
    ressortir l'image tournée, puisque le visualiseur n'aurait plus le tag pour
    la redresser.

    La transparence est aplatie sur fond blanc, comme l'affiche une visionneuse :
    sans cela, la conversion en RGB rendait visibles les couleurs cachées sous
    les pixels transparents (une zone effacée à la gomme réapparaissait).

    Une image à plusieurs pages (TIFF de scanner, image animée) est refusée :
    seule la première serait anonymisée, les autres disparaîtraient de la
    sortie sans que l'utilisateur le voie."""
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise UnsupportedImageFormat(
            f"Format non supporté : {path.suffix}. "
            f"Formats acceptés : {', '.join(sorted(SUPPORTED_SUFFIXES))}")
    try:
        img = Image.open(path)
        img.load()
        frames = getattr(img, "n_frames", 1)
    except Image.DecompressionBombError as exc:
        raise CorruptImageError(
            "Image trop grande pour être traitée sans risque "
            "(plus de 180 millions de pixels)") from exc
    except (UnidentifiedImageError, OSError, ValueError, TypeError,
            SyntaxError, EOFError) as exc:
        # Pillow lève selon le format OSError, mais aussi TypeError (TIFF
        # tronqué), SyntaxError ou EOFError : tous valent « illisible ».
        raise CorruptImageError("Image illisible ou endommagée") from exc
    if frames > 1:
        raise UnsupportedImageFormat(
            f"Cette image contient {frames} pages ou vues : seule la "
            "première serait anonymisée et les autres perdues. Enregistrez "
            "chaque page dans un fichier séparé, puis anonymisez-les une à une.")
    return _flatten(ImageOps.exif_transpose(img))


def _flatten(img: Image.Image) -> Image.Image:
    """RGB opaque ; la transparence est posée sur fond blanc."""
    if "A" in img.mode or "transparency" in img.info:
        rgba = img.convert("RGBA")
        fond = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(fond, rgba).convert("RGB")
    return img.convert("RGB")


def strip_metadata(img: Image.Image) -> Image.Image:
    """Rend une copie ne portant que les pixels : ni EXIF, ni ICC, ni commentaire.

    On reconstruit l'image depuis son tampon brut — recopier l'objet Pillow
    traînerait son dictionnaire `info`."""
    return Image.frombytes(img.mode, img.size, img.tobytes())


def save_image(img: Image.Image, out_path: Path) -> Path:
    """Écrit l'image sans aucune métadonnée. L'original n'est jamais modifié."""
    clean = strip_metadata(img)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean.save(out_path)
    return out_path


# --- orchestration (miroir de pdf_io.scan_pdf / anonymize_pdf_redact) ---

def scan_image(path: Path, ocr, ner: NerDetector,
               ref: Referential) -> list[PageScan]:
    """Lit l'image, reconstruit sa couche de texte et y détecte les entités.

    L'image est relue redressée si son texte est couché ou à l'envers (cf.
    `orientation`). Rend une liste d'une seule page, pour que la session de
    revue spatiale — écrite pour le PDF multi-pages — s'applique sans cas
    particulier.

    Lève UnsupportedImageFormat / CorruptImageError."""
    img = load_image(path)
    page = page_upright(ocr, img)
    entities = detect_long(page.text, ner, ref)
    # Une valeur reconnue une fois est cherchée partout dans l'image : GLiNER
    # ne voit pas toujours un nom à chacune de ses apparitions.
    entities = propagate_across_pages([page], [entities])[0]
    return [PageScan(page.page_index, page.text, page.words, entities)]


def anonymize_image_redact(path: Path, rects: list[Rect], output_dir: Path,
                           when: datetime) -> Path:
    """Caviarde les rectangles retenus, purge les métadonnées, enregistre.
    L'original n'est jamais modifié."""
    img = load_image(path)
    out = anonymized_path(path, output_dir, when)
    return save_image(redact_image(img, rects), out)
