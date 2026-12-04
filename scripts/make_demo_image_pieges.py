"""Génère trois images de démonstration « piégées » pour l'écran Image :

    .venv/Scripts/python scripts/make_demo_image_pieges.py

À partir de `exemples/capture_mail_demo.png` :

- `exemples/photo_ecran_demo.jpg` : la capture photographiée de travers,
  penchée de 5° et rangée à l'envers, sans tag d'orientation pour la redresser,
  avec un auteur, une position GPS, un XMP et un commentaire nominatifs ;
- `exemples/capture_gommee_demo.png` : la capture dont la ligne du
  destinataire a été « gommée » (pixels transparents qui gardent leur couleur) ;
- `exemples/scan_2pages_demo.tif` : un TIFF de deux pages, qui doit être refusé.

Ils servent de contrôle manuel (mémo des points de contrôle, module Image).
**Toutes les données sont fictives** (univers de `clients_demo.csv`).
"""
from pathlib import Path

import numpy as np
from PIL import Image

RACINE = Path(__file__).resolve().parent.parent
EXEMPLES = RACINE / "exemples"
SOURCE = EXEMPLES / "capture_mail_demo.png"

XMP = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
       b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
       b'<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/">'
       b'<dc:creator>Delphine Salvatore</dc:creator></rdf:Description>'
       b'</rdf:RDF></x:xmpmeta>')


def photo_ecran(capture: Image.Image) -> None:
    penchee = capture.rotate(5, expand=True, fillcolor=(214, 210, 200),
                             resample=Image.BICUBIC)
    a_l_envers = penchee.rotate(180)
    exif = Image.Exif()
    exif[0x013B] = "Delphine Salvatore"                 # Artist
    exif[0x010F] = "Telephone de Delphine Salvatore"    # Make
    gps = exif.get_ifd(0x8825)
    gps.update({1: "N", 2: (47.0, 13.0, 5.0), 3: "W", 4: (1.0, 33.0, 12.0)})
    a_l_envers.save(EXEMPLES / "photo_ecran_demo.jpg", quality=92, exif=exif,
                    xmp=XMP, comment=b"Photo prise par Delphine Salvatore")


def capture_gommee(capture: Image.Image) -> None:
    rgba = np.array(capture.convert("RGBA"))
    rgba[105:140, 780:1060, 3] = 0       # « À : compta@exemple-cabinet.fr »
    Image.fromarray(rgba).save(EXEMPLES / "capture_gommee_demo.png")


def scan_deux_pages(capture: Image.Image) -> None:
    page2 = Image.new("RGB", capture.size, "white")
    capture.save(EXEMPLES / "scan_2pages_demo.tif", save_all=True,
                 append_images=[page2], compression="tiff_lzw")


if __name__ == "__main__":
    capture = Image.open(SOURCE).convert("RGB")
    photo_ecran(capture)
    capture_gommee(capture)
    scan_deux_pages(capture)
    print("Images écrites dans", EXEMPLES)
