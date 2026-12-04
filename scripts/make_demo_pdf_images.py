"""Génère le PDF de démonstration des images : exemples/note_dossier_capture_demo.pdf

    .venv/Scripts/python scripts/make_demo_pdf_images.py

Une note de suivi de dossier, PDF natif (texte sélectionnable), dans laquelle on
a collé la capture d'écran d'un e-mail : `exemples/capture_mail_demo.png`, la
démonstration du mode Image. C'est le cas courant d'une pièce collée dans un
compte rendu : les coordonnées de la capture ne sont pas dans la couche texte
du PDF, seul l'OCR des images les voit.

**Toutes les données sont fictives** et reprennent l'univers de
`clients_demo.csv` et de la capture (Ateliers Tanguy EURL, Delphine Salvatore,
Nantes).

Le PDF fait travailler :

- la couche texte : noms, téléphone et e-mail dans le corps de la note ;
- l'OCR des images : e-mail, téléphone, IBAN, SIRET lus dans la capture, puis
  effacés dans l'image seule (le reste de la capture reste lisible) ;
- la zone manuelle : la signature manuscrite et la pastille d'initiales de la
  capture, qu'aucune lecture ne détecte.

La page 2 (annexe) reprend les pièges relevés par la revue de l'écran PDF :

- un RIB scanné posé de travers (image tournée d'un quart de tour) : l'OCR doit
  le relire redressé pour y trouver le nom et l'IBAN ;
- un lien `mailto:` derrière l'adresse du comptable : la cible du lien est
  retirée avec l'adresse ;
- une note (annotation) dont le contenu et l'objet nomment une personne ;
- un bas de page rogné (hors de la zone visible) qui porte un téléphone : il
  n'apparaît pas à la revue et doit être détruit ;
- deux signets dont l'un nomme la gérante.
"""
import io
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

RACINE = Path(__file__).resolve().parent.parent
CAPTURE = RACINE / "exemples" / "capture_mail_demo.png"
SORTIE = RACINE / "exemples" / "note_dossier_capture_demo.pdf"

ENCRE = (0.11, 0.13, 0.16)
GRIS = (0.45, 0.48, 0.53)
ACCENT = (0.23, 0.38, 0.63)

NOTE = (
    "Suite à l'appel de Mme Delphine Salvatore, gérante des Ateliers Tanguy EURL, "
    "le 14 janvier 2025, le dossier d'adhésion passe au prélèvement automatique "
    "des cotisations. Mme Salvatore a transmis ses coordonnées bancaires par "
    "e-mail ; la capture du message est reproduite ci-dessous pour mémoire.\n\n"
    "Points de vigilance : vérifier la concordance entre le SIRET de la capture et "
    "celui de la fiche client, et rappeler M. Damien Lacroix, comptable de "
    "l'entreprise, pour confirmer la date du premier prélèvement. Contact interne "
    "sur ce dossier : Julien Morvan, 02 40 11 22 33, j.morvan@exemple-cabinet.fr."
)


def _police(taille: int):
    for nom in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"):
        for dossier in ("", "/usr/share/fonts/truetype/dejavu/",
                        "C:/Windows/Fonts/", "/Library/Fonts/",
                        "/usr/share/fonts/truetype/liberation/"):
            try:
                return ImageFont.truetype(dossier + nom, taille)
            except OSError:
                continue
    return ImageFont.load_default()


def rib_scanne() -> bytes:
    """Un relevé d'identité bancaire « scanné » : fond grisé, texte noir."""
    img = Image.new("RGB", (1100, 520), (246, 244, 238))
    d = ImageDraw.Draw(img)
    d.rectangle((10, 10, 1089, 509), outline=(90, 90, 90), width=3)
    titre, corps = _police(40), _police(32)
    d.text((40, 35), "Relevé d'identité bancaire", font=titre, fill=(20, 20, 20))
    lignes = [
        "Titulaire : Ateliers Tanguy EURL",
        "Représentée par Delphine Salvatore",
        "IBAN FR76 3000 4000 3123 4567 8901 138",
        "BIC BNPAFRPPXXX",
        "Domiciliation : Agence Nantes Graslin",
    ]
    for i, ligne in enumerate(lignes):
        d.text((40, 120 + 70 * i), ligne, font=corps, fill=(25, 25, 25))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


ANNEXE = (
    "Pièce jointe au dossier ADH-2025-0117 : le relevé d'identité bancaire "
    "transmis par Mme Delphine Salvatore. Le document a été numérisé de travers "
    "par le copieur de l'accueil ; il est reproduit tel quel ci-contre.\n\n"
    "Le premier prélèvement est fixé au 5 février 2025, après accord de "
    "M. Damien Lacroix, comptable de l'entreprise, joignable à "
    "d.lacroix@cabinet-lacroix.fr. Toute question sur ce dossier peut être "
    "adressée à Julien Morvan."
)


def annexe(doc: fitz.Document) -> None:
    page = doc.new_page()
    marge = 50
    page.insert_text((marge, 62), "Annexe : pièce justificative", fontname="hebo",
                     fontsize=15, color=ACCENT)
    page.insert_text((marge, 78), "Note de suivi ADH-2025-0117 (données fictives)",
                     fontsize=9, color=GRIS)
    page.draw_line((marge, 90), (595 - marge, 90), color=ACCENT, width=1.2)

    page.insert_textbox(fitz.Rect(marge, 105, 330, 420), ANNEXE, fontsize=10,
                        color=ENCRE, lineheight=1.35)
    # Lien mailto derrière l'adresse du comptable.
    for zone in page.search_for("d.lacroix@cabinet-lacroix.fr"):
        page.insert_link({"kind": fitz.LINK_URI, "from": zone,
                          "uri": "mailto:d.lacroix@cabinet-lacroix.fr"})

    # Le RIB, posé d'un quart de tour : 1100 x 520 px → 160 x 340 pt debout.
    zone = fitz.Rect(360, 105, 520, 443)
    page.insert_image(zone, stream=rib_scanne(), rotate=90)
    page.draw_rect(zone, color=(0.85, 0.87, 0.9), width=0.6)

    # Note de relecture : son texte n'est pas dans la page.
    note = page.add_text_annot((540, 110), "Vérifier l'IBAN avec Delphine Salvatore "
                               "avant le premier prélèvement.")
    note.set_info(title="Sophie Le Gall", subject="Rappel Delphine Salvatore")
    note.update()

    page.insert_text((marge, 842 - 40),
                     "Document de démonstration Anonymator : toutes les données "
                     "sont fictives.", fontsize=8, color=GRIS)
    # Bas de page rogné : écrit, puis sorti de la zone visible.
    page.insert_text((marge, 842 - 15), "Ligne directe de la gérante : 06 98 76 54 32",
                     fontsize=8, color=GRIS)
    page.set_cropbox(fitz.Rect(0, 0, 595, 842 - 30))


def construire() -> fitz.Document:
    doc = fitz.open()
    page = doc.new_page()                      # A4 portrait, 595 x 842 pt
    marge = 50

    page.insert_text((marge, 62), "Cabinet Exemple Conseil", fontname="hebo",
                     fontsize=15, color=ACCENT)
    page.insert_text((marge, 78), "Note de suivi de dossier (données fictives)",
                     fontsize=9, color=GRIS)
    page.draw_line((marge, 90), (595 - marge, 90), color=ACCENT, width=1.2)

    lignes = [
        ("Dossier", "ADH-2025-0117, Ateliers Tanguy EURL"),
        ("Date", "15 janvier 2025"),
        ("Rédactrice", "Sophie Le Gall, service adhérents"),
        ("Objet", "Mise en place du prélèvement automatique"),
    ]
    y = 112
    for libelle, valeur in lignes:
        page.insert_text((marge, y), libelle, fontname="hebo", fontsize=10, color=ENCRE)
        page.insert_text((marge + 90, y), valeur, fontsize=10, color=ENCRE)
        y += 16

    page.insert_textbox(fitz.Rect(marge, y + 8, 595 - marge, y + 150), NOTE,
                        fontsize=10, color=ENCRE, lineheight=1.35)

    # La capture : 1120 x 760 px, posée sur la largeur utile en gardant le ratio.
    largeur = 595 - 2 * marge
    hauteur = largeur * 760 / 1120
    haut = y + 165
    page.insert_text((marge, haut - 8), "Pièce : capture du message reçu",
                     fontname="heit", fontsize=9, color=GRIS)
    zone = fitz.Rect(marge, haut, marge + largeur, haut + hauteur)
    page.insert_image(zone, filename=str(CAPTURE))
    page.draw_rect(zone, color=(0.85, 0.87, 0.9), width=0.6)

    page.insert_text((marge, 842 - 40),
                     "Document de démonstration Anonymator : toutes les données "
                     "sont fictives.", fontsize=8, color=GRIS)

    annexe(doc)
    doc.set_toc([[1, "Note de suivi", 1],
                 [1, "Annexe : RIB de Delphine Salvatore", 2]])
    doc.set_metadata({
        "title": "Note de suivi ADH-2025-0117",
        "author": "Sophie Le Gall - Cabinet Exemple Conseil",
        "subject": "Prélèvement Ateliers Tanguy EURL (données fictives)",
        "keywords": "demo, données fictives, anonymisation, image",
        "creator": "Cabinet Exemple Conseil - modèle de note",
    })
    return doc


def main() -> None:
    doc = construire()
    doc.save(SORTIE, garbage=4, deflate=True)
    print(f"écrit : {SORTIE}")


if __name__ == "__main__":
    main()
