import pytest
from PIL import Image
from anonymator.files.image import image_io


def test_formats_supportes_contient_les_extensions_attendues():
    assert ".png" in image_io.SUPPORTED_SUFFIXES
    assert ".jpg" in image_io.SUPPORTED_SUFFIXES
    assert ".heic" not in image_io.SUPPORTED_SUFFIXES


def test_format_non_supporte_leve_une_erreur_metier(tmp_path):
    p = tmp_path / "photo.heic"
    p.write_bytes(b"pas une image")
    with pytest.raises(image_io.UnsupportedImageFormat):
        image_io.load_image(p)


def test_fichier_corrompu_leve_une_erreur_metier(tmp_path):
    p = tmp_path / "casse.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\n corrompu")
    with pytest.raises(image_io.CorruptImageError):
        image_io.load_image(p)


def test_chargement_rend_une_image_rgb(tmp_path):
    p = tmp_path / "gris.png"
    Image.new("L", (10, 10), 128).save(p)
    assert image_io.load_image(p).mode == "RGB"


def test_orientation_exif_est_appliquee_avant_la_purge(tmp_path):
    # Orientation=6 => rotation de 90° ; une image 20x10 doit ressortir 10x20.
    p = tmp_path / "tournee.jpg"
    img = Image.new("RGB", (20, 10), (10, 20, 30))
    exif = img.getexif()
    exif[274] = 6                      # 274 = tag Orientation
    img.save(p, exif=exif)
    loaded = image_io.load_image(p)
    assert loaded.size == (10, 20)


def test_une_image_animee_est_refusee(tmp_path):
    """Seule la première vue serait anonymisée : les autres disparaissaient
    de la sortie sans que l'utilisateur le voie."""
    p = tmp_path / "anime.webp"
    v1 = Image.new("RGB", (10, 10), (255, 0, 0))
    v2 = Image.new("RGB", (10, 10), (0, 0, 255))
    v1.save(p, save_all=True, append_images=[v2], duration=100, loop=0)
    with pytest.raises(image_io.UnsupportedImageFormat, match="2 pages"):
        image_io.load_image(p)


def test_un_tiff_de_plusieurs_pages_est_refuse(tmp_path):
    p = tmp_path / "scan.tif"
    Image.new("RGB", (10, 10), "white").save(
        p, save_all=True, append_images=[Image.new("RGB", (10, 10), "black")])
    with pytest.raises(image_io.UnsupportedImageFormat, match="plusieurs|pages"):
        image_io.load_image(p)


def test_les_pixels_transparents_restent_invisibles(tmp_path):
    """Une zone effacée à la gomme garde ses couleurs sous un alpha nul : la
    conversion en RGB les rendait visibles dans l'aperçu et la sortie."""
    p = tmp_path / "gomme.png"
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))     # noir, transparent
    img.save(p)
    assert image_io.load_image(p).getpixel((5, 5)) == (255, 255, 255)


def test_un_tiff_tronque_est_signale_illisible(tmp_path):
    p = tmp_path / "tronque.tif"
    Image.new("RGB", (50, 50), "white").save(p)
    p.write_bytes(p.read_bytes()[:20])
    with pytest.raises(image_io.CorruptImageError):
        image_io.load_image(p)


def test_une_image_geante_est_refusee_proprement(tmp_path, monkeypatch):
    p = tmp_path / "grande.png"
    Image.new("RGB", (100, 100), "white").save(p)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)   # 2x dépassé
    with pytest.raises(image_io.CorruptImageError, match="trop grande"):
        image_io.load_image(p)


def test_enregistrement_ne_conserve_aucune_metadonnee(tmp_path):
    src = tmp_path / "avec_exif.jpg"
    img = Image.new("RGB", (10, 10), (1, 2, 3))
    exif = img.getexif()
    exif[271] = "MarqueAppareil"       # 271 = Make
    img.save(src, exif=exif)
    out = tmp_path / "sortie.jpg"
    image_io.save_image(image_io.load_image(src), out)
    assert dict(Image.open(out).getexif()) == {}

