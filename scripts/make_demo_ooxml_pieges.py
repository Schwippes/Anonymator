"""Génère deux fichiers de démonstration « piégés » pour l'écran Fichier :

    .venv/Scripts/python scripts/make_demo_ooxml_pieges.py

- `exemples/bilan_commercial_demo.pptx` : une présentation avec un graphique
  dont les catégories sont des noms de commerciaux, un texte alternatif
  nominatif, des notes du présentateur et des propriétés de document ;
- `exemples/suivi_heures_demo.xlsx` : un classeur « une feuille par salarié »
  (onglets au nom des personnes), un tableau Excel, une feuille de synthèse dont
  les formules pointent vers les onglets nominatifs, un commentaire de cellule
  et une propriété personnalisée `_AuthorEmail`.

Ils servent aussi de contrôle manuel : après anonymisation, chaque fichier doit
s'ouvrir dans PowerPoint ou Excel sans demande de réparation, sans aucun nom en
clair (onglets, graphique, propriétés comprises).

**Toutes les données sont fictives** et reprennent l'univers de
`clients_demo.csv` (commerciaux Marchand, Delaunay, Ohayon, Kerbrat ; Ateliers
Tanguy EURL, Delphine Salvatore).
"""
from pathlib import Path

import openpyxl
from openpyxl.comments import Comment
from openpyxl.packaging.custom import StringProperty
from openpyxl.worksheet.table import Table, TableStyleInfo
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Inches, Pt

RACINE = Path(__file__).resolve().parent.parent
PPTX = RACINE / "exemples" / "bilan_commercial_demo.pptx"
XLSX = RACINE / "exemples" / "suivi_heures_demo.xlsx"

COMMERCIAUX = ["Pascal Marchand", "Sophie Delaunay", "Mehdi Ohayon",
               "Anne Kerbrat"]
CA = [5230.6, 4722.7, 4240.1, 1105.4]       # k€, fictif


def make_pptx() -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    titre = prs.slides.add_slide(prs.slide_layouts[0])
    titre.shapes.title.text = "Bilan commercial 2025"
    titre.placeholders[1].text = ("Préparé par Sophie Delaunay "
                                  "(sophie.delaunay@cap-demo.fr)")

    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Chiffre d'affaires par commercial"
    data = CategoryChartData()
    data.categories = COMMERCIAUX
    data.add_series("CA 2025 (k€)", CA)
    frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.6),
        Inches(11.3), Inches(5.4), data)
    chart = frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.has_title = True
    chart.chart_title.text_frame.text = "Meilleure progression : Mehdi Ohayon"
    # Texte alternatif nominatif : lu par les lecteurs d'écran, jamais affiché.
    frame._element.nvGraphicFramePr.cNvPr.set(
        "descr", "Graphique du CA de Pascal Marchand, Sophie Delaunay, "
                 "Mehdi Ohayon et Anne Kerbrat")

    notes = slide.notes_slide.notes_text_frame
    notes.text = ("Rappeler que Delphine Salvatore (Ateliers Tanguy EURL, "
                  "05 32 14 79 60) a demandé un geste commercial.")
    for p in notes.paragraphs:
        for r in p.runs:
            r.font.size = Pt(12)

    props = prs.core_properties
    props.author = "Sophie Delaunay"
    props.last_modified_by = "Pascal Marchand"
    props.title = "Bilan commercial 2025 - Sophie Delaunay"
    prs.save(PPTX)


def make_xlsx() -> None:
    wb = openpyxl.Workbook()
    synthese = wb.active
    synthese.title = "Synthèse"
    synthese.append(["Salarié", "Heures janvier", "Heures février"])

    heures = {
        "Delphine Salvatore": [(151.67, 140.0), "Temps partiel thérapeutique"],
        "Pascal Marchand": [(160.0, 158.5), ""],
        "Anne Kerbrat": [(151.67, 151.67), "Joignable au 06 12 45 78 90"],
    }
    for i, (nom, ((jan, fev), remarque)) in enumerate(heures.items(), start=2):
        ws = wb.create_sheet(nom)
        ws.append(["Mois", "Heures", "Remarque"])
        ws.append(["Janvier", jan, remarque])
        ws.append(["Février", fev, ""])
        ws.add_table(Table(
            displayName=f"Heures{i - 1}", ref="A1:C3",
            tableStyleInfo=TableStyleInfo(name="TableStyleMedium2",
                                          showRowStripes=True)))
        for col, width in zip("ABC", (12, 10, 34)):
            ws.column_dimensions[col].width = width
        # Formules qui pointent vers l'onglet nominatif : elles doivent suivre
        # le renommage de la feuille.
        synthese.cell(row=i, column=1, value=nom)
        synthese.cell(row=i, column=2, value=f"='{nom}'!B2")
        synthese.cell(row=i, column=3, value=f"='{nom}'!B3")

    # Tableau Excel dont un intitulé est nominatif (tableau croisé à plat).
    croise = wb.create_sheet("Astreintes")
    croise.append(["Semaine", "Delphine Salvatore", "Pascal Marchand"])
    croise.append(["S01", 2, 0])
    croise.append(["S02", 0, 3])
    croise.add_table(Table(displayName="Astreintes", ref="A1:C3"))

    synthese["A1"].comment = Comment(
        "Chiffres validés par Anne Kerbrat (anne.kerbrat@cap-demo.fr)",
        "Anne Kerbrat")
    for col, width in zip("ABC", (22, 16, 16)):
        synthese.column_dimensions[col].width = width

    wb.properties.creator = "Anne Kerbrat"
    wb.properties.title = "Suivi des heures - équipe commerciale"
    wb.custom_doc_props.append(
        StringProperty(name="_AuthorEmail", value="anne.kerbrat@cap-demo.fr"))
    wb.custom_doc_props.append(
        StringProperty(name="_AuthorEmailDisplayName", value="Anne Kerbrat"))
    wb.save(XLSX)


if __name__ == "__main__":
    make_pptx()
    make_xlsx()
    print(f"Écrit : {PPTX.relative_to(RACINE)}, {XLSX.relative_to(RACINE)}")
