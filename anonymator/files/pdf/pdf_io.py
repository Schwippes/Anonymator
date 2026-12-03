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
from anonymator.files.pdf import extract, redact, render, propagate
from anonymator.files.textlayer import WordBox, PageScan  # noqa: F401

Rect = tuple[float, float, float, float]


def scan_pdf(path: Path, ner: NerDetector, ref: Referential) -> list[PageScan]:
    """Extrait chaque page (texte plat + boîtes) et détecte les entités.
    Lève ScannedPdfNotSupported / EncryptedPdfError / CorruptPdfError."""
    doc = extract.open_document(path)
    try:
        extract.ensure_native(doc)
        pages = extract.extract_pages(doc)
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
        report.add(e.type, e.value, ref.tag_for(e.type), "pdf")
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
            report.add(e.type, e.value, ref.tag_for(e.type), f"page {page_index + 1}")
        parts.append(apply_masking(text, ents, ref))
    masked = "\n\n".join(parts)
    out = anonymized_path(path.with_suffix(".txt"), output_dir, when)
    txt_io.write_text(masked, "utf-8", out)
    return FileResult(out, report)


def anonymize_pdf_redact(path: Path, rects_by_page: dict[int, list[Rect]],
                         output_dir: Path, when: datetime,
                         ner: NerDetector | None = None,
                         ref: Referential | None = None,
                         report: AuditReport | None = None) -> Path:
    """Mode rédaction : caviarde les rectangles retenus par page, nettoie ce qui
    vit hors du flux de page, purge les métadonnées, sauvegarde. L'original
    n'est jamais modifié.

    Les images sont retirées de toutes les pages (cf. `redact.remove_images`) :
    leur contenu n'est pas analysé.

    `ner`/`ref` fournis, les annotations et les titres de signets passent par la
    détection ; les pièces jointes sont retirées dans tous les cas. Ces trois
    porteurs n'apparaissent jamais dans l'aperçu de revue, l'extraction ne
    lisant que les mots de la page : sans cette passe, ils sortaient intacts
    d'un document présenté comme caviardé."""
    report = report if report is not None else AuditReport()
    doc = extract.open_document(path)
    try:
        for i, page in enumerate(doc):
            rects = rects_by_page.get(i, [])
            if rects:
                redact.redact_page(page, rects)
        redact.remove_images(doc, report)
        if ner is not None and ref is not None:
            redact.scrub_annotations(doc, ner, ref, report)
            redact.scrub_toc(doc, ner, ref, report)
        redact.drop_embedded_files(doc, report)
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
