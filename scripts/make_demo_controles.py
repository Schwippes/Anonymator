"""Génère les fichiers d'exemple des points du mémo de contrôle qui n'en
avaient pas encore. Chaque point à tester du mémo nomme ainsi un fichier de
`exemples/` :

    .venv/Scripts/python scripts/make_demo_controles.py

Texte
- `texte_suite_demo.txt` : texte_demo.txt suivi de phrases qui reprennent un
  nom déjà vu et posent un homonyme (même nom, même numéro ; « Martin » seul) ;
- `reponse_ia_demo.txt` : la réponse d'IA à coller dans « Réponse de l'IA » ;
- `texte_balises_demo.txt` : un texte qui contient déjà des balises ;
- `texte_nom_seul_demo.txt` : une personne citée en entier puis par son seul
  nom de famille (début de phrase, « M. Martin », milieu de phrase,
  capitales), plus un « martin-pêcheur » qui doit rester en clair ;
- `texte_bic_demo.txt` : des BIC annoncés par « BIC » ou « SWIFT », et des
  mots en capitales qui ont la forme d'un BIC (« VIREMENT », « PAIEMENT »)
  et doivent rester lisibles.

Fichier
- `clients_unicode_demo.txt` : clients_demo.xlsx exporté comme le fait Excel
  en « Texte Unicode » (UTF-16 avec BOM, tabulations) ;
- `clients_binaire_demo.csv` : un classeur .xlsx renommé en .csv (à refuser) ;
- `suivi_heures_endommage_demo.xlsx` : un classeur tronqué (à refuser) ;
- `compte_rendu_revisions_demo.docx` : un document Word avec modifications
  suivies, un commentaire et des propriétés nominatives ;
- `synthese_tcd_demo.xlsx` : un classeur avec un tableau croisé dynamique dont
  le cache garde les lignes source.

PDF
- `pdf_scan_interrogeable_demo.pdf`, `pdf_texte_vectorise_demo.pdf`,
  `pdf_mixte_demo.pdf`, `pdf_protege_demo.pdf` (mot de passe : demo),
  `pdf_endommage_demo.pdf` : les PDF à refuser ;
- `pdf_elements_caches_demo.pdf` : une page avec tout ce que le caviardage
  retire sans revue (pièces jointes, tampon, JavaScript, texte alternatif,
  vignette) et un calque masqué.

Réglages
- `facture_tva_demo.txt` : un texte avec un n° de TVA intracommunautaire, type
  qui manquait dans la liste des Réglages ;
- `preferences_abimees_demo.json` et `regles_abimees_demo.json` : des
  fichiers de réglages tronqués comme par une coupure pendant l'enregistrement,
  à copier dans le dossier `.anonymator` de l'utilisateur.

Image
- `image_geante_demo.png` (plus de 180 millions de pixels),
  `capture_mail_demo.gif` (format hors liste), `image_endommagee_demo.png` :
  les images à refuser.

**Toutes les données sont fictives** et reprennent l'univers des autres
exemples (Claire Martin, Hugo Dupont, Delphine Salvatore, Anne Kerbrat…).
"""
import io
import zipfile
from pathlib import Path

import fitz
import openpyxl
from docx import Document
from docx.oxml.ns import qn
from lxml import etree
from PIL import Image, ImageDraw, ImageFont

RACINE = Path(__file__).resolve().parent.parent
EX = RACINE / "exemples"

REPONSE_IA = ("Bonjour, j'ai bien noté que [PERSONNE_1] a emménagé au "
              "[ADRESSE_1]. [Personne_1] attend un rappel. Je propose que "
              "[PERSONNE_2] la rappelle au [TEL_2] 🙂. La personne 1 sur 3 du "
              "dossier reste à contacter.")

TEXTE_NOM_SEUL = (
    "Claire Martin a signé le bail de l'appartement le 3 mars.\n"
    "Martin a rendu l'état des lieux le lendemain.\n"
    "Le gardien a remis le badge à M. Martin, faute de mieux.\n"
    "Le dossier de Martin est désormais complet.\n"
    "Sur la boîte aux lettres, l'étiquette indique MARTIN.\n"
    "Depuis la fenêtre, on voit un martin-pêcheur sur la rivière.\n")

TEXTE_BIC = (
    "OBJET : VIREMENT EN ATTENTE DE PAIEMENT\n"
    "Compte de Hugo Dupont : FR76 3000 4028 3700 0123 4567 873, "
    "BIC EXEMFRPPXXX.\n"
    "Pour le second compte, le code SWIFT de la banque est DEMOFRPP123.\n"
    "BIC :\n"
    "EXEMFRPP\n"
    "Le VIREMENT sera fait dès réception du PAIEMENT.\n")


def _police(taille: int):
    for chemin in ("C:/Windows/Fonts/arial.ttf",
                   "/System/Library/Fonts/Supplemental/Arial.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(chemin).exists():
            return ImageFont.truetype(chemin, taille)
    return ImageFont.load_default()


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# --- Texte ---------------------------------------------------------------

def texte() -> None:
    base = (EX / "texte_demo.txt").read_text(encoding="utf-8").rstrip()
    (EX / "texte_suite_demo.txt").write_text(
        base + "\n\nHugo Dupont rappellera Claire Martin. Julie Martin passera. "
        "Martin signera le bail.\n", encoding="utf-8")
    (EX / "reponse_ia_demo.txt").write_text(REPONSE_IA + "\n", encoding="utf-8")
    (EX / "texte_balises_demo.txt").write_text(
        "Compte rendu déjà passé dans un outil : [PERSONNE_1] a rappelé "
        "Hugo Dupont au 07 98 76 54 32 pour le dossier de [PERSONNE_1].\n",
        encoding="utf-8")
    (EX / "texte_nom_seul_demo.txt").write_text(TEXTE_NOM_SEUL, encoding="utf-8")
    (EX / "texte_bic_demo.txt").write_text(TEXTE_BIC, encoding="utf-8")


# --- Fichier -------------------------------------------------------------

def _tronquer(src: Path, dst: Path) -> None:
    data = src.read_bytes()
    dst.write_bytes(data[: len(data) // 2])


def fichier() -> None:
    ws = openpyxl.load_workbook(EX / "clients_demo.xlsx").active
    lignes = ["\t".join("" if c is None else str(c) for c in row)
              for row in ws.iter_rows(values_only=True)]
    # Excel écrit le « Texte Unicode » en UTF-16 petit-boutiste avec BOM.
    (EX / "clients_unicode_demo.txt").write_bytes(
        "\r\n".join(lignes).encode("utf-16") + "\r\n".encode("utf-16-le"))
    (EX / "clients_binaire_demo.csv").write_bytes(
        (EX / "clients_demo.xlsx").read_bytes())
    _tronquer(EX / "suivi_heures_demo.xlsx", EX / "suivi_heures_endommage_demo.xlsx")
    _docx_revisions(EX / "compte_rendu_revisions_demo.docx")
    _xlsx_tcd(EX / "synthese_tcd_demo.xlsx")


def _docx_revisions(path: Path) -> None:
    doc = Document()
    doc.add_heading("Compte rendu de la réunion d'équipe", 1)
    p = doc.add_paragraph("Présents : Pascal Marchand, Sophie Delaunay. ")
    run = p.add_run("Anne Kerbrat reprend le suivi des heures.")
    doc.add_comment([run], text="Prévenir Anne Kerbrat (anne.kerbrat@exemple-cuma.fr) "
                    "avant diffusion.", author="Mehdi Ohayon", initials="MO")

    # Suppression suivie : le texte retiré reste dans le fichier (<w:delText>).
    p_del = doc.add_paragraph("Contact du client : ")
    d = etree.SubElement(p_del._p, qn("w:del"))
    d.set(qn("w:id"), "11"); d.set(qn("w:author"), "Sophie Delaunay")
    d.set(qn("w:date"), "2026-11-20T09:00:00Z")
    r = etree.SubElement(d, qn("w:r"))
    etree.SubElement(r, qn("w:delText")).text = "Delphine Salvatore, 05 32 14 79 60"
    # Insertion suivie.
    i = etree.SubElement(p_del._p, qn("w:ins"))
    i.set(qn("w:id"), "12"); i.set(qn("w:author"), "Sophie Delaunay")
    i.set(qn("w:date"), "2026-11-20T09:01:00Z")
    r2 = etree.SubElement(i, qn("w:r"))
    etree.SubElement(r2, qn("w:t")).text = "voir la fiche client"

    doc.core_properties.author = "Pascal Marchand"
    doc.core_properties.last_modified_by = "Sophie Delaunay"
    doc.core_properties.title = "CR équipe — Anne Kerbrat"
    doc.save(str(path))


_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_HEURES = [("Delphine Salvatore", "Janvier", 151), ("Delphine Salvatore", "Février", 140),
           ("Anne Kerbrat", "Janvier", 120), ("Anne Kerbrat", "Février", 132),
           ("Mehdi Ohayon", "Janvier", 98), ("Mehdi Ohayon", "Février", 105)]


def _xlsx_tcd(path: Path) -> None:
    """Classeur avec un tableau croisé dynamique. openpyxl ne sait pas en
    créer : on écrit le classeur, puis on ajoute les trois parties du tableau
    croisé (définition du cache, enregistrements, tableau)."""
    wb = openpyxl.Workbook()
    src = wb.active
    src.title = "Heures"
    src.append(["Salarié", "Mois", "Heures"])
    for ligne in _HEURES:
        src.append(list(ligne))
    syn = wb.create_sheet("Synthese")
    noms = ["Delphine Salvatore", "Anne Kerbrat", "Mehdi Ohayon"]
    syn["A1"] = "Total des heures par salarié (tableau croisé)"
    syn["A3"], syn["B3"] = "Étiquettes de lignes", "Somme de Heures"
    for k, nom in enumerate(noms):
        syn.cell(row=4 + k, column=1, value=nom)
        syn.cell(row=4 + k, column=2, value=sum(h for n, _m, h in _HEURES if n == nom))
    syn["A7"], syn["B7"] = "Total général", sum(h for *_x, h in _HEURES)
    wb.save(path)

    mois = ["Janvier", "Février"]
    shared = "".join(f'<s v="{n}"/>' for n in noms)
    cache_def = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<pivotCacheDefinition xmlns="{_NS}" xmlns:r="{_R}" r:id="rId1" '
        f'refreshOnLoad="1" createdVersion="6" refreshedVersion="6" '
        f'minRefreshableVersion="3" recordCount="{len(_HEURES)}">'
        f'<cacheSource type="worksheet"><worksheetSource ref="A1:C{len(_HEURES) + 1}" '
        f'sheet="Heures"/></cacheSource><cacheFields count="3">'
        f'<cacheField name="Salarié" numFmtId="0"><sharedItems count="3">{shared}'
        f'</sharedItems></cacheField>'
        f'<cacheField name="Mois" numFmtId="0"><sharedItems count="2">'
        + "".join(f'<s v="{m}"/>' for m in mois) +
        '</sharedItems></cacheField>'
        '<cacheField name="Heures" numFmtId="0"><sharedItems containsSemiMixedTypes="0" '
        'containsString="0" containsNumber="1" containsInteger="1" minValue="98" '
        'maxValue="151"/></cacheField></cacheFields></pivotCacheDefinition>')
    records = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<pivotCacheRecords xmlns="{_NS}" count="{len(_HEURES)}">'
        + "".join(f'<r><x v="{noms.index(n)}"/><x v="{mois.index(m)}"/><n v="{h}"/></r>'
                  for n, m, h in _HEURES) + '</pivotCacheRecords>')
    table = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<pivotTableDefinition xmlns="{_NS}" name="TCD1" cacheId="1" '
        'applyNumberFormats="0" applyBorderFormats="0" applyFontFormats="0" '
        'applyPatternFormats="0" applyAlignmentFormats="0" applyWidthHeightFormats="1" '
        'dataCaption="Valeurs" updatedVersion="6" minRefreshableVersion="3" '
        'createdVersion="6" useAutoFormatting="1" itemPrintTitles="1" indent="0" '
        'outline="1" outlineData="1">'
        '<location ref="A3:B7" firstHeaderRow="1" firstDataRow="1" firstDataCol="1"/>'
        '<pivotFields count="3">'
        '<pivotField axis="axisRow" showAll="0"><items count="4"><item x="0"/>'
        '<item x="1"/><item x="2"/><item t="default"/></items></pivotField>'
        '<pivotField showAll="0"/><pivotField dataField="1" showAll="0"/></pivotFields>'
        '<rowFields count="1"><field x="0"/></rowFields>'
        '<rowItems count="4"><i><x/></i><i><x v="1"/></i><i><x v="2"/></i>'
        '<i t="grand"><x/></i></rowItems><colItems count="1"><i/></colItems>'
        '<dataFields count="1"><dataField name="Somme de Heures" fld="2" '
        'baseField="0" baseItem="0"/></dataFields></pivotTableDefinition>')
    rel = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
           'relationships">{}</Relationships>')
    T = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    parts = {
        "xl/pivotCache/pivotCacheDefinition1.xml": cache_def,
        "xl/pivotCache/pivotCacheRecords1.xml": records,
        "xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels": rel.format(
            f'<Relationship Id="rId1" Type="{T}pivotCacheRecords" '
            'Target="pivotCacheRecords1.xml"/>'),
        "xl/pivotTables/pivotTable1.xml": table,
        "xl/pivotTables/_rels/pivotTable1.xml.rels": rel.format(
            f'<Relationship Id="rId1" Type="{T}pivotCacheDefinition" '
            'Target="../pivotCache/pivotCacheDefinition1.xml"/>'),
        "xl/worksheets/_rels/sheet2.xml.rels": rel.format(
            f'<Relationship Id="rId1" Type="{T}pivotTable" '
            'Target="../pivotTables/pivotTable1.xml"/>'),
    }
    CT = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as zin, \
            zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename).decode("utf-8") \
                if item.filename.endswith((".xml", ".rels")) else zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace("</Types>", (
                    f'<Override PartName="/xl/pivotCache/pivotCacheDefinition1.xml" '
                    f'ContentType="{CT}pivotCacheDefinition+xml"/>'
                    f'<Override PartName="/xl/pivotCache/pivotCacheRecords1.xml" '
                    f'ContentType="{CT}pivotCacheRecords+xml"/>'
                    f'<Override PartName="/xl/pivotTables/pivotTable1.xml" '
                    f'ContentType="{CT}pivotTable+xml"/></Types>'))
            elif item.filename == "xl/_rels/workbook.xml.rels":
                data = data.replace("</Relationships>", (
                    f'<Relationship Id="rIdTcd1" Type="{T}pivotCacheDefinition" '
                    'Target="pivotCache/pivotCacheDefinition1.xml"/></Relationships>'))
            elif item.filename == "xl/workbook.xml":
                bloc = (f'<pivotCaches><pivotCache xmlns:r="{_R}" cacheId="1" '
                        'r:id="rIdTcd1"/></pivotCaches>')
                if "<calcPr" in data:
                    debut = data.index("<calcPr")
                    fin = data.index("/>", debut) + 2
                    data = data[:fin] + bloc + data[fin:]
                else:
                    data = data.replace("</workbook>", bloc + "</workbook>")
            zout.writestr(item, data)
        for name, content in parts.items():
            zout.writestr(name, content)
    tmp.replace(path)


# --- PDF -----------------------------------------------------------------

def _vectoriser(texte: str) -> fitz.Document:
    src = fitz.open()
    src.new_page().insert_textbox(fitz.Rect(50, 50, 550, 300), texte, fontsize=12)
    svg = src[0].get_svg_image(text_as_path=True)
    return fitz.open("pdf", fitz.open("svg", svg.encode()).convert_to_pdf())


def pdf() -> None:
    capture = (EX / "capture_mail_demo.png").read_bytes()

    # Scan « interrogeable » : la page est une image, la couche de texte du
    # copieur est invisible et lit mal certains chiffres.
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    zone = fitz.Rect(20, 40, 575, 417)
    page.insert_image(zone, stream=capture)
    for k, ligne in enumerate([
            "Delphine Salvatore delphine.salvatore@ateliers-tanguy.net",
            "Objet : Coordonnées bancaires pour le prélèvement",
            "Comme convenu au téléphone, voici les éléments pour la mise",
            "en place du prélèvement automatique de nos cotisations.",
            "Ateliers Tanguy EURL 14 rue des Charmilles, 44000 Nantes",
            "SIRET : 4O4 833 O48 OOO22", "IBAN : FR76 3OOO 6OOO O112 3456 789O 189",
            "Pour toute question, notre comptable Damien Lacroix reste",
            "joignable au O5 32 I4 79 6O.", "Bien cordialement, Delphine Salvatore"]):
        page.insert_text((50, 110 + 26 * k), ligne, fontsize=9, render_mode=3)
    doc.save(str(EX / "pdf_scan_interrogeable_demo.pdf"), deflate=True, garbage=3)

    # Texte vectorisé, avec un pied de page en vrai texte.
    doc = fitz.open()
    page = doc.new_page()
    page.show_pdf_page(page.rect, _vectoriser(
        "Attestation de Claire Martin, 18 rue des Acacias, 69003 Lyon, joignable "
        "au 06 12 34 56 78. IBAN FR76 3000 6000 0112 3456 7890 189."), 0)
    page.insert_text((50, 800), "Page 1 sur 1 - Document confidentiel", fontsize=9)
    doc.save(str(EX / "pdf_texte_vectorise_demo.pdf"))

    # PDF mixte : une page de texte, puis une page scannée.
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 60, 545, 400),
                        "Note de suivi du dossier Ateliers Tanguy EURL.\n\n"
                        "La gérante, Delphine Salvatore, nous a transmis ses coordonnées "
                        "bancaires par e-mail. La capture du mail est jointe en page 2.",
                        fontsize=11)
    doc.new_page().insert_image(fitz.Rect(20, 40, 575, 417), stream=capture)
    doc.save(str(EX / "pdf_mixte_demo.pdf"), deflate=True, garbage=3)

    # Protégé par mot de passe (« demo »).
    doc = fitz.open(str(EX / "note_dossier_capture_demo.pdf"))
    doc.save(str(EX / "pdf_protege_demo.pdf"), encryption=fitz.PDF_ENCRYPT_AES_256,
             user_pw="demo", owner_pw="demo-proprietaire")
    # Seuls les 2 premiers Ko : trop peu pour que le lecteur répare le fichier.
    # (Un PDF seulement tronqué en fin est réparé à l'ouverture : ses pages
    # perdues sortent blanches, sans fuite.)
    (EX / "pdf_endommage_demo.pdf").write_bytes(
        (EX / "note_dossier_capture_demo.pdf").read_bytes()[:2000])

    _pdf_elements_caches(EX / "pdf_elements_caches_demo.pdf")


def _pdf_elements_caches(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 545, 200),
                        "Validation des heures de novembre.\n\nDossier suivi par "
                        "Anne Kerbrat (anne.kerbrat@exemple-cuma.fr). Pièces jointes : "
                        "le relevé des heures, en trombone ci-dessous et dans le volet "
                        "Pièces jointes.", fontsize=11)
    releve = ("Salarié;Heures\nDelphine Salvatore;151\nAnne Kerbrat;120\n"
              "Mehdi Ohayon;98\n").encode("utf-8")
    doc.embfile_add("releve_heures.csv", releve, filename="releve_heures.csv")
    page.add_file_annot(fitz.Point(60, 230), releve, "releve_heures_annexe.csv")

    tampon = Image.new("RGB", (500, 120), (255, 255, 255))
    d = ImageDraw.Draw(tampon)
    d.rectangle([3, 3, 496, 116], outline=(180, 20, 20), width=6)
    d.text((24, 30), "VALIDÉ — Anne Kerbrat", fill=(180, 20, 20), font=_police(34))
    page.add_stamp_annot(fitz.Rect(300, 260, 550, 320), stamp=_png(tampon))

    # Calque masqué : invisible à l'écran, présent dans le fichier.
    oc = doc.add_ocg("Brouillon", on=False)
    page.insert_text((50, 380), "Brouillon : Mehdi Ohayon, 06 45 12 78 90", oc=oc,
                     fontsize=11)

    # Texte alternatif (balisage d'accessibilité), JavaScript et vignette.
    st = doc.get_new_xref()
    doc.update_object(st, "<</Type/StructElem/S/Figure/Alt(Photo d'Anne Kerbrat)>>")
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "StructTreeRoot", f"<</Type/StructTreeRoot/K {st} 0 R>>")
    # Clé ajoutée à côté des pièces jointes du document (Names/EmbeddedFiles).
    doc.xref_set_key(cat, "Names/JavaScript", "<</Names [(contact) <</S/JavaScript"
                     "/JS(app.alert('anne.kerbrat@exemple-cuma.fr'))>>]>>")
    vignette = Image.new("RGB", (60, 85), (255, 255, 255))
    ImageDraw.Draw(vignette).text((2, 10), "A. Kerbrat", fill=(0, 0, 0))
    page.insert_image(fitz.Rect(0, 0, 1, 1), stream=_png(vignette))
    xref = page.get_images()[-1][0]
    doc.xref_set_key(page.xref, "Thumb", f"{xref} 0 R")
    doc.save(str(path))


# --- Image ---------------------------------------------------------------

def image() -> None:
    capture = Image.open(EX / "capture_mail_demo.png").convert("RGB")
    capture.save(EX / "capture_mail_demo.gif")
    _tronquer(EX / "capture_mail_demo.png", EX / "image_endommagee_demo.png")
    # 13 500 × 13 500 = 182 millions de pixels : au-delà du seuil de 180
    # millions. Uniforme, le PNG ne pèse que quelques centaines de Ko.
    Image.new("L", (13500, 13500), 255).save(EX / "image_geante_demo.png",
                                             optimize=True)


# --- Réglages ------------------------------------------------------------

def reglages() -> None:
    (EX / "facture_tva_demo.txt").write_text(
        "Facture n° 2026-118 adressée à Claire Martin, Atelier des Acacias, "
        "18 rue des Acacias, 69003 Lyon. N° de TVA intracommunautaire : "
        "FR 14 987 654 324. Contact : claire.martin@exemple.fr.\n",
        encoding="utf-8")
    # Coupés en plein milieu, comme une écriture interrompue.
    prefs = ('{\n  "theme": "cap",\n  "output_dir": null,\n  "entity_overrides": '
             '{\n    "PERSON": false,\n    "PHO')
    (EX / "preferences_abimees_demo.json").write_text(prefs, encoding="utf-8")
    regles = ('{\n  "rules": [\n    {\n      "mode": "simple",\n      '
              '"pattern": "Projet Ardoise",\n      "action": "mask",\n      "ena')
    (EX / "regles_abimees_demo.json").write_text(regles, encoding="utf-8")


if __name__ == "__main__":
    texte()
    fichier()
    pdf()
    image()
    reglages()
    print("Exemples écrits dans", EX)
