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
"""
from pathlib import Path

import fitz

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
