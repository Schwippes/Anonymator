# anonymator/files/pdf/pdf_io.py
from datetime import datetime
from pathlib import Path

from anonymator.ner import NerDetector
from anonymator.referential import Referential
from anonymator.core.chunking import detect_long
from anonymator.anonymize import apply_masking
from anonymator.report.audit import AuditReport
from anonymator.output_naming import anonymized_path
from anonymator.files import txt_io
from anonymator.files.anonymize_file import FileResult
from anonymator.files.pdf import extract, image_ocr, redact, render, propagate
from anonymator.files.textlayer import WordBox, PageScan  # noqa: F401

Rect = tuple[float, float, float, float]


def scan_pdf(path: Path, ner: NerDetector, ref: Referential,
             ocr=None) -> list[PageScan]:
    """Extrait chaque page (texte plat + boîtes) et détecte les entités.

    `ocr` fourni, le texte des images de chaque page est lu et ajouté à sa
    couche texte (cf. `image_ocr`) : ce qui y est détecté passe en revue et est
    caviardé comme le reste.
    Lève ScannedPdfNotSupported / EncryptedPdfError / CorruptPdfError."""
    doc = extract.open_document(path)
    try:
        extract.ensure_native(doc)
        pages = extract.extract_pages(doc)
        if ocr is not None:
            pages = [image_ocr.with_page_text(
                         pt, image_ocr.image_text(doc[pt.page_index], ocr, pt.words,
                                                  pt.page_index))
                     for pt in pages]
    finally:
        doc.close()
    per_page = [detect_long(pt.text, ner, ref) for pt in pages]
    per_page = propagate.propagate_across_pages(pages, per_page)
    return [PageScan(pt.page_index, pt.text, pt.words, ents)
            for pt, ents in zip(pages, per_page)]


def anonymize_pdf_text(path: Path, ner: NerDetector, ref: Referential,
                       output_dir: Path, when: datetime) -> FileResult:
    """Mode extraction : texte plat de toutes les pages → pipeline texte → .txt."""
    doc = extract.open_document(path)
    try:
        extract.ensure_native(doc)
        pages = extract.extract_pages(doc)
    finally:
        doc.close()
    text = "\n\n".join(p.text for p in pages)
    ents = [e for e in detect_long(text, ner, ref) if e.confirmed]
    report = AuditReport()
    for e in ents:
        report.add(e.type, e.value, ref.tag_entity(e), "pdf")
    masked = apply_masking(text, ents, ref)
    out = anonymized_path(path.with_suffix(".txt"), output_dir, when)
    txt_io.write_text(masked, "utf-8", out)
    return FileResult(out, report)


def anonymize_pdf_text_from_session(path: Path, session, output_dir: Path,
                                    when: datetime) -> FileResult:
    """Mode extraction cohérent avec la revue visuelle : masque page par page
    uniquement l'ensemble retenu de la session (décochages type/valeur honorés),
    puis joint les pages comme anonymize_pdf_text. Contrairement à celui-ci, ne
    re-détecte pas — une valeur décochée reste en clair dans le .txt.

    `session` est un PdfReviewSession (typage canard pour éviter un import
    circulaire : pdf_review_session importe déjà PageScan depuis ce module)."""
    ref = session.ref
    ents_by_page = session.retained_entities_by_page()
    report = AuditReport()
    parts: list[str] = []
    for page_index, text in session.page_texts():
        ents = ents_by_page.get(page_index, [])
        for e in ents:
            report.add(e.type, e.value, ref.tag_entity(e), f"page {page_index + 1}")
        parts.append(apply_masking(text, ents, ref))
    masked = "\n\n".join(parts)
    out = anonymized_path(path.with_suffix(".txt"), output_dir, when)
    txt_io.write_text(masked, "utf-8", out)
    return FileResult(out, report)


def anonymize_pdf_redact(path: Path, rects_by_page: dict[int, list[Rect]],
                         output_dir: Path, when: datetime,
                         ner: NerDetector | None = None,
                         ref: Referential | None = None,
                         report: AuditReport | None = None,
                         remove_images: bool = False,
                         labels_by_page: dict | None = None) -> Path:
    """Mode rédaction : caviarde les rectangles retenus par page, nettoie ce qui
    vit hors du flux de page, purge les métadonnées, sauvegarde. L'original
    n'est jamais modifié.

    `remove_images` : à demander quand l'analyse n'a pas pu lire les images
    (moteur OCR absent) ; elles sont alors retirées de toutes les pages, sans
    quoi leur contenu sortirait sans examen (cf. `redact.remove_images`).

    Le contenu posé hors de la zone visible (page rognée, image débordante) est
    détruit : il n'a jamais été revu (cf. `redact.remove_outside_view`). Les
    annotations à pièce jointe ou à image, l'arbre de structure, les vignettes
    et le JavaScript sont retirés dans tous les cas.

    `ner`/`ref` fournis, les annotations, les titres de signets et les cibles
    des liens passent par la détection ; les pièces jointes sont retirées dans
    tous les cas. Ces trois
    porteurs n'apparaissent jamais dans l'aperçu de revue, l'extraction ne
    lisant que les mots de la page : sans cette passe, ils sortaient intacts
    d'un document présenté comme caviardé.

    `labels_by_page` (pseudonymes) : par page, les libellés alignés sur les
    rectangles (voir `redact.redact_page`)."""
    report = report if report is not None else AuditReport()
    doc = extract.open_document(path)
    try:
        for i, page in enumerate(doc):
            if redact.remove_outside_view(page):
                report.add("HORS_CHAMP", "Contenu hors de la zone visible", "",
                           f"page {i + 1}")
            rects = rects_by_page.get(i, [])
            if rects:
                labels = labels_by_page.get(i) if labels_by_page is not None else None
                dropped = redact.redact_page(page, rects, labels)
                for _ in range(dropped or 0):
                    report.add("PSEUDO", "(pseudonyme sans place)", "",
                               f"page {i + 1}")
        if remove_images:
            redact.remove_images(doc, report)
        redact.drop_annotation_payloads(doc, report)
        if ner is not None and ref is not None:
            redact.scrub_annotations(doc, ner, ref, report)
            redact.scrub_toc(doc, ner, ref, report)
            redact.scrub_links(doc, ner, ref, report)
        redact.drop_embedded_files(doc, report)
        redact.drop_hidden_carriers(doc, report)
        redact.purge_metadata(doc)
        out = anonymized_path(path, output_dir, when)
        redact.save_redacted(doc, out)
    finally:
        doc.close()
    return out


def page_count(path: Path) -> int:
    """Nombre de pages, sans extraire le texte. Lève EncryptedPdfError /
    CorruptPdfError si le document est inexploitable (via open_document)."""
    doc = extract.open_document(path)
    try:
        return doc.page_count
    finally:
        doc.close()


def render_page_at(path: Path, page_index: int,
                   zoom: float = render.RENDER_ZOOM) -> bytes:
    """Rend une page en PNG (pour l'aperçu de revue)."""
    doc = extract.open_document(path)
    try:
        return render.render_page(doc[page_index], zoom=zoom)
    finally:
        doc.close()
