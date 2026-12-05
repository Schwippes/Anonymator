"""Génère `exemples/FS_Ateliers_Tanguy_EURL_plan_de_recolte_demo.docx`.

Une spécification fonctionnelle factice qui reproduit les pièges relevés le
5 décembre 2026 sur un document réel (faux positifs en masse) :

- un sommaire Word (champ TOC) : titre, tabulation, numéro de page, liens
  vers des signets « _Toc… » ; le titre collé au numéro (« Principe3 ») était
  pris pour un mot de passe, le signet aussi ;
- des noms de fichiers d'export (« Adh_PADE_26062.txt ») pris pour des mots
  de passe ;
- « L'utilisateur / chef de plaine » : « / » pris pour un identifiant ;
- des pronoms et des fonctions (« Il », « Rédacteur », « adhérent », « le chef
  de plaine ») que le modèle prend pour des personnes ;
- « Table des matières » prise pour une organisation.

Et, à côté, les vraies données qui doivent rester masquées : rédactrice,
e-mail, téléphone, identifiant, mot de passe, un nom sur deux lignes (saut de
ligne manuel) et le nom de la société, repris dans le nom du fichier pour
le masquage du nom du fichier produit.

    .venv/Scripts/python scripts/make_demo_faux_positifs.py

**Toutes les données sont fictives** (univers Ateliers Tanguy EURL des
autres exemples).
"""
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

EX = Path(__file__).resolve().parent.parent / "exemples"
NOM = "FS_Ateliers_Tanguy_EURL_plan_de_recolte_demo.docx"

TITRES = [("1. Principe", 3), ("2. Fonctionnement", 4), ("3. Duplication", 5),
          ("4. Ecrans", 6), ("5. Impression", 7)]


def _run(p, text=None, *, tab=False, instr=None, fld=None, br=False):
    r = etree.SubElement(p, qn("w:r"))
    if fld:
        etree.SubElement(r, qn("w:fldChar")).set(qn("w:fldCharType"), fld)
    if instr:
        t = etree.SubElement(r, qn("w:instrText"))
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = instr
    if tab:
        etree.SubElement(r, qn("w:tab"))
    if br:
        etree.SubElement(r, qn("w:br"))
    if text is not None:
        t = etree.SubElement(r, qn("w:t"))
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = text
    return r


def _sommaire(doc) -> None:
    doc.add_paragraph("Table des matières", style="TOC Heading"
                      if "TOC Heading" in [s.name for s in doc.styles]
                      else None)
    for n, (titre, page) in enumerate(TITRES):
        signet = f"_Toc19552371{n}"
        p = doc.add_paragraph()._p
        if n == 0:
            _run(p, fld="begin"); _run(p, instr=' TOC \\o "1-3" \\h \\z \\u ')
            _run(p, fld="separate")
        _run(p, fld="begin"); _run(p, instr=f' HYPERLINK \\l "{signet}" ')
        _run(p, fld="separate")
        _run(p, titre)
        _run(p, tab=True)
        _run(p, fld="begin"); _run(p, instr=f" PAGEREF {signet} \\h ")
        _run(p, fld="separate"); _run(p, str(page)); _run(p, fld="end")
        _run(p, fld="end")
        if n == len(TITRES) - 1:
            _run(p, fld="end")


def _titre(doc, texte: str, n: int) -> None:
    h = doc.add_heading(texte, 1)._p
    debut = etree.Element(qn("w:bookmarkStart"))
    debut.set(qn("w:id"), str(n)); debut.set(qn("w:name"), f"_Toc19552371{n}")
    fin = etree.Element(qn("w:bookmarkEnd")); fin.set(qn("w:id"), str(n))
    h.insert(1, debut); h.append(fin)


def generer(path: Path) -> None:
    doc = Document()
    doc.add_heading("FS – Gestion des parcelles – Plan de récolte", 0)
    doc.add_paragraph("Rédacteur : Delphine Salvatore — "
                      "delphine.salvatore@ateliers-tanguy-demo.fr — 05 32 14 79 60")
    doc.add_paragraph("Client : Ateliers Tanguy EURL")
    _sommaire(doc)

    _titre(doc, TITRES[0][0], 0)
    doc.add_paragraph("Le plan de travail est l'interface principale du chef de "
                      "plaine pour préparer la campagne. Il ordonne les coupes "
                      "de chaque adhérent.")
    doc.add_paragraph("L'utilisateur / chef de plaine choisit les parcelles à "
                      "récolter, puis Le chef de plaine valide le plan.")
    _titre(doc, TITRES[1][0], 1)
    doc.add_paragraph("Fichiers produits pour chaque plan de récolte :")
    doc.add_paragraph("Adh_PADE_26062.txt > Plan Andainage", style="List Bullet")
    doc.add_paragraph("Adh_PRDE_26062.txt > Plan Récolte", style="List Bullet")
    doc.add_paragraph("Utilisateur ayant généré l'export.", style="List Bullet")
    _titre(doc, TITRES[2][0], 2)
    doc.add_paragraph("Rédacteur et Utilisateur sont deux rôles distincts : "
                      "l'adhérent ne voit que ses parcelles.")
    _titre(doc, TITRES[3][0], 3)
    p = doc.add_paragraph()._p
    _run(p, "Référent terrain : Pierre"); _run(p, br=True); _run(p, "Marchand")
    _titre(doc, TITRES[4][0], 4)
    doc.add_paragraph("Accès de test : identifiant : d.salvatore44 ; "
                      "mot de passe : Rec0lte!2026")

    doc.core_properties.author = "Delphine Salvatore"
    doc.core_properties.title = "FS Plan de récolte — Ateliers Tanguy EURL"
    doc.save(str(path))


if __name__ == "__main__":
    generer(EX / NOM)
    print("Écrit :", EX / NOM)
