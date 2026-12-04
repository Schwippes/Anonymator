# anonymator/files/pdf/redact.py
"""Caviardage d'un PDF et nettoyage de ce qui n'est pas dans le flux de page.

`apply_redactions` détruit réellement le texte du flux de contenu, ce qui est
l'essentiel. Mais trois porteurs de données vivent ailleurs dans le fichier et
y survivent intacts :

- **la valeur d'un champ de formulaire**, rangée dans l'objet du widget et non
  dans le flux. Elle est pourtant extraite par `get_text`, donc détectée,
  affichée à la revue et cochée par l'utilisateur : sans la vider ici, la donnée
  ressort d'un document que l'application vient de présenter comme caviardé ;
- **le contenu et l'auteur des annotations**, invisibles à l'aperçu de revue
  puisque l'extraction ne lit que les mots de la page ;
- **les pièces jointes embarquées et les titres de signets**, que `garbage=4`
  ne supprime pas : ils sont référencés depuis le catalogue, donc pas orphelins.
"""
from pathlib import Path
import re

import fitz

from anonymator.anonymize import apply_masking
from anonymator.pipeline import detect
from anonymator.report.audit import AuditReport

Rect = tuple[float, float, float, float]

# Types d'annotation qui portent la saisie de l'utilisateur. Le widget (champ de
# formulaire) est traité à part : il se vide, il ne se supprime pas.
_WIDGET = getattr(fitz, "PDF_ANNOT_WIDGET", 19)


def _clear_widgets(page: "fitz.Page", boxes: list["fitz.Rect"]) -> int:
    """Vide les champs de formulaire recoupant une zone caviardée.

    On se limite aux champs effectivement visés : l'utilisateur a coché des
    entités, pas décidé de vider tout le formulaire. Un champ intact hors zone
    reste donc rempli, comme le reste du texte non coché."""
    cleared = 0
    for widget in list(page.widgets() or []):
        if not any(widget.rect.intersects(b) for b in boxes):
            continue
        if not (widget.field_value or ""):
            continue
        # Affecter la chaîne vide ne prend pas : PyMuPDF ignore une valeur
        # fausse et laisse `/V` intact, donc la donnée reste dans le fichier
        # (vérifié en 1.28). Une espace, elle, est bien écrite et régénère le
        # flux d'apparence sans le texte.
        widget.field_value = " "
        widget.update()
        try:
            # Affinage : `/V` réellement vide plutôt qu'une espace. Passe par
            # l'objet brut, faute d'API publique pour le faire. Sans effet sur
            # la fuite, déjà traitée ci-dessus — d'où le garde silencieux.
            page.parent.xref_set_key(widget.xref, "V", "()")
        except Exception:   # noqa: BLE001 — API bas niveau, absente ailleurs
            pass
        cleared += 1
    return cleared


# Pseudonymes écrits dans les zones : fond clair, texte noir, police Helvetica.
_LABEL_FILL = (0.93, 0.95, 0.97)
_LABEL_FONT = "helv"
_MIN_FONT = 6.0
# Libellé d'une zone tracée à la main : reste noire, même en mode pseudonymes.
BLACK = "noir"


def _fit_font(text: str, box: "fitz.Rect") -> float | None:
    """Plus grande taille (≤ celle de la ligne, ≥ 6 pt) à laquelle `text` tient
    dans `box`, ou None. PyMuPDF n'écrit rien, sans erreur, quand le texte
    déborde : la mesure doit précéder."""
    fs = min(box.height / 1.25, 12.0)
    while fs >= _MIN_FONT:
        if fitz.get_text_length(text, fontname=_LABEL_FONT, fontsize=fs) <= box.width - 1:
            return fs
        fs -= 0.5
    return None


def redact_page(page: "fitz.Page", rects: list[Rect], labels=None) -> int:
    """Marque chaque rectangle pour rédaction puis applique — destruction réelle
    du texte dans le flux du PDF (pas un simple masque visuel).

    `labels` (pseudonymes) : une entrée par rectangle, `None` ou
    `(balise, forme_courte)` où `forme_courte` est un appelable (la table ne
    retient une forme courte que si elle est réellement écrite). Avec un
    libellé, la zone est claire et porte la balise ; à défaut de place, police
    réduite, puis forme courte, puis zone sans texte. Sans `labels`, zones
    noires comme avant. Renvoie le nombre de libellés qui n'ont pas tenu.

    Les champs de formulaire visés sont vidés avant : `apply_redactions` ne
    touche pas à leur valeur, qui vit hors du flux de page."""
    boxes = [fitz.Rect(*r) for r in rects]
    _clear_widgets(page, boxes)
    dropped = 0
    for i, box in enumerate(boxes):
        label = labels[i] if labels is not None and i < len(labels) else None
        if labels is None:
            page.add_redact_annot(box, fill=(0, 0, 0))
            continue
        if label == BLACK:
            page.add_redact_annot(box, fill=(0, 0, 0))
            continue
        if label is None:
            page.add_redact_annot(box, fill=_LABEL_FILL)
            continue
        full, short = label
        text, fs = full, _fit_font(full, box)
        if fs is None:
            text = short()
            fs = _fit_font(text, box)
        if fs is None:
            dropped += 1
            page.add_redact_annot(box, fill=_LABEL_FILL)
            continue
        page.add_redact_annot(box, text=text, fontname=_LABEL_FONT, fontsize=fs,
                              fill=_LABEL_FILL, text_color=(0, 0, 0),
                              align=fitz.TEXT_ALIGN_CENTER)
    # Les pixels d'image sous une zone caviardée sont effacés dans le bitmap
    # lui-même, pas seulement recouverts : le bitmap d'origine n'est plus
    # extractible du fichier. Le reste de l'image est conservé : depuis la
    # lecture OCR des images, un nom lu dans une capture ne doit pas faire
    # disparaître toute la capture.
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)
    return dropped


def scrub_annotations(doc: "fitz.Document", ner, ref,
                      report: AuditReport) -> None:
    """Masque le contenu des annotations et efface le nom de leur auteur.

    Une annotation n'est jamais proposée à la revue : son texte n'appartient pas
    au flux de page, donc l'extraction ne le voit pas. On applique donc ici les
    seules entités confirmées, comme pour les commentaires d'un .docx — une
    donnée invisible à l'écran ne peut pas être arbitrée à l'écran."""
    for index, page in enumerate(doc, 1):
        for annot in list(page.annots() or []):
            if annot.type[0] == _WIDGET:
                continue                  # champ de formulaire : cf. _clear_widgets
            info = annot.info
            author = info.get("title") or ""
            changes = {}
            # Le contenu et l'objet (« Appel Claire Martin ») sont deux textes
            # libres, l'un comme l'autre affichés par les lecteurs.
            for cle in ("content", "subject"):
                texte = info.get(cle) or ""
                if not texte.strip():
                    continue
                ents = [e for e in detect(texte, ner, ref) if e.confirmed]
                if ents:
                    for e in ents:
                        report.add(e.type, e.value, ref.tag_entity(e),
                                   f"page {index} / Annotation")
                    changes[cle] = apply_masking(texte, ents, ref)
            if author.strip():
                report.add("META", author, "", "Métadonnées / Auteur d'annotation")
                # Une espace, pas la chaîne vide : PyMuPDF ignore une valeur
                # fausse et laisse le champ intact (même piège que pour la
                # valeur d'un champ de formulaire, cf. `_clear_widgets`).
                changes["title"] = " "
            if changes:
                annot.set_info(**changes)
                annot.update()


def scrub_toc(doc: "fitz.Document", ner, ref, report: AuditReport) -> None:
    """Masque les titres de signets. « Dossier de Claire Petit » nomme la
    personne dans le volet de navigation, sans jamais paraître sur une page."""
    toc = doc.get_toc()
    if not toc:
        return
    changed = False
    for entry in toc:
        title = entry[1] or ""
        if not title.strip():
            continue
        ents = [e for e in detect(title, ner, ref) if e.confirmed]
        if not ents:
            continue
        for e in ents:
            report.add(e.type, e.value, ref.tag_entity(e), "Signet")
        entry[1] = apply_masking(title, ents, ref)
        changed = True
    if changed:
        doc.set_toc(toc)


# Marge autour de la zone visible couverte par le nettoyage du hors-champ : un
# contenu posé à plusieurs pages de distance reste couvert.
_HORS_CHAMP = 1e5
# Tolérance, en points, avant de tenir une image pour débordante.
_TOLERANCE = 0.5


def _outside_view(page: "fitz.Page") -> bool:
    """Vrai si la page porte du texte ou une image hors de sa zone visible."""
    vue = page.rect
    mots = page.get_text("words", clip=fitz.INFINITE_RECT(),
                         flags=fitz.TEXTFLAGS_WORDS & ~fitz.TEXT_MEDIABOX_CLIP)
    if any(not fitz.Rect(w[:4]).intersects(vue) or not fitz.Rect(w[:4]) in vue
           for w in mots):
        return True
    marge = vue + (-_TOLERANCE, -_TOLERANCE, _TOLERANCE, _TOLERANCE)
    return any(not fitz.Rect(info["bbox"]) in marge
               for info in page.get_image_info())


def remove_outside_view(page: "fitz.Page") -> bool:
    """Détruit ce qui est posé hors de la zone visible de la page et renvoie
    vrai s'il y avait quelque chose.

    Page rognée (CropBox), texte posé hors page, image qui déborde : ce contenu
    n'est ni extrait ni montré à la revue, mais il reste dans le fichier, où un
    copier-coller ou un « annuler le rognage » le rend. Rien de ce qui est hors
    champ n'ayant été revu, on retire tout : le texte, et les pixels des images
    débordantes (la partie visible de l'image est conservée). Les tracés sont
    laissés : un cadre qui touche le bord de page n'a pas à disparaître."""
    if not _outside_view(page):
        return False
    vue = page.rect
    x0, y0 = vue.x0 - _HORS_CHAMP, vue.y0 - _HORS_CHAMP
    x1, y1 = vue.x1 + _HORS_CHAMP, vue.y1 + _HORS_CHAMP
    for bande in (fitz.Rect(x0, y0, x1, vue.y0), fitz.Rect(x0, vue.y1, x1, y1),
                  fitz.Rect(x0, vue.y0, vue.x0, vue.y1),
                  fitz.Rect(vue.x1, vue.y0, x1, vue.y1)):
        page.add_redact_annot(bande, fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS,
                          graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    return True


_FILE_ATTACHMENT = getattr(fitz, "PDF_ANNOT_FILE_ATTACHMENT", 17)
_SOUND = getattr(fitz, "PDF_ANNOT_SOUND", 18)
_REF = re.compile(rb"(\d+) 0 R")


def _appearance_has_image(doc: "fitz.Document", annot_xref: int) -> bool:
    """Vrai si l'apparence de l'annotation dessine une image (tampon image,
    signature scannée). On suit les objets référencés depuis /AP seulement :
    jamais /P, qui mènerait aux images de la page elle-même."""
    kind, ap = doc.xref_get_key(annot_xref, "AP")
    if kind == "null":
        return False
    a_voir = [int(x) for x in _REF.findall(ap.encode())]
    vus: set[int] = set()
    while a_voir and len(vus) < 200:
        xref = a_voir.pop()
        if xref in vus or xref <= 0 or xref >= doc.xref_length():
            continue
        vus.add(xref)
        if doc.xref_get_key(xref, "Subtype")[1] == "/Image":
            return True
        a_voir += [int(x) for x in _REF.findall(doc.xref_object(xref).encode())]
    return False


def drop_annotation_payloads(doc: "fitz.Document", report: AuditReport) -> None:
    """Retire les annotations qui portent un contenu que la revue ne voit pas.

    - pièce jointe déposée en annotation (le trombone) et son : un fichier
      opaque, souvent la source du document, qui s'extrait en deux clics ;
      `embfile_names` ne liste que les pièces jointes du document, pas celles-ci ;
    - annotation dont l'apparence est une image (tampon, signature scannée) :
      l'aperçu la montre, mais ni l'OCR ni le caviardage n'y touchent, une zone
      manuelle tracée dessus comprise, puisqu'elle vit hors du flux de page."""
    for index, page in enumerate(doc, 1):
        for annot in list(page.annots() or []):
            kind = annot.type[0]
            if kind in (_FILE_ATTACHMENT, _SOUND):
                nom = ""
                try:
                    nom = annot.file_info.get("filename", "")
                except Exception:   # noqa: BLE001 — son : pas de fichier
                    pass
                report.add("META", nom or "(pièce jointe)", "",
                           f"page {index} / Pièce jointe d'annotation retirée")
                page.delete_annot(annot)
            elif _appearance_has_image(doc, annot.xref):
                report.add("IMAGE", "Image d'annotation (tampon, signature)", "",
                           f"page {index}")
                page.delete_annot(annot)
        for widget in list(page.widgets() or []):
            if _appearance_has_image(doc, widget.xref):
                report.add("IMAGE", "Image de champ (signature)", "", f"page {index}")
                page.delete_widget(widget)


def scrub_links(doc: "fitz.Document", ner, ref, report: AuditReport) -> None:
    """Retire les liens qui portent une donnée : `mailto:` vers une personne,
    adresse nominative. La cible d'un lien n'est pas du texte de la page :
    la revue ne la montre pas. Les liens qui lancent un fichier local
    (chemin de poste, nom d'utilisateur) sont retirés dans tous les cas."""
    for index, page in enumerate(doc, 1):
        for link in list(page.get_links()):
            if link.get("kind") == fitz.LINK_LAUNCH:
                report.add("META", link.get("file", "") or "(lien)", "",
                           f"page {index} / Lien vers un fichier retiré")
                page.delete_link(link)
                continue
            uri = link.get("uri") or ""
            if not uri.strip():
                continue
            ents = [e for e in detect(uri, ner, ref) if e.confirmed]
            if not ents:
                continue
            for e in ents:
                report.add(e.type, e.value, ref.tag_entity(e), f"page {index} / Lien")
            page.delete_link(link)


def drop_hidden_carriers(doc: "fitz.Document", report: AuditReport) -> None:
    """Retire ce qui recopie le document hors des pages :

    - l'arbre de structure (PDF balisé, export Word) : textes alternatifs des
      images (« Photo de Claire Martin »), titres et textes de remplacement,
      que les lecteurs d'écran lisent à voix haute ;
    - les vignettes de page (/Thumb) : une image de la page d'origine, avant
      caviardage ;
    - le JavaScript du document et des actions, qui peut contenir n'importe
      quel texte."""
    cat = doc.pdf_catalog()
    if doc.xref_get_key(cat, "StructTreeRoot")[0] != "null":
        doc.xref_set_key(cat, "StructTreeRoot", "null")
        report.add("META", "Balisage d'accessibilité", "",
                   "Structure retirée (textes alternatifs)")
    for index, page in enumerate(doc, 1):
        if doc.xref_get_key(page.xref, "Thumb")[0] != "null":
            doc.xref_set_key(page.xref, "Thumb", "null")
            report.add("META", "Vignette de page", "", f"page {index} / retirée")
    names = doc.xref_get_key(cat, "Names/JavaScript")
    if names[0] != "null":
        doc.xref_set_key(cat, "Names/JavaScript", "null")
        report.add("META", "JavaScript du document", "", "Script retiré")
    if "JavaScript" in doc.xref_get_key(cat, "OpenAction")[1]:
        doc.xref_set_key(cat, "OpenAction", "null")
    doc.xref_set_key(cat, "AA", "null")
    doc.scrub(attached_files=False, clean_pages=False, embedded_files=False,
              hidden_text=False, javascript=True, metadata=False,
              redactions=False, remove_links=False, reset_fields=False,
              reset_responses=False, thumbnails=False, xml_metadata=False)


def remove_images(doc: "fitz.Document", report: AuditReport) -> int:
    """Retire toutes les images des pages et renvoie leur nombre.

    Repli quand le moteur OCR manque à la build : les images n'ont pas été
    lues, donc une carte d'identité ou une signature collée dans une page de
    texte sortirait intacte d'un document présenté comme caviardé. On les
    retire toutes, logos compris. Le texte et les tracés de la page ne sont
    pas touchés (rédaction limitée aux images)."""
    removed = 0
    for index, page in enumerate(doc, 1):
        boxes = [fitz.Rect(info["bbox"]) for info in page.get_image_info()]
        boxes = [b for b in boxes if not (b & page.rect).is_empty]
        if not boxes:
            continue
        for box in boxes:
            page.add_redact_annot(box, fill=False)
            report.add("IMAGE", "Image", "", f"page {index}")
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE,
                              graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                              text=fitz.PDF_REDACT_TEXT_NONE)
        removed += len(boxes)
    return removed


def drop_embedded_files(doc: "fitz.Document", report: AuditReport) -> None:
    """Retire les pièces jointes embarquées.

    Leur contenu est opaque — c'est souvent le tableur source du rapport — donc
    ni analysable ni masquable. Elles voyagent avec le PDF et s'extraient en
    deux clics dans un lecteur : les laisser reviendrait à diffuser le fichier
    source à côté du document caviardé."""
    for name in list(doc.embfile_names() or []):
        doc.embfile_del(name)
        report.add("META", name, "", "Pièce jointe retirée")


def purge_metadata(doc: "fitz.Document") -> None:
    """Vide les métadonnées document et le bloc XML (XMP)."""
    doc.set_metadata({})
    try:
        doc.del_xml_metadata()
    except Exception:   # noqa: BLE001 — absent sur certains PDF, sans gravité
        pass


def save_redacted(doc: "fitz.Document", out_path: Path) -> None:
    """Sauvegarde avec nettoyage (garbage collection des objets orphelins)."""
    doc.save(str(out_path), garbage=4, deflate=True, clean=True)
